"""
Backtest API — endpoints for scoring snapshot analysis and missed opportunity review.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Query
from sqlalchemy import select, func, and_, case
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import AsyncSessionLocal
from backend.models import ScoringSnapshot
from backend.enums import ScoringOutcome, Direction

router = APIRouter()


# ─── Snapshot List ────────────────────────────────────────────────────────────

@router.get("/snapshots")
async def get_snapshots(
    from_ts: Optional[str] = Query(None, description="ISO datetime filter start"),
    to_ts: Optional[str] = Query(None, description="ISO datetime filter end"),
    outcome: Optional[str] = Query(None, description="Filter by outcome"),
    limit: int = Query(200, le=1000),
    offset: int = Query(0),
):
    """Paginated list of all scoring snapshots with full diagnostic data."""
    async with AsyncSessionLocal() as session:
        q = select(ScoringSnapshot).order_by(ScoringSnapshot.timestamp.desc())

        if from_ts:
            q = q.where(ScoringSnapshot.timestamp >= datetime.fromisoformat(from_ts))
        if to_ts:
            q = q.where(ScoringSnapshot.timestamp <= datetime.fromisoformat(to_ts))
        if outcome:
            q = q.where(ScoringSnapshot.outcome == outcome)

        total_result = await session.execute(
            select(func.count()).select_from(q.subquery())
        )
        total = total_result.scalar() or 0

        result = await session.execute(q.offset(offset).limit(limit))
        rows = result.scalars().all()

        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "items": [_snap_to_dict(r) for r in rows],
        }


# ─── Missed Opportunities ─────────────────────────────────────────────────────

@router.get("/missed-opportunities")
async def get_missed_opportunities(
    from_ts: Optional[str] = Query(None),
    to_ts: Optional[str] = Query(None),
    min_pnl: float = Query(0.0, description="Minimum estimated PnL"),
    limit: int = Query(100, le=500),
    offset: int = Query(0),
):
    """Snapshots where the algorithm missed a profitable trade opportunity."""
    async with AsyncSessionLocal() as session:
        q = (
            select(ScoringSnapshot)
            .where(
                ScoringSnapshot.was_opportunity == True,
                ScoringSnapshot.opportunity_pnl_estimate >= min_pnl,
            )
            .order_by(ScoringSnapshot.timestamp.desc())
        )

        if from_ts:
            q = q.where(ScoringSnapshot.timestamp >= datetime.fromisoformat(from_ts))
        if to_ts:
            q = q.where(ScoringSnapshot.timestamp <= datetime.fromisoformat(to_ts))

        total_result = await session.execute(
            select(func.count()).select_from(q.subquery())
        )
        total = total_result.scalar() or 0

        result = await session.execute(q.offset(offset).limit(limit))
        rows = result.scalars().all()

        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "items": [_snap_to_dict(r) for r in rows],
        }


# ─── Summary Stats ────────────────────────────────────────────────────────────

@router.get("/snapshot-summary")
async def get_snapshot_summary(
    hours: int = Query(1, ge=1, le=168, description="Look-back window in hours"),
):
    """
    Aggregate analysis for the last N hours.
    Returns evaluation counts, gate breakdown, component averages, and opportunity stats.
    """
    from_time = datetime.utcnow() - timedelta(hours=hours)

    async with AsyncSessionLocal() as session:
        # Total evaluations by outcome
        outcome_result = await session.execute(
            select(ScoringSnapshot.outcome, func.count(ScoringSnapshot.id))
            .where(ScoringSnapshot.timestamp >= from_time)
            .group_by(ScoringSnapshot.outcome)
        )
        outcome_counts = {ScoringOutcome.get_str(row[0]) or str(row[0]): row[1] for row in outcome_result.all()}

        total_evals = sum(outcome_counts.values())
        signal_count = (
            outcome_counts.get("SIGNAL_STRONG", 0) +
            outcome_counts.get("SIGNAL_SCALP", 0)
        )

        # Average component scores for evaluations that reached Layer 2
        component_avg_result = await session.execute(
            select(
                func.avg(ScoringSnapshot.score_ob_imbalance),
                func.avg(ScoringSnapshot.score_tick_momentum),
                func.avg(ScoringSnapshot.score_micro_sr),
                func.avg(ScoringSnapshot.score_candle_body),
                func.avg(ScoringSnapshot.score_body_accel),
                func.avg(ScoringSnapshot.score_wick_rejection),
                func.avg(ScoringSnapshot.score_volume_confirm),
                func.avg(ScoringSnapshot.score_liquidation),
                func.avg(ScoringSnapshot.score_htf_channel),
                func.avg(ScoringSnapshot.normalized_score),
            )
            .where(
                ScoringSnapshot.timestamp >= from_time,
                ScoringSnapshot.normalized_score.isnot(None),
            )
        )
        comp_row = component_avg_result.one_or_none()

        component_averages = {}
        if comp_row:
            names = [
                "ob_imbalance", "tick_momentum", "micro_sr", "candle_body",
                "body_accel", "wick_rejection", "volume_confirm", "liquidation",
                "htf_channel", "normalized_score"
            ]
            component_averages = {
                name: round(val, 2) if val is not None else None
                for name, val in zip(names, comp_row)
            }

        # Opportunity stats (for annotated snapshots only)
        opp_result = await session.execute(
            select(
                func.count(ScoringSnapshot.id).filter(ScoringSnapshot.was_opportunity == True),
                func.sum(ScoringSnapshot.opportunity_pnl_estimate).filter(ScoringSnapshot.was_opportunity == True),
                func.count(ScoringSnapshot.id).filter(ScoringSnapshot.annotated_at.isnot(None)),
            )
            .where(ScoringSnapshot.timestamp >= from_time)
        )
        opp_row = opp_result.one_or_none()
        missed_count = opp_row[0] if opp_row else 0
        missed_pnl = round(opp_row[1] or 0.0, 4) if opp_row else 0.0
        annotated_count = opp_row[2] if opp_row else 0

        # Average volatility ratio for gate-blocked by volatility
        vol_result = await session.execute(
            select(func.avg(ScoringSnapshot.gate_volatility_ratio))
            .where(
                ScoringSnapshot.timestamp >= from_time,
                ScoringSnapshot.gate_volatility_ratio.isnot(None),
            )
        )
        avg_vol_ratio = vol_result.scalar()

        return {
            "window_hours": hours,
            "from_ts": from_time.isoformat(),
            "total_evaluations": total_evals,
            "signal_count": signal_count,
            "rejection_count": total_evals - signal_count,
            "signal_rate_pct": round(signal_count / total_evals * 100, 1) if total_evals else 0,
            "outcome_breakdown": outcome_counts,
            "component_averages": component_averages,
            "avg_volatility_ratio": round(avg_vol_ratio, 3) if avg_vol_ratio else None,
            "opportunity_stats": {
                "annotated_count": annotated_count,
                "missed_count": missed_count,
                "missed_pnl_estimate": missed_pnl,
            },
        }


# ─── Single Snapshot Detail ───────────────────────────────────────────────────

@router.get("/snapshots/{snapshot_id}")
async def get_snapshot(snapshot_id: int):
    """Full detail for a single scoring snapshot."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(ScoringSnapshot).where(ScoringSnapshot.id == snapshot_id)
        )
        snap = result.scalar_one_or_none()
        if snap is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="Snapshot not found")
        return _snap_to_dict(snap)


# ─── What-If Simulation ───────────────────────────────────────────────────────

@router.post("/what-if")
async def what_if_simulation(body: dict):
    """
    Replay scoring snapshots from a time window with modified thresholds.

    Body:
    {
      "from_ts": "2026-04-04T10:00:00",
      "to_ts":   "2026-04-04T11:00:00",
      "overrides": {
        "VOLATILITY_RATIO_MIN": 0.4,
        "VOLATILITY_RATIO_MAX": 3.5,
        "SCALP_THRESHOLD": 55,
        "STRONG_THRESHOLD": 70,
        "MICRO_TREND_MIN_PAIRS": 2
      }
    }
    """
    from_ts = datetime.fromisoformat(body.get("from_ts", (datetime.utcnow() - timedelta(hours=1)).isoformat()))
    to_ts = datetime.fromisoformat(body.get("to_ts", datetime.utcnow().isoformat()))
    overrides = body.get("overrides", {})

    from backend.config import (
        VOLATILITY_RATIO_MIN, VOLATILITY_RATIO_MAX, MICRO_TREND_MIN_PAIRS,
        SCALP_THRESHOLD, STRONG_THRESHOLD, RAW_SCORE_TOTAL,
    )

    # Apply overrides (only supported keys)
    vol_min = float(overrides.get("VOLATILITY_RATIO_MIN", VOLATILITY_RATIO_MIN))
    vol_max = float(overrides.get("VOLATILITY_RATIO_MAX", VOLATILITY_RATIO_MAX))
    mt_min_pairs = int(overrides.get("MICRO_TREND_MIN_PAIRS", MICRO_TREND_MIN_PAIRS))
    scalp_thresh = float(overrides.get("SCALP_THRESHOLD", SCALP_THRESHOLD))
    strong_thresh = float(overrides.get("STRONG_THRESHOLD", STRONG_THRESHOLD))

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(ScoringSnapshot)
            .where(
                ScoringSnapshot.timestamp >= from_ts,
                ScoringSnapshot.timestamp <= to_ts,
                ScoringSnapshot.pair == body.get("pair", "BTCUSDT"),
            )
            .order_by(ScoringSnapshot.timestamp)
        )
        snapshots = result.scalars().all()

    original_signals = 0
    whatif_signals = 0
    recovered_snapshots = []

    for snap in snapshots:
        # Original outcome
        is_original_signal = snap.outcome in (ScoringOutcome.to_int("SIGNAL_STRONG"), ScoringOutcome.to_int("SIGNAL_SCALP"))
        if is_original_signal:
            original_signals += 1

        # What-if re-evaluation
        new_outcome = _replay_snapshot(snap, vol_min, vol_max, mt_min_pairs, scalp_thresh, strong_thresh, RAW_SCORE_TOTAL)
        is_new_signal = new_outcome in ("SIGNAL_STRONG", "SIGNAL_SCALP")
        if is_new_signal:
            whatif_signals += 1

        # Track newly recovered opportunities
        if not is_original_signal and is_new_signal:
            recovered_snapshots.append({
                "id": snap.id,
                "timestamp": snap.timestamp.isoformat(),
                "price": snap.current_price,
                "direction": Direction.get_str(snap.direction),
                "original_outcome": ScoringOutcome.get_str(snap.outcome),
                "what_if_outcome": new_outcome,
                "score": snap.normalized_score,
                "was_opportunity": snap.was_opportunity,
                "opportunity_pnl": snap.opportunity_pnl_estimate,
            })

    total = len(snapshots)
    return {
        "window": {"from_ts": from_ts.isoformat(), "to_ts": to_ts.isoformat()},
        "total_evaluated": total,
        "overrides_applied": overrides,
        "original": {
            "signals": original_signals,
            "rejections": total - original_signals,
        },
        "what_if": {
            "signals": whatif_signals,
            "rejections": total - whatif_signals,
            "new_signals": whatif_signals - original_signals,
        },
        "recovered_snapshots": recovered_snapshots[:50],  # cap response size
    }


def _replay_snapshot(
    snap: ScoringSnapshot,
    vol_min: float, vol_max: float, mt_min_pairs: int,
    scalp_thresh: float, strong_thresh: float, raw_total: int,
) -> str:
    """Pure re-evaluation of a captured snapshot against new thresholds."""
    # Gate 1: Micro trend
    hh = snap.gate_micro_trend_hh or 0
    hl = snap.gate_micro_trend_hl or 0
    ll = snap.gate_micro_trend_ll or 0
    lh = snap.gate_micro_trend_lh or 0

    long_ok = hh >= mt_min_pairs and hl >= mt_min_pairs
    short_ok = ll >= mt_min_pairs and lh >= mt_min_pairs
    if not long_ok and not short_ok:
        return "GATE_MICRO_TREND"

    # Gate 2: Volatility
    if snap.gate_volatility_ratio is not None:
        ratio = snap.gate_volatility_ratio
        if ratio < vol_min or ratio > vol_max:
            return "GATE_VOLATILITY"
    elif snap.outcome == ScoringOutcome.to_int("GATE_VOLATILITY"):
        return "GATE_VOLATILITY"

    # Gate 3: Spread (captured value, threshold not changed in what-if)
    if snap.gate_spread_pct is not None and snap.outcome == ScoringOutcome.to_int("GATE_SPREAD"):
        return "GATE_SPREAD"

    # Layer 2: re-normalize with current weights (weights unchanged in this version)
    if snap.raw_total is None:
        return ScoringOutcome.get_str(snap.outcome) or "UNKNOWN"  # Can't replay without component data

    normalized = (snap.raw_total / raw_total) * 100
    if normalized >= strong_thresh:
        return "SIGNAL_STRONG"
    elif normalized >= scalp_thresh:
        return "SIGNAL_SCALP"
    return "SCORE_BELOW_THRESHOLD"


# ─── Helper ───────────────────────────────────────────────────────────────────

def _snap_to_dict(snap: ScoringSnapshot) -> dict:
    return {
        "id": snap.id,
        "timestamp": snap.timestamp.isoformat() if snap.timestamp else None,
        "pair": snap.pair,
        "current_price": snap.current_price,
        "outcome": ScoringOutcome.get_str(snap.outcome),
        "direction": Direction.get_str(snap.direction),
        "gates": {
            "micro_trend": {
                "hh": snap.gate_micro_trend_hh,
                "hl": snap.gate_micro_trend_hl,
                "ll": snap.gate_micro_trend_ll,
                "lh": snap.gate_micro_trend_lh,
            },
            "volatility_ratio": snap.gate_volatility_ratio,
            "spread_pct": snap.gate_spread_pct,
        },
        "components": {
            "ob_imbalance": snap.score_ob_imbalance,
            "tick_momentum": snap.score_tick_momentum,
            "micro_sr": snap.score_micro_sr,
            "candle_body": snap.score_candle_body,
            "body_accel": snap.score_body_accel,
            "wick_rejection": snap.score_wick_rejection,
            "volume_confirm": snap.score_volume_confirm,
            "liquidation": snap.score_liquidation,
            "htf_channel": snap.score_htf_channel,
        },
        "raw_total": snap.raw_total,
        "normalized_score": snap.normalized_score,
        "ob_imbalance_value": snap.ob_imbalance_value,
        "tick_momentum_value": snap.tick_momentum_value,
        "signal_id": snap.signal_id,
        "opportunity": {
            "price_after_60s": snap.price_after_60s,
            "price_after_180s": snap.price_after_180s,
            "max_favorable_move_pct": snap.max_favorable_move_pct,
            "max_adverse_move_pct": snap.max_adverse_move_pct,
            "was_opportunity": snap.was_opportunity,
            "pnl_estimate": snap.opportunity_pnl_estimate,
            "annotated_at": snap.annotated_at.isoformat() if snap.annotated_at else None,
        },
    }
