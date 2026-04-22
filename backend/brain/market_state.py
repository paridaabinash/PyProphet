"""
Shared market data container populated by ingestion, consumed by brain modules.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

import pandas as pd

from backend.config import TICK_BUFFER_SIZE, OB_SNAPSHOT_HISTORY, HISTORICAL_CANDLES, HISTORICAL_CANDLES_5M, OI_HISTORY_SIZE


@dataclass
class MarketState:
    """Thread-safe-ish snapshot of all live market data streams."""

    # Rolling 300 closed 1m candles (populated by kline WS + warmup)
    candles_buffer: deque = field(
        default_factory=lambda: deque(maxlen=HISTORICAL_CANDLES)
    )

    # Rolling 100 closed 5m candles — HTF structural anchors for liquidation scoring
    candles_buffer_5m: deque = field(
        default_factory=lambda: deque(maxlen=HISTORICAL_CANDLES_5M)
    )

    # Latest price from kline stream
    current_price: float = 0.0

    # Last 50 price ticks: {"price": float, "timestamp": float, "volume": float}
    tick_buffer: deque = field(
        default_factory=lambda: deque(maxlen=TICK_BUFFER_SIZE)
    )

    # Last 3 order book snapshots for anti-spoof averaging
    # Each: {"bids": [(price, qty), ...], "asks": [(price, qty), ...], "timestamp": float}
    orderbook_snapshots: deque = field(
        default_factory=lambda: deque(maxlen=OB_SNAPSHOT_HISTORY)
    )

    # Current forming (partial) candle from kline stream
    partial_candle: dict | None = None

    # Cached 1H 200 EMA (refreshed every 5 min by background task)
    htf_ema_cached: float | None = None

    # Open interest data (refreshed every 30s by background task)
    open_interest: float = 0.0
    long_short_ratio: float = 1.0
    oi_history: deque = field(
        default_factory=lambda: deque(maxlen=OI_HISTORY_SIZE)
    )

    def get_candles_df(self) -> pd.DataFrame:
        """Convert the candle deque to a DataFrame for indicator calculations."""
        if not self.candles_buffer:
            return pd.DataFrame()
        return pd.DataFrame(list(self.candles_buffer))

    def get_htf_df_5m(self) -> pd.DataFrame:
        """Convert the 5m candle deque to a DataFrame for HTF structural scoring."""
        if not self.candles_buffer_5m:
            return pd.DataFrame()
        return pd.DataFrame(list(self.candles_buffer_5m))

    def get_latest_orderbook(self) -> dict | None:
        """Return the most recent order book snapshot, or None if empty."""
        if not self.orderbook_snapshots:
            return None
        return self.orderbook_snapshots[-1]

    def orderbook_age_ms(self) -> float:
        """Milliseconds since the latest order book snapshot."""
        if not self.orderbook_snapshots:
            return float("inf")
        return (time.time() - self.orderbook_snapshots[-1]["timestamp"]) * 1000
