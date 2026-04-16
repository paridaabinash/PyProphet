"""
Forward Simulator — deterministic candle-walk TP/SL resolver.

Takes a hypothetical entry (price, direction, tp, sl, time_limit_s) and a slice
of historical candles, walks through them candle-by-candle, and returns whether
the trade would have hit TP, SL, or expired.

Additionally tracks:
  - resolution_time_s: how many seconds until the outcome was reached
  - max_favorable_excursion_pct (MFE): furthest price travelled toward TP
  - max_adverse_excursion_pct (MAE): furthest price travelled toward SL

No randomness. No approximation. Pure arithmetic on closed candle data.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd

SimOutcome = Literal["WOULD_TP", "WOULD_SL", "WOULD_EXPIRE"]


@dataclass
class SimResult:
    """Rich outcome from forward simulation."""
    outcome: SimOutcome
    resolution_time_s: float          # seconds from entry to outcome
    max_favorable_excursion_pct: float # furthest move toward TP (always >= 0)
    max_adverse_excursion_pct: float   # furthest move toward SL (always >= 0)


def simulate_trade(
    entry_price: float,
    direction: str,
    tp: float,
    sl: float,
    time_limit_s: int,
    candles: list[dict],
    entry_timestamp_ms: int | None = None,
) -> SimResult:
    """
    Walk through candles and check TP/SL hits within time limit.

    Args:
        entry_price: hypothetical entry price
        direction: "LONG" or "SHORT"
        tp: take profit price
        sl: stop loss price
        time_limit_s: max duration in seconds before WOULD_EXPIRE
        candles: list of dicts with keys: timestamp (datetime or ms), high, low, close
        entry_timestamp_ms: if set, skip candles before this time and count time from here

    Returns:
        SimResult with outcome, resolution time, MFE, and MAE.
    """
    elapsed_s = 0.0
    prev_ts = None
    max_favorable = 0.0  # best move toward TP
    max_adverse = 0.0    # worst move toward SL

    tp_distance = abs(tp - entry_price)
    sl_distance = abs(sl - entry_price)

    for candle in candles:
        # Parse timestamp
        ts = candle.get("timestamp")
        if isinstance(ts, pd.Timestamp):
            ts_ms = int(ts.timestamp() * 1000)
        elif isinstance(ts, (int, float)):
            ts_ms = int(ts) if ts > 1e12 else int(ts * 1000)
        else:
            continue

        # Skip candles before entry
        if entry_timestamp_ms is not None and ts_ms < entry_timestamp_ms:
            prev_ts = ts_ms
            continue

        # Track elapsed time
        if prev_ts is not None:
            elapsed_s += (ts_ms - prev_ts) / 1000.0
        prev_ts = ts_ms

        if elapsed_s > time_limit_s:
            break

        high = candle["high"]
        low = candle["low"]

        # Track MFE/MAE before checking TP/SL
        if direction == "LONG":
            favorable_move = high - entry_price
            adverse_move = entry_price - low
        else:  # SHORT
            favorable_move = entry_price - low
            adverse_move = high - entry_price

        max_favorable = max(max_favorable, favorable_move)
        max_adverse = max(max_adverse, adverse_move)

        # Check TP/SL (SL first — conservative, assumes worst case within candle)
        if direction == "LONG":
            if low <= sl:
                return SimResult(
                    outcome="WOULD_SL",
                    resolution_time_s=elapsed_s,
                    max_favorable_excursion_pct=_pct(max_favorable, entry_price),
                    max_adverse_excursion_pct=_pct(max_adverse, entry_price),
                )
            if high >= tp:
                return SimResult(
                    outcome="WOULD_TP",
                    resolution_time_s=elapsed_s,
                    max_favorable_excursion_pct=_pct(max_favorable, entry_price),
                    max_adverse_excursion_pct=_pct(max_adverse, entry_price),
                )
        else:  # SHORT
            if high >= sl:
                return SimResult(
                    outcome="WOULD_SL",
                    resolution_time_s=elapsed_s,
                    max_favorable_excursion_pct=_pct(max_favorable, entry_price),
                    max_adverse_excursion_pct=_pct(max_adverse, entry_price),
                )
            if low <= tp:
                return SimResult(
                    outcome="WOULD_TP",
                    resolution_time_s=elapsed_s,
                    max_favorable_excursion_pct=_pct(max_favorable, entry_price),
                    max_adverse_excursion_pct=_pct(max_adverse, entry_price),
                )

    return SimResult(
        outcome="WOULD_EXPIRE",
        resolution_time_s=elapsed_s,
        max_favorable_excursion_pct=_pct(max_favorable, entry_price),
        max_adverse_excursion_pct=_pct(max_adverse, entry_price),
    )


def _pct(move: float, entry: float) -> float:
    """Convert absolute move to percentage of entry price."""
    if entry <= 0:
        return 0.0
    return round((move / entry) * 100, 4)
