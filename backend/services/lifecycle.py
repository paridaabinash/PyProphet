import asyncio
import requests
import logging
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from datetime import datetime

from backend.config import (
    LIFECYCLE_POLL_FAST_S, LIFECYCLE_POLL_SLOW_S, SIMULATED_FEE_PCT,
)
from backend.database import AsyncSessionLocal
from backend.models import UserTrade, AppSignal
from backend.enums import Direction, SignalTier, TradeStatus

logger = logging.getLogger(__name__)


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
            timeout=5
        )
        if resp.status_code == 200:
            return float(resp.json()["price"])
    except Exception as e:
        logger.error(f"Lifecycle price fetch failed: {e}")

    return None


def _close_trade(trade: UserTrade, signal: AppSignal, close_price: float,
                 status: str, reason: str | None = None):
    """Close a trade with proper USDT P&L and fee deduction."""
    trade.status = TradeStatus.to_int(status)
    trade.close_price = close_price
    trade.closed_at = datetime.utcnow()
    if reason:
        trade.invalidation_reason = reason

    # Price-delta P&L
    if signal.direction == Direction.to_int("LONG"):
        price_pnl = close_price - trade.actual_entry_price
    else:
        price_pnl = trade.actual_entry_price - close_price
    trade.realized_pnl = price_pnl

    # USDT P&L with fee deduction
    if trade.quantity and trade.amount_usdt:
        gross_pnl_usdt = price_pnl * trade.quantity
        entry_fee = trade.amount_usdt * SIMULATED_FEE_PCT
        exit_value = trade.amount_usdt + gross_pnl_usdt
        exit_fee = abs(exit_value) * SIMULATED_FEE_PCT
        trade.fee_usdt = round(entry_fee + exit_fee, 6)
        trade.realized_pnl_usdt = round(gross_pnl_usdt - trade.fee_usdt, 6)

    pnl_str = f"${trade.realized_pnl_usdt:+.4f}" if trade.realized_pnl_usdt is not None else f"{price_pnl:+.2f} pts"
    logger.info(f"Trade {trade.id} {status}: ${close_price:.2f} | P&L: {pnl_str}")


async def monitor_active_trades():
    """
    Scans for ACTIVE trades and checks TP/SL hits + time decay.
    Uses faster polling for scalp-tier trades.
    """
    logger.info("Lifecycle Monitor Started.")

    while True:
        has_scalp_trades = False

        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(UserTrade)
                    .where(UserTrade.status == TradeStatus.to_int("ACTIVE"))
                    .options(selectinload(UserTrade.signal))
                )
                active_trades = result.scalars().all()

                if active_trades:
                    current_price = await asyncio.to_thread(_get_current_price)
                    if current_price is None:
                        logger.error("Lifecycle: Could not fetch current price")
                    else:
                        for trade in active_trades:
                            signal = trade.signal

                            if signal.signal_tier in (
                                SignalTier.to_int("SCALP"),
                                SignalTier.to_int("STRONG"),
                                SignalTier.to_int("EXTENDED"),
                            ):
                                has_scalp_trades = True

                            # 1. Check TP / SL
                            if signal.direction == Direction.to_int("LONG"):
                                if current_price >= trade.actual_tp:
                                    _close_trade(trade, signal, current_price, "CLOSED_TP")
                                    continue
                                elif current_price <= trade.actual_sl:
                                    _close_trade(trade, signal, current_price, "CLOSED_SL")
                                    continue
                            else:  # SHORT
                                if current_price <= trade.actual_tp:
                                    _close_trade(trade, signal, current_price, "CLOSED_TP")
                                    continue
                                elif current_price >= trade.actual_sl:
                                    _close_trade(trade, signal, current_price, "CLOSED_SL")
                                    continue

                            # 2. Check Time Decay
                            opened = trade.opened_at or signal.timestamp
                            elapsed_s = (datetime.utcnow() - opened).total_seconds()

                            if signal.trade_duration_s is not None:
                                if elapsed_s > signal.trade_duration_s:
                                    _close_trade(
                                        trade, signal, current_price, "INVALIDATED",
                                        reason=f"TIME_LIMIT_{signal.signal_tier or 'SCALP'}"
                                    )
                                    continue
                            elif signal.expected_timeframe_mins:
                                if elapsed_s / 60.0 > signal.expected_timeframe_mins:
                                    _close_trade(
                                        trade, signal, current_price, "INVALIDATED",
                                        reason="TIME_LIMIT_EXCEEDED"
                                    )
                                    continue

                await session.commit()

        except Exception as e:
            logger.error(f"Lifecycle Error: {e}")

        poll_interval = LIFECYCLE_POLL_FAST_S if has_scalp_trades else LIFECYCLE_POLL_SLOW_S
        await asyncio.sleep(poll_interval)
