"""
Backtest v2 — nine-stage empirical analysis of the v2 microstructure engine.

Implements the engagement plan in .agent/rules/bulk-analysis-engagement-plan.md
directly against the live database, with BTC reference klines fetched from
Binance and cached to disk.

Endpoints:
    GET /api/backtest/v2/report          composite — runs all stages in one call
    GET /api/backtest/v2/static/config   current backend/config.py snapshot
    GET /api/backtest/v2/static/plan     engagement plan markdown
"""
from __future__ import annotations

import asyncio
import io
import json
import math
import os
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import requests
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend import config as cfg
from backend.database import AsyncSessionLocal
from backend.enums import (
    BrainMode,
    Direction,
    ExchangeMode,
    ScoringOutcome,
    SignalTier,
    TradeStatus,
)
from backend.models import AppSignal, ScoringSnapshot, UserTrade

router = APIRouter()

# ─── Constants ────────────────────────────────────────────────────────
KLINE_CACHE_DIR = Path("/tmp/pyprophet_klines")
KLINE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"

SCORE_BUCKETS = [(45, 50), (50, 55), (55, 60), (60, 65), (65, 70), (70, 75), (75, 101)]
TIER_TIME_LIMIT_S = {
    "SCALP": cfg.SCALP_TIME_LIMIT_S,
    "STRONG": cfg.STRONG_TIME_LIMIT_S,
    "EXTENDED": cfg.EXTENDED_TIME_LIMIT_S,
}
TIER_TP_RANGE = {
    "SCALP": (cfg.TP_MULT_SCALP_MIN, cfg.TP_MULT_SCALP_MAX),
    "STRONG": (cfg.TP_MULT_STRONG_MIN, cfg.TP_MULT_STRONG_MAX),
    "EXTENDED": (cfg.TP_MULT_EXTENDED_MIN, cfg.TP_MULT_EXTENDED_MAX),
}
COMPONENT_NAMES = [
    ("ob_pressure", cfg.WEIGHT_OB_PRESSURE),
    ("ob_delta_flow", cfg.WEIGHT_OB_DELTA_FLOW),
    ("tick_aggression", cfg.WEIGHT_TICK_AGGRESSION),
    ("trade_size_skew", cfg.WEIGHT_TRADE_SIZE_SKEW),
    ("spoof", -cfg.WEIGHT_SPOOF_PENALTY),
    ("liquidation", cfg.WEIGHT_LIQUIDATION),
    ("sweep", cfg.WEIGHT_SWEEP_BONUS),
]
SIGNAL_OUTCOMES = {
    ScoringOutcome.to_int("SIGNAL_STRONG"),
    ScoringOutcome.to_int("SIGNAL_SCALP"),
    ScoringOutcome.to_int("SIGNAL_EXTENDED"),
}


# ─── Utility ──────────────────────────────────────────────────────────
def _scrub(val: Any) -> Any:
    """JSON-safe scalar — strip NaN/Inf/numpy types."""
    if val is None:
        return None
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return None
        return float(val)
    if isinstance(val, (pd.Timestamp, datetime)):
        return val.isoformat()
    if hasattr(val, "item"):
        try:
            return _scrub(val.item())
        except (ValueError, AttributeError):
            return val
    return val


def _scrub_dict(d: dict) -> dict:
    return {k: _scrub(v) for k, v in d.items()}


def _round(val: Any, digits: int = 2) -> Any:
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return None
    try:
        return round(float(val), digits)
    except (TypeError, ValueError):
        return None


def _parse_window(from_ts: Optional[str], to_ts: Optional[str]) -> tuple[datetime, datetime]:
    """Parse from/to ISO strings, defaulting to last 7 days."""
    end = datetime.fromisoformat(to_ts) if to_ts else datetime.utcnow()
    start = (
        datetime.fromisoformat(from_ts)
        if from_ts
        else end - timedelta(days=7)
    )
    return start, end


# ─── Kline fetcher with disk cache ────────────────────────────────────
def _kline_cache_path(symbol: str, start_ms: int, end_ms: int) -> Path:
    return KLINE_CACHE_DIR / f"{symbol}_{start_ms}_{end_ms}.parquet"


def _fetch_kline_chunk(symbol: str, start_ms: int, end_ms: int, limit: int = 1000) -> list[list]:
    """Single Binance REST call. Synchronous — wrap in to_thread."""
    resp = requests.get(
        BINANCE_KLINES_URL,
        params={
            "symbol": symbol,
            "interval": "1m",
            "startTime": start_ms,
            "endTime": end_ms,
            "limit": limit,
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


async def _fetch_klines(symbol: str, start: datetime, end: datetime) -> pd.DataFrame:
    """
    Fetch 1m klines for [start, end] from Binance, cached as parquet on disk
    keyed by (start_ms, end_ms). Falls back to empty DataFrame on failure.
    """
    start_ms = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    cache_file = _kline_cache_path(symbol, start_ms, end_ms)

    if cache_file.exists():
        try:
            return pd.read_parquet(cache_file)
        except Exception:
            cache_file.unlink(missing_ok=True)

    # Chunk the range into 1000-candle requests
    chunk_size_ms = 1000 * 60 * 1000  # 1000 minutes
    chunks: list[tuple[int, int]] = []
    cursor = start_ms
    while cursor < end_ms:
        chunks.append((cursor, min(cursor + chunk_size_ms, end_ms)))
        cursor += chunk_size_ms

    try:
        results = await asyncio.gather(*(
            asyncio.to_thread(_fetch_kline_chunk, symbol, s, e) for s, e in chunks
        ))
    except Exception:
        return pd.DataFrame(columns=["t", "o", "h", "l", "c", "v"])

    flat: list[list] = []
    for chunk in results:
        flat.extend(chunk)
    if not flat:
        return pd.DataFrame(columns=["t", "o", "h", "l", "c", "v"])

    df = pd.DataFrame(flat, columns=[
        "t", "o", "h", "l", "c", "v",
        "_close_t", "_qv", "_n", "_tbv", "_tqv", "_ig"
    ])
    df = df[["t", "o", "h", "l", "c", "v"]]
    for col in ["o", "h", "l", "c", "v"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["t"] = pd.to_datetime(df["t"], unit="ms", utc=True)
    df = df.drop_duplicates(subset=["t"]).sort_values("t").reset_index(drop=True)

    try:
        df.to_parquet(cache_file)
    except Exception:
        pass

    return df


# ─── Dataset loader ───────────────────────────────────────────────────
async def _load_dataset(
    session: AsyncSession,
    start: datetime,
    end: datetime,
    brain: int,
    exchange: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Returns (trades_df, snapshots_df).

    trades_df: trade row joined with its signal — one row per trade.
    snapshots_df: all scoring snapshots in window (signal_id may be NULL).
    """
    # Trades + signals (LEFT JOIN — trades without signals are kept with NaN cols)
    t_q = (
        select(UserTrade, AppSignal)
        .join(AppSignal, UserTrade.signal_id == AppSignal.id, isouter=True)
        .where(
            UserTrade.brain_mode == brain,
            UserTrade.exchange_mode == exchange,
            UserTrade.opened_at.is_not(None),
            UserTrade.opened_at >= start,
            UserTrade.opened_at <= end,
        )
        .order_by(UserTrade.opened_at)
    )
    t_rows = (await session.execute(t_q)).all()

    trade_records = []
    for trade, signal in t_rows:
        trade_records.append({
            "trade_id": trade.id,
            "signal_id": trade.signal_id,
            "pair": signal.pair if signal else None,
            "direction": Direction.get_str(signal.direction) if signal else None,
            "signal_tier": SignalTier.get_str(signal.signal_tier) if signal else None,
            "score": signal.probability_score if signal else None,
            "opened_at": trade.opened_at,
            "closed_at": trade.closed_at,
            "duration_s": (
                (trade.closed_at - trade.opened_at).total_seconds()
                if trade.opened_at and trade.closed_at else None
            ),
            "status": TradeStatus.get_str(trade.status),
            "invalidation_reason": trade.invalidation_reason,
            "actual_entry_price": trade.actual_entry_price,
            "actual_tp": trade.actual_tp,
            "actual_sl": trade.actual_sl,
            "close_price": trade.close_price,
            "amount_usdt": trade.amount_usdt,
            "realized_pnl": trade.realized_pnl,
            "realized_pnl_usdt": trade.realized_pnl_usdt,
            "fee_usdt": trade.fee_usdt,
            "exit_strategy": trade.exit_strategy,
            "brain_mode": BrainMode.get_str(trade.brain_mode),
            "exchange_mode": ExchangeMode.get_str(trade.exchange_mode),
        })
    trades_df = pd.DataFrame(trade_records)

    # All snapshots in window (we'll filter signal-only when needed)
    s_q = (
        select(ScoringSnapshot)
        .where(
            ScoringSnapshot.timestamp >= start,
            ScoringSnapshot.timestamp <= end,
        )
        .order_by(ScoringSnapshot.timestamp)
    )
    s_rows = (await session.execute(s_q)).scalars().all()

    snap_records = []
    for s in s_rows:
        snap_records.append({
            "id": s.id,
            "timestamp": s.timestamp,
            "pair": s.pair,
            "current_price": s.current_price,
            "outcome": ScoringOutcome.get_str(s.outcome),
            "outcome_int": s.outcome,
            "direction": Direction.get_str(s.direction),
            "tier": SignalTier.get_str(s.tier),
            "signal_id": s.signal_id,
            # Layer 0
            "gate_price_action_range_pct": s.gate_price_action_range_pct,
            "gate_volatility_ratio": s.gate_volatility_ratio,
            "gate_spread_pct": s.gate_spread_pct,
            "gate_data_freshness_ok": s.gate_data_freshness_ok,
            "gate_cooldown_remaining_s": s.gate_cooldown_remaining_s,
            # Layer 1
            "htf_trend": s.htf_trend,
            "htf_strength": s.htf_strength,
            "volatility_regime": s.volatility_regime,
            "session": s.session,
            "in_kill_zone": s.in_kill_zone,
            "ls_ratio": s.ls_ratio,
            "ls_extreme": s.ls_extreme,
            "near_24h_high": s.near_24h_high,
            "near_24h_low": s.near_24h_low,
            "bias_modifier_long": s.bias_modifier_long,
            "bias_modifier_short": s.bias_modifier_short,
            # Layer 2 dual-direction
            "score_ob_pressure_long": s.score_ob_pressure_long,
            "score_ob_pressure_short": s.score_ob_pressure_short,
            "score_ob_delta_flow_long": s.score_ob_delta_flow_long,
            "score_ob_delta_flow_short": s.score_ob_delta_flow_short,
            "score_tick_aggression_long": s.score_tick_aggression_long,
            "score_tick_aggression_short": s.score_tick_aggression_short,
            "score_trade_size_skew_long": s.score_trade_size_skew_long,
            "score_trade_size_skew_short": s.score_trade_size_skew_short,
            "score_spoof_long": s.score_spoof_long,
            "score_spoof_short": s.score_spoof_short,
            "score_liquidation_long": s.score_liquidation_long,
            "score_liquidation_short": s.score_liquidation_short,
            "score_sweep_long": s.score_sweep_long,
            "score_sweep_short": s.score_sweep_short,
            # Aggregates
            "long_raw_total": s.long_raw_total,
            "short_raw_total": s.short_raw_total,
            "long_normalized": s.long_normalized,
            "short_normalized": s.short_normalized,
            "raw_total": s.raw_total,
            "normalized_score": s.normalized_score,
        })
    snapshots_df = pd.DataFrame(snap_records)

    return trades_df, snapshots_df


# ─── Stage 1 — Sanity ─────────────────────────────────────────────────
def stage1_sanity(trades_df: pd.DataFrame, snaps_df: pd.DataFrame, start: datetime, end: datetime) -> dict:
    n = len(trades_df)
    if n == 0:
        return {
            "total_trades": 0,
            "window_days": (end - start).total_seconds() / 86400,
            "verdict": "NO_DATA",
            "blocked_stages": list(range(2, 10)),
            "message": "No trades in window — all subsequent stages skipped.",
        }

    by_status = trades_df["status"].value_counts(dropna=False).to_dict()
    by_tier = trades_df["signal_tier"].value_counts(dropna=False).to_dict()
    by_direction = trades_df["direction"].value_counts(dropna=False).to_dict()

    days = (trades_df["opened_at"].max() - trades_df["opened_at"].min()).total_seconds() / 86400 if n > 1 else 0
    trades_per_hour = n / max(days * 24, 1)

    if n < 50:
        verdict = "VERY_SPARSE"
        blocked = [3, 6, 8, 8.5]
    elif n < 100:
        verdict = "SPARSE"
        blocked = [6, 8.5]
    elif n < 200:
        verdict = "MODEST"
        blocked = []
    elif n < 500:
        verdict = "GOOD"
        blocked = []
    else:
        verdict = "EXCELLENT"
        blocked = []

    return _scrub_dict({
        "total_trades": n,
        "total_snapshots": len(snaps_df),
        "snapshots_with_signal": int(snaps_df["signal_id"].notna().sum()) if len(snaps_df) else 0,
        "window_start": start,
        "window_end": end,
        "window_days": _round((end - start).total_seconds() / 86400, 1),
        "calendar_days_covered": _round(days, 1),
        "trades_per_active_hour": _round(trades_per_hour, 2),
        "by_status": {str(k): int(v) for k, v in by_status.items()},
        "by_tier": {str(k): int(v) for k, v in by_tier.items()},
        "by_direction": {str(k): int(v) for k, v in by_direction.items()},
        "data_quality_flags": _data_quality_flags(trades_df),
        "verdict": verdict,
        "blocked_stages": blocked,
    })


def _data_quality_flags(trades_df: pd.DataFrame) -> list[str]:
    flags: list[str] = []
    if trades_df["trade_id"].duplicated().any():
        flags.append("duplicate_trade_ids")
    missing_signal = int(trades_df["signal_id"].isna().sum())
    if missing_signal > 0:
        flags.append(f"trades_without_signal: {missing_signal}")
    closed_no_pnl = int(((trades_df["status"].isin(["CLOSED_TP", "CLOSED_SL", "CLOSED_TRAIL"])) & (trades_df["realized_pnl_usdt"].isna())).sum())
    if closed_no_pnl > 0:
        flags.append(f"closed_without_pnl: {closed_no_pnl}")
    return flags


# ─── Stage 2 — P&L & Win Rate ─────────────────────────────────────────
def stage2_pnl(trades_df: pd.DataFrame) -> dict:
    if trades_df.empty:
        return {"empty": True}

    closed = trades_df[trades_df["status"].isin(["CLOSED_TP", "CLOSED_SL", "CLOSED_TRAIL", "INVALIDATED"])].copy()
    n_closed = len(closed)
    tp = int((closed["status"].isin(["CLOSED_TP", "CLOSED_TRAIL"])).sum())
    sl = int((closed["status"] == "CLOSED_SL").sum())
    inv = int((closed["status"] == "INVALIDATED").sum())
    win_rate = tp / max(tp + sl, 1) * 100

    pnl_total = float(closed["realized_pnl_usdt"].sum() or 0)
    avg_win = float(closed.loc[closed["realized_pnl_usdt"] > 0, "realized_pnl_usdt"].mean() or 0)
    avg_loss = float(closed.loc[closed["realized_pnl_usdt"] < 0, "realized_pnl_usdt"].mean() or 0)

    by_tier: dict[str, dict] = {}
    for tier, group in closed.groupby("signal_tier", dropna=False):
        if pd.isna(tier):
            continue
        g_tp = int(group["status"].isin(["CLOSED_TP", "CLOSED_TRAIL"]).sum())
        g_sl = int((group["status"] == "CLOSED_SL").sum())
        by_tier[str(tier)] = {
            "n": len(group),
            "tp": g_tp,
            "sl": g_sl,
            "win_rate_pct": _round(g_tp / max(g_tp + g_sl, 1) * 100, 1),
            "avg_pnl_usdt": _round(group["realized_pnl_usdt"].mean(), 4),
            "avg_duration_s": _round(group["duration_s"].mean(), 1),
        }

    by_direction: dict[str, dict] = {}
    for direction, group in closed.groupby("direction", dropna=False):
        if pd.isna(direction):
            continue
        g_tp = int(group["status"].isin(["CLOSED_TP", "CLOSED_TRAIL"]).sum())
        g_sl = int((group["status"] == "CLOSED_SL").sum())
        by_direction[str(direction)] = {
            "n": len(group),
            "tp": g_tp,
            "sl": g_sl,
            "win_rate_pct": _round(g_tp / max(g_tp + g_sl, 1) * 100, 1),
            "avg_pnl_usdt": _round(group["realized_pnl_usdt"].mean(), 4),
        }

    by_score_bucket = []
    for lo, hi in SCORE_BUCKETS:
        bucket = closed[(closed["score"] >= lo) & (closed["score"] < hi)]
        b_tp = int(bucket["status"].isin(["CLOSED_TP", "CLOSED_TRAIL"]).sum())
        b_sl = int((bucket["status"] == "CLOSED_SL").sum())
        by_score_bucket.append(_scrub_dict({
            "bucket": f"{lo}-{hi if hi < 101 else '+'}",
            "n": len(bucket),
            "tp": b_tp,
            "sl": b_sl,
            "win_rate_pct": _round(b_tp / max(b_tp + b_sl, 1) * 100, 1) if (b_tp + b_sl) > 0 else None,
            "avg_pnl_usdt": _round(bucket["realized_pnl_usdt"].mean(), 4),
        }))

    largest_win = closed.loc[closed["realized_pnl_usdt"].idxmax()] if (closed["realized_pnl_usdt"] > 0).any() else None
    largest_loss = closed.loc[closed["realized_pnl_usdt"].idxmin()] if (closed["realized_pnl_usdt"] < 0).any() else None

    sum_wins = float(closed.loc[closed["realized_pnl_usdt"] > 0, "realized_pnl_usdt"].sum())
    sum_losses = abs(float(closed.loc[closed["realized_pnl_usdt"] < 0, "realized_pnl_usdt"].sum()))
    profit_factor = sum_wins / sum_losses if sum_losses > 0 else (None if sum_wins == 0 else float("inf"))

    return _scrub_dict({
        "n_closed": n_closed,
        "tp": tp,
        "sl": sl,
        "invalidated": inv,
        "win_rate_pct": _round(win_rate, 1),
        "total_pnl_usdt": _round(pnl_total, 4),
        "avg_win_usdt": _round(avg_win, 4),
        "avg_loss_usdt": _round(avg_loss, 4),
        "profit_factor": _round(profit_factor, 2) if isinstance(profit_factor, float) and profit_factor != float("inf") else profit_factor,
        "by_tier": by_tier,
        "by_direction": by_direction,
        "by_score_bucket": by_score_bucket,
        "largest_win_usdt": _round(largest_win["realized_pnl_usdt"], 4) if largest_win is not None else None,
        "largest_loss_usdt": _round(largest_loss["realized_pnl_usdt"], 4) if largest_loss is not None else None,
        "verdict": _pnl_verdict(win_rate, pnl_total, n_closed),
    })


def _pnl_verdict(win_rate: float, total_pnl: float, n: int) -> str:
    if n == 0:
        return "NO_DATA"
    if total_pnl > 0 and win_rate > 50:
        return "PROFITABLE"
    if total_pnl > 0:
        return "BREAKEVEN_POSITIVE"
    if abs(total_pnl) < 0.5:
        return "BREAKEVEN_NEGATIVE"
    return "NEGATIVE"


# ─── Stage 3 — Component Delta ────────────────────────────────────────
def stage3_component_delta(trades_df: pd.DataFrame, snaps_df: pd.DataFrame) -> dict:
    """Per-component edge analysis using dual-direction snapshot scores."""
    if trades_df.empty or snaps_df.empty:
        return {"empty": True}

    # Join trades with their signal-time snapshot via signal_id
    sig_snaps = snaps_df[snaps_df["signal_id"].notna()].copy()
    if sig_snaps.empty:
        return {"empty": True, "reason": "no signal-linked snapshots"}

    sig_snaps["signal_id"] = sig_snaps["signal_id"].astype("Int64")
    trades_df = trades_df.copy()
    trades_df["signal_id"] = trades_df["signal_id"].astype("Int64")

    merged = trades_df.merge(
        sig_snaps,
        on="signal_id",
        how="inner",
        suffixes=("", "_snap"),
    )

    closed = merged[merged["status"].isin(["CLOSED_TP", "CLOSED_SL", "CLOSED_TRAIL"])].copy()
    if closed.empty:
        return {"empty": True, "reason": "no closed trades joined to snapshots"}

    closed["is_tp"] = closed["status"].isin(["CLOSED_TP", "CLOSED_TRAIL"])

    # Pick chosen-direction component scores
    def chosen(row, base):
        d = (row["direction_snap"] if "direction_snap" in row else row["direction"]) or row["direction"]
        suffix = "_long" if d == "LONG" else "_short"
        return row.get(f"score_{base}{suffix}")

    def opposite(row, base):
        d = (row["direction_snap"] if "direction_snap" in row else row["direction"]) or row["direction"]
        suffix = "_short" if d == "LONG" else "_long"
        return row.get(f"score_{base}{suffix}")

    components = []
    for name, max_pts in COMPONENT_NAMES:
        closed[f"_{name}_chosen"] = closed.apply(lambda r: chosen(r, name), axis=1)
        tp_avg = float(closed.loc[closed["is_tp"], f"_{name}_chosen"].mean() or 0)
        sl_avg = float(closed.loc[~closed["is_tp"], f"_{name}_chosen"].mean() or 0)
        delta = tp_avg - sl_avg
        rel = delta / abs(max_pts) if max_pts else 0
        verdict = _component_verdict(name, delta, rel)
        components.append(_scrub_dict({
            "component": name,
            "max_pts": max_pts,
            "tp_avg": _round(tp_avg, 2),
            "sl_avg": _round(sl_avg, 2),
            "delta": _round(delta, 2),
            "delta_pct_of_max": _round(rel * 100, 1),
            "verdict": verdict,
        }))

    # Opposite-side asymmetry: when LONG won, what was SHORT scoring?
    closed["chosen_norm"] = closed.apply(
        lambda r: r["long_normalized"] if r["direction"] == "LONG" else r["short_normalized"],
        axis=1,
    )
    closed["opp_norm"] = closed.apply(
        lambda r: r["short_normalized"] if r["direction"] == "LONG" else r["long_normalized"],
        axis=1,
    )
    closed["direction_margin"] = closed["chosen_norm"] - closed["opp_norm"]

    asymmetry = {
        "tp": _scrub_dict({
            "n": int(closed["is_tp"].sum()),
            "avg_chosen_norm": _round(closed.loc[closed["is_tp"], "chosen_norm"].mean(), 1),
            "avg_opposite_norm": _round(closed.loc[closed["is_tp"], "opp_norm"].mean(), 1),
            "avg_direction_margin": _round(closed.loc[closed["is_tp"], "direction_margin"].mean(), 1),
        }),
        "sl": _scrub_dict({
            "n": int((~closed["is_tp"]).sum()),
            "avg_chosen_norm": _round(closed.loc[~closed["is_tp"], "chosen_norm"].mean(), 1),
            "avg_opposite_norm": _round(closed.loc[~closed["is_tp"], "opp_norm"].mean(), 1),
            "avg_direction_margin": _round(closed.loc[~closed["is_tp"], "direction_margin"].mean(), 1),
        }),
    }

    # Direction margin buckets
    margin_buckets = []
    for lo, hi in [(0, 8), (8, 12), (12, 18), (18, 25), (25, 1000)]:
        bucket = closed[(closed["direction_margin"] >= lo) & (closed["direction_margin"] < hi)]
        if len(bucket) == 0:
            continue
        b_tp = int(bucket["is_tp"].sum())
        margin_buckets.append(_scrub_dict({
            "band": f"{lo}-{hi if hi < 1000 else '+'}",
            "n": len(bucket),
            "tp_rate_pct": _round(b_tp / len(bucket) * 100, 1),
            "avg_pnl_usdt": _round(bucket["realized_pnl_usdt"].mean(), 4),
        }))

    margin_verdict = _margin_verdict(margin_buckets)

    # Spoof penalty validation
    closed["spoof_chosen"] = closed.apply(lambda r: chosen(r, "spoof"), axis=1)
    spoof_active = closed[closed["spoof_chosen"].fillna(0) < 0]
    spoof_clean = closed[closed["spoof_chosen"].fillna(0) >= 0]
    spoof_validation = _scrub_dict({
        "with_penalty_n": len(spoof_active),
        "with_penalty_tp_rate_pct": _round(spoof_active["is_tp"].mean() * 100, 1) if len(spoof_active) else None,
        "without_penalty_n": len(spoof_clean),
        "without_penalty_tp_rate_pct": _round(spoof_clean["is_tp"].mean() * 100, 1) if len(spoof_clean) else None,
        "verdict": _spoof_verdict(spoof_active, spoof_clean),
    })

    return _scrub_dict({
        "components": components,
        "opposite_side_asymmetry": asymmetry,
        "direction_margin_buckets": margin_buckets,
        "direction_margin_verdict": margin_verdict,
        "spoof_validation": spoof_validation,
    })


def _component_verdict(name: str, delta: float, rel: float) -> str:
    if abs(rel) < 0.05:
        return "neutral — no edge"
    if name == "spoof":
        # spoof penalty is negative; LARGER negative on losers = working
        if delta < -0.3:
            return "detector working — bigger penalty on losers"
        if delta > 0.3:
            return "MISLEADING — penalty correlates with winners"
        return "neutral"
    if delta > 0:
        if rel > 0.20:
            return "strong positive — predictive"
        return "positive"
    if rel < -0.20:
        return "MISLEADING — high score on losers"
    return "weak negative"


def _margin_verdict(buckets: list[dict]) -> str:
    if len(buckets) < 2:
        return "insufficient buckets"
    rates = [(b["band"], b.get("tp_rate_pct") or 0) for b in buckets]
    if rates[0][1] < 50 and rates[-1][1] > rates[0][1] + 15:
        return f"MIN_DIRECTION_MARGIN may be too low — {rates[0][0]} band wins {rates[0][1]}%, top band wins {rates[-1][1]}%"
    return "margin filter appears correctly calibrated"


def _spoof_verdict(active: pd.DataFrame, clean: pd.DataFrame) -> str:
    if len(active) < 10:
        return "insufficient spoof-penalty samples"
    a = active["is_tp"].mean()
    c = clean["is_tp"].mean() if len(clean) else 0
    if a < c - 0.10:
        return "spoof detector validated — penalised trades win less"
    if a > c + 0.05:
        return "spoof detector firing on noise — penalised trades win more"
    return "spoof penalty has weak/neutral effect"


# ─── Stage 4 — Score Buckets ──────────────────────────────────────────
def stage4_score_buckets(trades_df: pd.DataFrame) -> dict:
    if trades_df.empty:
        return {"empty": True}

    closed = trades_df[trades_df["status"].isin(["CLOSED_TP", "CLOSED_SL", "CLOSED_TRAIL"])].copy()
    if closed.empty:
        return {"empty": True}

    rows = []
    for lo, hi in SCORE_BUCKETS:
        b = closed[(closed["score"] >= lo) & (closed["score"] < hi)]
        n = len(b)
        if n == 0:
            rows.append(_scrub_dict({"bucket": f"{lo}-{hi if hi < 101 else '+'}", "n": 0}))
            continue
        tp = int(b["status"].isin(["CLOSED_TP", "CLOSED_TRAIL"]).sum())
        rows.append(_scrub_dict({
            "bucket": f"{lo}-{hi if hi < 101 else '+'}",
            "n": n,
            "tp_rate_pct": _round(tp / n * 100, 1),
            "avg_pnl_usdt": _round(b["realized_pnl_usdt"].mean(), 4),
            "verdict": _bucket_verdict(tp / n, b["realized_pnl_usdt"].mean()),
        }))

    return {
        "buckets": rows,
        "threshold_recommendation": _threshold_recommendation(rows),
    }


def _bucket_verdict(tp_rate: float, avg_pnl: float) -> str:
    if pd.isna(avg_pnl):
        return "no data"
    if avg_pnl < -0.05:
        return "unprofitable"
    if avg_pnl < 0.05:
        return "break-even"
    if tp_rate > 0.65:
        return "very strong"
    if tp_rate > 0.55:
        return "strong"
    return "marginal"


def _threshold_recommendation(rows: list[dict]) -> str:
    profitable = [r for r in rows if r.get("avg_pnl_usdt") and r["avg_pnl_usdt"] > 0]
    if not profitable:
        return "no consistently profitable bucket — review entire scoring system"
    lowest = min(profitable, key=lambda r: int(r["bucket"].split("-")[0]))
    return f"profitability begins at score bucket {lowest['bucket']} — confirm tier thresholds align"


# ─── Stage 5 — Tier Validation ────────────────────────────────────────
def stage5_tier(trades_df: pd.DataFrame) -> dict:
    if trades_df.empty:
        return {"empty": True}

    closed = trades_df[trades_df["status"].isin(["CLOSED_TP", "CLOSED_SL", "CLOSED_TRAIL"])].copy()
    if closed.empty:
        return {"empty": True}

    tiers = []
    for tier in ["SCALP", "STRONG", "EXTENDED"]:
        g = closed[closed["signal_tier"] == tier]
        if g.empty:
            tiers.append({"tier": tier, "n": 0})
            continue
        tp = int(g["status"].isin(["CLOSED_TP", "CLOSED_TRAIL"]).sum())
        sl = int((g["status"] == "CLOSED_SL").sum())
        tp_dist_pct = ((g["actual_tp"] - g["actual_entry_price"]).abs() / g["actual_entry_price"]) * 100
        sl_dist_pct = ((g["actual_sl"] - g["actual_entry_price"]).abs() / g["actual_entry_price"]) * 100
        tiers.append(_scrub_dict({
            "tier": tier,
            "n": len(g),
            "tp": tp,
            "sl": sl,
            "win_rate_pct": _round(tp / max(tp + sl, 1) * 100, 1),
            "avg_pnl_usdt": _round(g["realized_pnl_usdt"].mean(), 4),
            "avg_duration_s": _round(g["duration_s"].mean(), 1),
            "expected_time_limit_s": TIER_TIME_LIMIT_S[tier],
            "avg_tp_distance_pct": _round(tp_dist_pct.mean(), 4),
            "avg_sl_distance_pct": _round(sl_dist_pct.mean(), 4),
        }))

    return {
        "tiers": tiers,
        "hierarchy_verdict": _tier_hierarchy_verdict(tiers),
    }


def _tier_hierarchy_verdict(tiers: list[dict]) -> str:
    rates: dict[str, Optional[float]] = {t["tier"]: t.get("win_rate_pct") for t in tiers}
    s, st, e = rates.get("SCALP"), rates.get("STRONG"), rates.get("EXTENDED")
    if None in (s, st, e):
        return "insufficient data across all tiers"
    if e >= st >= s:
        return "tier hierarchy validated — win rate increases with tier strength"
    if e < s:
        return "INVERTED — EXTENDED underperforms SCALP, tier system may be miscalibrated"
    return "partial hierarchy — re-evaluate tier thresholds"


# ─── Stage 6 — Regime & Bias Modifier ─────────────────────────────────
def stage6_regime(trades_df: pd.DataFrame, snaps_df: pd.DataFrame, klines: pd.DataFrame) -> dict:
    if trades_df.empty or snaps_df.empty:
        return {"empty": True}

    sig_snaps = snaps_df[snaps_df["signal_id"].notna()].copy()
    if sig_snaps.empty:
        return {"empty": True, "reason": "no signal-linked snapshots"}

    sig_snaps["signal_id"] = sig_snaps["signal_id"].astype("Int64")
    trades_df = trades_df.copy()
    trades_df["signal_id"] = trades_df["signal_id"].astype("Int64")
    merged = trades_df.merge(sig_snaps, on="signal_id", how="inner", suffixes=("", "_snap"))
    closed = merged[merged["status"].isin(["CLOSED_TP", "CLOSED_SL", "CLOSED_TRAIL"])].copy()
    if closed.empty:
        return {"empty": True}

    closed["is_tp"] = closed["status"].isin(["CLOSED_TP", "CLOSED_TRAIL"])

    # 6A: HTF trend × volatility regime heatmap
    heatmap = {}
    for direction in ["LONG", "SHORT"]:
        d_rows = closed[closed["direction"] == direction]
        cells = {}
        for vol in ["LOW", "MEDIUM", "HIGH"]:
            for trend in ["UP", "NEUTRAL", "DOWN"]:
                cell = d_rows[(d_rows["volatility_regime"] == vol) & (d_rows["htf_trend"] == trend)]
                if len(cell) == 0:
                    continue
                cells[f"{trend}_{vol}"] = _scrub_dict({
                    "n": len(cell),
                    "tp_rate_pct": _round(cell["is_tp"].mean() * 100, 1),
                    "avg_pnl_usdt": _round(cell["realized_pnl_usdt"].mean(), 4),
                    "preliminary": len(cell) < 10,
                })
        heatmap[direction] = cells

    # 6B: bias modifier empirical validation
    bias_validation = []
    bias_validation.append(_bias_check(closed, "LONG", "htf_trend", "UP", cfg.BIAS_MODIFIER_MAX, "HTF=UP for LONG"))
    bias_validation.append(_bias_check(closed, "LONG", "htf_trend", "DOWN", cfg.BIAS_MODIFIER_MIN, "HTF=DOWN for LONG"))
    bias_validation.append(_bias_check(closed, "SHORT", "htf_trend", "DOWN", cfg.BIAS_MODIFIER_MAX, "HTF=DOWN for SHORT"))
    bias_validation.append(_bias_check(closed, "SHORT", "near_24h_high", True, 1.10, "NEAR_24H_HIGH for SHORT"))
    bias_validation.append(_bias_check(closed, "LONG", "near_24h_low", True, 1.10, "NEAR_24H_LOW for LONG"))

    # 6C: session × kill zone
    sessions: dict[str, dict] = {}
    for sess, group in closed.groupby("session", dropna=False):
        if pd.isna(sess):
            continue
        sessions[str(sess)] = _scrub_dict({
            "n": len(group),
            "tp_rate_pct": _round(group["is_tp"].mean() * 100, 1),
            "avg_pnl_usdt": _round(group["realized_pnl_usdt"].mean(), 4),
        })
    kill_zone_in = closed[closed["in_kill_zone"] == True]
    kill_zone_out = closed[closed["in_kill_zone"] == False]
    kill_zone = _scrub_dict({
        "in_kz_n": len(kill_zone_in),
        "in_kz_tp_pct": _round(kill_zone_in["is_tp"].mean() * 100, 1) if len(kill_zone_in) else None,
        "out_kz_n": len(kill_zone_out),
        "out_kz_tp_pct": _round(kill_zone_out["is_tp"].mean() * 100, 1) if len(kill_zone_out) else None,
    })

    # 6D: L/S extreme & macro proximity
    ls_extreme: dict[str, dict] = {}
    for label, group in closed.groupby("ls_extreme", dropna=False):
        if pd.isna(label):
            continue
        ls_extreme[str(label)] = _scrub_dict({
            "n": len(group),
            "tp_rate_pct": _round(group["is_tp"].mean() * 100, 1),
        })

    # 6E: BTC actual trend cross-check (using klines)
    htf_xcheck = _htf_crosscheck(closed, klines)

    return _scrub_dict({
        "heatmap": heatmap,
        "bias_validation": bias_validation,
        "sessions": sessions,
        "kill_zone": kill_zone,
        "ls_extreme": ls_extreme,
        "htf_crosscheck": htf_xcheck,
    })


def _bias_check(closed: pd.DataFrame, direction: str, col: str, val: Any, hardcoded: float, label: str) -> dict:
    rows = closed[closed["direction"] == direction]
    if rows.empty:
        return _scrub_dict({"label": label, "n": 0, "verdict": "no data"})
    matched = rows[rows[col] == val]
    other = rows[rows[col] != val]
    if len(matched) < 5 or len(other) < 5:
        return _scrub_dict({"label": label, "n_matched": len(matched), "n_other": len(other), "verdict": "insufficient samples"})
    tp_match = matched["is_tp"].mean()
    tp_other = other["is_tp"].mean()
    if tp_other == 0:
        return _scrub_dict({"label": label, "verdict": "denominator zero"})
    empirical = tp_match / tp_other
    diff = empirical - hardcoded
    if abs(diff) < 0.10:
        verdict = "hardcoded value matches data"
    elif diff > 0:
        verdict = f"hardcoded too conservative (empirical {empirical:.2f} > {hardcoded:.2f})"
    else:
        verdict = f"hardcoded too generous (empirical {empirical:.2f} < {hardcoded:.2f})"
    return _scrub_dict({
        "label": label,
        "hardcoded": hardcoded,
        "empirical": _round(empirical, 2),
        "n_matched": len(matched),
        "n_other": len(other),
        "verdict": verdict,
    })


def _htf_crosscheck(closed: pd.DataFrame, klines: pd.DataFrame) -> dict:
    if klines.empty or closed.empty:
        return {"available": False}
    k = klines.copy()
    k["t"] = pd.to_datetime(k["t"], utc=True)
    k = k.set_index("t").sort_index()
    k15 = k["c"].resample("15min").last().dropna()
    if len(k15) < cfg.HTF_EMA_15M_SLOW:
        return {"available": False}
    k15_fast = k15.ewm(span=cfg.HTF_EMA_15M_FAST, adjust=False).mean()
    k15_slow = k15.ewm(span=cfg.HTF_EMA_15M_SLOW, adjust=False).mean()
    diff = (k15_fast - k15_slow).rename("htf_diff")

    samples = closed[["opened_at", "htf_trend"]].dropna().copy()
    if samples.empty:
        return {"available": False}
    samples["opened_at"] = pd.to_datetime(samples["opened_at"], utc=True)
    samples = samples.sort_values("opened_at")
    diff_df = diff.reset_index().rename(columns={"t": "ts"})
    aligned = pd.merge_asof(
        samples.rename(columns={"opened_at": "ts"}).sort_values("ts"),
        diff_df,
        on="ts",
        direction="backward",
    )
    aligned["computed"] = aligned["htf_diff"].apply(lambda v: "UP" if v > 0 else ("DOWN" if v < 0 else "NEUTRAL"))
    aligned["agree"] = aligned["computed"] == aligned["htf_trend"]
    n = int(aligned["agree"].notna().sum())
    n_agree = int(aligned["agree"].sum())
    rate = n_agree / max(n, 1)
    return _scrub_dict({
        "available": True,
        "n_compared": n,
        "agreement_rate_pct": _round(rate * 100, 1),
        "verdict": "HTF detector matches actual price trend" if rate > 0.7 else "POSSIBLE BUG — HTF detector disagrees with actual price trend",
    })


# ─── Stage 7 — Time of Day ────────────────────────────────────────────
def stage7_time_of_day(trades_df: pd.DataFrame) -> dict:
    if trades_df.empty:
        return {"empty": True}
    closed = trades_df[trades_df["status"].isin(["CLOSED_TP", "CLOSED_SL", "CLOSED_TRAIL"])].copy()
    if closed.empty:
        return {"empty": True}
    closed["hour_utc"] = closed["opened_at"].dt.hour
    closed["dow"] = closed["opened_at"].dt.day_name()
    closed["is_tp"] = closed["status"].isin(["CLOSED_TP", "CLOSED_TRAIL"])

    by_hour = []
    for h in range(24):
        bucket = closed[closed["hour_utc"] == h]
        if bucket.empty:
            by_hour.append({"hour_utc": h, "n": 0})
            continue
        by_hour.append(_scrub_dict({
            "hour_utc": h,
            "n": len(bucket),
            "tp_rate_pct": _round(bucket["is_tp"].mean() * 100, 1),
            "avg_pnl_usdt": _round(bucket["realized_pnl_usdt"].mean(), 4),
        }))

    by_dow: dict[str, dict] = {}
    for d, g in closed.groupby("dow"):
        by_dow[d] = _scrub_dict({
            "n": len(g),
            "tp_rate_pct": _round(g["is_tp"].mean() * 100, 1),
        })

    blackout_hours = [h["hour_utc"] for h in by_hour if h.get("n", 0) >= 5 and h.get("avg_pnl_usdt", 0) < -0.10]

    return {
        "by_hour_utc": by_hour,
        "by_day_of_week": by_dow,
        "suggested_blackout_hours_utc": blackout_hours,
    }


# ─── Stage 8 — Suppression Analysis ───────────────────────────────────
def stage8_suppression(snaps_df: pd.DataFrame, klines: pd.DataFrame, max_walk: int = 2000) -> dict:
    """
    Layer 0 gate cost analysis. For each suppressed snapshot that would have
    qualified for a tier, walk forward through klines to determine TP/SL outcome.

    `max_walk` caps the number of expensive walks done per reason to keep the
    request fast — over the cap we sample randomly.
    """
    if snaps_df.empty:
        return {"empty": True}

    suppressed = snaps_df[~snaps_df["outcome_int"].isin(SIGNAL_OUTCOMES)].copy()
    if suppressed.empty:
        return {"empty": True}

    by_reason_count = suppressed["outcome"].value_counts(dropna=False).to_dict()

    if klines.empty:
        return {
            "by_reason": [
                {"reason": k, "total": int(v), "would_tp": None, "would_sl": None, "verdict": "klines unavailable"}
                for k, v in by_reason_count.items()
            ],
            "klines_unavailable": True,
        }

    k = klines.copy()
    k["t"] = pd.to_datetime(k["t"], utc=True)
    k = k.set_index("t").sort_index()

    rows: list[dict] = []
    for reason, count in by_reason_count.items():
        group = suppressed[suppressed["outcome"] == reason]
        if len(group) > max_walk:
            group = group.sample(max_walk, random_state=42)

        tp = sl = exp = 0
        pnl_foregone = 0.0

        for _, row in group.iterrows():
            outcome = _walk_outcome(row, k)
            if outcome is None:
                continue
            if outcome["hit_tp"]:
                tp += 1
                pnl_foregone += outcome["pnl_pct"]
            elif outcome["hit_sl"]:
                sl += 1
                pnl_foregone += outcome["pnl_pct"]
            else:
                exp += 1

        scaled = count / max(len(group), 1)
        rows.append(_scrub_dict({
            "reason": reason,
            "total": int(count),
            "sampled": len(group),
            "would_tp": tp,
            "would_sl": sl,
            "would_expire": exp,
            "tp_rate_pct": _round(tp / max(tp + sl + exp, 1) * 100, 1),
            "estimated_net_pnl_pct": _round(pnl_foregone * scaled, 2),
            "verdict": _suppression_verdict(tp, sl, pnl_foregone),
        }))

    rows.sort(key=lambda r: r["total"], reverse=True)
    return {"by_reason": rows}


def _walk_outcome(row: pd.Series, klines: pd.DataFrame) -> Optional[dict]:
    """For a suppressed snapshot, infer TP/SL hit by walking 1m klines for the assumed tier window."""
    direction = row.get("direction")
    price = row.get("current_price")
    if not direction or pd.isna(price):
        return None

    # Choose tier-equivalent window: use SCALP defaults for safety-time-limit sized walk
    tier = row.get("tier") or "SCALP"
    horizon_s = TIER_TIME_LIMIT_S.get(tier, cfg.SCALP_TIME_LIMIT_S)
    tp_mult_lo, tp_mult_hi = TIER_TP_RANGE.get(tier, TIER_TP_RANGE["SCALP"])

    # SL distance: 0.0008 (SCALP fallback) — uses ATR fraction in real bot but we don't have ATR here
    sl_dist_pct = 0.0008
    tp_dist_pct = sl_dist_pct * (tp_mult_lo + tp_mult_hi) / 2

    ts = pd.to_datetime(row["timestamp"], utc=True)
    end_ts = ts + pd.Timedelta(seconds=horizon_s)
    window = klines.loc[ts:end_ts]
    if window.empty:
        return None

    if direction == "LONG":
        tp_price = price * (1 + tp_dist_pct)
        sl_price = price * (1 - sl_dist_pct)
        hit_tp = (window["h"] >= tp_price).any()
        hit_sl = (window["l"] <= sl_price).any()
        # Whichever came first
        tp_idx = window.index[window["h"] >= tp_price].min() if hit_tp else None
        sl_idx = window.index[window["l"] <= sl_price].min() if hit_sl else None
    else:
        tp_price = price * (1 - tp_dist_pct)
        sl_price = price * (1 + sl_dist_pct)
        hit_tp = (window["l"] <= tp_price).any()
        hit_sl = (window["h"] >= sl_price).any()
        tp_idx = window.index[window["l"] <= tp_price].min() if hit_tp else None
        sl_idx = window.index[window["h"] >= sl_price].min() if hit_sl else None

    if hit_tp and hit_sl:
        if tp_idx <= sl_idx:
            return {"hit_tp": True, "hit_sl": False, "pnl_pct": tp_dist_pct * 100}
        return {"hit_tp": False, "hit_sl": True, "pnl_pct": -sl_dist_pct * 100}
    if hit_tp:
        return {"hit_tp": True, "hit_sl": False, "pnl_pct": tp_dist_pct * 100}
    if hit_sl:
        return {"hit_tp": False, "hit_sl": True, "pnl_pct": -sl_dist_pct * 100}
    return {"hit_tp": False, "hit_sl": False, "pnl_pct": 0}


def _suppression_verdict(tp: int, sl: int, pnl: float) -> str:
    if tp + sl < 5:
        return "insufficient samples"
    if pnl > 0.5:
        return f"GATE COSTING MONEY — net +{pnl:.2f}% foregone"
    if pnl < -0.3:
        return f"gate saving money — net {pnl:.2f}%"
    return "roughly neutral"


# ─── Stage 8.5 — Mid-Trade Inversion Validation ───────────────────────
def stage8_5_inversion(trades_df: pd.DataFrame, klines: pd.DataFrame) -> dict:
    if trades_df.empty:
        return {"empty": True}

    inv = trades_df[
        trades_df["invalidation_reason"].fillna("").str.contains("INVERSION|SPOOF|HTF_FLIP", regex=True)
    ].copy()
    if inv.empty:
        return {"empty": True, "reason": "no inversion-exit trades in window"}

    if klines.empty:
        return {"empty": True, "reason": "klines unavailable for counterfactual"}

    k = klines.copy()
    k["t"] = pd.to_datetime(k["t"], utc=True)
    k = k.set_index("t").sort_index()

    by_reason: dict[str, dict] = {}
    for reason, group in inv.groupby("invalidation_reason"):
        cf_pnls = []
        actual_pnls = []
        for _, row in group.iterrows():
            actual = row.get("realized_pnl_usdt")
            if actual is None or pd.isna(actual):
                continue
            cf = _counterfactual_hold(row, k)
            if cf is None:
                continue
            cf_pnls.append(cf)
            actual_pnls.append(float(actual))
        if not cf_pnls:
            continue
        avg_actual = sum(actual_pnls) / len(actual_pnls)
        avg_cf = sum(cf_pnls) / len(cf_pnls)
        saved = avg_cf - avg_actual  # positive = inversion saved money (would have been worse)
        by_reason[reason] = _scrub_dict({
            "n": len(cf_pnls),
            "avg_inversion_exit_usdt": _round(avg_actual, 4),
            "avg_counterfactual_hold_usdt": _round(avg_cf, 4),
            "saved_per_trade_usdt": _round(-saved, 4),
            "verdict": "inversion saved money" if saved < -0.05 else "inversion cost money" if saved > 0.05 else "neutral",
        })

    return {"by_reason": by_reason}


def _counterfactual_hold(row: pd.Series, klines: pd.DataFrame) -> Optional[float]:
    """Estimate P&L if trade had been held to its tier time limit instead of inversion-exiting."""
    entry = row.get("actual_entry_price")
    tp = row.get("actual_tp")
    sl = row.get("actual_sl")
    direction = row.get("direction")
    tier = row.get("signal_tier") or "SCALP"
    opened = row.get("opened_at")
    amount = row.get("amount_usdt") or cfg.TRADE_AMOUNT_USDT
    if any(v is None for v in [entry, sl, direction, opened]) or pd.isna(entry):
        return None
    horizon = TIER_TIME_LIMIT_S.get(tier, cfg.SCALP_TIME_LIMIT_S)
    ts = pd.to_datetime(opened, utc=True)
    window = klines.loc[ts:ts + pd.Timedelta(seconds=horizon)]
    if window.empty:
        return None

    qty = amount / entry
    if direction == "LONG":
        if tp and (window["h"] >= tp).any():
            return (tp - entry) * qty
        if (window["l"] <= sl).any():
            return (sl - entry) * qty
        exit_p = window["c"].iloc[-1]
        return (exit_p - entry) * qty
    else:
        if tp and (window["l"] <= tp).any():
            return (entry - tp) * qty
        if (window["h"] >= sl).any():
            return (entry - sl) * qty
        exit_p = window["c"].iloc[-1]
        return (entry - exit_p) * qty


# ─── Stage 9 — Synthesis ──────────────────────────────────────────────
def stage9_synthesis(stages: dict) -> dict:
    """Combine prior stage findings into action items."""
    strong: list[dict] = []
    weak: list[dict] = []
    architectural: list[str] = []
    issues: list[str] = []

    s2 = stages.get("stage2") or {}
    s3 = stages.get("stage3") or {}
    s4 = stages.get("stage4") or {}
    s5 = stages.get("stage5") or {}
    s6 = stages.get("stage6") or {}
    s8 = stages.get("stage8") or {}

    # Strong: components with strong positive/negative delta
    for c in (s3.get("components") or []):
        if c.get("verdict", "").startswith("strong positive"):
            strong.append({
                "type": "component_weight",
                "component": c["component"],
                "evidence": f"TP avg {c['tp_avg']} vs SL avg {c['sl_avg']} (delta {c['delta']}, {c['delta_pct_of_max']}% of max)",
                "recommendation": f"keep weight WEIGHT_{c['component'].upper()}, possibly increase",
                "confidence": "HIGH" if abs(c.get("delta_pct_of_max") or 0) > 25 else "MEDIUM",
            })
        elif "MISLEADING" in c.get("verdict", ""):
            strong.append({
                "type": "component_weight",
                "component": c["component"],
                "evidence": f"TP avg {c['tp_avg']} vs SL avg {c['sl_avg']} (delta {c['delta']})",
                "recommendation": f"REDUCE WEIGHT_{c['component'].upper()} or remove — predicts losers",
                "confidence": "HIGH",
            })
        elif c.get("verdict") == "neutral — no edge":
            weak.append({"component": c["component"], "evidence": "no measurable edge"})

    # Direction margin
    if "may be too low" in (s3.get("direction_margin_verdict") or ""):
        strong.append({
            "type": "config",
            "key": "MIN_DIRECTION_MARGIN",
            "evidence": s3["direction_margin_verdict"],
            "recommendation": "raise to ~12 (data shows margins below 12 produce barely-profitable trades)",
            "confidence": "MEDIUM",
        })

    # Threshold from score buckets
    rec = s4.get("threshold_recommendation")
    if rec and "no consistently profitable" not in rec:
        weak.append({"type": "thresholds", "evidence": rec})

    # Tier hierarchy
    tv = s5.get("hierarchy_verdict")
    if tv and "INVERTED" in tv:
        issues.append(f"Tier hierarchy issue: {tv}")
    elif tv and "validated" in tv:
        architectural.append("Dual-tier hierarchy validated by data")

    # HTF cross-check
    hx = (s6.get("htf_crosscheck") or {})
    if hx.get("verdict", "").startswith("POSSIBLE BUG"):
        issues.append(f"HTF cross-check: {hx['verdict']}")

    # Suppression
    for r in (s8.get("by_reason") or []):
        if "GATE COSTING MONEY" in (r.get("verdict") or ""):
            strong.append({
                "type": "gate_review",
                "key": r["reason"],
                "evidence": f"net foregone {r['estimated_net_pnl_pct']}% over {r['total']} blocks",
                "recommendation": f"review/loosen {r['reason']} — currently blocking profitable setups",
                "confidence": "MEDIUM",
            })

    # P&L bottom line
    if (s2.get("verdict")) in ("NEGATIVE", "BREAKEVEN_NEGATIVE"):
        issues.append(f"Strategy net P&L is {s2['verdict']} over the window ({s2.get('total_pnl_usdt')} USDT)")

    return {
        "section_a_strong_signals": strong,
        "section_b_weak_signals": weak,
        "section_c_architectural_findings": architectural,
        "section_d_open_questions": [
            "Inversion threshold sweep needs more data" if not (stages.get("stage8_5") or {}).get("by_reason") else None,
        ],
        "section_e_critical_issues": issues,
    }


# ─── Composite endpoint ───────────────────────────────────────────────
@router.get("/v2/report")
async def get_report(
    from_ts: Optional[str] = Query(None, description="ISO datetime — window start"),
    to_ts: Optional[str] = Query(None, description="ISO datetime — window end"),
    brain: str = Query("pandas"),
    exchange: str = Query("testnet"),
):
    """
    Composite v2 report. Runs all 9 stages over the requested window and returns
    a single JSON payload. BTC reference klines are fetched live (cached on disk).
    """
    started = time.time()
    start, end = _parse_window(from_ts, to_ts)
    brain_int = BrainMode.to_int(brain)
    exchange_int = ExchangeMode.to_int(exchange)

    async with AsyncSessionLocal() as session:
        trades_df, snaps_df = await _load_dataset(session, start, end, brain_int, exchange_int)

    klines = await _fetch_klines(cfg.SYMBOL, start, end + timedelta(minutes=15))

    out: dict = {
        "meta": {
            "window_start": start.isoformat(),
            "window_end": end.isoformat(),
            "brain": brain,
            "exchange": exchange,
            "klines_fetched": len(klines),
        },
    }

    out["stage1"] = stage1_sanity(trades_df, snaps_df, start, end)
    if out["stage1"].get("verdict") == "NO_DATA":
        out["meta"]["elapsed_s"] = round(time.time() - started, 2)
        return out

    out["stage2"] = stage2_pnl(trades_df)
    out["stage3"] = stage3_component_delta(trades_df, snaps_df)
    out["stage4"] = stage4_score_buckets(trades_df)
    out["stage5"] = stage5_tier(trades_df)
    out["stage6"] = stage6_regime(trades_df, snaps_df, klines)
    out["stage7"] = stage7_time_of_day(trades_df)
    out["stage8"] = stage8_suppression(snaps_df, klines)
    out["stage8_5"] = stage8_5_inversion(trades_df, klines)
    out["stage9"] = stage9_synthesis(out)

    out["meta"]["elapsed_s"] = round(time.time() - started, 2)
    return out


# ─── Static reference endpoints ───────────────────────────────────────
@router.get("/v2/static/config")
async def static_config():
    """Current backend/config.py: raw text + parsed key/value snapshot of UPPERCASE constants."""
    cfg_path = Path(__file__).resolve().parent.parent / "config.py"
    raw = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
    snapshot: dict[str, Any] = {}
    for name in dir(cfg):
        if name.startswith("_") or not name.isupper():
            continue
        val = getattr(cfg, name)
        if callable(val):
            continue
        if isinstance(val, (str, int, float, bool, list, tuple, dict, type(None))):
            snapshot[name] = list(val) if isinstance(val, tuple) else val
    return {"raw": raw, "snapshot": snapshot}


@router.get("/v2/static/plan")
async def static_plan():
    """Engagement plan markdown source-of-truth for the analysis."""
    plan_path = Path(__file__).resolve().parents[2] / ".agent" / "rules" / "bulk-analysis-engagement-plan.md"
    if not plan_path.exists():
        return {"available": False, "content": ""}
    return {"available": True, "content": plan_path.read_text(encoding="utf-8")}


# ─── Plan-vs-actual config keymap (embedded in context.json) ──────────
# The engagement plan's context.json example uses some key names and TP/SL
# fields that don't match this codebase verbatim. The full config.py source
# is shipped as `config_snapshot_raw` in context.json — that is the ground
# truth. This list maps plan-named keys → actual code, with notes on any
# semantic or architectural differences.
_PLAN_TO_ACTUAL_KEYMAP: list[dict[str, Any]] = [
    {
        "plan_key": "WEIGHT_SPOOF_PENALTY_MAX",
        "actual_key": "WEIGHT_SPOOF_PENALTY",
        "plan_example_value": -10,
        "note": "Stored as positive 10; applied as a negative cap (-WEIGHT_SPOOF_PENALTY) in scoring.",
    },
    {
        "plan_key": "WEIGHT_SWEEP",
        "actual_key": "WEIGHT_SWEEP_BONUS",
        "plan_example_value": 10,
        "note": "Renamed only — same semantics.",
    },
    {
        "plan_key": "TIER_HTF_NEUTRAL_STRONG",
        "actual_key": "TIER_NEUTRAL_STRONG",
        "plan_example_value": 60,
        "note": "Plan prefix HTF_ dropped — same value.",
    },
    {
        "plan_key": "TIER_HTF_NEUTRAL_SCALP",
        "actual_key": "TIER_NEUTRAL_SCALP",
        "plan_example_value": 50,
        "note": "Plan prefix HTF_ dropped — same value.",
    },
    {
        "plan_key": "BIAS_MOD_CLAMP_MIN",
        "actual_key": "BIAS_MODIFIER_MIN",
        "plan_example_value": 0.7,
        "note": "Renamed only — same semantics.",
    },
    {
        "plan_key": "BIAS_MOD_CLAMP_MAX",
        "actual_key": "BIAS_MODIFIER_MAX",
        "plan_example_value": 1.4,
        "note": "Renamed only — same semantics.",
    },
    {
        "plan_key": "MAX_CONCURRENT_TRADES_PER_PAIR_DIRECTION",
        "actual_key": "MAX_CONCURRENT_TRADES",
        "plan_example_value": 1,
        "note": "Plan implies per-pair-direction granularity; actual is a single global cap (services/ingestion.py:442).",
    },
    {
        "plan_key": "SCALP_TP_MIN_PCT / SCALP_TP_MAX_PCT / SCALP_SL_PCT",
        "actual_key": "TP_MULT_SCALP_MIN / TP_MULT_SCALP_MAX (+ structural anchors)",
        "plan_example_value": "0.0010 / 0.0018 / 0.0008 (flat percentages)",
        "note": (
            "ARCHITECTURAL MISMATCH. Actual TP/SL is NOT flat-percentage. "
            "TP uses a multiplier × structural distance (liquidation anchor or ATR fallback); "
            "SL uses LIQ_SL_BUFFER_PCT past the structural level or SL_FALLBACK_ATR_MULT × ATR. "
            "See backend/brain/scoring_detail.py for the full target generation."
        ),
    },
    {
        "plan_key": "STRONG_TP_MIN_PCT / STRONG_TP_MAX_PCT / STRONG_SL_PCT",
        "actual_key": "TP_MULT_STRONG_MIN / TP_MULT_STRONG_MAX (+ structural anchors)",
        "plan_example_value": "0.0018 / 0.0030 / 0.0012",
        "note": "Same architectural mismatch as SCALP — multiplier × structural distance.",
    },
    {
        "plan_key": "EXTENDED_INITIAL_SL_PCT / EXTENDED_TRAIL_ACTIVATE_PCT / EXTENDED_TRAIL_DISTANCE_PCT",
        "actual_key": "TP_MULT_EXTENDED_MIN/MAX, TRAIL_ACTIVATE_ATR_MULT, TRAIL_DISTANCE_ATR_MULT",
        "plan_example_value": "0.0020 / 0.0025 / 0.0020",
        "note": "EXTENDED tier uses ATR-multiplied trail distances, not flat % offsets.",
    },
    {
        "plan_key": "MIN_DIRECTION_MARGIN",
        "actual_key": "(not a config constant)",
        "plan_example_value": 8.0,
        "note": (
            "Direction margin is computed inline (chosen_norm − opposite_norm) at "
            "backend/api/backtest_v2.py:551 and analysed in Stage 3C, but no "
            "MIN_DIRECTION_MARGIN gate is currently enforced in the live scoring path."
        ),
    },
    {
        "plan_key": "BIAS_MOD_HTF_UP_LONG / BIAS_MOD_HTF_UP_SHORT / BIAS_MOD_LS_OVERLEVERAGED_COUNTER / BIAS_MOD_NEAR_24H_EXTREME_COUNTER",
        "actual_key": "(hardcoded — not in config.py)",
        "plan_example_value": "1.15 / 0.85 / 1.10 / 1.10",
        "note": (
            "Hardcoded inline in backend/brain/regime.py:147-180 (_compute_bias_modifier). "
            "Values match the plan; the structure is just not exposed as config tunables."
        ),
    },
    {
        "plan_key": "ALLOW_HEDGE_POSITIONS",
        "actual_key": "(not implemented)",
        "plan_example_value": False,
        "note": "Hedge positions are not a configured concept in this build.",
    },
    {
        "plan_key": "PRICE_ACTION_MIN_RANGE_PCT (illustrative 0.0001)",
        "actual_key": "PRICE_ACTION_MIN_RANGE_PCT",
        "plan_example_value": 0.0001,
        "note": "Plan example is illustrative — see config_snapshot_parsed for the real value.",
    },
]


# ─── Export — analysis_data.zip per the engagement plan ───────────────
_PLAN_TRADE_COLUMNS = [
    "trade_id", "signal_id", "pair", "direction", "signal_tier", "score",
    "opened_at", "closed_at", "duration_seconds",
    "status", "invalidation_reason",
    "actual_entry_price", "actual_tp", "actual_sl", "close_price",
    "amount_usdt", "realized_pnl", "realized_pnl_usdt", "fee_usdt",
    "brain_mode", "exchange_mode",
]

_PLAN_SNAPSHOT_COLUMNS = [
    "id", "timestamp", "pair", "current_price", "outcome", "direction", "tier", "signal_id",
    # Layer 0 gates
    "gate_price_action_range_pct", "gate_volatility_ratio", "gate_spread_pct",
    "gate_data_freshness_ok", "gate_cooldown_remaining_s",
    # Layer 1 regime
    "htf_trend", "htf_strength", "volatility_regime", "session", "in_kill_zone",
    "ls_ratio", "ls_extreme", "near_24h_high", "near_24h_low",
    "bias_modifier_long", "bias_modifier_short",
    # Layer 2 dual-direction component scores
    "score_ob_pressure_long", "score_ob_pressure_short",
    "score_ob_delta_flow_long", "score_ob_delta_flow_short",
    "score_tick_aggression_long", "score_tick_aggression_short",
    "score_trade_size_skew_long", "score_trade_size_skew_short",
    "score_spoof_long", "score_spoof_short",
    "score_liquidation_long", "score_liquidation_short",
    "score_sweep_long", "score_sweep_short",
    # Aggregates
    "long_raw_total", "short_raw_total",
    "long_normalized", "short_normalized",
    "raw_total", "normalized_score",
]


def _conform_columns(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Return df reindexed to the given columns (missing → NaN, extras dropped)."""
    if df.empty:
        return pd.DataFrame(columns=columns)
    out = df.copy()
    for col in columns:
        if col not in out.columns:
            out[col] = None
    return out[columns]


def _klines_to_plan_csv(klines_df: pd.DataFrame) -> pd.DataFrame:
    """Convert internal klines DataFrame to the plan's btcusdt_1m.csv schema."""
    cols = ["timestamp_ms", "open", "high", "low", "close", "volume"]
    if klines_df.empty:
        return pd.DataFrame(columns=cols)
    # Resolution-agnostic ms conversion: pandas 3.x stores tz-aware datetimes at
    # ms resolution while older versions use ns — Timedelta division works for both.
    epoch = pd.Timestamp(0, tz="UTC")
    ts_ms = ((klines_df["t"] - epoch) // pd.Timedelta(milliseconds=1)).astype("int64")
    return pd.DataFrame({
        "timestamp_ms": ts_ms,
        "open": klines_df["o"],
        "high": klines_df["h"],
        "low": klines_df["l"],
        "close": klines_df["c"],
        "volume": klines_df["v"],
    })


def _build_context_json(
    start: datetime,
    end: datetime,
    brain: str,
    exchange: str,
    n_trades: int,
    n_snaps_signals: int,
    n_snaps_all: Optional[int],
    n_klines: int,
) -> str:
    """Compose context.json — full config.py source + plan-vs-actual keymap."""
    cfg_path = Path(__file__).resolve().parent.parent / "config.py"
    cfg_raw = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""

    cfg_snapshot: dict[str, Any] = {}
    for name in dir(cfg):
        if name.startswith("_") or not name.isupper():
            continue
        val = getattr(cfg, name)
        if callable(val):
            continue
        if isinstance(val, (str, int, float, bool, list, tuple, type(None))):
            cfg_snapshot[name] = list(val) if isinstance(val, tuple) else val

    # Resolve actual_value at runtime where the keymap row points at a single key.
    keymap_resolved: list[dict[str, Any]] = []
    for entry in _PLAN_TO_ACTUAL_KEYMAP:
        e = dict(entry)
        actual_key = e["actual_key"].split(" ")[0]
        if actual_key.isidentifier() and hasattr(cfg, actual_key):
            e["actual_value"] = getattr(cfg, actual_key)
        else:
            e["actual_value"] = None
        keymap_resolved.append(e)

    context = {
        "data_window_start": start.isoformat(),
        "data_window_end": end.isoformat(),
        "architecture_version": "v2",
        "brain_mode_filter": brain,
        "exchange_mode_filter": exchange,
        "symbol": cfg.SYMBOL,
        "row_counts": {
            "trades": n_trades,
            "snapshots_signals": n_snaps_signals,
            "snapshots_all": n_snaps_all,
            "klines_1m": n_klines,
        },
        "config_snapshot_raw": cfg_raw,
        "config_snapshot_parsed": cfg_snapshot,
        "plan_to_actual_keymap_notes": (
            "The engagement plan's context.json example uses some key names and TP/SL "
            "fields that don't exist verbatim in this codebase. The full config.py source "
            "is included above as `config_snapshot_raw` — that is the ground truth. The "
            "table below maps plan-named keys to the actual code, with notes on any "
            "semantic or architectural differences."
        ),
        "plan_to_actual_keymap": keymap_resolved,
        "config_changes_during_window": (
            "Not tracked at runtime — config.py is read once at process start. "
            "If the bot was restarted with config edits during this window, intermediate "
            "values are not represented in the snapshot above."
        ),
        "v2_implementation_status": {
            "_comment": "Inferred from code presence in this repo; verify against runtime if it matters.",
            "dual_direction_scoring": "implemented (per-direction columns in scoring_snapshots — backend/models.py:128-141)",
            "regime_profile_layer1": "implemented (backend/brain/regime.py)",
            "bias_modifier": "implemented but multipliers are hardcoded in regime.py:147-180, not config-driven",
            "score_scaled_tp": "implemented (TP_MULT_*_MIN/MAX in config.py)",
            "trailing_stops_extended": "implemented (UserTrade.trail_* columns + TRAIL_*_ATR_MULT)",
            "mid_trade_inversion_detection": "implemented (config.py MID_TRADE_INVERSION_*)",
            "ob_pressure_with_stability": "implemented",
            "ob_delta_flow": "implemented",
            "tick_aggression": "implemented",
            "trade_size_skew": "implemented",
            "spoof_penalty": "implemented",
            "min_direction_margin_gate": "NOT enforced as a hard gate — analysed only in Stage 3C of the report",
        },
        "known_issues": [
            "Direction margin is analysed but not gated — see plan_to_actual_keymap entry for MIN_DIRECTION_MARGIN.",
            "TP/SL config differs structurally from the plan's flat-percentage example — see SCALP/STRONG/EXTENDED entries in plan_to_actual_keymap.",
        ],
    }
    return json.dumps(context, indent=2, default=str)


@router.get("/v2/export")
async def export_data_zip(
    from_ts: Optional[str] = Query(None, description="ISO datetime — window start"),
    to_ts: Optional[str] = Query(None, description="ISO datetime — window end"),
    brain: str = Query("pandas"),
    exchange: str = Query("testnet"),
    include_all_snapshots: bool = Query(
        False,
        description="Include Export 2B (snapshots_all.csv) — needed only for Stage 8 suppression analysis.",
    ),
):
    """
    Build the analysis ZIP described in .agent/rules/bulk-analysis-engagement-plan.md:

        analysis_data.zip
        ├── trades.csv
        ├── snapshots_signals.csv          (Export 2A)
        ├── snapshots_all.csv              (Export 2B — only if include_all_snapshots=true)
        ├── btcusdt_1m.csv
        └── context.json

    Enums are decoded to strings in the CSVs. context.json contains the full
    backend/config.py source plus a plan-vs-actual key comparison table.
    """
    start, end = _parse_window(from_ts, to_ts)
    brain_int = BrainMode.to_int(brain)
    exchange_int = ExchangeMode.to_int(exchange)

    async with AsyncSessionLocal() as session:
        trades_df, snaps_df = await _load_dataset(session, start, end, brain_int, exchange_int)

    klines_df = await _fetch_klines(cfg.SYMBOL, start, end + timedelta(minutes=15))

    # ── trades.csv ────────────────────────────────────────────────────
    trades_export = trades_df.copy() if not trades_df.empty else pd.DataFrame()
    if not trades_export.empty:
        trades_export = trades_export.rename(columns={"duration_s": "duration_seconds"})
    trades_export = _conform_columns(trades_export, _PLAN_TRADE_COLUMNS)

    # ── snapshots_signals.csv (Export 2A) ─────────────────────────────
    if not snaps_df.empty:
        snaps_signals = snaps_df[snaps_df["signal_id"].notna()].copy()
    else:
        snaps_signals = pd.DataFrame()
    snaps_signals = _conform_columns(snaps_signals, _PLAN_SNAPSHOT_COLUMNS)

    # ── snapshots_all.csv (Export 2B — optional) ──────────────────────
    if include_all_snapshots:
        snaps_all = _conform_columns(snaps_df, _PLAN_SNAPSHOT_COLUMNS)
        n_snaps_all: Optional[int] = int(len(snaps_all))
    else:
        snaps_all = None
        n_snaps_all = None

    # ── btcusdt_1m.csv ────────────────────────────────────────────────
    klines_export = _klines_to_plan_csv(klines_df)

    # ── context.json ──────────────────────────────────────────────────
    context_json = _build_context_json(
        start=start,
        end=end,
        brain=brain,
        exchange=exchange,
        n_trades=int(len(trades_export)),
        n_snaps_signals=int(len(snaps_signals)),
        n_snaps_all=n_snaps_all,
        n_klines=int(len(klines_export)),
    )

    # ── Build zip in-memory ───────────────────────────────────────────
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("trades.csv", trades_export.to_csv(index=False))
        zf.writestr("snapshots_signals.csv", snaps_signals.to_csv(index=False))
        if snaps_all is not None:
            zf.writestr("snapshots_all.csv", snaps_all.to_csv(index=False))
        zf.writestr("btcusdt_1m.csv", klines_export.to_csv(index=False))
        zf.writestr("context.json", context_json)
    buf.seek(0)

    fname = (
        f"analysis_data_{start.strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}"
        f"_{brain}_{exchange}.zip"
    )
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
