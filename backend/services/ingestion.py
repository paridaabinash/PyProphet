import asyncio
import json
import time
import hashlib
import websockets
import pandas as pd
import requests
import logging
from collections import deque
from datetime import datetime

from sqlalchemy import select, func, update
from sqlalchemy.orm import selectinload
from backend.config import (
    SYMBOL, KLINE_INTERVAL,
    HISTORICAL_CANDLES, HISTORICAL_CANDLES_5M,
    HISTORICAL_CANDLES_15M, HISTORICAL_CANDLES_1H,
    KLINE_WS_URL, KLINE_5M_WS_URL, KLINE_15M_WS_URL, KLINE_1H_WS_URL,
    ORDERBOOK_WS_URL, BINANCE_REST_URL,
    SCORING_THROTTLE_S,
    get_brain_mode, get_exchange_mode,
    TRADE_AMOUNT_USDT, MAX_CONCURRENT_TRADES,
    OI_CACHE_TTL_S, BINANCE_FUTURES_OI_URL, BINANCE_FUTURES_LS_URL,
)
from backend.brain.market_state import MarketState
from backend.brain.scoring_detail import ScoringDetail
from backend.database import AsyncSessionLocal
from backend.models import AppSignal, UserTrade, ScoringSnapshot
from backend.api.ws import manager
from backend.services.recorder import recorder, EventType

# Map kline-stream labels to event_type codes for the recorder.
_KLINE_EVENT_TYPE: dict[str, int] = {
    "1m": EventType.KLINE_1M,
    "5m": EventType.KLINE_5M,
    "15m": EventType.KLINE_15M,
    "1h": EventType.KLINE_1H,
}

logger = logging.getLogger(__name__)
scoring_logger = logging.getLogger("backend.services.scoring")

# ─── Shared Market State (populated by WS streams, consumed by brain) ─────
market_state = MarketState()


# ─── Historical Warm-up ──────────────────────────────────────────────────────

def fetch_klines(symbol: str, interval: str, limit: int, max_retries: int = 5) -> list:
    """Fetches klines from Binance REST API with retry logic."""
    for attempt in range(1, max_retries + 1):
        try:
            params = {"symbol": symbol, "interval": interval, "limit": limit}
            response = requests.get(BINANCE_REST_URL, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            wait_time = 2 ** attempt
            logger.error(f"[fetch_klines] Attempt {attempt}/{max_retries} failed ({interval}): {e}")
            if attempt < max_retries:
                import time as _time
                _time.sleep(wait_time)
    logger.critical(f"[fetch_klines] All {max_retries} attempts failed for {symbol} {interval}.")
    return []


def _parse_klines_into(buffer: deque, rows: list) -> None:
    for k in rows:
        buffer.append({
            "timestamp": pd.to_datetime(k[0], unit='ms'),
            "open":  float(k[1]),
            "high":  float(k[2]),
            "low":   float(k[3]),
            "close": float(k[4]),
            "volume": float(k[5]),
        })


def fetch_historical_warmup(max_retries: int = 5):
    """Fetches 1m / 5m / 15m / 1h candles to populate buffers on startup."""
    logger.info(f"[Warmup] Fetching {HISTORICAL_CANDLES} × 1m candles for {SYMBOL}...")
    _parse_klines_into(market_state.candles_buffer,
                       fetch_klines(SYMBOL, KLINE_INTERVAL, HISTORICAL_CANDLES, max_retries))
    logger.info(f"[Warmup] 1m loaded: {len(market_state.candles_buffer)} candles.")

    logger.info(f"[Warmup] Fetching {HISTORICAL_CANDLES_5M} × 5m candles...")
    _parse_klines_into(market_state.candles_buffer_5m,
                       fetch_klines(SYMBOL, "5m", HISTORICAL_CANDLES_5M, max_retries))
    logger.info(f"[Warmup] 5m loaded: {len(market_state.candles_buffer_5m)} candles.")

    logger.info(f"[Warmup] Fetching {HISTORICAL_CANDLES_15M} × 15m candles...")
    _parse_klines_into(market_state.candles_buffer_15m,
                       fetch_klines(SYMBOL, "15m", HISTORICAL_CANDLES_15M, max_retries))
    logger.info(f"[Warmup] 15m loaded: {len(market_state.candles_buffer_15m)} candles.")

    logger.info(f"[Warmup] Fetching {HISTORICAL_CANDLES_1H} × 1h candles...")
    _parse_klines_into(market_state.candles_buffer_1h,
                       fetch_klines(SYMBOL, "1h", HISTORICAL_CANDLES_1H, max_retries))
    logger.info(f"[Warmup] 1h loaded: {len(market_state.candles_buffer_1h)} candles.")


# ─── Kline WebSocket Streams ─────────────────────────────────────────────────

async def _generic_kline_ws(url: str, buffer: deque, label: str, on_tick: bool = False) -> None:
    """Listens to a kline stream and appends closed candles to ``buffer``.

    When ``on_tick=True`` (used by the 1m stream), every message also feeds
    the tick buffer and updates the partial-candle/current-price fields.
    """
    while True:
        try:
            async with websockets.connect(url) as ws:
                logger.info(f"[{label} Kline WS] Connected: {url}")
                while True:
                    msg = await ws.recv()
                    data = json.loads(msg)
                    kline = data['k']

                    # Recorder hook: capture every kline message (partial + closed)
                    # keyed on Binance event time. Replay re-feeds these in order.
                    event_type = _KLINE_EVENT_TYPE.get(label)
                    if event_type is not None:
                        recorder.record(
                            event_type=event_type,
                            captured_at_ms=int(data.get("E") or kline.get("t") or time.time() * 1000),
                            payload={
                                "o": kline["o"], "h": kline["h"], "l": kline["l"],
                                "c": kline["c"], "v": kline["v"], "q": kline.get("q"),
                                "t": kline["t"], "T": kline["T"],
                                "n": kline.get("n"), "x": kline.get("x", False),
                            },
                        )

                    if on_tick:
                        market_state.last_kline_1m_msg_time = time.time()
                        price = float(kline['c'])
                        market_state.current_price = price
                        market_state.tick_buffer.append({
                            "price": price,
                            "timestamp": time.time(),
                            "volume": float(kline['v']),
                        })
                        market_state.partial_candle = {
                            "open": float(kline['o']),
                            "high": float(kline['h']),
                            "low": float(kline['l']),
                            "close": price,
                            "volume": float(kline['v']),
                            "timestamp_ms": int(kline['t']),
                        }

                    if kline['x']:  # closed candle
                        new_candle = {
                            "timestamp": pd.to_datetime(kline['T'], unit='ms'),
                            "open": float(kline['o']),
                            "high": float(kline['h']),
                            "low": float(kline['l']),
                            "close": float(kline['c']),
                            "volume": float(kline['v']),
                        }
                        buffer.append(new_candle)
                        scoring_logger.info(
                            f"[{label} CLOSED] {new_candle['timestamp']} | Close: {new_candle['close']}"
                        )
        except Exception as e:
            logger.error(f"[{label} Kline WS] Error: {e}. Reconnecting in 5s...")
            await asyncio.sleep(5)


async def kline_ws():
    await _generic_kline_ws(KLINE_WS_URL, market_state.candles_buffer, "1m", on_tick=True)


async def kline_5m_ws():
    await _generic_kline_ws(KLINE_5M_WS_URL, market_state.candles_buffer_5m, "5m")


async def kline_15m_ws():
    await _generic_kline_ws(KLINE_15M_WS_URL, market_state.candles_buffer_15m, "15m")


async def kline_1h_ws():
    await _generic_kline_ws(KLINE_1H_WS_URL, market_state.candles_buffer_1h, "1h")


# ─── Order Book WebSocket Stream ─────────────────────────────────────────────

async def orderbook_ws():
    """Listens to the depth5@100ms stream. Stores parsed snapshots for scoring."""
    while True:
        try:
            async with websockets.connect(ORDERBOOK_WS_URL) as ws:
                logger.info(f"[OB WS] Connected: {ORDERBOOK_WS_URL}")
                prev_msg_time = 0.0
                while True:
                    msg = await ws.recv()
                    now = time.time()
                    if prev_msg_time > 0:
                        gap_ms = (now - prev_msg_time) * 1000
                        if gap_ms > 500:
                            logger.warning(
                                f"[OB WS] Gap {gap_ms:.0f}ms between messages "
                                f"(stream is 100ms — possible network/backpressure)"
                            )
                    prev_msg_time = now
                    market_state.last_ob_msg_time = now
                    data = json.loads(msg)

                    # Recorder hook: capture raw bids/asks at Binance event time.
                    # Replay reconstructs orderbook_snapshots from these rows.
                    recorder.record(
                        event_type=EventType.DEPTH5,
                        captured_at_ms=int(data.get("E") or now * 1000),
                        payload={
                            "bids": data.get("bids", []),
                            "asks": data.get("asks", []),
                            "u": data.get("u"),
                        },
                    )

                    snapshot = {
                        "bids": [(float(p), float(q)) for p, q in data.get("bids", [])],
                        "asks": [(float(p), float(q)) for p, q in data.get("asks", [])],
                        "timestamp": now,
                    }
                    market_state.orderbook_snapshots.append(snapshot)
        except Exception as e:
            logger.error(f"[OB WS] Error: {e}. Reconnecting in 5s...")
            await asyncio.sleep(5)


# ─── Open Interest Cache Loop ────────────────────────────────────────────────

async def oi_cache_loop():
    """Background task: refreshes open interest + long/short ratio every 30s."""
    while True:
        try:
            oi_resp = await asyncio.to_thread(
                requests.get,
                BINANCE_FUTURES_OI_URL,
                params={"symbol": SYMBOL},
                timeout=10,
            )
            if oi_resp.status_code == 200:
                oi_data = oi_resp.json()
                oi_value = float(oi_data.get("openInterest", 0))
                market_state.open_interest = oi_value
                market_state.oi_history.append(oi_value)

                # Recorder hook: persist OI poll result keyed on poll time.
                recorder.record(
                    event_type=EventType.OI,
                    captured_at_ms=int(time.time() * 1000),
                    payload={"oi": oi_value, "symbol": SYMBOL},
                )

            ls_resp = await asyncio.to_thread(
                requests.get,
                BINANCE_FUTURES_LS_URL,
                params={"symbol": SYMBOL, "period": "5m", "limit": 1},
                timeout=10,
            )
            if ls_resp.status_code == 200:
                ls_data = ls_resp.json()
                if ls_data:
                    ls_entry = ls_data[0]
                    market_state.long_short_ratio = float(ls_entry.get("longShortRatio", 1.0))

                    # Recorder hook: persist L/S ratio + account-side breakdowns.
                    recorder.record(
                        event_type=EventType.LS_RATIO,
                        captured_at_ms=int(time.time() * 1000),
                        payload={
                            "ratio": float(ls_entry.get("longShortRatio", 1.0)),
                            "long_acc": float(ls_entry.get("longAccount", 0.0)),
                            "short_acc": float(ls_entry.get("shortAccount", 0.0)),
                        },
                    )

            logger.info(
                f"[OI Cache] OI: {market_state.open_interest:.2f} | "
                f"L/S Ratio: {market_state.long_short_ratio:.3f} | "
                f"History: {len(market_state.oi_history)} readings"
            )
        except Exception as e:
            logger.error(f"[OI Cache] Failed to refresh: {e}")

        await asyncio.sleep(OI_CACHE_TTL_S)


# ─── Scoring Loop (Throttled) ────────────────────────────────────────────────

def _ob_hash(snapshots: deque) -> str:
    """Quick hash of latest order book to detect meaningful changes."""
    if not snapshots:
        return ""
    latest = snapshots[-1]
    raw = str(latest["bids"][:3]) + str(latest["asks"][:3])
    return hashlib.md5(raw.encode()).hexdigest()


async def scoring_loop():
    """Runs the brain scoring engine at a throttled interval with change detection."""
    last_score_time = 0.0
    last_ob_hash = ""
    last_tick_count = 0

    from backend.brain.router import evaluate as brain_evaluate

    while True:
        await asyncio.sleep(0.5)

        now = time.time()
        if now - last_score_time < SCORING_THROTTLE_S:
            continue

        current_ob_hash = _ob_hash(market_state.orderbook_snapshots)
        current_tick_count = len(market_state.tick_buffer)

        if current_ob_hash == last_ob_hash and current_tick_count == last_tick_count:
            continue

        if not market_state.candles_buffer or market_state.current_price == 0:
            continue

        last_score_time = now
        last_ob_hash = current_ob_hash
        last_tick_count = current_tick_count

        try:
            detail = await brain_evaluate(market_state)

            # Risk overlay: ensure mid-trade inversion fields are populated
            # regardless of the user-selected brain. The inversion check in
            # lifecycle reads structured microstructure scores (spoof, normalized
            # totals) which only pandas brain produces — without this, a bot
            # running with claude brain has no inversion protection.
            if get_brain_mode() != "pandas":
                await _apply_risk_overlay(detail)

            # Publish for lifecycle mid-trade inversion checks
            market_state.latest_scoring_detail = detail
            market_state.latest_scoring_time = now

            snapshot_id = await _persist_snapshot(detail)
            await _broadcast_layer_update(detail)
            if detail.brain_result:
                await _emit_signal(detail.brain_result, snapshot_id=snapshot_id)
        except Exception as e:
            logger.error(f"[Scoring Loop] Error: {e}")


# ─── Risk Overlay (Pandas brain re-run for inversion fields) ────────────────

_overlay_brain = None


async def _apply_risk_overlay(detail: ScoringDetail) -> None:
    """Run pandas brain in replay mode purely to populate inversion fields on
    `detail`. replay_mode skips cooldown gate, safety locks, and the
    mark_signal_emitted hook, so the overlay never interferes with the active
    brain. Scoring logger is silenced for the duration so this doesn't double
    the log volume. Side effect: pandas brain calls compute_regime_profile,
    which writes market_state.latest_regime — needed by the HTF-flip trigger.
    """
    global _overlay_brain
    if _overlay_brain is None:
        from backend.brain.pandas_brain import PandasScalpBrain
        _overlay_brain = PandasScalpBrain()

    prev_disabled = scoring_logger.disabled
    scoring_logger.disabled = True
    try:
        overlay = await _overlay_brain.evaluate(market_state, replay_mode=True)
    except Exception as e:
        scoring_logger.disabled = prev_disabled
        logger.warning(f"[Risk Overlay] failed: {e}")
        return
    finally:
        scoring_logger.disabled = prev_disabled

    # Copy only the fields used by check_mid_trade_inversion. Never copy
    # brain_result — we must not emit signals from the overlay.
    detail.score_spoof_long = overlay.score_spoof_long
    detail.score_spoof_short = overlay.score_spoof_short
    detail.long_normalized = overlay.long_normalized
    detail.short_normalized = overlay.short_normalized


# ─── Layer Update Broadcasting ───────────────────────────────────────────────

async def _broadcast_layer_update(detail: ScoringDetail):
    """Broadcast structural liquidity zones for chart overlays."""
    try:
        payload: dict = {
            "type": "layer_update",
            "price": detail.current_price,
            "timestamp": time.time(),
        }
        if detail.liq_zones and isinstance(detail.liq_zones, dict):
            price = detail.current_price
            buy_side = detail.liq_zones.get("buy_side", [])
            sell_side = detail.liq_zones.get("sell_side", [])

            nearest_buys = sorted(buy_side, key=lambda p: abs(p - price))[:5]
            nearest_sells = sorted(sell_side, key=lambda p: abs(p - price))[:5]

            payload["liq_zones"] = {
                "buy_side":      [round(p, 2) for p in nearest_buys],
                "sell_side":     [round(p, 2) for p in nearest_sells],
                "nearest_below": detail.liq_zones.get("nearest_below"),
                "nearest_above": detail.liq_zones.get("nearest_above"),
            }
        await manager.broadcast(payload)
    except Exception as e:
        logger.error(f"[Layer Broadcast] Failed: {e}")


# ─── Snapshot Persistence ────────────────────────────────────────────────────

async def _persist_snapshot(detail: ScoringDetail) -> int | None:
    """Persist a v2 scoring evaluation snapshot. Returns the new row id, or None on failure."""
    try:
        async with AsyncSessionLocal() as session:
            from backend.enums import ScoringOutcome, Direction, SignalTier
            snap = ScoringSnapshot(
                pair=SYMBOL,
                current_price=detail.current_price,
                outcome=ScoringOutcome.to_int(detail.outcome),
                direction=Direction.get_int(detail.direction),
                tier=SignalTier.get_int(detail.tier) if detail.tier else None,
                gate_price_action_range_pct=detail.gate_price_action_range_pct,
                gate_volatility_ratio=detail.gate_volatility_ratio,
                gate_spread_pct=detail.gate_spread_pct,
                gate_data_freshness_ok=detail.gate_data_freshness_ok,
                gate_cooldown_remaining_s=detail.gate_cooldown_remaining_s,
                htf_trend=detail.htf_trend,
                htf_strength=detail.htf_strength,
                volatility_regime=detail.volatility_regime,
                session=detail.session,
                in_kill_zone=detail.in_kill_zone,
                ls_ratio=detail.ls_ratio,
                ls_extreme=detail.ls_extreme,
                near_24h_high=detail.near_24h_high,
                near_24h_low=detail.near_24h_low,
                bias_modifier_long=detail.bias_modifier_long,
                bias_modifier_short=detail.bias_modifier_short,
                score_ob_pressure_long=detail.score_ob_pressure_long,
                score_ob_pressure_short=detail.score_ob_pressure_short,
                score_ob_delta_flow_long=detail.score_ob_delta_flow_long,
                score_ob_delta_flow_short=detail.score_ob_delta_flow_short,
                score_tick_aggression_long=detail.score_tick_aggression_long,
                score_tick_aggression_short=detail.score_tick_aggression_short,
                score_trade_size_skew_long=detail.score_trade_size_skew_long,
                score_trade_size_skew_short=detail.score_trade_size_skew_short,
                score_spoof_long=detail.score_spoof_long,
                score_spoof_short=detail.score_spoof_short,
                score_liquidation_long=detail.score_liquidation_long,
                score_liquidation_short=detail.score_liquidation_short,
                score_sweep_long=detail.score_sweep_long,
                score_sweep_short=detail.score_sweep_short,
                long_raw_total=detail.long_raw_total,
                short_raw_total=detail.short_raw_total,
                long_normalized=detail.long_normalized,
                short_normalized=detail.short_normalized,
                raw_total=detail.raw_total,
                normalized_score=detail.normalized_score,
            )
            session.add(snap)
            await session.commit()
            return snap.id
    except Exception as e:
        logger.error(f"[Snapshot] Failed to persist: {e}")
        return None


# ─── Signal Emission (DB + Broadcast) ────────────────────────────────────────

async def _emit_signal(result: dict, snapshot_id: int | None = None):
    """Saves the brain result to DB, auto-executes a paper trade with USDT sizing,
    and broadcasts to UI. If ``snapshot_id`` is provided, links that scoring
    snapshot row to the newly created signal."""
    brain_mode = get_brain_mode()
    exchange_mode = get_exchange_mode()

    async with AsyncSessionLocal() as session:
        try:
            from backend.enums import Direction, SignalTier, BrainMode, ExchangeMode, TradeStatus
            active_result = await session.execute(
                select(UserTrade)
                .join(AppSignal)
                .where(
                    UserTrade.status == TradeStatus.to_int("ACTIVE"),
                    AppSignal.pair == SYMBOL,
                    UserTrade.brain_mode == BrainMode.to_int(brain_mode),
                    UserTrade.exchange_mode == ExchangeMode.to_int(exchange_mode),
                )
                .options(selectinload(UserTrade.signal))
            )
            active_trades = active_result.scalars().all()
            if len(active_trades) >= MAX_CONCURRENT_TRADES:
                parts = []
                for t in active_trades:
                    direction = Direction.to_str(t.signal.direction)
                    opened = t.opened_at.strftime("%H:%M:%S") if t.opened_at else "?"
                    tp_str = f"{t.actual_tp:.2f}" if t.actual_tp is not None else "TRAIL"
                    parts.append(
                        f"{direction} Entry:{t.actual_entry_price:.2f} "
                        f"TP:{tp_str} SL:{t.actual_sl:.2f} | Opened:{opened}"
                    )
                scoring_logger.info(
                    f"[SKIP] Max {MAX_CONCURRENT_TRADES} concurrent — " + " / ".join(parts)
                )
                return

            entry_price = result["entry"]
            tp = result.get("tp")
            sl = result["sl"]
            exit_strategy = result.get("exit_strategy", "fixed")

            new_signal = AppSignal(
                pair=SYMBOL,
                direction=Direction.to_int(result["direction"]),
                probability_score=int(result["score"]),
                suggested_entry_price=entry_price,
                suggested_tp=tp,
                suggested_sl=sl,
                expected_timeframe_mins=(result["time_limit_s"] // 60) or 1,
                signal_tier=SignalTier.to_int(result["signal_tier"]),
                trade_duration_s=result["time_limit_s"],
                exit_strategy=exit_strategy,
                tp_multiplier=result.get("tp_multiplier"),
                brain_mode=BrainMode.to_int(brain_mode),
                exchange_mode=ExchangeMode.to_int(exchange_mode),
            )
            session.add(new_signal)
            await session.flush()

            if snapshot_id is not None:
                await session.execute(
                    update(ScoringSnapshot)
                    .where(ScoringSnapshot.id == snapshot_id)
                    .values(signal_id=new_signal.id)
                )

            quantity = TRADE_AMOUNT_USDT / entry_price

            trade = UserTrade(
                signal_id=new_signal.id,
                status=TradeStatus.to_int("ACTIVE"),
                actual_entry_price=entry_price,
                actual_tp=tp,
                actual_sl=sl,
                exit_strategy=exit_strategy,
                trail_activate_distance=result.get("trail_activate_distance"),
                trail_distance=result.get("trail_distance"),
                trail_active=False,
                brain_mode=BrainMode.to_int(brain_mode),
                exchange_mode=ExchangeMode.to_int(exchange_mode),
                amount_usdt=TRADE_AMOUNT_USDT,
                quantity=quantity,
                opened_at=datetime.utcnow(),
            )
            session.add(trade)
            await session.commit()

            from backend.services.lifecycle import register_active_trade
            register_active_trade(trade.id)

            tp_str = f"{tp:.2f}" if tp is not None else "TRAIL"
            scoring_logger.info(
                f">>> [{brain_mode}/{exchange_mode}] {result['signal_tier']} "
                f"{result['score']:.0f}% {result['direction']} | "
                f"ID: {new_signal.id} | Entry: {entry_price:.2f} | "
                f"TP: {tp_str} | SL: {sl:.2f} | "
                f"Size: ${TRADE_AMOUNT_USDT:.0f} ({quantity:.6f} BTC)"
            )

            payload = {
                "id": new_signal.id,
                "pair": SYMBOL,
                "direction": result["direction"],
                "score": int(result["score"]),
                "entry": entry_price,
                "tp": tp,
                "sl": sl,
                "signal_tier": result["signal_tier"],
                "exit_strategy": exit_strategy,
                "brain_mode": brain_mode,
                "exchange_mode": exchange_mode,
                "amount_usdt": TRADE_AMOUNT_USDT,
                "quantity": round(quantity, 8),
                "trade_duration_s": result["time_limit_s"],
                "emitted_at": datetime.utcnow().isoformat() + "Z",
            }
            await manager.broadcast(payload)
        except Exception as e:
            await session.rollback()
            logger.error(f"[Signal Emit] Database error: {e}")


# ─── Event Loop Health Monitor ───────────────────────────────────────────────

async def event_loop_heartbeat():
    """Detects async event loop blocking. asyncio.sleep(0.5) should never drift
    more than a few ms — if it does, a coroutine ran a blocking operation."""
    while True:
        t0 = time.time()
        await asyncio.sleep(0.5)
        lag_ms = (time.time() - t0 - 0.5) * 1000
        if lag_ms > 200:
            logger.warning(f"[EventLoop] LAG {lag_ms:.0f}ms — loop was blocked")


# ─── Main Entry Point ────────────────────────────────────────────────────────

async def binance_ws_ingestion():
    """Starts all data streams and the scoring loop concurrently."""
    fetch_historical_warmup()

    await asyncio.gather(
        kline_ws(),
        kline_5m_ws(),
        kline_15m_ws(),
        kline_1h_ws(),
        orderbook_ws(),
        scoring_loop(),
        oi_cache_loop(),
        event_loop_heartbeat(),
    )
