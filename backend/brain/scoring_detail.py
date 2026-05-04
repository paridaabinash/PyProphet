"""
ScoringDetail — full diagnostic output from every brain evaluation cycle.

Always returned, capturing gate rejections, score misses, regime context,
microstructure scores, and any emitted signal. Lifecycle reads the latest
ScoringDetail for mid-trade inversion checks.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.brain.interface import BrainResult


# ─── Outcome constants ──────────────────────────────────────────────
# Layer 0 gates
OUTCOME_GATE_PRICE_ACTION = "GATE_PRICE_ACTION"
OUTCOME_GATE_VOLATILITY = "GATE_VOLATILITY"
OUTCOME_GATE_SPREAD = "GATE_SPREAD"
OUTCOME_GATE_DATA_STALE = "GATE_DATA_STALE"
OUTCOME_GATE_COOLDOWN = "GATE_COOLDOWN"

# Layer 3 / score-related
OUTCOME_SCORE_BELOW_THRESHOLD = "SCORE_BELOW_THRESHOLD"

# Layer 5 safety
OUTCOME_SAFETY_FEE = "SAFETY_FEE"
OUTCOME_SAFETY_OB_STALE = "SAFETY_OB_STALE"

# Signals
OUTCOME_SIGNAL_SCALP = "SIGNAL_SCALP"
OUTCOME_SIGNAL_STRONG = "SIGNAL_STRONG"
OUTCOME_SIGNAL_EXTENDED = "SIGNAL_EXTENDED"

# Other
OUTCOME_INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
OUTCOME_BLOCKED_COMBINATION = "BLOCKED_COMBINATION"
OUTCOME_CLAUDE_NOOP = "CLAUDE_NOOP"


@dataclass
class ScoringDetail:
    """
    Full diagnostic record of one scoring evaluation cycle (v2 architecture).
    """
    outcome: str
    current_price: float

    # Layer 1 regime context (always populated when Layer 0 passes)
    htf_trend: str | None = None
    htf_strength: float | None = None
    volatility_regime: str | None = None
    session: str | None = None
    in_kill_zone: bool | None = None
    ls_ratio: float | None = None
    ls_extreme: str | None = None
    near_24h_high: bool | None = None
    near_24h_low: bool | None = None
    bias_modifier_long: float | None = None
    bias_modifier_short: float | None = None

    # Layer 0 gate diagnostics
    gate_price_action_range_pct: float | None = None
    gate_volatility_ratio: float | None = None
    gate_spread_pct: float | None = None
    gate_data_freshness_ok: bool | None = None
    gate_cooldown_remaining_s: float | None = None

    # ─── Layer 2 microstructure component scores (per direction) ────────
    # Tier 1
    score_ob_pressure_long: float | None = None
    score_ob_pressure_short: float | None = None
    score_ob_delta_flow_long: float | None = None
    score_ob_delta_flow_short: float | None = None
    score_tick_aggression_long: float | None = None
    score_tick_aggression_short: float | None = None
    score_trade_size_skew_long: float | None = None
    score_trade_size_skew_short: float | None = None
    score_spoof_long: float | None = None    # negative penalty
    score_spoof_short: float | None = None

    # Tier 2
    score_liquidation_long: float | None = None
    score_liquidation_short: float | None = None
    score_sweep_long: float | None = None
    score_sweep_short: float | None = None

    # Aggregates per direction
    long_raw_total: float | None = None
    short_raw_total: float | None = None
    long_normalized: float | None = None    # 0-100, after bias modifier
    short_normalized: float | None = None

    # Selected direction (whichever fired the signal, or higher-scoring side)
    direction: str | None = None
    raw_total: float | None = None
    normalized_score: float | None = None

    # Tier classification
    tier: str | None = None

    # The emitted signal — only set when outcome is SIGNAL_*
    brain_result: "BrainResult | None" = None

    # Layer data for chart visualisation
    liq_zones: dict | None = None       # {"buy_side": [...], "sell_side": [...], ...}
