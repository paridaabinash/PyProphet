"""
Random Brain — Dev-only signal generator for UI/DB testing.
Produces randomized signals matching the BrainResult interface.
NEVER allowed on Live exchange.
"""
from __future__ import annotations

import random
import logging

from backend.brain.interface import BrainResult
from backend.brain.market_state import MarketState
from backend.brain.scoring_detail import ScoringDetail, OUTCOME_RANDOM_SIGNAL, OUTCOME_INSUFFICIENT_DATA

scoring_logger = logging.getLogger("backend.services.scoring")


class RandomBrain:
    """Generates random BUY/SELL/HOLD signals for testing the full pipeline."""

    async def evaluate(self, state: MarketState) -> ScoringDetail:
        if state.current_price == 0:
            return ScoringDetail(outcome=OUTCOME_INSUFFICIENT_DATA, current_price=0.0)

        price = state.current_price

        # 30% chance of HOLD (no signal)
        action = random.choices(["LONG", "SHORT", "HOLD"], weights=[35, 35, 30])[0]
        if action == "HOLD":
            scoring_logger.info("[RANDOM] Rolled HOLD — no signal")
            return ScoringDetail(outcome=OUTCOME_RANDOM_SIGNAL, current_price=price)

        score = round(random.uniform(55, 95), 1)
        tier = "STRONG" if score >= 75 else "SCALP"

        spread = price * random.uniform(0.001, 0.005)
        if action == "LONG":
            tp = price + spread * 2
            sl = price - spread
        else:
            tp = price - spread * 2
            sl = price + spread

        reason = "[RANDOM DEV SIGNAL — NOT A REAL TRADE]"

        scoring_logger.info(
            f"[RANDOM] {tier} {score:.0f}% {action} | "
            f"Entry: {price:.2f} | TP: {tp:.2f} | SL: {sl:.2f}"
        )

        brain_result = BrainResult(
            direction=action,
            score=score,
            signal_tier=tier,
            ob_imbalance=round(random.uniform(-1, 1), 3),
            tick_momentum=round(random.uniform(-5, 20), 1),
            entry=price,
            tp=tp,
            sl=sl,
            time_limit_s=180,
            reason=reason,
        )

        return ScoringDetail(
            outcome=OUTCOME_RANDOM_SIGNAL,
            current_price=price,
            direction=action,
            normalized_score=score,
            brain_result=brain_result,
        )
