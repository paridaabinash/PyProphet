from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from backend.database import AsyncSessionLocal
from backend.models import AppSignal, UserTrade
from backend.config import get_brain_mode, get_exchange_mode, STARTING_BALANCE_USDT
from backend.enums import Direction, SignalTier, BrainMode, ExchangeMode, TradeStatus
import json
import math
import requests
import pandas as pd
import pandas_ta as ta

router = APIRouter()


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def _sanitize(val):
    """Convert NaN/Inf to None for JSON compliance."""
    if val is None:
        return None
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    return val


@router.get("/analytics")
async def get_analytics_dashboard(
    brain: str = Query(None),
    exchange: str = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Full analytics with USDT metrics for backtesting."""
    b = brain or get_brain_mode()
    e = exchange or get_exchange_mode()

    # Signal count
    sig_count = await db.execute(
        select(func.count(AppSignal.id))
        .where(AppSignal.brain_mode == BrainMode.to_int(b), AppSignal.exchange_mode == ExchangeMode.to_int(e))
    )
    total_signals = sig_count.scalar() or 0

    # Trade breakdown — single SQL query
    breakdown = await db.execute(
        select(
            func.count().label("total"),
            func.sum(case((UserTrade.status == TradeStatus.to_int("CLOSED_TP"), 1), else_=0)).label("wins"),
            func.sum(case((UserTrade.status == TradeStatus.to_int("CLOSED_SL"), 1), else_=0)).label("losses"),
            func.sum(case((UserTrade.status == TradeStatus.to_int("ACTIVE"), 1), else_=0)).label("active"),
            func.sum(case((UserTrade.status == TradeStatus.to_int("INVALIDATED"), 1), else_=0)).label("invalidated"),
        )
        .where(UserTrade.brain_mode == BrainMode.to_int(b), UserTrade.exchange_mode == ExchangeMode.to_int(e))
    )
    row = breakdown.first()
    wins = row.wins or 0
    losses = row.losses or 0
    active = row.active or 0
    invalidated = row.invalidated or 0
    win_rate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0

    # Invalidation forensics
    inval = await db.execute(
        select(UserTrade.invalidation_reason, func.count().label("cnt"))
        .where(
            UserTrade.brain_mode == BrainMode.to_int(b), UserTrade.exchange_mode == ExchangeMode.to_int(e),
            UserTrade.status == TradeStatus.to_int("INVALIDATED"),
        )
        .group_by(UserTrade.invalidation_reason)
    )
    forensics = {r.invalidation_reason or "unknown": r.cnt for r in inval.all()}

    # USDT metrics — aggregates on closed trades with realized_pnl_usdt
    usdt_agg = await db.execute(
        select(
            func.sum(UserTrade.realized_pnl_usdt).label("total_pnl"),
            func.sum(UserTrade.fee_usdt).label("total_fees"),
            func.sum(case(
                (UserTrade.realized_pnl_usdt > 0, UserTrade.realized_pnl_usdt), else_=0
            )).label("sum_wins"),
            func.sum(case(
                (UserTrade.realized_pnl_usdt < 0, UserTrade.realized_pnl_usdt), else_=0
            )).label("sum_losses"),
            func.avg(case(
                (UserTrade.status == TradeStatus.to_int("CLOSED_TP"), UserTrade.realized_pnl_usdt), else_=None
            )).label("avg_win"),
            func.avg(case(
                (UserTrade.status == TradeStatus.to_int("CLOSED_SL"), UserTrade.realized_pnl_usdt), else_=None
            )).label("avg_loss"),
        )
        .where(
            UserTrade.brain_mode == BrainMode.to_int(b), UserTrade.exchange_mode == ExchangeMode.to_int(e),
            UserTrade.status != TradeStatus.to_int("ACTIVE"),
            UserTrade.realized_pnl_usdt.is_not(None),
        )
    )
    ur = usdt_agg.first()
    total_pnl = ur.total_pnl or 0
    total_fees = ur.total_fees or 0
    sum_wins = ur.sum_wins or 0
    sum_losses = abs(ur.sum_losses or 0)
    profit_factor = (sum_wins / sum_losses) if sum_losses > 0 else (float("inf") if sum_wins > 0 else 0)

    # Max drawdown — fetch ordered P&Ls and compute running peak
    pnl_rows = await db.execute(
        select(UserTrade.realized_pnl_usdt)
        .where(
            UserTrade.brain_mode == BrainMode.to_int(b), UserTrade.exchange_mode == ExchangeMode.to_int(e),
            UserTrade.status != TradeStatus.to_int("ACTIVE"),
            UserTrade.realized_pnl_usdt.is_not(None),
        )
        .order_by(UserTrade.closed_at.asc())
    )
    max_drawdown = _compute_max_drawdown([r[0] for r in pnl_rows.all()])

    # Average trade duration
    dur_result = await db.execute(
        select(func.avg(
            func.extract("epoch", UserTrade.closed_at) - func.extract("epoch", UserTrade.opened_at)
        ).label("avg_dur"))
        .where(
            UserTrade.brain_mode == BrainMode.to_int(b), UserTrade.exchange_mode == ExchangeMode.to_int(e),
            UserTrade.status != TradeStatus.to_int("ACTIVE"),
            UserTrade.closed_at.is_not(None),
            UserTrade.opened_at.is_not(None),
        )
    )
    avg_dur = dur_result.scalar() or 0

    return {
        "status": "success",
        "mode": {"brain": b, "exchange": e},
        "data": {
            "total_signals_generated": total_signals,
            "win_rate_percentage": round(win_rate, 2),
            "trade_breakdown": {
                "wins_tp": wins,
                "losses_sl": losses,
                "active_mid_trade": active,
                "auto_invalidated": invalidated,
            },
            "invalidation_forensics": forensics,
            "usdt_metrics": {
                "starting_balance": STARTING_BALANCE_USDT,
                "total_pnl_usdt": round(total_pnl, 4),
                "total_fees_usdt": round(total_fees, 4),
                "current_balance_usdt": round(STARTING_BALANCE_USDT + total_pnl, 4),
                "profit_factor": round(profit_factor, 2) if profit_factor != float("inf") else "inf",
                "avg_win_usdt": round(ur.avg_win or 0, 4),
                "avg_loss_usdt": round(ur.avg_loss or 0, 4),
                "max_drawdown_usdt": round(max_drawdown, 4),
                "avg_trade_duration_s": round(avg_dur, 1),
            },
        },
    }


def _compute_max_drawdown(pnl_list: list[float]) -> float:
    """Compute max drawdown from a list of individual trade P&Ls."""
    if not pnl_list:
        return 0.0
    cumulative = 0.0
    peak = 0.0
    max_dd = 0.0
    for pnl in pnl_list:
        cumulative += pnl
        if cumulative > peak:
            peak = cumulative
        dd = peak - cumulative
        if dd > max_dd:
            max_dd = dd
    return -max_dd  # Return as negative number


@router.get("/trades")
async def get_trade_history(
    brain: str = Query(None),
    exchange: str = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Paginated trade history with signal context for backtesting reports."""
    b = brain or get_brain_mode()
    e = exchange or get_exchange_mode()

    # Count total
    total_q = await db.execute(
        select(func.count(UserTrade.id))
        .where(UserTrade.brain_mode == BrainMode.to_int(b), UserTrade.exchange_mode == ExchangeMode.to_int(e))
    )
    total = total_q.scalar() or 0

    # Fetch trades with signal join
    trades_q = await db.execute(
        select(UserTrade)
        .where(UserTrade.brain_mode == BrainMode.to_int(b), UserTrade.exchange_mode == ExchangeMode.to_int(e))
        .options(selectinload(UserTrade.signal))
        .order_by(UserTrade.id.desc())
        .limit(limit)
        .offset(offset)
    )
    trades = trades_q.scalars().all()

    return {
        "trades": [
            {
                "id": t.id,
                "signal_id": t.signal_id,
                "pair": t.signal.pair if t.signal else "BTCUSDT",
                "direction": Direction.get_str(t.signal.direction) if t.signal else None,
                "status": TradeStatus.get_str(t.status),
                "invalidation_reason": t.invalidation_reason,
                "signal_tier": SignalTier.get_str(t.signal.signal_tier) if t.signal else None,
                "score": t.signal.probability_score if t.signal else None,
                "entry_price": t.actual_entry_price,
                "tp": t.actual_tp,
                "sl": t.actual_sl,
                "close_price": t.close_price,
                "amount_usdt": t.amount_usdt,
                "quantity": t.quantity,
                "realized_pnl_usdt": t.realized_pnl_usdt,
                "fee_usdt": t.fee_usdt,
                "opened_at": t.opened_at.isoformat() if t.opened_at else None,
                "closed_at": t.closed_at.isoformat() if t.closed_at else None,
            }
            for t in trades
        ],
        "pagination": {"total": total, "limit": limit, "offset": offset},
    }


@router.get("/equity-curve")
async def get_equity_curve(
    brain: str = Query(None),
    exchange: str = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Chronological equity curve for charting."""
    b = brain or get_brain_mode()
    e = exchange or get_exchange_mode()

    rows = await db.execute(
        select(
            UserTrade.closed_at,
            UserTrade.realized_pnl_usdt,
            UserTrade.fee_usdt,
            UserTrade.status,
        )
        .where(
            UserTrade.brain_mode == BrainMode.to_int(b), UserTrade.exchange_mode == ExchangeMode.to_int(e),
            UserTrade.status != TradeStatus.to_int("ACTIVE"),
            UserTrade.realized_pnl_usdt.is_not(None),
            UserTrade.closed_at.is_not(None),
        )
        .order_by(UserTrade.closed_at.asc())
    )

    cumulative = 0.0
    curve = []
    for r in rows.all():
        cumulative += r.realized_pnl_usdt
        curve.append({
            "closed_at": r.closed_at.isoformat(),
            "pnl": round(r.realized_pnl_usdt, 4),
            "cumulative_pnl": round(cumulative, 4),
            "balance": round(STARTING_BALANCE_USDT + cumulative, 4),
            "status": TradeStatus.get_str(r.status),
        })

    return {
        "starting_balance": STARTING_BALANCE_USDT,
        "curve": curve,
        "total_trades": len(curve),
        "final_balance": round(STARTING_BALANCE_USDT + cumulative, 4) if curve else STARTING_BALANCE_USDT,
    }


@router.get("/config/indicators")
async def get_indicators_config():
    try:
        with open("indicators.json", "r") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


@router.get("/klines")
async def get_klines_with_indicators(
    symbol: str = Query("BTCUSDT"),
    interval: str = Query("1h"),
    limit: int = Query(300),
):
    url = "https://api.binance.com/api/v3/klines"
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    response = requests.get(url, params=params)
    data = response.json()

    df = pd.DataFrame(data, columns=['t','o','h','l','c','v','_','_','_','_','_','_'])
    for col in ['o', 'h', 'l', 'c', 'v']:
        df[col] = pd.to_numeric(df[col], errors='coerce')

    indicators = []
    try:
        with open("indicators.json", "r") as f:
            indicators = json.load(f)
        for ind in indicators:
            if ind["type"] == "sma":
                df[ind["id"]] = ta.sma(df['c'], length=ind["length"])
            elif ind["type"] == "ema":
                df[ind["id"]] = ta.ema(df['c'], length=ind["length"])
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    result = []
    for _, row in df.iterrows():
        base_candle = {
            "time": _sanitize(row['t'] / 1000),
            "open": _sanitize(row['o']),
            "high": _sanitize(row['h']),
            "low": _sanitize(row['l']),
            "close": _sanitize(row['c']),
            "volume": _sanitize(row['v']),
        }
        for ind in indicators:
            if ind["id"] in row.index:
                base_candle[ind["id"]] = _sanitize(row[ind["id"]])
        result.append(base_candle)

    return result
