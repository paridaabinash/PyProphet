"""
Brain interface contract — all brain implementations must conform to this protocol.
"""
from __future__ import annotations

from typing import Protocol, TypedDict

from backend.brain.market_state import MarketState


class BrainResult(TypedDict, total=False):
    """Standardised output from any brain module — only present when a signal fires."""
    direction: str       # "LONG" | "SHORT"
    score: float         # 0.0 – 100.0 (normalized)
    signal_tier: str     # "SCALP" | "STRONG" | "EXTENDED"
    entry: float
    tp: float | None     # None for trailing exits (EXTENDED tier)
    sl: float
    time_limit_s: int
    reason: str

    # v2 additions
    exit_strategy: str   # "fixed" | "trailing"
    tp_multiplier: float
    trail_activate_distance: float | None
    trail_distance: float | None

    # Optional diagnostics (not required by lifecycle/persistence)
    ob_imbalance: float
    tick_momentum: float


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
