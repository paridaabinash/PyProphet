"""
Backtest Engine — hourly orchestrator (Section 16.3).

Triggered after each 1-hour compute window. Runs two independent analyses:
  Mode 1 — Missed Opportunity Scan: replays full scoring across the hour's candles,
           identifies valid setups that were not emitted as signals, forward-simulates them.
  Mode 2 — SL Autopsy Scan: for each CLOSED_SL trade, replays entry variants A/B/C
           and forward-simulates to determine whether entry timing was the issue.

Writes results to `backtest_events` table. Never touches live tables.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from datetime import datetime, timedelta

import pandas as pd
import pandas_ta as ta

from sqlalchemy import select, and_

from backend.config import (
    SYMBOL, HISTORICAL_CANDLES,
    SIGNAL_COOLDOWN_S,
    VOLATILITY_ATR_PERIOD, VOLATILITY_AVG_PERIOD,
    VOLATILITY_RATIO_MIN, VOLATILITY_RATIO_MAX,
    MICRO_TREND_CANDLES, MICRO_TREND_MIN_PAIRS,
    SPREAD_MAX_PCT,
    WEIGHT_OB_IMBALANCE, WEIGHT_TICK_MOMENTUM, WEIGHT_MICRO_SR,
    WEIGHT_CANDLE_BODY, WEIGHT_BODY_ACCEL, WEIGHT_WICK_REJECTION,
    WEIGHT_VOLUME_CONFIRM, WEIGHT_LIQUIDATION, WEIGHT_HTF_CHANNEL,
    RAW_SCORE_TOTAL,
    STRONG_THRESHOLD, SCALP_THRESHOLD,
    STRONG_TP_MULT, STRONG_SL_MULT, SCALP_TP_MULT, SCALP_SL_MULT,
    EXTENDED_SL_MULT, EXTENDED_TIME_LIMIT_S,
    MIN_RANGE_PCT, TICK_WINDOW_FOR_RANGE,
    SCALP_TIME_LIMIT_S, STRONG_TIME_LIMIT_S,
    BACKTEST_TRIGGER_INTERVAL_H,
    BACKTEST_VOL_LOW_MAX, BACKTEST_VOL_HIGH_MIN,
    BACKTEST_NEAR_MISS_LOWER,
    TRADE_AMOUNT_USDT,
)
from backend.brain.market_state import MarketState
from backend.brain.pandas_brain import PandasScalpBrain
from backend.brain.scoring_detail import ScoringDetail
from backend.database import AsyncSessionLocal
from backend.models import AppSignal, UserTrade, BacktestEvent, ScoringSnapshot
from backend.services.forward_simulator import simulate_trade, SimResult
from backend.enums import (
    Direction, SignalTier, BrainMode, ExchangeMode, TradeStatus,
    ScoringOutcome, BacktestMode, VolRegime, TimeSession,
    SuppressionReason, BacktestOutcome, AutopsyVariant,
)

logger = logging.getLogger(__name__)

# Dedicated brain instance for replay — never used by live system
_replay_brain = PandasScalpBrain()


def _get_config_snapshot() -> dict:
    """Freeze current config.py weights into a JSON-serializable dict."""
    return {
        "VOLATILITY_RATIO_MIN": VOLATILITY_RATIO_MIN,
        "VOLATILITY_RATIO_MAX": VOLATILITY_RATIO_MAX,
        "MICRO_TREND_CANDLES": MICRO_TREND_CANDLES,
        "MICRO_TREND_MIN_PAIRS": MICRO_TREND_MIN_PAIRS,
        "SPREAD_MAX_PCT": SPREAD_MAX_PCT,
        "WEIGHT_OB_IMBALANCE": WEIGHT_OB_IMBALANCE,
        "WEIGHT_TICK_MOMENTUM": WEIGHT_TICK_MOMENTUM,
        "WEIGHT_MICRO_SR": WEIGHT_MICRO_SR,
        "WEIGHT_CANDLE_BODY": WEIGHT_CANDLE_BODY,
        "WEIGHT_BODY_ACCEL": WEIGHT_BODY_ACCEL,
        "WEIGHT_WICK_REJECTION": WEIGHT_WICK_REJECTION,
        "WEIGHT_VOLUME_CONFIRM": WEIGHT_VOLUME_CONFIRM,
        "WEIGHT_LIQUIDATION": WEIGHT_LIQUIDATION,
        "WEIGHT_HTF_CHANNEL": WEIGHT_HTF_CHANNEL,
        "RAW_SCORE_TOTAL": RAW_SCORE_TOTAL,
        "STRONG_THRESHOLD": STRONG_THRESHOLD,
        "SCALP_THRESHOLD": SCALP_THRESHOLD,
        "STRONG_TP_MULT": STRONG_TP_MULT,
        "STRONG_SL_MULT": STRONG_SL_MULT,
        "SCALP_TP_MULT": SCALP_TP_MULT,
        "SCALP_SL_MULT": SCALP_SL_MULT,
        "EXTENDED_SL_MULT": EXTENDED_SL_MULT,
        "SCALP_TIME_LIMIT_S": SCALP_TIME_LIMIT_S,
        "STRONG_TIME_LIMIT_S": STRONG_TIME_LIMIT_S,
        "EXTENDED_TIME_LIMIT_S": EXTENDED_TIME_LIMIT_S,
    }


def _classify_vol_regime(atr_ratio: float | None) -> int:
    """Returns VolRegime int: LOW=0 / MEDIUM=1 / HIGH=2 based on ATR ratio."""
    if atr_ratio is None:
        return VolRegime.to_int("MEDIUM")
    if atr_ratio <= BACKTEST_VOL_LOW_MAX:
        return VolRegime.to_int("LOW")
    if atr_ratio >= BACKTEST_VOL_HIGH_MIN:
        return VolRegime.to_int("HIGH")
    return VolRegime.to_int("MEDIUM")


def _classify_time_session(ts: datetime) -> int:
    """Returns TimeSession int: ASIAN=0 / EU=1 / US=2 based on UTC hour."""
    hour = ts.hour
    if 0 <= hour < 8:
        return TimeSession.to_int("ASIAN")
    elif 8 <= hour < 16:
        return TimeSession.to_int("EU")
    else:
        return TimeSession.to_int("US")


def _build_component_scores_json(detail: ScoringDetail, sim: "SimResult | None" = None) -> dict:
    """Extract component scores + optional sim diagnostics into a JSON-serializable dict."""
    d = {
        "ob_imbalance_pts": detail.score_ob_imbalance,
        "tick_momentum_pts": detail.score_tick_momentum,
        "micro_sr_pts": detail.score_micro_sr,
        "body_pressure_pts": detail.score_candle_body,
        "body_accel_pts": detail.score_body_accel,
        "wick_rejection_pts": detail.score_wick_rejection,
        "volume_confirm_pts": detail.score_volume_confirm,
        "liquidation_pts": detail.score_liquidation,
        "htf_channel_pts": detail.score_htf_channel,
        "raw_total": detail.raw_total,
        "normalized_score": detail.normalized_score,
    }
    if sim is not None:
        d["resolution_time_s"] = sim.resolution_time_s
        d["max_favorable_excursion_pct"] = sim.max_favorable_excursion_pct
        d["max_adverse_excursion_pct"] = sim.max_adverse_excursion_pct
    return d


def _build_synthetic_market_state(candles: list[dict], idx: int) -> MarketState:
    """
    Build a synthetic MarketState from historical candle data at position `idx`.
    Uses candles[0:idx+1] as the candle buffer.
    Tick buffer and OB are synthesized from candle data (limited fidelity).
    """
    state = MarketState()

    # Populate candle buffer (up to 300 most recent closed candles before idx)
    start = max(0, idx - HISTORICAL_CANDLES + 1)
    for i in range(start, idx + 1):
        state.candles_buffer.append(candles[i])

    current_candle = candles[idx]
    state.current_price = current_candle["close"]

    # Synthesize partial candle from current
    state.partial_candle = {
        "open": current_candle["open"],
        "high": current_candle["high"],
        "low": current_candle["low"],
        "close": current_candle["close"],
        "volume": current_candle["volume"],
        "timestamp_ms": int(current_candle["timestamp"].timestamp() * 1000)
            if isinstance(current_candle["timestamp"], pd.Timestamp) else 0,
    }

    # Synthesize tick buffer from last few candles
    for i in range(max(0, idx - 4), idx + 1):
        c = candles[i]
        ts = c["timestamp"].timestamp() if isinstance(c["timestamp"], pd.Timestamp) else time.time()
        state.tick_buffer.append({"price": c["open"], "timestamp": ts, "volume": c["volume"] / 4})
        state.tick_buffer.append({"price": c["high"], "timestamp": ts + 15, "volume": c["volume"] / 4})
        state.tick_buffer.append({"price": c["low"], "timestamp": ts + 30, "volume": c["volume"] / 4})
        state.tick_buffer.append({"price": c["close"], "timestamp": ts + 45, "volume": c["volume"] / 4})

    # Synthesize order book from current candle's price (minimal — spread gate will pass)
    price = state.current_price
    spread = price * 0.0001  # 0.01% synthetic spread
    snap = {
        "bids": [(price - spread / 2, 1.0), (price - spread, 0.5)],
        "asks": [(price + spread / 2, 1.0), (price + spread, 0.5)],
        "timestamp": time.time(),
    }
    state.orderbook_snapshots.append(snap)
    state.orderbook_snapshots.append(snap)
    state.orderbook_snapshots.append(snap)

    return state


# ═══════════════════════════════════════════════════════════════════════
# BACKTEST LOOP
# ═══════════════════════════════════════════════════════════════════════

async def backtest_engine_loop():
    """Background task: runs the backtest engine every BACKTEST_TRIGGER_INTERVAL_H hours."""
    logger.info("[Backtest Engine] Started. Waiting for first window to complete...")
    await asyncio.sleep(60)  # Brief startup delay

    while True:
        try:
            await _run_backtest_session()
        except Exception as e:
            logger.error(f"[Backtest Engine] Error: {e}")
            import traceback
            logger.error(traceback.format_exc())

        await asyncio.sleep(BACKTEST_TRIGGER_INTERVAL_H * 3600)


async def _run_backtest_session():
    """Run one backtest session covering the last BACKTEST_TRIGGER_INTERVAL_H hours."""
    now = datetime.utcnow()
    window_start = now - timedelta(hours=BACKTEST_TRIGGER_INTERVAL_H)
    session_id = window_start.strftime("%Y-%m-%dT%H")

    logger.info(f"[Backtest Engine] Session {session_id} — scanning {window_start} to {now}")

    # Fetch candles from the scoring_snapshots table for price data
    # We need actual candle data — pull from the candle buffer stored in ingestion
    candles = await _fetch_session_candles(window_start, now)
    if len(candles) < MICRO_TREND_CANDLES + 20:
        logger.info(f"[Backtest Engine] Insufficient candles ({len(candles)}) — skipping.")
        return

    config_snapshot = _get_config_snapshot()

    # Fetch live signals from this session for cooldown replay
    live_signal_times = await _fetch_live_signal_times(window_start, now)

    # Pre-fetch ScoringSnapshots for suppression reason lookup
    suppression_snapshots = await _fetch_suppression_snapshots(window_start, now)

    # Mode 1: Missed Opportunity Scan
    missed_events = await _mode1_missed_opportunity_scan(
        candles, live_signal_times, session_id, config_snapshot,
        window_start, now, suppression_snapshots,
    )

    # Mode 2: SL Autopsy Scan
    autopsy_events = await _mode2_sl_autopsy(
        candles, window_start, now, session_id, config_snapshot
    )

    # Persist all events
    all_events = missed_events + autopsy_events
    if all_events:
        async with AsyncSessionLocal() as session:
            session.add_all(all_events)
            await session.commit()

    logger.info(
        f"[Backtest Engine] Session {session_id} complete: "
        f"{len(missed_events)} missed-opp events, {len(autopsy_events)} autopsy events"
    )


async def _fetch_session_candles(start: datetime, end: datetime) -> list[dict]:
    """Fetch candle data from scoring_snapshots (price series) or from the live buffer."""
    try:
        from backend.services.ingestion import market_state
        candles = list(market_state.candles_buffer)

        # Filter to session window
        result = []
        for c in candles:
            ts = c["timestamp"]
            if isinstance(ts, pd.Timestamp):
                if start <= ts.to_pydatetime().replace(tzinfo=None) <= end:
                    result.append(c)
            else:
                result.append(c)

        if len(result) >= 30:
            return result
    except Exception:
        pass

    # Fallback: pull from Binance REST (blocking)
    import requests
    from backend.config import BINANCE_REST_URL, KLINE_INTERVAL
    try:
        start_ms = int(start.timestamp() * 1000)
        end_ms = int(end.timestamp() * 1000)
        resp = requests.get(
            BINANCE_REST_URL,
            params={
                "symbol": SYMBOL,
                "interval": KLINE_INTERVAL,
                "startTime": start_ms,
                "endTime": end_ms,
                "limit": 120,
            },
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            candles = []
            for k in data:
                candles.append({
                    "timestamp": pd.to_datetime(k[0], unit='ms'),
                    "open": float(k[1]),
                    "high": float(k[2]),
                    "low": float(k[3]),
                    "close": float(k[4]),
                    "volume": float(k[5]),
                })
            return candles
    except Exception as e:
        logger.error(f"[Backtest] Failed to fetch candles from REST: {e}")

    return []


async def _fetch_live_signal_times(start: datetime, end: datetime) -> list[float]:
    """Fetch timestamps of live signals emitted during the session window."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(AppSignal.timestamp)
            .where(
                AppSignal.pair == SYMBOL,
                AppSignal.timestamp >= start,
                AppSignal.timestamp <= end,
            )
        )
        rows = result.scalars().all()
        return [r.timestamp() if hasattr(r, 'timestamp') else 0 for r in rows]


async def _fetch_suppression_snapshots(start: datetime, end: datetime) -> list[dict]:
    """
    Pre-fetch ScoringSnapshots that indicate suppression (safety-blocked or gate-blocked).
    Used to determine the EXACT suppression_reason for each missed opportunity.
    """
    suppression_outcome_ints = tuple(
        ScoringOutcome.to_int(o) for o in (
            "SAFETY_COOLDOWN", "SAFETY_OB_STALE", "SAFETY_FEE",
            "GATE_MICRO_TREND", "GATE_VOLATILITY", "GATE_SPREAD",
        )
    )
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(
                ScoringSnapshot.timestamp,
                ScoringSnapshot.outcome,
                ScoringSnapshot.normalized_score,
            )
            .where(
                ScoringSnapshot.timestamp >= start,
                ScoringSnapshot.timestamp <= end,
                ScoringSnapshot.outcome.in_(suppression_outcome_ints),
            )
            .order_by(ScoringSnapshot.timestamp)
        )
        rows = result.all()
        return [
            {
                "ts_epoch": r[0].timestamp() if r[0] else 0,
                "outcome": r[1],
                "score": r[2],
            }
            for r in rows
        ]


# Outcome string → suppression_reason int mapping
_OUTCOME_TO_SUPPRESSION = {
    "SAFETY_COOLDOWN": SuppressionReason.to_int("COOLDOWN"),
    "SAFETY_OB_STALE": SuppressionReason.to_int("OB_STALENESS"),
    "SAFETY_FEE": SuppressionReason.to_int("FEE_VIABILITY"),
    "GATE_MICRO_TREND": SuppressionReason.to_int("LAYER1_GATE"),
    "GATE_VOLATILITY": SuppressionReason.to_int("LAYER1_GATE"),
    "GATE_SPREAD": SuppressionReason.to_int("SPREAD_GATE"),
}


def _lookup_suppression_reason(
    candle_epoch: float,
    suppression_snapshots: list[dict],
    tolerance_s: float = 35.0,
) -> int | None:
    """
    Find the ScoringSnapshot closest to candle_epoch that indicates a suppression.
    Returns the suppression_reason int or None if no snapshot within tolerance.
    """
    best_reason = None
    best_delta = tolerance_s

    for snap in suppression_snapshots:
        delta = abs(snap["ts_epoch"] - candle_epoch)
        if delta < best_delta:
            best_delta = delta
            # snap["outcome"] is an int from DB, convert back to string for lookup
            outcome_str = ScoringOutcome.get_str(snap["outcome"])
            if outcome_str:
                best_reason = _OUTCOME_TO_SUPPRESSION.get(outcome_str)

    return best_reason


def _infer_direction_from_gate(detail: ScoringDetail) -> str | None:
    """
    Infer direction from Layer 1 gate data when the gate blocked scoring.
    Uses micro-trend HH/HL vs LL/LH counts to lean direction.
    """
    hh = detail.gate_micro_trend_hh or 0
    hl = detail.gate_micro_trend_hl or 0
    ll = detail.gate_micro_trend_ll or 0
    lh = detail.gate_micro_trend_lh or 0

    long_strength = hh + hl
    short_strength = ll + lh

    if long_strength >= 3 and long_strength > short_strength:
        return "LONG"
    elif short_strength >= 3 and short_strength > long_strength:
        return "SHORT"
    return None


def _infer_direction_from_price(candles: list[dict], idx: int) -> str | None:
    """Infer direction from subsequent price movement (last resort)."""
    if idx + 3 >= len(candles):
        return None
    current_close = candles[idx]["close"]
    future_close = candles[idx + 3]["close"]
    if future_close > current_close * 1.0001:
        return "LONG"
    elif future_close < current_close * 0.9999:
        return "SHORT"
    return None


# ═══════════════════════════════════════════════════════════════════════
# MODE 1: MISSED OPPORTUNITY SCAN
# ═══════════════════════════════════════════════════════════════════════

async def _mode1_missed_opportunity_scan(
    candles: list[dict],
    live_signal_times: list[float],
    session_id: str,
    config_snapshot: dict,
    window_start: datetime,
    window_end: datetime,
    suppression_snapshots: list[dict],
) -> list[BacktestEvent]:
    """
    Slide a window across the session's candles (Section 16.2 Mode 1).

    At each candle, re-run the full scoring engine WITHOUT safety checks
    (replay_mode=True — safety checks depend on live state, not historical state).

    Three cases are handled:
    1. Score >= threshold, gates passed → missed signal. Determine suppression_reason
       from ScoringSnapshot (what the live system recorded) or default to COOLDOWN.
    2. Gate blocked (Layer 1 killed scoring) → infer direction, forward-simulate
       with default TP/SL to detect if the gate cost a profitable trade.
    3. Score < threshold → not a missed opportunity, skip.

    The suppression_reason is the critical diagnostic: it tells you WHICH guard
    caused each miss. Without it, the aggregator cannot identify which guard
    is costing the most profitable trades (Section 16.5a).
    """
    events: list[BacktestEvent] = []
    last_simulated_signal_time = 0.0  # Replay 30s cooldown faithfully

    # Need enough candles for ATR + micro-trend warmup
    start_idx = max(VOLATILITY_AVG_PERIOD + VOLATILITY_ATR_PERIOD, 60)

    for idx in range(start_idx, len(candles)):
        candle = candles[idx]
        candle_ts = candle["timestamp"]
        candle_epoch = candle_ts.timestamp() if isinstance(candle_ts, pd.Timestamp) else 0

        # Replay cooldown between flagged moments
        if candle_epoch - last_simulated_signal_time < SIGNAL_COOLDOWN_S:
            continue

        # Check if the live system emitted a signal near this moment
        live_hit = any(
            abs(candle_epoch - lt) < SIGNAL_COOLDOWN_S
            for lt in live_signal_times
        )
        if live_hit:
            last_simulated_signal_time = candle_epoch
            continue

        # Build synthetic MarketState and run scoring WITHOUT safety checks
        state = _build_synthetic_market_state(candles, idx)
        detail = await _replay_brain.evaluate(state, replay_mode=True)

        candle_dt = candle_ts.to_pydatetime() if isinstance(candle_ts, pd.Timestamp) else datetime.utcnow()
        vol_regime = _classify_vol_regime(detail.gate_volatility_ratio)
        tod_session = _classify_time_session(candle_dt)

        # ── CASE 0: Insufficient data — skip entirely ──
        if detail.outcome == "INSUFFICIENT_DATA":
            continue

        # ── CASE 1: Score below threshold — check for near-miss (Mode 3) ──
        if detail.outcome == "SCORE_BELOW_THRESHOLD":
            # Near-miss: score 45–59, gates passed, direction known — forward simulate
            if (detail.normalized_score is not None
                    and detail.normalized_score >= BACKTEST_NEAR_MISS_LOWER
                    and detail.direction is not None):

                price = detail.current_price
                direction = detail.direction
                micro_range = price * (MIN_RANGE_PCT / 100)
                nm_tp = price + micro_range * SCALP_TP_MULT if direction == "LONG" else price - micro_range * SCALP_TP_MULT
                nm_sl = price - micro_range * SCALP_SL_MULT if direction == "LONG" else price + micro_range * SCALP_SL_MULT

                future_candles = candles[idx + 1:]
                if future_candles:
                    candle_ts_ms = int(candle_epoch * 1000) if candle_epoch > 0 else None
                    sim = simulate_trade(
                        entry_price=price,
                        direction=direction,
                        tp=nm_tp,
                        sl=nm_sl,
                        time_limit_s=SCALP_TIME_LIMIT_S,
                        candles=future_candles,
                        entry_timestamp_ms=candle_ts_ms,
                    )

                    events.append(BacktestEvent(
                        session_id=session_id,
                        mode=BacktestMode.to_int("NEAR_MISS"),
                        signal_timestamp=candle_dt,
                        direction=Direction.to_int(direction),
                        entry_price=price,
                        tp_price=nm_tp,
                        sl_price=nm_sl,
                        score=detail.normalized_score,
                        signal_tier=None,
                        vol_regime=vol_regime,
                        time_of_day_session=tod_session,
                        suppression_reason=SuppressionReason.to_int("SCORE_BELOW_THRESHOLD"),
                        outcome=BacktestOutcome.to_int(f"NEAR_MISS_{sim.outcome}"),
                        component_scores=_build_component_scores_json(detail, sim),
                        config_snapshot=config_snapshot,
                        autopsy_variant=None,
                    ))
            continue

        # ── CASE 2: Gate blocked (Layer 1 killed scoring) ──
        if detail.outcome in ("GATE_MICRO_TREND", "GATE_VOLATILITY", "GATE_SPREAD"):
            # The gate prevented scoring entirely. But did the market move?
            # Infer direction from gate data or subsequent price movement.
            direction = _infer_direction_from_gate(detail)
            if direction is None:
                direction = _infer_direction_from_price(candles, idx)
            if direction is None:
                continue  # Cannot determine direction — skip

            # Use default SCALP TP/SL based on current price and config
            price = detail.current_price
            micro_range = price * (MIN_RANGE_PCT / 100)  # Floor range
            tp = price + micro_range * SCALP_TP_MULT if direction == "LONG" else price - micro_range * SCALP_TP_MULT
            sl = price - micro_range * SCALP_SL_MULT if direction == "LONG" else price + micro_range * SCALP_SL_MULT

            future_candles = candles[idx + 1:]
            if not future_candles:
                continue

            candle_ts_ms = int(candle_epoch * 1000) if candle_epoch > 0 else None
            sim = simulate_trade(
                entry_price=price,
                direction=direction,
                tp=tp,
                sl=sl,
                time_limit_s=SCALP_TIME_LIMIT_S,
                candles=future_candles,
                entry_timestamp_ms=candle_ts_ms,
            )

            suppression_reason = _OUTCOME_TO_SUPPRESSION.get(detail.outcome, SuppressionReason.to_int("LAYER1_GATE"))

            events.append(BacktestEvent(
                session_id=session_id,
                mode=BacktestMode.to_int("MISSED_OPP"),
                signal_timestamp=candle_dt,
                direction=Direction.to_int(direction),
                entry_price=price,
                tp_price=tp,
                sl_price=sl,
                score=None,
                signal_tier=None,
                vol_regime=vol_regime,
                time_of_day_session=tod_session,
                suppression_reason=suppression_reason,
                outcome=BacktestOutcome.to_int(f"MISSED_{sim.outcome}"),
                component_scores={"resolution_time_s": sim.resolution_time_s, "mfe_pct": sim.max_favorable_excursion_pct, "mae_pct": sim.max_adverse_excursion_pct},
                config_snapshot=config_snapshot,
                autopsy_variant=None,
            ))
            continue

        # ── CASE 3: Score >= threshold, gates passed — missed signal ──
        if detail.brain_result is not None:
            result = detail.brain_result
            last_simulated_signal_time = candle_epoch

            future_candles = candles[idx + 1:]
            if not future_candles:
                continue

            candle_ts_ms = int(candle_epoch * 1000) if candle_epoch > 0 else None
            sim = simulate_trade(
                entry_price=result["entry"],
                direction=result["direction"],
                tp=result["tp"],
                sl=result["sl"],
                time_limit_s=result["time_limit_s"],
                candles=future_candles,
                entry_timestamp_ms=candle_ts_ms,
            )

            # Determine suppression reason from ScoringSnapshot data
            suppression_reason = _lookup_suppression_reason(
                candle_epoch, suppression_snapshots
            )
            if suppression_reason is None:
                suppression_reason = SuppressionReason.to_int("COOLDOWN")

            events.append(BacktestEvent(
                session_id=session_id,
                mode=BacktestMode.to_int("MISSED_OPP"),
                signal_timestamp=candle_dt,
                direction=Direction.to_int(result["direction"]),
                entry_price=result["entry"],
                tp_price=result["tp"],
                sl_price=result["sl"],
                score=result["score"],
                signal_tier=SignalTier.to_int(result["signal_tier"]),
                vol_regime=vol_regime,
                time_of_day_session=tod_session,
                suppression_reason=suppression_reason,
                outcome=BacktestOutcome.to_int(f"MISSED_{sim.outcome}"),
                component_scores=_build_component_scores_json(detail, sim),
                config_snapshot=config_snapshot,
                autopsy_variant=None,
            ))

    return events


# ═══════════════════════════════════════════════════════════════════════
# MODE 2: SL AUTOPSY SCAN
# ═══════════════════════════════════════════════════════════════════════

async def _mode2_sl_autopsy(
    candles: list[dict],
    window_start: datetime,
    window_end: datetime,
    session_id: str,
    config_snapshot: dict,
) -> list[BacktestEvent]:
    """
    For every CLOSED_SL trade in this session, replay 3 entry variants:
      A — original entry (exact signal timestamp)
      B — entry 1 candle earlier
      C — entry 1 candle later
    Forward-simulate each to determine if timing was the issue.
    """
    events: list[BacktestEvent] = []

    # Fetch CLOSED_SL trades from this session
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(UserTrade, AppSignal)
            .join(AppSignal)
            .where(
                UserTrade.status == TradeStatus.to_int("CLOSED_SL"),
                AppSignal.pair == SYMBOL,
                UserTrade.closed_at >= window_start,
                UserTrade.closed_at <= window_end,
            )
        )
        sl_trades = result.all()

    if not sl_trades:
        return events

    # Build a time-indexed candle lookup
    candle_times = []
    for i, c in enumerate(candles):
        ts = c["timestamp"]
        if isinstance(ts, pd.Timestamp):
            candle_times.append((ts.to_pydatetime().replace(tzinfo=None), i))
        else:
            candle_times.append((ts, i))

    for trade, signal in sl_trades:
        signal_time = signal.timestamp
        if signal_time is None:
            continue

        # Find the candle index closest to signal time
        best_idx = None
        best_delta = float('inf')
        for ct, ci in candle_times:
            delta = abs((ct - signal_time).total_seconds())
            if delta < best_delta:
                best_delta = delta
                best_idx = ci

        if best_idx is None or best_idx < 5:
            continue

        # Determine vol regime from ATR at signal time
        state_at_signal = _build_synthetic_market_state(candles, best_idx)
        detail_at_signal = await _replay_brain.evaluate(state_at_signal, replay_mode=True)
        vol_regime = _classify_vol_regime(detail_at_signal.gate_volatility_ratio)
        tod_session = _classify_time_session(signal_time)

        # Entry variants: A (original), B (1 candle earlier), C (1 candle later)
        variants = {
            "A": best_idx,
            "B": max(0, best_idx - 1),
            "C": min(len(candles) - 2, best_idx + 1),
        }

        for variant_label, entry_idx in variants.items():
            entry_candle = candles[entry_idx]
            entry_price = entry_candle["close"]

            # Use original TP/SL multipliers but with the variant's entry price
            tp = signal.suggested_tp
            sl_price = signal.suggested_sl

            # For variants B/C, recalculate TP/SL relative to the new entry
            if variant_label != "A":
                spread = abs(signal.suggested_tp - signal.suggested_entry_price)
                sl_spread = abs(signal.suggested_sl - signal.suggested_entry_price)
                if signal.direction == Direction.to_int("LONG"):
                    tp = entry_price + spread
                    sl_price = entry_price - sl_spread
                else:
                    tp = entry_price - spread
                    sl_price = entry_price + sl_spread

            future_candles = candles[entry_idx + 1:]
            if not future_candles:
                continue

            time_limit = signal.trade_duration_s or SCALP_TIME_LIMIT_S
            direction_str = Direction.to_str(signal.direction)
            sim = simulate_trade(
                entry_price=entry_price,
                direction=direction_str,
                tp=tp,
                sl=sl_price,
                time_limit_s=time_limit,
                candles=future_candles,
            )

            # Get component scores at the variant's entry moment
            state_at_variant = _build_synthetic_market_state(candles, entry_idx)
            detail_at_variant = await _replay_brain.evaluate(state_at_variant, replay_mode=True)

            events.append(BacktestEvent(
                session_id=session_id,
                mode=BacktestMode.to_int("SL_AUTOPSY"),
                signal_timestamp=entry_candle["timestamp"].to_pydatetime()
                    if isinstance(entry_candle["timestamp"], pd.Timestamp) else datetime.utcnow(),
                direction=signal.direction,  # already int from DB
                entry_price=entry_price,
                tp_price=tp,
                sl_price=sl_price,
                score=detail_at_variant.normalized_score,
                signal_tier=signal.signal_tier,  # already int from DB
                vol_regime=vol_regime,
                time_of_day_session=tod_session,
                outcome=BacktestOutcome.to_int(sim.outcome),
                component_scores=_build_component_scores_json(detail_at_variant, sim),
                config_snapshot=config_snapshot,
                autopsy_variant=AutopsyVariant.to_int(variant_label),
                trade_id=trade.id,
            ))

    return events
