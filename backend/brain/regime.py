"""
Layer 1 — Regime Context (non-scoring).

Produces a RegimeProfile object consumed by Layer 3 tier qualification.
HTF context is treated as a multiplier on signal value, not as a scored signal.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import pandas as pd
import pandas_ta as ta

from backend.core import clock

from backend.brain.market_state import MarketState
from backend.config import (
    HTF_EMA_15M_FAST, HTF_EMA_15M_SLOW, HTF_EMA_1H,
    VOL_REGIME_LOW_MAX, VOL_REGIME_HIGH_MIN,
    LS_OVERLEVERAGED_LONG, LS_OVERLEVERAGED_SHORT,
    MACRO_PROXIMITY_PCT, MACRO_LOOKBACK_1M_CANDLES,
    BIAS_MODIFIER_MIN, BIAS_MODIFIER_MAX,
    VOLATILITY_ATR_PERIOD, VOLATILITY_AVG_PERIOD,
)

scoring_logger = logging.getLogger("backend.services.scoring")


@dataclass
class RegimeProfile:
    """Non-scoring context object produced by Layer 1."""
    htf_trend: str               # "UP", "DOWN", "NEUTRAL"
    htf_strength: float          # 0.0 to 1.0
    volatility_regime: str       # "LOW", "NORMAL", "HIGH"
    session: str                 # "ASIA", "EUROPE", "US", "QUIET", "OVERLAP"
    in_kill_zone: bool           # London open, NY open, NY close
    ls_ratio: float
    ls_extreme: str | None       # "OVERLEVERAGED_LONG", "OVERLEVERAGED_SHORT" or None
    near_24h_high: bool
    near_24h_low: bool
    bias_modifier: dict = field(default_factory=lambda: {"LONG": 1.0, "SHORT": 1.0})


def _compute_htf_trend(df_15m: pd.DataFrame, df_1h: pd.DataFrame) -> tuple[str, float]:
    """Two-timeframe trend agreement using EMAs."""
    if df_15m.empty or df_1h.empty:
        return "NEUTRAL", 0.0

    if len(df_15m) < HTF_EMA_15M_SLOW + 1 or len(df_1h) < HTF_EMA_1H + 1:
        return "NEUTRAL", 0.0

    ema_15m_fast = ta.ema(df_15m["close"], length=HTF_EMA_15M_FAST)
    ema_15m_slow = ta.ema(df_15m["close"], length=HTF_EMA_15M_SLOW)
    ema_1h = ta.ema(df_1h["close"], length=HTF_EMA_1H)

    if (
        ema_15m_fast is None or ema_15m_slow is None or ema_1h is None
        or pd.isna(ema_15m_fast.iloc[-1]) or pd.isna(ema_15m_slow.iloc[-1])
        or pd.isna(ema_1h.iloc[-1])
    ):
        return "NEUTRAL", 0.0

    price = float(df_1h["close"].iloc[-1])
    bull_15m = float(ema_15m_fast.iloc[-1]) > float(ema_15m_slow.iloc[-1])
    bull_1h = price > float(ema_1h.iloc[-1])

    if bull_15m and bull_1h:
        return "UP", 1.0
    if (not bull_15m) and (not bull_1h):
        return "DOWN", 1.0
    # Disagreement — weaker signal anchored to the 1h
    if bull_1h:
        return "UP", 0.4
    return "DOWN", 0.4


def _compute_volatility_regime(df_1m: pd.DataFrame) -> str:
    """Classifies into LOW / NORMAL / HIGH based on ATR ratio (current vs 50-period avg)."""
    atr = ta.atr(df_1m["high"], df_1m["low"], df_1m["close"], length=VOLATILITY_ATR_PERIOD)
    if atr is None or atr.empty:
        return "NORMAL"
    current = atr.iloc[-1]
    # Average excluding the most recent bar to avoid look-ahead
    avg = atr.iloc[:-1].rolling(VOLATILITY_AVG_PERIOD).mean().iloc[-1] if len(atr) > 1 else None
    if avg is None or pd.isna(current) or pd.isna(avg) or avg == 0:
        return "NORMAL"
    ratio = float(current) / float(avg)
    if ratio < VOL_REGIME_LOW_MAX:
        return "LOW"
    if ratio > VOL_REGIME_HIGH_MIN:
        return "HIGH"
    return "NORMAL"


def _compute_session() -> tuple[str, bool]:
    """
    UTC-hour-based session classification + kill-zone flag.
    Kill zones: London open (7-9 UTC), NY open (13-16 UTC), NY close (20-21 UTC).
    """
    hour = clock.get().now_utc().hour

    # Kill zones
    in_kill_zone = (
        (7 <= hour < 9)       # London open
        or (13 <= hour < 16)  # NY open
        or (20 <= hour < 21)  # NY close
    )

    # Sessions (rough overlap windows)
    if 0 <= hour < 7:
        session = "ASIA"
    elif 7 <= hour < 13:
        session = "EUROPE"
    elif 13 <= hour < 16:
        session = "OVERLAP"
    elif 16 <= hour < 21:
        session = "US"
    else:
        session = "QUIET"

    return session, in_kill_zone


def _compute_ls_extreme(ls_ratio: float) -> str | None:
    if ls_ratio > LS_OVERLEVERAGED_LONG:
        return "OVERLEVERAGED_LONG"
    if ls_ratio < LS_OVERLEVERAGED_SHORT:
        return "OVERLEVERAGED_SHORT"
    return None


def _compute_macro_proximity(df_1m: pd.DataFrame, price: float) -> tuple[bool, bool]:
    """Returns (near_24h_high, near_24h_low)."""
    if df_1m.empty or price <= 0:
        return False, False
    window = df_1m.tail(MACRO_LOOKBACK_1M_CANDLES)
    if window.empty:
        return False, False
    high_24h = float(window["high"].max())
    low_24h = float(window["low"].min())
    near_high = abs(price - high_24h) / price <= MACRO_PROXIMITY_PCT
    near_low = abs(price - low_24h) / price <= MACRO_PROXIMITY_PCT
    return near_high, near_low


def _compute_bias_modifier(
    htf_trend: str,
    ls_extreme: str | None,
    near_24h_high: bool,
    near_24h_low: bool,
) -> dict:
    modifier = {"LONG": 1.0, "SHORT": 1.0}

    if htf_trend == "UP":
        modifier["LONG"] *= 1.15
        modifier["SHORT"] *= 0.85
    elif htf_trend == "DOWN":
        modifier["LONG"] *= 0.85
        modifier["SHORT"] *= 1.15

    if ls_extreme == "OVERLEVERAGED_LONG":
        modifier["LONG"] *= 0.90    # crowd already long → less fuel
        modifier["SHORT"] *= 1.10
    elif ls_extreme == "OVERLEVERAGED_SHORT":
        modifier["LONG"] *= 1.10
        modifier["SHORT"] *= 0.90

    if near_24h_high:
        modifier["LONG"] *= 0.85    # less room to run
        modifier["SHORT"] *= 1.10   # reversal zone
    elif near_24h_low:
        modifier["LONG"] *= 1.10
        modifier["SHORT"] *= 0.85

    # Clamp to prevent regime context from overwhelming the score
    for k in modifier:
        modifier[k] = max(BIAS_MODIFIER_MIN, min(modifier[k], BIAS_MODIFIER_MAX))

    return modifier


def compute_regime_profile(state: MarketState) -> RegimeProfile:
    """
    Build the RegimeProfile for the current market state.
    Returns a fully-populated profile — never None.
    """
    df_15m = state.get_htf_df_15m()
    df_1h = state.get_htf_df_1h()
    df_1m = state.get_candles_df()
    price = state.current_price

    htf_trend, htf_strength = _compute_htf_trend(df_15m, df_1h)
    volatility_regime = _compute_volatility_regime(df_1m) if not df_1m.empty else "NORMAL"
    session, in_kill_zone = _compute_session()
    ls_ratio = float(state.long_short_ratio)
    ls_extreme = _compute_ls_extreme(ls_ratio)
    near_24h_high, near_24h_low = _compute_macro_proximity(df_1m, price)
    bias_modifier = _compute_bias_modifier(htf_trend, ls_extreme, near_24h_high, near_24h_low)

    profile = RegimeProfile(
        htf_trend=htf_trend,
        htf_strength=htf_strength,
        volatility_regime=volatility_regime,
        session=session,
        in_kill_zone=in_kill_zone,
        ls_ratio=ls_ratio,
        ls_extreme=ls_extreme,
        near_24h_high=near_24h_high,
        near_24h_low=near_24h_low,
        bias_modifier=bias_modifier,
    )
    state.latest_regime = profile

    scoring_logger.info(
        f"  [Regime] HTF: {htf_trend} ({htf_strength:.1f}) | "
        f"Vol: {volatility_regime} | Session: {session}"
        f"{' [KILL ZONE]' if in_kill_zone else ''} | "
        f"L/S: {ls_ratio:.2f}{f' [{ls_extreme}]' if ls_extreme else ''} | "
        f"Near: {'24hH' if near_24h_high else ('24hL' if near_24h_low else '—')} | "
        f"Bias: L={bias_modifier['LONG']:.2f} S={bias_modifier['SHORT']:.2f}"
    )
    return profile
