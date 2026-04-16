"""
Backtest Report API — Section 16.4/16.5 endpoints.

/api/backtest/report  — Run the aggregator on demand, returns structured Section A-D report
/api/backtest/events  — Paginated backtest events list
/api/backtest/sessions — List of completed backtest sessions
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

import logging
import traceback

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from sqlalchemy import select, func, distinct

logger = logging.getLogger(__name__)

from backend.database import AsyncSessionLocal
from backend.models import BacktestEvent
from backend.services.aggregator import generate_report
from backend.enums import (
    BacktestMode, Direction, SignalTier, VolRegime, TimeSession,
    SuppressionReason, BacktestOutcome, AutopsyVariant,
)

router = APIRouter()


@router.get("/backtest/report")
async def get_backtest_report(
    session: Optional[str] = Query(None, description="Filter by session_id prefix (e.g. '2026-04-04')"),
):
    """
    Run the aggregator and return the full structured improvement report.
    Sections A (strong signals), B (weak signals), C (thresholds), D (residuals).
    """
    try:
        return await generate_report(session_filter=session)
    except Exception as e:
        logger.error(f"[BacktestReport] generate_report failed: {e}\n{traceback.format_exc()}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e)},
        )


@router.get("/backtest/events")
async def get_backtest_events(
    session_id: Optional[str] = Query(None),
    mode: Optional[str] = Query(None, description="MISSED_OPP or SL_AUTOPSY"),
    outcome: Optional[str] = Query(None),
    vol_regime: Optional[str] = Query(None),
    limit: int = Query(100, le=500),
    offset: int = Query(0),
):
    """Paginated list of backtest events with optional filters."""
    try:
        async with AsyncSessionLocal() as db:
            q = select(BacktestEvent).order_by(BacktestEvent.created_at.desc())

            if session_id:
                q = q.where(BacktestEvent.session_id == session_id)
            if mode:
                q = q.where(BacktestEvent.mode == mode)
            if outcome:
                q = q.where(BacktestEvent.outcome == outcome)
            if vol_regime:
                q = q.where(BacktestEvent.vol_regime == vol_regime)

            total_result = await db.execute(
                select(func.count()).select_from(q.subquery())
            )
            total = total_result.scalar() or 0

            result = await db.execute(q.offset(offset).limit(limit))
            rows = result.scalars().all()

            return {
                "total": total,
                "offset": offset,
                "limit": limit,
                "items": [_event_to_dict(r) for r in rows],
            }
    except Exception as e:
        logger.error(f"[BacktestReport] get_backtest_events failed: {e}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})


@router.get("/backtest/sessions")
async def get_backtest_sessions():
    """List all completed backtest sessions with summary stats."""
    try:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(
                    BacktestEvent.session_id,
                    func.count(BacktestEvent.id),
                    func.count(BacktestEvent.id).filter(BacktestEvent.mode == BacktestMode.to_int("MISSED_OPP")),
                    func.count(BacktestEvent.id).filter(BacktestEvent.mode == BacktestMode.to_int("SL_AUTOPSY")),
                    func.count(BacktestEvent.id).filter(BacktestEvent.outcome.in_([
                        BacktestOutcome.to_int("WOULD_TP"),
                        BacktestOutcome.to_int("MISSED_WOULD_TP"),
                        BacktestOutcome.to_int("NEAR_MISS_WOULD_TP"),
                    ])),
                    func.count(BacktestEvent.id).filter(BacktestEvent.outcome.in_([
                        BacktestOutcome.to_int("WOULD_SL"),
                        BacktestOutcome.to_int("MISSED_WOULD_SL"),
                        BacktestOutcome.to_int("NEAR_MISS_WOULD_SL"),
                    ])),
                    func.min(BacktestEvent.created_at),
                )
                .group_by(BacktestEvent.session_id)
                .order_by(BacktestEvent.session_id.desc())
            )
            rows = result.all()

            return [
                {
                    "session_id": row[0],
                    "total_events": row[1],
                    "missed_opp_count": row[2],
                    "sl_autopsy_count": row[3],
                    "tp_outcomes": row[4],
                    "sl_outcomes": row[5],
                    "created_at": row[6].isoformat() if row[6] else None,
                }
                for row in rows
            ]
    except Exception as e:
        logger.error(f"[BacktestReport] get_backtest_sessions failed: {e}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})


def _event_to_dict(e: BacktestEvent) -> dict:
    return {
        "id": e.id,
        "session_id": e.session_id,
        "mode": BacktestMode.get_str(e.mode),
        "signal_timestamp": e.signal_timestamp.isoformat() if e.signal_timestamp else None,
        "direction": Direction.get_str(e.direction),
        "entry_price": e.entry_price,
        "tp_price": e.tp_price,
        "sl_price": e.sl_price,
        "score": e.score,
        "signal_tier": SignalTier.get_str(e.signal_tier),
        "vol_regime": VolRegime.get_str(e.vol_regime),
        "time_of_day_session": TimeSession.get_str(e.time_of_day_session),
        "suppression_reason": SuppressionReason.get_str(e.suppression_reason),
        "outcome": BacktestOutcome.get_str(e.outcome),
        "component_scores": e.component_scores,
        "config_snapshot": e.config_snapshot,
        "autopsy_variant": AutopsyVariant.get_str(e.autopsy_variant),
        "trade_id": e.trade_id,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }
