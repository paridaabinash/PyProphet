"""
ScoringDetail — full diagnostic output from every brain evaluation cycle.

Unlike BrainResult (which only exists when a signal fires), ScoringDetail is
ALWAYS returned, capturing gate rejections, score misses, and safety blocks.
This data feeds the ScoringSnapshot table for backtesting/missed-opp analysis.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.brain.interface import BrainResult


# Outcome constants — stored in scoring_snapshots.outcome
OUTCOME_SIGNAL_STRONG = "SIGNAL_STRONG"
OUTCOME_SIGNAL_SCALP = "SIGNAL_SCALP"
OUTCOME_GATE_MICRO_TREND = "GATE_MICRO_TREND"
OUTCOME_GATE_VOLATILITY = "GATE_VOLATILITY"
OUTCOME_GATE_SPREAD = "GATE_SPREAD"
OUTCOME_SCORE_BELOW_THRESHOLD = "SCORE_BELOW_THRESHOLD"
OUTCOME_SAFETY_COOLDOWN = "SAFETY_COOLDOWN"
OUTCOME_SAFETY_FEE = "SAFETY_FEE"
OUTCOME_SAFETY_OB_STALE = "SAFETY_OB_STALE"
OUTCOME_INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
OUTCOME_BLOCKED_COMBINATION = "BLOCKED_COMBINATION"
OUTCOME_RANDOM_SIGNAL = "RANDOM_SIGNAL"
OUTCOME_CLAUDE_NOOP = "CLAUDE_NOOP"
OUTCOME_SIGNAL_EXTENDED = "SIGNAL_EXTENDED"


@dataclass
class ScoringDetail:
    """
    Full diagnostic record of one scoring evaluation cycle.

    Always populated up to the point of failure:
    - GATE_* outcomes: gate diagnostic fields are set, Layer 2 fields are None
    - SCORE_BELOW_THRESHOLD: all component scores are set
    - SAFETY_* outcomes: all scores set, brain_result is None
    - SIGNAL_* outcomes: all fields set, brain_result is the emitted signal
    """
    outcome: str
    current_price: float

    # Direction: set if micro-trend gate passed, None otherwise
    direction: str | None = None

    # Layer 1 gate diagnostics
    gate_micro_trend_hh: int | None = None
    gate_micro_trend_hl: int | None = None
    gate_micro_trend_ll: int | None = None
    gate_micro_trend_lh: int | None = None
    gate_volatility_ratio: float | None = None
    gate_spread_pct: float | None = None

    # Layer 2 component scores (None if gate-blocked before scoring)
    score_ob_imbalance: float | None = None
    score_tick_momentum: float | None = None
    score_micro_sr: float | None = None
    score_candle_body: float | None = None
    score_body_accel: float | None = None
    score_wick_rejection: float | None = None
    score_volume_confirm: float | None = None
    score_liquidation: float | None = None
    score_htf_channel: float | None = None
    raw_total: float | None = None
    normalized_score: float | None = None

    # Raw market values used in scoring
    ob_imbalance_value: float | None = None
    tick_momentum_value: float | None = None

    # The emitted signal — only set when outcome is SIGNAL_*
    brain_result: BrainResult | None = None

    # Layer data for chart visualization (always populated when scoring reaches Layer 2)
    liq_zones: list | None = None        # List of {"type", "price", "weight", "leverage"} dicts
    htf_channel: dict | None = None      # {"upper": float, "lower": float, "midline": float, "slope": float}
