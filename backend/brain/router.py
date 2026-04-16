"""
Brain Router — delegates to the active brain module based on current mode.
Supports hot-switching at runtime via config.set_mode().
"""
from __future__ import annotations

import logging

from backend.brain.interface import BrainInterface
from backend.brain.market_state import MarketState
from backend.brain.scoring_detail import ScoringDetail, OUTCOME_BLOCKED_COMBINATION
from backend.config import get_brain_mode, get_exchange_mode, BLOCKED_COMBINATIONS

logger = logging.getLogger("backend.services.scoring")

# Lazy-loaded brain instances
_brains: dict[str, BrainInterface] = {}


def _get_or_create_brain(mode: str) -> BrainInterface:
    """Lazy-instantiate brain modules on first use."""
    if mode not in _brains:
        if mode == "pandas":
            from backend.brain.pandas_brain import PandasScalpBrain
            _brains[mode] = PandasScalpBrain()
        elif mode == "claude":
            from backend.brain.claude_brain import ClaudeBrain
            _brains[mode] = ClaudeBrain()
        elif mode == "random":
            from backend.brain.random_brain import RandomBrain
            _brains[mode] = RandomBrain()
        else:
            raise ValueError(f"Unknown brain mode: {mode}")
    return _brains[mode]


async def evaluate(state: MarketState) -> ScoringDetail:
    """
    Route to the currently active brain based on config state.
    Always returns ScoringDetail — never None.
    ScoringDetail.brain_result is set only when a signal is emitted.
    """
    brain_mode = get_brain_mode()
    exchange_mode = get_exchange_mode()

    if (brain_mode, exchange_mode) in BLOCKED_COMBINATIONS:
        logger.warning(f"BLOCKED: {brain_mode} + {exchange_mode} is not permitted")
        return ScoringDetail(
            outcome=OUTCOME_BLOCKED_COMBINATION,
            current_price=state.current_price,
        )

    brain = _get_or_create_brain(brain_mode)
    return await brain.evaluate(state)
