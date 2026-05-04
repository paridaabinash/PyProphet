"""
Lifecycle monitor — watches ACTIVE trades for TP/SL hits, time decay,
trailing-stop updates (EXTENDED tier), and mid-trade microstructure
inversion (Section 3.7.5 of the v2 architecture).
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime

import requests
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.core import clock
from backend.config import (
    LIFECYCLE_POLL_FAST_S, LIFECYCLE_POLL_SLOW_S, SIMULATED_FEE_PCT,
    MID_TRADE_INVERSION_ENABLED,
    MID_TRADE_INVERSION_THRESHOLD,
    MID_TRADE_INVERSION_MARGIN,
    MID_TRADE_INVERSION_CYCLES,
    MID_TRADE_SPOOF_INSTANT_EXIT,
    MID_TRADE_HTF_FLIP_BIAS_THRESHOLD,
)
from backend.database import AsyncSessionLocal
from backend.models import UserTrade, AppSignal
from backend.enums import Direction, SignalTier, TradeStatus
from backend.brain.scoring_detail import ScoringDetail
from backend.api.ws import manager as ws_manager

logger = logging.getLogger(__name__)


# Broadcast payloads queued by lifecycle code and drained by monitor_active_trades
# after the DB commit, so what hits the wire reflects committed state only.
_pending_close_broadcasts: list[dict] = []
_pending_update_broadcasts: list[dict] = []

# In-memory registry of trade IDs currently in ACTIVE status. Hydrated once on
# the first lifecycle tick (so production restarts that don't drop tables resume
# correctly) and mutated by ingestion._emit_signal (register) and _close_trade
# (deregister). When the set is empty the loop skips the DB session entirely.
_active_trade_ids: set[int] = set()
_hydrated: bool = False


def register_active_trade(trade_id: int) -> None:
    """Called by ingestion after a UserTrade row is committed."""
    _active_trade_ids.add(trade_id)


def _deregister_active_trade(trade_id: int) -> None:
    _active_trade_ids.discard(trade_id)


async def _hydrate_active_trades() -> None:
    """Populate _active_trade_ids from the DB once at startup."""
    global _hydrated
    if _hydrated:
        return
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(UserTrade.id).where(UserTrade.status == TradeStatus.to_int("ACTIVE"))
            )
            ids = [row[0] for row in result.all()]
            _active_trade_ids.update(ids)
        logger.info(f"Lifecycle hydrated: {len(_active_trade_ids)} active trade(s) from DB.")
    except Exception as e:
        logger.error(f"Lifecycle hydrate failed: {e}")
    finally:
        _hydrated = True


# ─── Per-trade inversion state ──────────────────────────────────────

@dataclass
class TradeInversionState:
    """Counts consecutive opposing-direction scoring cycles."""
    trade_id: int
    inversion_cycle_count: int = 0
    last_check_scoring_time: float = 0.0
    spoof_severity_history: deque = field(default_factory=lambda: deque(maxlen=5))


_inversion_states: dict[int, TradeInversionState] = {}


# ─── Price helper ────────────────────────────────────────────────────

def _get_current_price() -> float | None:
    """Try to get price from market_state first, fall back to REST."""
    try:
        from backend.services.ingestion import market_state
        if market_state.current_price > 0:
            return market_state.current_price
    except Exception:
        pass
    try:
        resp = requests.get(
            "https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT",
            timeout=5,
        )
        if resp.status_code == 200:
            return float(resp.json()["price"])
    except Exception as e:
        logger.error(f"Lifecycle price fetch failed: {e}")
    return None


# ─── Trade close ────────────────────────────────────────────────────

def _close_trade(trade: UserTrade, signal: AppSignal, close_price: float,
                 status: str, reason: str | None = None):
    """Close a trade with proper USDT P&L and fee deduction."""
    trade.status = TradeStatus.to_int(status)
    trade.close_price = close_price
    trade.closed_at = clock.get().utcnow()
    if reason:
        trade.invalidation_reason = reason

    if signal.direction == Direction.to_int("LONG"):
        price_pnl = close_price - trade.actual_entry_price
    else:
        price_pnl = trade.actual_entry_price - close_price
    trade.realized_pnl = price_pnl

    if trade.quantity and trade.amount_usdt:
        gross_pnl_usdt = price_pnl * trade.quantity
        entry_fee = trade.amount_usdt * SIMULATED_FEE_PCT
        exit_value = trade.amount_usdt + gross_pnl_usdt
        exit_fee = abs(exit_value) * SIMULATED_FEE_PCT
        trade.fee_usdt = round(entry_fee + exit_fee, 6)
        trade.realized_pnl_usdt = round(gross_pnl_usdt - trade.fee_usdt, 6)

    pnl_str = (
        f"${trade.realized_pnl_usdt:+.4f}" if trade.realized_pnl_usdt is not None
        else f"{price_pnl:+.2f} pts"
    )
    logger.info(f"Trade {trade.id} {status}: ${close_price:.2f} | P&L: {pnl_str}")

    _inversion_states.pop(trade.id, None)
    _deregister_active_trade(trade.id)

    _pending_close_broadcasts.append({
        "type": "trade_close",
        "id": trade.id,
        "status": status,
        "close_price": close_price,
        "closed_at": trade.closed_at.isoformat() + "Z",
        "realized_pnl_usdt": trade.realized_pnl_usdt,
        "fee_usdt": trade.fee_usdt,
        "reason": reason,
    })


# ─── Trailing-stop update (EXTENDED tier) ───────────────────────────

def _apply_trailing_stop(trade: UserTrade, signal: AppSignal, current_price: float) -> bool:
    """
    Update high/low water mark and SL for trailing-stop trades.
    Returns True if the trade was closed by the trail.
    """
    is_long = signal.direction == Direction.to_int("LONG")
    activate_distance = trade.trail_activate_distance or 0.0
    trail_distance = trade.trail_distance or 0.0

    if is_long:
        if (trade.trail_high_water_mark is None
                or current_price > trade.trail_high_water_mark):
            trade.trail_high_water_mark = current_price

        favorable = current_price - trade.actual_entry_price
        if not trade.trail_active and favorable >= activate_distance:
            trade.trail_active = True

        if trade.trail_active:
            new_sl = trade.trail_high_water_mark - trail_distance
            if new_sl > (trade.actual_sl or 0):
                trade.actual_sl = new_sl
                _pending_update_broadcasts.append({
                    "type": "trade_update",
                    "id": trade.id,
                    "sl": new_sl,
                    "trail_active": True,
                })

        if current_price <= trade.actual_sl:
            _close_trade(trade, signal, current_price, "CLOSED_TRAIL")
            return True
    else:
        if (trade.trail_low_water_mark is None
                or current_price < trade.trail_low_water_mark):
            trade.trail_low_water_mark = current_price

        favorable = trade.actual_entry_price - current_price
        if not trade.trail_active and favorable >= activate_distance:
            trade.trail_active = True

        if trade.trail_active:
            new_sl = trade.trail_low_water_mark + trail_distance
            if trade.actual_sl is None or new_sl < trade.actual_sl:
                trade.actual_sl = new_sl
                _pending_update_broadcasts.append({
                    "type": "trade_update",
                    "id": trade.id,
                    "sl": new_sl,
                    "trail_active": True,
                })

        if current_price >= trade.actual_sl:
            _close_trade(trade, signal, current_price, "CLOSED_TRAIL")
            return True

    return False


# ─── Mid-trade inversion detection ──────────────────────────────────

def _spoof_for_direction(detail: ScoringDetail, direction: str) -> float:
    """Extract spoof penalty against a trade direction from the latest scoring detail."""
    if direction == "LONG":
        return float(detail.score_spoof_long or 0.0)
    return float(detail.score_spoof_short or 0.0)


def check_mid_trade_inversion(
    trade: UserTrade,
    signal: AppSignal,
    detail: ScoringDetail,
    inv_state: TradeInversionState,
    market_state,
) -> tuple[bool, str | None]:
    """
    Returns (should_exit, reason).
    Three triggers, in order of severity:
      1. Spoof against trade direction → instant exit (no persistence required)
      2. Sustained opposing direction score for N cycles → exit
      3. HTF flip (EXTENDED tier only) → exit
    """
    trade_direction = "LONG" if signal.direction == Direction.to_int("LONG") else "SHORT"
    opposing_direction = "SHORT" if trade_direction == "LONG" else "LONG"

    # Trigger 1 — instant spoof exit
    spoof_against = _spoof_for_direction(detail, trade_direction)
    inv_state.spoof_severity_history.append(spoof_against)
    if spoof_against <= MID_TRADE_SPOOF_INSTANT_EXIT:
        return True, f"INVALIDATED_SPOOF_{trade_direction}"

    # Trigger 2 — sustained inversion
    same_norm = (
        detail.long_normalized if trade_direction == "LONG" else detail.short_normalized
    )
    opposing_norm = (
        detail.short_normalized if trade_direction == "LONG" else detail.long_normalized
    )
    if same_norm is not None and opposing_norm is not None:
        inversion_active = (
            opposing_norm >= MID_TRADE_INVERSION_THRESHOLD
            and (opposing_norm - same_norm) >= MID_TRADE_INVERSION_MARGIN
        )
        if inversion_active:
            inv_state.inversion_cycle_count += 1
        else:
            inv_state.inversion_cycle_count = 0
        if inv_state.inversion_cycle_count >= MID_TRADE_INVERSION_CYCLES:
            return True, f"INVALIDATED_INVERSION_{opposing_direction}"

    # Trigger 3 — HTF flip (EXTENDED only)
    if signal.signal_tier == SignalTier.to_int("EXTENDED"):
        regime = getattr(market_state, "latest_regime", None)
        if regime is not None:
            bias = regime.bias_modifier.get(trade_direction, 1.0)
            if bias < MID_TRADE_HTF_FLIP_BIAS_THRESHOLD:
                return True, f"INVALIDATED_HTF_FLIP_{trade_direction}"

    return False, None


# ─── Monitor loop ────────────────────────────────────────────────────

async def monitor_active_trades():
    """Scans ACTIVE trades and applies TP/SL, trailing, time decay, and inversion checks.

    Driven by an in-memory registry (_active_trade_ids) populated by ingestion on
    emit and drained by _close_trade on close. When the registry is empty no DB
    session is opened — the loop sleeps and yields. The DB SELECT is by primary
    key (status filter retained as belt-and-suspenders against a stale entry).
    """
    logger.info("Lifecycle Monitor Started.")
    await _hydrate_active_trades()

    while True:
        has_fast_trades = False
        try:
            if not _active_trade_ids:
                await asyncio.sleep(LIFECYCLE_POLL_SLOW_S)
                continue

            async with AsyncSessionLocal() as session:
                ids_snapshot = list(_active_trade_ids)
                result = await session.execute(
                    select(UserTrade)
                    .where(
                        UserTrade.id.in_(ids_snapshot),
                        UserTrade.status == TradeStatus.to_int("ACTIVE"),
                    )
                    .options(selectinload(UserTrade.signal))
                )
                active_trades = result.scalars().all()

                # Reconcile the registry: any id in the snapshot but not returned
                # by the query is no longer ACTIVE — drop it from the registry so
                # we don't keep querying for it.
                fetched_ids = {t.id for t in active_trades}
                for stale in (set(ids_snapshot) - fetched_ids):
                    _deregister_active_trade(stale)

                if active_trades:
                    current_price = await asyncio.to_thread(_get_current_price)
                    if current_price is None:
                        logger.error("Lifecycle: Could not fetch current price")
                    else:
                        # Pull the live market_state for inversion detection
                        market_state = None
                        try:
                            from backend.services.ingestion import market_state as _ms
                            market_state = _ms
                        except Exception:
                            pass

                        for trade in active_trades:
                            signal = trade.signal
                            tier_int = signal.signal_tier
                            if tier_int in (
                                SignalTier.to_int("SCALP"),
                                SignalTier.to_int("STRONG"),
                                SignalTier.to_int("EXTENDED"),
                            ):
                                has_fast_trades = True

                            # 1. Trailing stop (EXTENDED)
                            if trade.exit_strategy == "trailing":
                                if _apply_trailing_stop(trade, signal, current_price):
                                    continue
                            else:
                                # 1b. Fixed TP / SL
                                if signal.direction == Direction.to_int("LONG"):
                                    if trade.actual_tp is not None and current_price >= trade.actual_tp:
                                        _close_trade(trade, signal, current_price, "CLOSED_TP")
                                        continue
                                    if current_price <= trade.actual_sl:
                                        _close_trade(trade, signal, current_price, "CLOSED_SL")
                                        continue
                                else:
                                    if trade.actual_tp is not None and current_price <= trade.actual_tp:
                                        _close_trade(trade, signal, current_price, "CLOSED_TP")
                                        continue
                                    if current_price >= trade.actual_sl:
                                        _close_trade(trade, signal, current_price, "CLOSED_SL")
                                        continue

                            # 2. Mid-trade inversion check
                            if MID_TRADE_INVERSION_ENABLED and market_state is not None:
                                detail = market_state.latest_scoring_detail
                                if detail is not None:
                                    inv_state = _inversion_states.get(trade.id) or TradeInversionState(trade_id=trade.id)
                                    _inversion_states[trade.id] = inv_state

                                    # Only act when scoring has been refreshed since our last check
                                    if market_state.latest_scoring_time != inv_state.last_check_scoring_time:
                                        inv_state.last_check_scoring_time = market_state.latest_scoring_time
                                        should_exit, reason = check_mid_trade_inversion(
                                            trade, signal, detail, inv_state, market_state,
                                        )
                                        if should_exit:
                                            _close_trade(trade, signal, current_price, "INVALIDATED", reason=reason)
                                            continue

                            # 3. Time decay
                            opened = trade.opened_at or signal.timestamp
                            elapsed_s = (clock.get().utcnow() - opened).total_seconds()
                            if signal.trade_duration_s is not None:
                                if elapsed_s > signal.trade_duration_s:
                                    _close_trade(
                                        trade, signal, current_price, "INVALIDATED",
                                        reason=f"TIME_LIMIT_{SignalTier.get_str(signal.signal_tier) or 'SCALP'}",
                                    )
                                    continue
                            elif signal.expected_timeframe_mins:
                                if elapsed_s / 60.0 > signal.expected_timeframe_mins:
                                    _close_trade(
                                        trade, signal, current_price, "INVALIDATED",
                                        reason="TIME_LIMIT_EXCEEDED",
                                    )
                                    continue

                await session.commit()

            if _pending_update_broadcasts:
                payloads = _pending_update_broadcasts[:]
                _pending_update_broadcasts.clear()
                for payload in payloads:
                    try:
                        await ws_manager.broadcast(payload)
                    except Exception as e:
                        logger.error(f"[Lifecycle] trade_update broadcast failed: {e}")

            if _pending_close_broadcasts:
                payloads = _pending_close_broadcasts[:]
                _pending_close_broadcasts.clear()
                for payload in payloads:
                    try:
                        await ws_manager.broadcast(payload)
                    except Exception as e:
                        logger.error(f"[Lifecycle] trade_close broadcast failed: {e}")

        except Exception as e:
            logger.error(f"Lifecycle Error: {e}")

        # Trailing trades require fast polling regardless of tier
        poll_interval = LIFECYCLE_POLL_FAST_S if has_fast_trades else LIFECYCLE_POLL_SLOW_S
        await asyncio.sleep(poll_interval)
