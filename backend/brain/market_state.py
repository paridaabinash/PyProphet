"""
Shared market data container populated by ingestion, consumed by brain modules.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pandas as pd

from backend.config import (
    TICK_BUFFER_SIZE, OB_SNAPSHOT_HISTORY,
    HISTORICAL_CANDLES, HISTORICAL_CANDLES_5M,
    HISTORICAL_CANDLES_15M, HISTORICAL_CANDLES_1H,
    OI_HISTORY_SIZE,
)
from backend.core import clock

if TYPE_CHECKING:
    from backend.brain.scoring_detail import ScoringDetail
    from backend.brain.regime import RegimeProfile


@dataclass
class MarketState:
    """Thread-safe-ish snapshot of all live market data streams."""

    # Rolling closed 1m candles (populated by kline WS + warmup)
    candles_buffer: deque = field(
        default_factory=lambda: deque(maxlen=HISTORICAL_CANDLES)
    )

    # Rolling closed 5m candles — used by liquidation swing-pivot detection.
    candles_buffer_5m: deque = field(
        default_factory=lambda: deque(maxlen=HISTORICAL_CANDLES_5M)
    )

    # Rolling closed 15m candles — Layer 1 HTF trend (EMA8 vs EMA21).
    candles_buffer_15m: deque = field(
        default_factory=lambda: deque(maxlen=HISTORICAL_CANDLES_15M)
    )

    # Rolling closed 1h candles — Layer 1 HTF trend (price vs EMA50).
    candles_buffer_1h: deque = field(
        default_factory=lambda: deque(maxlen=HISTORICAL_CANDLES_1H)
    )

    # Latest price from kline stream
    current_price: float = 0.0

    # Last 50 price ticks: {"price": float, "timestamp": float, "volume": float}
    tick_buffer: deque = field(
        default_factory=lambda: deque(maxlen=TICK_BUFFER_SIZE)
    )

    # Last N order book snapshots (10 in v2 — 1s window for OB Delta Flow).
    # Each: {"bids": [(price, qty), ...], "asks": [(price, qty), ...], "timestamp": float}
    orderbook_snapshots: deque = field(
        default_factory=lambda: deque(maxlen=OB_SNAPSHOT_HISTORY)
    )

    # Current forming (partial) candle from kline stream
    partial_candle: dict | None = None

    # Open interest data (refreshed every 30s by background task)
    open_interest: float = 0.0
    long_short_ratio: float = 1.0
    oi_history: deque = field(
        default_factory=lambda: deque(maxlen=OI_HISTORY_SIZE)
    )

    # Latest scoring snapshot — populated by scoring_loop after each evaluation.
    # Lifecycle monitor reads this for mid-trade inversion checks.
    latest_scoring_detail: "ScoringDetail | None" = None
    latest_scoring_time: float = 0.0

    # Latest regime profile — produced by Layer 1 each evaluation, used by
    # lifecycle for HTF flip detection on EXTENDED-tier trades.
    latest_regime: "RegimeProfile | None" = None

    # Raw WS message arrival times — updated on every recv() regardless of candle close.
    # Used by the staleness gate diagnostic to distinguish broken streams from natural gaps.
    last_kline_1m_msg_time: float = 0.0
    last_ob_msg_time: float = 0.0

    def get_candles_df(self) -> pd.DataFrame:
        """Convert the 1m candle deque to a DataFrame for indicator calculations."""
        if not self.candles_buffer:
            return pd.DataFrame()
        return pd.DataFrame(list(self.candles_buffer))

    def get_htf_df_5m(self) -> pd.DataFrame:
        """Convert the 5m candle deque to a DataFrame for HTF structural scoring."""
        if not self.candles_buffer_5m:
            return pd.DataFrame()
        return pd.DataFrame(list(self.candles_buffer_5m))

    def get_htf_df_15m(self) -> pd.DataFrame:
        """Convert the 15m candle deque to a DataFrame for HTF trend computation."""
        if not self.candles_buffer_15m:
            return pd.DataFrame()
        return pd.DataFrame(list(self.candles_buffer_15m))

    def get_htf_df_1h(self) -> pd.DataFrame:
        """Convert the 1h candle deque to a DataFrame for HTF trend computation."""
        if not self.candles_buffer_1h:
            return pd.DataFrame()
        return pd.DataFrame(list(self.candles_buffer_1h))

    def get_latest_orderbook(self) -> dict | None:
        """Return the most recent order book snapshot, or None if empty."""
        if not self.orderbook_snapshots:
            return None
        return self.orderbook_snapshots[-1]

    def orderbook_age_ms(self) -> float:
        """Milliseconds since the latest order book snapshot."""
        if not self.orderbook_snapshots:
            return float("inf")
        return (clock.get().time() - self.orderbook_snapshots[-1]["timestamp"]) * 1000

    def tick_age_ms(self) -> float:
        """Milliseconds since the latest tick."""
        if not self.tick_buffer:
            return float("inf")
        return (clock.get().time() - self.tick_buffer[-1]["timestamp"]) * 1000

    def latest_closed_candle_age_s(self) -> float:
        """Seconds since the latest closed 1m candle's timestamp."""
        if not self.candles_buffer:
            return float("inf")
        ts = self.candles_buffer[-1]["timestamp"]
        if hasattr(ts, "to_pydatetime"):
            ts = ts.to_pydatetime()
        try:
            ts_epoch = ts.timestamp()
        except Exception:
            return float("inf")
        return clock.get().time() - ts_epoch
