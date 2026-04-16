"""
Claude Brain — LLM-based signal generation for Intraday mode.
Uses Anthropic API (Haiku 4.5) with prompt caching.

NOTE: This is a stub. Claude Brain is designed for intraday (15min–multi-hour)
trades, NOT sub-minute scalping. It uses the legacy scoring inputs (1H EMA,
RSI, ATR) rather than tick-level data.
"""
from __future__ import annotations

import logging

from backend.brain.market_state import MarketState
from backend.brain.scoring_detail import ScoringDetail, OUTCOME_CLAUDE_NOOP, OUTCOME_INSUFFICIENT_DATA
from backend.config import ANTHROPIC_API_KEY

scoring_logger = logging.getLogger("backend.services.scoring")


class ClaudeBrain:
    """
    Claude AI signal generator — Intraday mode.
    Sends pre-computed indicators to Claude and parses JSON response.
    """

    async def evaluate(self, state: MarketState) -> ScoringDetail:
        if not ANTHROPIC_API_KEY:
            scoring_logger.warning("[CLAUDE] No ANTHROPIC_API_KEY configured — skipping")
            return ScoringDetail(outcome=OUTCOME_INSUFFICIENT_DATA, current_price=state.current_price)

        # TODO: Implement full Claude integration
        # 1. Build prompt with: price, 1H EMA regime, RSI, ATR, MACD, VWAP
        # 2. Send to Anthropic API with prompt caching
        # 3. Parse JSON response into BrainResult
        # 4. Validate score threshold

        scoring_logger.info("[CLAUDE] Brain not yet implemented — returning noop")
        return ScoringDetail(outcome=OUTCOME_CLAUDE_NOOP, current_price=state.current_price)
