"""
Layer 5 — Safety guards. Cooldown moved to Layer 0 in v2; this module now
exposes:
  * cooldown timer state (last_signal_time / mark_signal_emitted) — used by
    Layer 0 to fail-fast before scoring
  * fee viability check — TP profit must clear 2.5x round-trip Binance fees
  * orderbook freshness check — re-verified at signal emission

Each check returns (passed: bool, reason: str).
"""
from __future__ import annotations

import logging

from backend.config import (
    BINANCE_FEE_PCT,
    FEE_VIABILITY_MULT,
    OB_STALENESS_MS,
)
from backend.brain.market_state import MarketState
from backend.core import clock

logger = logging.getLogger("backend.services.scoring")

# Module-level state for the post-signal cooldown timer
_last_signal_time: float = 0.0


def last_signal_time() -> float:
    return _last_signal_time


def mark_signal_emitted() -> None:
    """Call this after a signal is successfully emitted to start the cooldown."""
    global _last_signal_time
    _last_signal_time = clock.get().time()


def reset_cooldown() -> None:
    """Reset the cooldown timer — called by ReplayDriver before each replay job
    so prior live signals don't bleed in and gate the first replay tick."""
    global _last_signal_time
    _last_signal_time = 0.0


def check_fee_viability(entry: float, tp: float) -> tuple[bool, str]:
    """Reject if TP profit doesn't clear FEE_VIABILITY_MULT × round-trip fees."""
    profit = abs(tp - entry)
    min_viable = entry * BINANCE_FEE_PCT * FEE_VIABILITY_MULT
    if profit < min_viable:
        return False, f"Fee guard — profit ${profit:.2f} < min ${min_viable:.2f} ({FEE_VIABILITY_MULT}x fees)"
    return True, "OK"


def check_orderbook_staleness(state: MarketState) -> tuple[bool, str]:
    """Reject if order book data is older than OB_STALENESS_MS at emission time."""
    age_ms = state.orderbook_age_ms()
    if age_ms > OB_STALENESS_MS:
        return False, f"OB stale — {age_ms:.0f}ms old (max {OB_STALENESS_MS}ms)"
    return True, "OK"
