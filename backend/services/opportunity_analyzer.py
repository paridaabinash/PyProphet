"""
Opportunity Analyzer — background task that annotates scoring snapshots.

Runs every 60s. For each un-annotated rejection snapshot that's at least
3 minutes old, it looks at the price trajectory using subsequent snapshots
and determines whether the market moved favorably (a missed opportunity).

This enables the backtesting tab to show: "you missed 12 trades worth ~$8 PnL".
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import AsyncSessionLocal
from backend.models import ScoringSnapshot
from backend.config import SYMBOL, TRADE_AMOUNT_USDT
from backend.enums import ScoringOutcome, Direction

logger = logging.getLogger(__name__)

# Minimum favorable move to classify as a missed opportunity (0.06%)
MIN_OPPORTUNITY_MOVE_PCT = 0.06
# Look-ahead window: annotate snapshots older than this
ANNOTATION_DELAY_S = 185  # Slightly longer than SCALP time limit (180s)
# Batch size per run to avoid long transactions
BATCH_SIZE = 50


async def opportunity_analyzer_loop():
    """Background task: annotates snapshots with price-after and opportunity data."""
    logger.info("[Opportunity Analyzer] Started.")
    while True:
        try:
            await _annotate_batch()
        except Exception as e:
            logger.error(f"[Opportunity Analyzer] Error: {e}")
        await asyncio.sleep(60)


async def _annotate_batch():
    """Annotate up to BATCH_SIZE un-annotated non-signal snapshots."""
    cutoff_time = datetime.utcnow() - timedelta(seconds=ANNOTATION_DELAY_S)

    async with AsyncSessionLocal() as session:
        # Find un-annotated rejections old enough to have price data after them
        result = await session.execute(
            select(ScoringSnapshot)
            .where(
                and_(
                    ScoringSnapshot.annotated_at.is_(None),
                    ScoringSnapshot.timestamp < cutoff_time,
                    ScoringSnapshot.pair == SYMBOL,
                    # Skip signal rows (they have trades — no need for opportunity analysis)
                    ~ScoringSnapshot.outcome.in_([
                        ScoringOutcome.to_int("SIGNAL_STRONG"),
                        ScoringOutcome.to_int("SIGNAL_SCALP"),
                    ]),
                    # Skip noisy outcomes that carry no market direction info
                    ~ScoringSnapshot.outcome.in_([
                        ScoringOutcome.to_int("INSUFFICIENT_DATA"),
                        ScoringOutcome.to_int("BLOCKED_COMBINATION"),
                        ScoringOutcome.to_int("CLAUDE_NOOP"),
                    ]),
                )
            )
            .order_by(ScoringSnapshot.timestamp)
            .limit(BATCH_SIZE)
        )
        snapshots = result.scalars().all()

        if not snapshots:
            return

        logger.info(f"[Opportunity Analyzer] Annotating {len(snapshots)} snapshots...")

        for snap in snapshots:
            await _annotate_snapshot(session, snap)

        await session.commit()
        logger.info(f"[Opportunity Analyzer] Done annotating batch.")


async def _annotate_snapshot(session: AsyncSession, snap: ScoringSnapshot):
    """Look up price data after this snapshot and annotate it."""
    ts = snap.timestamp
    price_at_snap = snap.current_price

    if not price_at_snap or price_at_snap == 0:
        snap.annotated_at = datetime.utcnow()
        return

    # Fetch subsequent snapshots within the 3-minute window for price tracking
    window_end = ts + timedelta(seconds=185)

    result = await session.execute(
        select(ScoringSnapshot.timestamp, ScoringSnapshot.current_price)
        .where(
            and_(
                ScoringSnapshot.pair == snap.pair,
                ScoringSnapshot.timestamp > ts,
                ScoringSnapshot.timestamp <= window_end,
                ScoringSnapshot.current_price.isnot(None),
                ScoringSnapshot.current_price > 0,
            )
        )
        .order_by(ScoringSnapshot.timestamp)
    )
    subsequent = result.all()

    if not subsequent:
        # No data yet — skip this one (will be retried next run)
        return

    prices = [row.current_price for row in subsequent]
    timestamps = [row.timestamp for row in subsequent]

    # Find prices at ~60s and ~180s after snapshot
    price_60s = _price_near_offset(ts, subsequent, 60)
    price_180s = _price_near_offset(ts, subsequent, 180)

    snap.price_after_60s = price_60s
    snap.price_after_180s = price_180s

    # Determine inferred direction for this rejected snapshot
    direction = _infer_direction(snap)

    if direction is None:
        # Can't determine direction — still annotate so we don't reprocess
        snap.was_opportunity = False
        snap.annotated_at = datetime.utcnow()
        return

    # Calculate max favorable and adverse moves in the window
    if direction == "LONG":
        max_favorable = max(prices) - price_at_snap
        max_adverse = price_at_snap - min(prices)
    else:
        max_favorable = price_at_snap - min(prices)
        max_adverse = max(prices) - price_at_snap

    max_favorable_pct = (max_favorable / price_at_snap) * 100
    max_adverse_pct = (max_adverse / price_at_snap) * 100

    snap.max_favorable_move_pct = round(max_favorable_pct, 4)
    snap.max_adverse_move_pct = round(max_adverse_pct, 4)

    # Classify as opportunity if favorable move exceeds minimum threshold
    is_opportunity = max_favorable_pct >= MIN_OPPORTUNITY_MOVE_PCT
    snap.was_opportunity = is_opportunity

    if is_opportunity:
        # Estimate PnL: favorable move * position size, minus fees (0.1% each side)
        move_usdt = (max_favorable_pct / 100) * TRADE_AMOUNT_USDT
        fees = TRADE_AMOUNT_USDT * 0.001 * 2  # 0.1% entry + 0.1% exit
        snap.opportunity_pnl_estimate = round(move_usdt - fees, 4)
    else:
        snap.opportunity_pnl_estimate = 0.0

    snap.annotated_at = datetime.utcnow()


def _price_near_offset(base_ts: datetime, rows: list, offset_s: int) -> float | None:
    """Find the price closest to base_ts + offset_s."""
    target = base_ts + timedelta(seconds=offset_s)
    best = None
    best_delta = None
    for row in rows:
        delta = abs((row.timestamp - target).total_seconds())
        if best_delta is None or delta < best_delta:
            best_delta = delta
            best = row.current_price
    return best


def _infer_direction(snap: ScoringSnapshot) -> str | None:
    """
    Infer trade direction from snapshot data.
    - If direction is explicitly set (passed micro-trend gate), use it.
    - Otherwise use micro-trend counts to infer.
    - Returns None if direction is truly indeterminate.
    """
    if snap.direction is not None:
        return Direction.to_str(snap.direction)

    # Infer from micro-trend gate data if available
    hh = snap.gate_micro_trend_hh or 0
    hl = snap.gate_micro_trend_hl or 0
    ll = snap.gate_micro_trend_ll or 0
    lh = snap.gate_micro_trend_lh or 0

    long_score = hh + hl
    short_score = ll + lh

    if long_score > short_score and long_score >= 4:
        return "LONG"
    if short_score > long_score and short_score >= 4:
        return "SHORT"

    return None
