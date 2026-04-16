"""
Brain interface contract — all brain implementations must conform to this protocol.
"""
from __future__ import annotations

from typing import Protocol, TypedDict

from backend.brain.market_state import MarketState


class BrainResult(TypedDict):
    """Standardised output from any brain module — only present when a signal fires."""
    direction: str       # "LONG" | "SHORT"
    score: float         # 0.0 – 100.0 (normalized)
    signal_tier: str     # "STRONG" | "SCALP" | "EXTENDED"
    ob_imbalance: float  # Order book imbalance at signal time (-1 to +1)
    tick_momentum: float # Tick momentum score for analytics
    entry: float         # Entry price
    tp: float            # Take profit
    sl: float            # Stop loss
    time_limit_s: int    # Max trade duration in seconds
    reason: str          # Human-readable signal breakdown


class BrainInterface(Protocol):
    """Protocol that all brain modules must implement."""

    async def evaluate(self, state: MarketState) -> "ScoringDetail":
        """
        Evaluate current market state and return a ScoringDetail.
        ScoringDetail.brain_result is set only when a signal is emitted;
        it is None for all rejection/gate/safety outcomes.
        """
        ...


# Avoid circular import — ScoringDetail is defined in scoring_detail.py
from backend.brain.scoring_detail import ScoringDetail  # noqa: E402
