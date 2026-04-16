"""
Safety guards that run AFTER scoring, BEFORE signal emission.
Every guard returns (passed: bool, reason: str).
"""
from __future__ import annotations

import logging
import time

from backend.config import (
    SIGNAL_COOLDOWN_S,
    BINANCE_FEE_PCT,
    FEE_VIABILITY_MULT,
    OB_STALENESS_MS,
)
from backend.brain.market_state import MarketState

logger = logging.getLogger("backend.services.scoring")

# Module-level state for frequency throttle
_last_signal_time: float = 0.0


def check_frequency_throttle() -> tuple[bool, str]:
    """Max 1 signal per SIGNAL_COOLDOWN_S seconds to prevent overtrading."""
    global _last_signal_time
    now = time.time()
    elapsed = now - _last_signal_time

    if _last_signal_time > 0 and elapsed < SIGNAL_COOLDOWN_S:
        remaining = SIGNAL_COOLDOWN_S - elapsed
        return False, f"Throttled — {remaining:.0f}s cooldown remaining"

    return True, "OK"


def mark_signal_emitted():
    """Call this after a signal is successfully emitted."""
    global _last_signal_time
    _last_signal_time = time.time()


def check_fee_viability(entry: float, tp: float) -> tuple[bool, str]:
    """Reject if TP profit doesn't clear 2.5x round-trip Binance fees."""
    profit = abs(tp - entry)
    min_viable = entry * BINANCE_FEE_PCT * FEE_VIABILITY_MULT

    if profit < min_viable:
        return False, f"Fee guard — profit ${profit:.2f} < min ${min_viable:.2f} (2.5x fees)"

    return True, "OK"


def check_orderbook_staleness(state: MarketState) -> tuple[bool, str]:
    """Reject if order book data is older than OB_STALENESS_MS."""
    age_ms = state.orderbook_age_ms()

    if age_ms > OB_STALENESS_MS:
        return False, f"OB stale — {age_ms:.0f}ms old (max {OB_STALENESS_MS}ms)"

    return True, "OK"


def run_all_safety_checks(state: MarketState, entry: float, tp: float) -> tuple[bool, str]:
    """Run all safety guards. Returns (passed, reason) for the first failure."""
    checks = [
        check_frequency_throttle(),
        check_fee_viability(entry, tp),
        check_orderbook_staleness(state),
    ]

    for passed, reason in checks:
        if not passed:
            logger.info(f"  [SAFETY BLOCK] {reason}")
            return False, reason

    return True, "OK"
