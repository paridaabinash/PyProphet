"""
Centralised enum mappings for all database SmallInteger columns.

Every column that stores a fixed set of string values is stored as a SmallInteger
in PostgreSQL for storage efficiency. This module provides the bidirectional
mapping between human-readable strings and their integer representations.

Usage:
    from backend.enums import Direction, ScoringOutcome
    val = Direction.to_int("LONG")        # → 0
    label = Direction.to_str(0)           # → "LONG"
"""
from __future__ import annotations


class _EnumMap:
    """Bidirectional int↔str mapper for a fixed set of values."""

    def __init__(self, values: list[str]):
        self._to_int: dict[str, int] = {v: i for i, v in enumerate(values)}
        self._to_str: dict[int, str] = {i: v for i, v in enumerate(values)}
        self.values = values

    def to_int(self, label: str) -> int:
        return self._to_int[label]

    def to_str(self, val: int) -> str:
        return self._to_str[val]

    def get_int(self, label: str | None) -> int | None:
        if label is None:
            return None
        return self._to_int.get(label)

    def get_str(self, val: int | None) -> str | None:
        if val is None:
            return None
        return self._to_str.get(val)


# ── Direction (LONG / SHORT) ─────────────────────────────────────────
Direction = _EnumMap(["LONG", "SHORT"])
# 0 = LONG, 1 = SHORT

# ── Signal Tier ──────────────────────────────────────────────────────
SignalTier = _EnumMap(["STRONG", "SCALP", "EXTENDED"])
# 0 = STRONG, 1 = SCALP, 2 = EXTENDED

# ── Brain Mode ───────────────────────────────────────────────────────
BrainMode = _EnumMap(["pandas", "claude"])
# 0 = pandas, 1 = claude

# ── Exchange Mode ────────────────────────────────────────────────────
ExchangeMode = _EnumMap(["testnet", "live"])
# 0 = testnet, 1 = live

# ── Trade Status ─────────────────────────────────────────────────────
TradeStatus = _EnumMap(["ACTIVE", "CLOSED_TP", "CLOSED_SL", "INVALIDATED", "CLOSED_TRAIL"])
# 0 = ACTIVE, 1 = CLOSED_TP, 2 = CLOSED_SL, 3 = INVALIDATED, 4 = CLOSED_TRAIL

# ── Scoring Outcome (v2 architecture) ────────────────────────────────
ScoringOutcome = _EnumMap([
    "SIGNAL_STRONG",          # 0
    "SIGNAL_SCALP",           # 1
    "GATE_PRICE_ACTION",      # 2
    "GATE_VOLATILITY",        # 3
    "GATE_SPREAD",            # 4
    "SCORE_BELOW_THRESHOLD",  # 5
    "GATE_COOLDOWN",          # 6
    "SAFETY_FEE",             # 7
    "SAFETY_OB_STALE",        # 8
    "INSUFFICIENT_DATA",      # 9
    "BLOCKED_COMBINATION",    # 10
    "RANDOM_SIGNAL",          # 11  (deprecated; index reserved for backward compat with historical DB rows)
    "CLAUDE_NOOP",            # 12
    "SIGNAL_EXTENDED",        # 13
    "GATE_DATA_STALE",        # 14
])

# ── Backtest Event Mode ──────────────────────────────────────────────
BacktestMode = _EnumMap(["MISSED_OPP", "SL_AUTOPSY", "NEAR_MISS"])
# 0 = MISSED_OPP, 1 = SL_AUTOPSY, 2 = NEAR_MISS

# ── Volatility Regime ────────────────────────────────────────────────
VolRegime = _EnumMap(["LOW", "MEDIUM", "HIGH"])
# 0 = LOW, 1 = MEDIUM, 2 = HIGH

# ── Time of Day Session ──────────────────────────────────────────────
TimeSession = _EnumMap(["ASIAN", "EU", "US"])
# 0 = ASIAN, 1 = EU, 2 = US

# ── Suppression Reason ───────────────────────────────────────────────
SuppressionReason = _EnumMap([
    "COOLDOWN",       # 0
    "OB_STALENESS",   # 1
    "SPREAD_GATE",    # 2
    "FEE_VIABILITY",  # 3
    "LAYER1_GATE",    # 4
    "SCORE_BELOW_THRESHOLD",  # 5  (used by near-miss mode)
])

# ── Backtest Outcome ─────────────────────────────────────────────────
BacktestOutcome = _EnumMap([
    "WOULD_TP",               # 0
    "WOULD_SL",               # 1
    "WOULD_EXPIRE",           # 2
    "MISSED_WOULD_TP",        # 3
    "MISSED_WOULD_SL",        # 4
    "MISSED_WOULD_EXPIRE",    # 5
    "NEAR_MISS_WOULD_TP",     # 6
    "NEAR_MISS_WOULD_SL",     # 7
    "NEAR_MISS_WOULD_EXPIRE", # 8
])

# ── Autopsy Variant ──────────────────────────────────────────────────
AutopsyVariant = _EnumMap(["A", "B", "C"])
# 0 = A, 1 = B, 2 = C
