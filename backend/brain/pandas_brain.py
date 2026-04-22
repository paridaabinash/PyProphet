"""
Pandas Scalp Brain — HFT-oriented scoring engine using tick-level data,
order book imbalance, and micro price action signals.

Replaces the legacy lagging-indicator engine for scalp mode.
"""
from __future__ import annotations

import logging
from collections import deque

import pandas as pd
import pandas_ta as ta

import numpy as np

from backend.config import (
    MICRO_TREND_CANDLES, MICRO_TREND_MIN_PAIRS,
    VOLATILITY_ATR_PERIOD, VOLATILITY_AVG_PERIOD,
    VOLATILITY_RATIO_MIN, VOLATILITY_RATIO_MAX,
    SPREAD_MAX_PCT,
    WEIGHT_OB_IMBALANCE, WEIGHT_TICK_MOMENTUM, WEIGHT_MICRO_SR,
    WEIGHT_CANDLE_BODY, WEIGHT_BODY_ACCEL, WEIGHT_WICK_REJECTION,
    WEIGHT_SWEEP_BONUS,
    WEIGHT_VOLUME_CONFIRM, WEIGHT_LIQUIDATION, WEIGHT_HTF_CHANNEL,
    RAW_SCORE_TOTAL,
    STRONG_THRESHOLD, SCALP_THRESHOLD,
    STRONG_TP_MULT, STRONG_SL_MULT, SCALP_TP_MULT, SCALP_SL_MULT,
    EXTENDED_SL_MULT, EXTENDED_LIQ_TP_RATIO, EXTENDED_MIN_RR,
    MIN_RANGE_PCT, TICK_WINDOW_FOR_RANGE,
    SCALP_TIME_LIMIT_S, STRONG_TIME_LIMIT_S, EXTENDED_TIME_LIMIT_S,
    LIQ_PROXIMITY_MAX_PCT,
    LIQ_OI_GROWTH_BONUS, LIQ_SCORE_THRESHOLD_FOR_EXTENDED,
    HTF_CHANNEL_CANDLES_1M, HTF_CHANNEL_BLOCK_UPPER, HTF_CHANNEL_BLOCK_LOWER,
    HTF_CHANNEL_BONUS_UPPER, HTF_CHANNEL_BONUS_LOWER,
)
from backend.brain.interface import BrainResult
from backend.brain.market_state import MarketState
from backend.brain.scoring_detail import (
    ScoringDetail,
    OUTCOME_SIGNAL_STRONG, OUTCOME_SIGNAL_SCALP, OUTCOME_SIGNAL_EXTENDED,
    OUTCOME_GATE_MICRO_TREND, OUTCOME_GATE_VOLATILITY, OUTCOME_GATE_SPREAD,
    OUTCOME_SCORE_BELOW_THRESHOLD,
    OUTCOME_SAFETY_COOLDOWN, OUTCOME_SAFETY_FEE, OUTCOME_SAFETY_OB_STALE,
    OUTCOME_INSUFFICIENT_DATA,
)
from backend.exchange.safety_locks import run_all_safety_checks, mark_signal_emitted

scoring_logger = logging.getLogger("backend.services.scoring")

# Maps safety block reason prefix → outcome constant
_SAFETY_OUTCOME_MAP = {
    "Throttled": OUTCOME_SAFETY_COOLDOWN,
    "Fee guard": OUTCOME_SAFETY_FEE,
    "OB stale": OUTCOME_SAFETY_OB_STALE,
}


class PandasScalpBrain:
    """Full HFT scalp scoring engine: Layer 1 gates + Layer 2 10-component scorer."""

    async def evaluate(self, state: MarketState, replay_mode: bool = False) -> ScoringDetail:
        df = state.get_candles_df()
        price = state.current_price

        if len(df) < MICRO_TREND_CANDLES + 10:
            return ScoringDetail(outcome=OUTCOME_INSUFFICIENT_DATA, current_price=price)

        # ─── LAYER 1: GATEKEEPERS ─────────────────────────────────────
        scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        scoring_logger.info("LAYER 1: SCALP GATEKEEPERS")
        scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        direction, mt_counts = self._gate_micro_trend(df)
        if direction is None:
            scoring_logger.info("  [RESULT] Layer 1 KILLED — No clear micro trend")
            return ScoringDetail(
                outcome=OUTCOME_GATE_MICRO_TREND,
                current_price=price,
                gate_micro_trend_hh=mt_counts["hh"],
                gate_micro_trend_hl=mt_counts["hl"],
                gate_micro_trend_ll=mt_counts["ll"],
                gate_micro_trend_lh=mt_counts["lh"],
            )

        vol_passed, vol_ratio = self._gate_volatility(df)
        if not vol_passed:
            scoring_logger.info("  [RESULT] Layer 1 KILLED — Volatility out of range")
            return ScoringDetail(
                outcome=OUTCOME_GATE_VOLATILITY,
                current_price=price,
                direction=direction,
                gate_micro_trend_hh=mt_counts["hh"],
                gate_micro_trend_hl=mt_counts["hl"],
                gate_micro_trend_ll=mt_counts["ll"],
                gate_micro_trend_lh=mt_counts["lh"],
                gate_volatility_ratio=vol_ratio,
            )

        spread_passed, spread_pct = self._gate_spread(state.orderbook_snapshots)
        if not spread_passed:
            scoring_logger.info("  [RESULT] Layer 1 KILLED — Spread too wide")
            return ScoringDetail(
                outcome=OUTCOME_GATE_SPREAD,
                current_price=price,
                direction=direction,
                gate_micro_trend_hh=mt_counts["hh"],
                gate_micro_trend_hl=mt_counts["hl"],
                gate_micro_trend_ll=mt_counts["ll"],
                gate_micro_trend_lh=mt_counts["lh"],
                gate_volatility_ratio=vol_ratio,
                gate_spread_pct=spread_pct,
            )

        scoring_logger.info(f"  [RESULT] Layer 1 PASSED — Direction: {direction}")

        # ─── LAYER 2: SCORING ENGINE ──────────────────────────────────
        scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        scoring_logger.info("LAYER 2: SCALP SCORING (110 raw pts)")
        scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        ob_score, ob_imbalance = self._score_ob_imbalance(state.orderbook_snapshots, direction)
        tick_score, tick_momentum = self._score_tick_momentum(state.tick_buffer, direction)
        liq_score, liq_result = self._score_liquidation(price, direction, state, state.get_htf_df_5m())
        sr_score = self._score_micro_swing(df, price, direction)
        body_score = self._score_candle_body(state.partial_candle, direction)
        accel_score = self._score_body_acceleration(df, direction)
        wick_score = self._score_wick_rejection(df, direction)
        volume_score = self._score_volume_confirmation(df, direction)
        channel_score, channel_data = self._score_htf_channel(df, price, direction)

        raw_total = (
            ob_score + tick_score + liq_score + sr_score + body_score +
            accel_score + wick_score + volume_score + channel_score
        )
        normalized = (raw_total / RAW_SCORE_TOTAL) * 100

        scoring_logger.info(f"  ──────────────────────────────────")
        scoring_logger.info(
            f"  RAW: {raw_total:.1f}/{RAW_SCORE_TOTAL} | "
            f"NORMALIZED: {normalized:.1f}/100"
        )

        # Shared gate/component data for all downstream returns
        base_detail = dict(
            current_price=price,
            direction=direction,
            gate_micro_trend_hh=mt_counts["hh"],
            gate_micro_trend_hl=mt_counts["hl"],
            gate_micro_trend_ll=mt_counts["ll"],
            gate_micro_trend_lh=mt_counts["lh"],
            gate_volatility_ratio=vol_ratio,
            gate_spread_pct=spread_pct,
            score_ob_imbalance=ob_score,
            score_tick_momentum=tick_score,
            score_liquidation=liq_score,
            score_micro_sr=sr_score,
            score_candle_body=body_score,
            score_body_accel=accel_score,
            score_wick_rejection=wick_score,
            score_volume_confirm=volume_score,
            score_htf_channel=channel_score,
            raw_total=raw_total,
            normalized_score=normalized,
            ob_imbalance_value=ob_imbalance,
            tick_momentum_value=tick_momentum,
            # Layer data for chart overlays — buy_side = swing highs, sell_side = swing lows
            liq_zones=liq_result,   # already a dict, pass directly
            htf_channel=channel_data,
        )

        # ─── TIER CLASSIFICATION ──────────────────────────────────────
        if normalized >= STRONG_THRESHOLD:
            tier = "STRONG"
        elif normalized >= SCALP_THRESHOLD:
            tier = "SCALP"
        else:
            scoring_logger.info(f"  [NO TRADE] Score {normalized:.1f} below {SCALP_THRESHOLD} threshold")
            return ScoringDetail(outcome=OUTCOME_SCORE_BELOW_THRESHOLD, **base_detail)

        # ─── TARGET GENERATION ────────────────────────────────────────
        tp, sl = self._generate_micro_targets(state.tick_buffer, price, direction, tier, liq_result)

        # ─── EXTENDED TIER UPGRADE ────────────────────────────────────
        # If STRONG + liquidation score high enough, try to extend TP to liq zone
        if tier == "STRONG" and liq_score >= LIQ_SCORE_THRESHOLD_FOR_EXTENDED:
            extended_tp = self._try_extend_tp(price, direction, tp, sl, liq_result)
            if extended_tp is not None:
                tp = extended_tp
                tier = "EXTENDED"
                scoring_logger.info(
                    f"  [TIER UPGRADE] STRONG → EXTENDED | "
                    f"TP extended to {tp:.2f} (liquidation target)"
                )

        # ─── SAFETY CHECKS ───────────────────────────────────────────
        # In replay_mode, skip safety checks entirely — they depend on live
        # system state (cooldown timer, OB timestamps) which is wrong for replay.
        if not replay_mode:
            passed, block_reason = run_all_safety_checks(state, price, tp)
            if not passed:
                # Map block reason to outcome constant
                outcome = OUTCOME_SAFETY_COOLDOWN
                for prefix, oc in _SAFETY_OUTCOME_MAP.items():
                    if block_reason.startswith(prefix):
                        outcome = oc
                        break
                return ScoringDetail(outcome=outcome, **base_detail)

        time_limits = {
            "EXTENDED": EXTENDED_TIME_LIMIT_S,
            "STRONG": STRONG_TIME_LIMIT_S,
            "SCALP": SCALP_TIME_LIMIT_S,
        }
        time_limit = time_limits[tier]

        reason = (
            f"OB:{ob_score:.0f} Tick:{tick_score:.0f} Liq:{liq_score:.0f} "
            f"SR:{sr_score:.0f} Body:{body_score:.0f} Accel:{accel_score:.0f} "
            f"Wick:{wick_score:.0f} Vol:{volume_score:.0f} Chan:{channel_score:.0f}"
        )

        if not replay_mode:
            scoring_logger.info(
                f"  >>> {tier} {normalized:.0f}% {direction} | "
                f"Entry: {price:.2f} | TP: {tp:.2f} | SL: {sl:.2f} | "
                f"TimeLimit: {time_limit}s"
            )
            mark_signal_emitted()

        brain_result = BrainResult(
            direction=direction,
            score=normalized,
            signal_tier=tier,
            ob_imbalance=ob_imbalance,
            tick_momentum=tick_momentum,
            entry=price,
            tp=tp,
            sl=sl,
            time_limit_s=time_limit,
            reason=reason,
        )

        outcome_map = {
            "EXTENDED": OUTCOME_SIGNAL_EXTENDED,
            "STRONG": OUTCOME_SIGNAL_STRONG,
            "SCALP": OUTCOME_SIGNAL_SCALP,
        }
        outcome = outcome_map[tier]
        return ScoringDetail(outcome=outcome, brain_result=brain_result, **base_detail)

    # ═══════════════════════════════════════════════════════════════════
    # LAYER 1: GATEKEEPERS
    # ═══════════════════════════════════════════════════════════════════

    def _gate_micro_trend(self, df: pd.DataFrame) -> tuple[str | None, dict]:
        """
        Determines short-term direction from last 5 candles using consecutive
        higher-highs/higher-lows (LONG) or lower-lows/lower-highs (SHORT).
        Requires 3-of-4 consecutive pairs matching for a clear signal.

        Returns (direction | None, counts_dict).
        """
        last_n = df.tail(MICRO_TREND_CANDLES)
        highs = last_n['high'].values
        lows = last_n['low'].values
        n = len(highs)

        hh = sum(1 for i in range(1, n) if highs[i] > highs[i - 1])
        hl = sum(1 for i in range(1, n) if lows[i] > lows[i - 1])
        lh = sum(1 for i in range(1, n) if highs[i] < highs[i - 1])
        ll = sum(1 for i in range(1, n) if lows[i] < lows[i - 1])

        counts = {"hh": hh, "hl": hl, "ll": ll, "lh": lh}
        threshold = MICRO_TREND_MIN_PAIRS  # 3 of 4

        if hh >= threshold and hl >= threshold:
            scoring_logger.info(f"  1. Micro Trend   — LONG  | HH: {hh}/4 HL: {hl}/4")
            return "LONG", counts
        elif ll >= threshold and lh >= threshold:
            scoring_logger.info(f"  1. Micro Trend   — SHORT | LL: {ll}/4 LH: {lh}/4")
            return "SHORT", counts

        scoring_logger.info(f"  1. Micro Trend   — NEUTRAL | HH:{hh} HL:{hl} LL:{ll} LH:{lh}")
        return None, counts

    def _gate_volatility(self, df: pd.DataFrame) -> tuple[bool, float | None]:
        """
        ATR ratio gate: current ATR vs 50-period average. Replaces ADX.
        Returns (passed, ratio_value).
        """
        atr_series = ta.atr(df['high'], df['low'], df['close'], length=VOLATILITY_ATR_PERIOD)
        if atr_series is None or atr_series.empty:
            scoring_logger.info("  2. Volatility    — FAILED | No ATR data")
            return False, None

        atr_current = atr_series.iloc[-1]
        atr_avg = atr_series.rolling(VOLATILITY_AVG_PERIOD).mean().iloc[-1]

        if pd.isna(atr_current) or pd.isna(atr_avg) or atr_avg == 0:
            scoring_logger.info("  2. Volatility    — FAILED | ATR data insufficient")
            return False, None

        ratio = atr_current / atr_avg

        if ratio < VOLATILITY_RATIO_MIN:
            scoring_logger.info(f"  2. Volatility    — FAILED | Ratio {ratio:.2f} < {VOLATILITY_RATIO_MIN} (too quiet)")
            return False, ratio
        if ratio > VOLATILITY_RATIO_MAX:
            scoring_logger.info(f"  2. Volatility    — FAILED | Ratio {ratio:.2f} > {VOLATILITY_RATIO_MAX} (flash spike)")
            return False, ratio

        scoring_logger.info(f"  2. Volatility    — PASSED | Ratio {ratio:.2f} in [{VOLATILITY_RATIO_MIN}, {VOLATILITY_RATIO_MAX}]")
        return True, ratio

    def _gate_spread(self, snapshots: deque) -> tuple[bool, float | None]:
        """
        Reject if bid-ask spread is abnormally wide.
        Returns (passed, spread_pct).
        """
        if not snapshots:
            scoring_logger.info("  3. Spread Gate   — FAILED | No order book data")
            return False, None

        latest = snapshots[-1]
        if not latest["bids"] or not latest["asks"]:
            scoring_logger.info("  3. Spread Gate   — FAILED | Empty order book")
            return False, None

        best_bid = latest["bids"][0][0]
        best_ask = latest["asks"][0][0]

        if best_bid == 0:
            return False, None

        spread_pct = (best_ask - best_bid) / best_bid * 100

        if spread_pct > SPREAD_MAX_PCT:
            scoring_logger.info(f"  3. Spread Gate   — FAILED | Spread {spread_pct:.4f}% > {SPREAD_MAX_PCT}%")
            return False, spread_pct

        scoring_logger.info(f"  3. Spread Gate   — PASSED | Spread {spread_pct:.4f}%")
        return True, spread_pct

    # ═══════════════════════════════════════════════════════════════════
    # LAYER 2: SCORING COMPONENTS
    # ═══════════════════════════════════════════════════════════════════

    def _score_ob_imbalance(self, snapshots: deque, direction: str) -> tuple[float, float]:
        """
        Order Book Imbalance (25 pts).
        Averages last 3 snapshots to resist spoofing.
        """
        if len(snapshots) < 2:
            scoring_logger.info(f"  OB Imbalance     — 0/{WEIGHT_OB_IMBALANCE} pts | Insufficient snapshots")
            return 0.0, 0.0

        imbalances = []
        for snap in snapshots:
            bid_vol = sum(qty for _, qty in snap["bids"])
            ask_vol = sum(qty for _, qty in snap["asks"])
            total = bid_vol + ask_vol
            if total > 0:
                imbalances.append((bid_vol - ask_vol) / total)
            else:
                imbalances.append(0.0)

        avg_imbalance = sum(imbalances) / len(imbalances)

        if direction == "LONG":
            score = max(0, avg_imbalance) * WEIGHT_OB_IMBALANCE
        else:
            score = max(0, -avg_imbalance) * WEIGHT_OB_IMBALANCE

        score = min(score, WEIGHT_OB_IMBALANCE)
        scoring_logger.info(f"  OB Imbalance     — {score:.1f}/{WEIGHT_OB_IMBALANCE} pts | Imbalance: {avg_imbalance:+.3f}")
        return score, avg_imbalance

    def _score_tick_momentum(self, tick_buffer: deque, direction: str) -> tuple[float, float]:
        """
        Tick Momentum (20 pts).
        Measures price acceleration using bounded formula to avoid divide-by-zero.
        """
        ticks = list(tick_buffer)
        if len(ticks) < 10:
            scoring_logger.info(f"  Tick Momentum    — 0/{WEIGHT_TICK_MOMENTUM} pts | Insufficient ticks ({len(ticks)})")
            return 0.0, 0.0

        prices = [t["price"] for t in ticks[-20:]]
        mid = len(prices) // 2

        early_move = prices[mid] - prices[0]
        late_move = prices[-1] - prices[mid]

        total_move = abs(late_move) + abs(early_move)
        if total_move < 0.01:
            scoring_logger.info(f"  Tick Momentum    — 0/{WEIGHT_TICK_MOMENTUM} pts | Negligible movement")
            return 0.0, late_move

        acceleration = (abs(late_move) - abs(early_move)) / total_move

        direction_aligned = (
            (late_move > 0 and direction == "LONG") or
            (late_move < 0 and direction == "SHORT")
        )

        if not direction_aligned:
            scoring_logger.info(f"  Tick Momentum    — 0/{WEIGHT_TICK_MOMENTUM} pts | Against direction")
            return 0.0, late_move

        score = max(0, acceleration) * WEIGHT_TICK_MOMENTUM
        score = min(score, WEIGHT_TICK_MOMENTUM)
        scoring_logger.info(f"  Tick Momentum    — {score:.1f}/{WEIGHT_TICK_MOMENTUM} pts | Accel: {acceleration:+.3f}")
        return score, late_move

    def _score_micro_swing(self, df: pd.DataFrame, price: float, direction: str) -> float:
        """
        Micro Swing S/R (15 pts).
        Price near swing low = good for LONG, near swing high = good for SHORT.
        """
        recent = df.tail(10)
        swing_high = recent['high'].max()
        swing_low = recent['low'].min()
        price_range = swing_high - swing_low

        if price_range == 0:
            scoring_logger.info(f"  Micro Swing S/R  — 0/{WEIGHT_MICRO_SR} pts | Zero range")
            return 0.0

        if direction == "LONG":
            distance = (price - swing_low) / price_range
            if distance <= 0.15:
                score = WEIGHT_MICRO_SR
            elif distance <= 0.30:
                score = WEIGHT_MICRO_SR * 0.5
            else:
                score = 0.0
        else:
            distance = (swing_high - price) / price_range
            if distance <= 0.15:
                score = WEIGHT_MICRO_SR
            elif distance <= 0.30:
                score = WEIGHT_MICRO_SR * 0.5
            else:
                score = 0.0

        scoring_logger.info(f"  Micro Swing S/R  — {score:.1f}/{WEIGHT_MICRO_SR} pts | Distance: {distance:.2f}")
        return score

    def _score_candle_body(self, partial_candle: dict | None, direction: str) -> float:
        """
        Candle Body Pressure (10 pts).
        Strong body with small wick = conviction move.
        """
        if not partial_candle:
            scoring_logger.info(f"  Candle Body      — 0/{WEIGHT_CANDLE_BODY} pts | No partial candle")
            return 0.0

        open_ = partial_candle["open"]
        high = partial_candle["high"]
        low = partial_candle["low"]
        close = partial_candle["close"]

        total_range = high - low
        if total_range == 0:
            scoring_logger.info(f"  Candle Body      — 0/{WEIGHT_CANDLE_BODY} pts | Zero range")
            return 0.0

        body = abs(close - open_)
        body_ratio = body / total_range

        is_bullish = close > open_
        is_bearish = close < open_

        if (direction == "LONG" and is_bullish) or (direction == "SHORT" and is_bearish):
            score = body_ratio * WEIGHT_CANDLE_BODY
        else:
            score = 0.0

        scoring_logger.info(f"  Candle Body      — {score:.1f}/{WEIGHT_CANDLE_BODY} pts | Ratio: {body_ratio:.2f}")
        return score

    def _score_body_acceleration(self, df: pd.DataFrame, direction: str) -> float:
        """
        Body Acceleration (10 pts).
        Are candle bodies getting bigger (acceleration) or smaller (exhaustion)?
        """
        last_5 = df.tail(5)
        bodies = abs(last_5['close'] - last_5['open'])

        early_avg = bodies.iloc[:2].mean()
        late_avg = bodies.iloc[3:].mean()

        if early_avg == 0:
            scoring_logger.info(f"  Body Accel       — 0/{WEIGHT_BODY_ACCEL} pts | No early body data")
            return 0.0

        accel_ratio = late_avg / early_avg

        last_candle = last_5.iloc[-1]
        aligned = (
            (direction == "LONG" and last_candle['close'] > last_candle['open']) or
            (direction == "SHORT" and last_candle['close'] < last_candle['open'])
        )

        if not aligned or accel_ratio < 1.0:
            scoring_logger.info(f"  Body Accel       — 0/{WEIGHT_BODY_ACCEL} pts | Ratio: {accel_ratio:.2f} aligned: {aligned}")
            return 0.0

        score = min(1.0, (accel_ratio - 1.0)) * WEIGHT_BODY_ACCEL
        scoring_logger.info(f"  Body Accel       — {score:.1f}/{WEIGHT_BODY_ACCEL} pts | Ratio: {accel_ratio:.2f}")
        return score

    def _score_wick_rejection(self, df: pd.DataFrame, direction: str) -> float:
        """
        Wick Rejection (8 pts).
        Long lower wicks = buyers rejecting lower prices = bullish.
        Long upper wicks = sellers rejecting higher prices = bearish.
        """
        last_3 = df.tail(3)
        total_ranges = last_3['high'] - last_3['low']

        safe_ranges = total_ranges.replace(0, 1)

        lower_wicks = last_3[['open', 'close']].min(axis=1) - last_3['low']
        upper_wicks = last_3['high'] - last_3[['open', 'close']].max(axis=1)

        if direction == "LONG":
            avg_ratio = (lower_wicks / safe_ranges).mean()
        else:
            avg_ratio = (upper_wicks / safe_ranges).mean()

        score = avg_ratio * WEIGHT_WICK_REJECTION
        score = min(score, WEIGHT_WICK_REJECTION)

         # ── Liquidity Sweep Bonus (new) ────────────────────────────────────
        sweep_bonus = 0.0
        if len(df) >= 6:
            current = df.iloc[-1]
            prior_5 = df.iloc[-6:-1]
            body_bearish = current['close'] < current['open']
            body_bullish = current['close'] > current['open']

            if direction == "SHORT":
                if current['high'] > prior_5['high'].max() and body_bearish:
                    sweep_bonus = WEIGHT_SWEEP_BONUS
                    scoring_logger.info(
                        f"  Sweep Bonus      — SHORT confirmed | "
                        f"Swept ${prior_5['high'].max():.0f}"
                    )

            elif direction == "LONG":
                if current['low'] < prior_5['low'].min() and body_bullish:
                    sweep_bonus = WEIGHT_SWEEP_BONUS
                    scoring_logger.info(
                        f"  Sweep Bonus      — LONG confirmed | "
                        f"Swept ${prior_5['low'].min():.0f}"
                    )

        total = score + sweep_bonus
        scoring_logger.info(
            f"  Wick Rejection   — {score:.1f}/{WEIGHT_WICK_REJECTION} pts | "
            f"Ratio: {avg_ratio:.2f} | Sweep bonus: {sweep_bonus:.0f}"
        )
        return total

    def _score_volume_confirmation(self, df: pd.DataFrame, direction: str) -> float:
        """
        Volume Confirmation (7 pts).
        Volume should be higher on candles moving in our direction.
        """
        last_5 = df.tail(5)
        is_bullish = last_5['close'] > last_5['open']

        up_volume = last_5.loc[is_bullish, 'volume'].mean() if is_bullish.any() else 0
        down_volume = last_5.loc[~is_bullish, 'volume'].mean() if (~is_bullish).any() else 0

        if direction == "LONG":
            if down_volume == 0:
                ratio = 2.0
            else:
                ratio = up_volume / (down_volume + 1e-10)
        else:
            if up_volume == 0:
                ratio = 2.0
            else:
                ratio = down_volume / (up_volume + 1e-10)

        score = min(1.0, ratio / 2.0) * WEIGHT_VOLUME_CONFIRM
        scoring_logger.info(f"  Volume Confirm   — {score:.1f}/{WEIGHT_VOLUME_CONFIRM} pts | Ratio: {ratio:.2f}")
        return score

    def _find_htf_liquidity_levels(
        self, df: pd.DataFrame, swing_n: int = 5
    ) -> tuple[list[float], list[float]]:
        """
        Identify buy-side and sell-side liquidity from swing points.

        swing_n: candles required on each side to confirm a pivot.
        With 5m candles and swing_n=5, each level is confirmed by
        25 minutes of price action on each side — avoids noise.
        Use swing_n=10 for stronger structural levels only.

        Buy-side  = swing highs (short traders' stops sit just above these)
        Sell-side = swing lows  (long traders' stops sit just below these)
        """
        buy_side:  list[float] = []
        sell_side: list[float] = []

        highs = df['high'].values
        lows  = df['low'].values

        for i in range(swing_n, len(df) - swing_n):
            # Swing high: highest in a window of (2*swing_n + 1) candles
            if highs[i] == highs[i - swing_n : i + swing_n + 1].max():
                buy_side.append(float(highs[i]))

            # Swing low: lowest in same window
            if lows[i] == lows[i - swing_n : i + swing_n + 1].min():
                sell_side.append(float(lows[i]))

        return buy_side, sell_side

    def _distance_to_score(self, distance_pct: float) -> float:
        """
        Linear decay: 1.0 at 0% distance → 0.0 at LIQ_PROXIMITY_MAX_PCT (2%).
        Smooth — no arbitrary step tiers.
        """
        if distance_pct >= LIQ_PROXIMITY_MAX_PCT:
            return 0.0
        return 1.0 - (distance_pct / LIQ_PROXIMITY_MAX_PCT)

    def _score_liquidation(
        self,
        price:     float,
        direction: str,
        state:     MarketState,
        df:        pd.DataFrame,    # 5m candles from state.get_htf_df_5m()
    ) -> tuple[float, dict]:
        """
        Liquidation Proximity (15 pts).

        Uses HTF swing highs/lows as fixed anchors for real stop/liquidation clusters.
        Two-sided scoring per direction:

        LONG:
          Primary   (0.6 weight) — sell-side level BELOW price.
            A swing low below means long traders placed stops just under it.
            Price sitting above it = those stops haven't fired = structural support.
            The closer price is to that swept level, the stronger the bounce fuel.

          Secondary (0.4 weight) — buy-side level ABOVE price.
            An unswept swing high above = short traders' stops clustered just above it.
            Acts as a magnet — if price approaches, those stops fire as market buys,
            accelerating the move. Scored lower than foundation because it is a
            future target, not a confirmed support.

        SHORT:
          Primary   (0.6 weight) — buy-side level ABOVE price  (mirror of LONG logic)
          Secondary (0.4 weight) — sell-side level BELOW price (mirror of LONG logic)

        The 0.6 / 0.4 split ensures the trade always needs a structural foundation
        beneath/above it to score well. The secondary magnet alone cannot push the
        score high enough to fire a signal without the foundation.
        """
        result = {
            "buy_side":      [],     # all detected swing highs
            "sell_side":     [],     # all detected swing lows
            "nearest_below": None,   # closest level below price (sell-side)
            "nearest_above": None,   # closest level above price (buy-side)
            "below_score":   0.0,    # points contributed by the below level
            "above_score":   0.0,    # points contributed by the above level
            "final_score":   0.0,    # after OI bonus and cap
        }

        # ── Step 1: Detect swing levels ───────────────────────────────────────────
        # swing_n=5 on 5m candles = level confirmed by 25 minutes on each side.
        # If you later add a dedicated 15m/1h HTF feed to MarketState, pass that
        # df here instead and reduce swing_n back to 3.
        buy_side, sell_side = self._find_htf_liquidity_levels(df, swing_n=5)

        if not buy_side and not sell_side:
            scoring_logger.info(
                f"  Liquidation      — 0/{WEIGHT_LIQUIDATION} pts | No swing levels found"
            )
            return 0.0, result

        result["buy_side"]  = buy_side
        result["sell_side"] = sell_side

        # ── Step 2: Foundation score (primary — 0.6 weight) ──────────────────────
        below_score   = 0.0
        above_score   = 0.0
        nearest_below = None
        nearest_above = None

        if direction == "LONG":
            # Primary: sell-side (swing lows) BELOW — structural support
            candidates = [l for l in sell_side if l < price]
            if candidates:
                nearest_below = max(candidates)          # closest swing low below price
                dist = (price - nearest_below) / price
                below_score = self._distance_to_score(dist) * WEIGHT_LIQUIDATION * 0.6

            # Secondary: buy-side (swing highs) ABOVE — short-stop magnet
            candidates = [l for l in buy_side if l > price]
            if candidates:
                nearest_above = min(candidates)          # closest swing high above price
                dist = (nearest_above - price) / price
                above_score = self._distance_to_score(dist) * WEIGHT_LIQUIDATION * 0.4

        elif direction == "SHORT":
            # Primary: buy-side (swing highs) ABOVE — structural resistance
            candidates = [l for l in buy_side if l > price]
            if candidates:
                nearest_above = min(candidates)          # closest swing high above price
                dist = (nearest_above - price) / price
                above_score = self._distance_to_score(dist) * WEIGHT_LIQUIDATION * 0.6

            # Secondary: sell-side (swing lows) BELOW — long-stop magnet
            candidates = [l for l in sell_side if l < price]
            if candidates:
                nearest_below = max(candidates)          # closest swing low below price
                dist = (price - nearest_below) / price
                below_score = self._distance_to_score(dist) * WEIGHT_LIQUIDATION * 0.4

        result["nearest_below"] = nearest_below
        result["nearest_above"] = nearest_above
        result["below_score"]   = round(below_score, 2)
        result["above_score"]   = round(above_score, 2)

        score = below_score + above_score

        # ── Step 3: OI growth bonus ───────────────────────────────────────────────
        # More open interest = more positions available to cascade at these levels.
        # Applied as a multiplier only when a base score already exists —
        # OI growth cannot manufacture a signal from zero structural evidence.
        if score > 0 and len(state.oi_history) >= 5:
            oldest = state.oi_history[-5]
            if oldest > 0:
                oi_trend = state.oi_history[-1] / oldest
                if oi_trend > 1.02:
                    score *= LIQ_OI_GROWTH_BONUS

        score = min(score, WEIGHT_LIQUIDATION)
        result["final_score"] = round(score, 2)

        # ── Logging ───────────────────────────────────────────────────────────────
        below_str = (
            f"${nearest_below:.0f} ({(price - nearest_below) / price * 100:.2f}%) "
            f"[{below_score:.1f}pt]"
            if nearest_below else "none"
        )
        above_str = (
            f"${nearest_above:.0f} ({(nearest_above - price) / price * 100:.2f}%) "
            f"[{above_score:.1f}pt]"
            if nearest_above else "none"
        )
        scoring_logger.info(
            f"  Liquidation      — {score:.1f}/{WEIGHT_LIQUIDATION} pts | "
            f"Below: {below_str} | Above: {above_str}"
        )
        return score, result

    def _score_htf_channel(self, df: pd.DataFrame, price: float, direction: str) -> tuple[float, dict | None]:
        """
        HTF Trend Channel Position (5 pts).
        Fits a linear regression to recent 1m candles (simulating a 15m channel)
        and scores based on where price sits in the channel.
        LONG near bottom = good. SHORT near top = good.
        Can also BLOCK trades at channel extremes.

        Returns (score, channel_data) where channel_data contains the band geometry.
        """
        if len(df) < HTF_CHANNEL_CANDLES_1M:
            scoring_logger.info(f"  HTF Channel      — 0/{WEIGHT_HTF_CHANNEL} pts | Insufficient data")
            return 0.0, None

        closes = df.tail(HTF_CHANNEL_CANDLES_1M)['close'].values
        x = np.arange(len(closes))

        try:
            coeffs = np.polyfit(x, closes, 1)
            slope, intercept = coeffs[0], coeffs[1]
        except (np.linalg.LinAlgError, ValueError):
            scoring_logger.info(f"  HTF Channel      — 0/{WEIGHT_HTF_CHANNEL} pts | Regression failed")
            return 0.0, None

        fitted = slope * x + intercept
        residuals = closes - fitted
        std = np.std(residuals)

        if std == 0:
            scoring_logger.info(f"  HTF Channel      — 0/{WEIGHT_HTF_CHANNEL} pts | Zero std")
            return 0.0, None

        # Project channel boundaries to current bar
        current_fit = slope * len(closes) + intercept
        upper = current_fit + 2 * std
        lower = current_fit - 2 * std

        # Build channel geometry for chart overlay
        channel_data = {
            "upper": round(float(upper), 2),
            "lower": round(float(lower), 2),
            "midline": round(float(current_fit), 2),
            "slope": round(float(slope), 4),
        }

        channel_range = upper - lower
        if channel_range == 0:
            return 0.0, channel_data

        position = (price - lower) / channel_range
        position = max(0.0, min(1.0, position))

        if direction == "LONG":
            if position > HTF_CHANNEL_BLOCK_UPPER:
                scoring_logger.info(
                    f"  HTF Channel      — 0/{WEIGHT_HTF_CHANNEL} pts | "
                    f"LONG blocked at top ({position:.2f})"
                )
                return 0.0, channel_data
            elif position < HTF_CHANNEL_BONUS_LOWER:
                score = WEIGHT_HTF_CHANNEL
            else:
                score = WEIGHT_HTF_CHANNEL * 0.5
        else:  # SHORT
            if position < HTF_CHANNEL_BLOCK_LOWER:
                scoring_logger.info(
                    f"  HTF Channel      — 0/{WEIGHT_HTF_CHANNEL} pts | "
                    f"SHORT blocked at bottom ({position:.2f})"
                )
                return 0.0, channel_data
            elif position > HTF_CHANNEL_BONUS_UPPER:
                score = WEIGHT_HTF_CHANNEL
            else:
                score = WEIGHT_HTF_CHANNEL * 0.5

        scoring_logger.info(
            f"  HTF Channel      — {score:.1f}/{WEIGHT_HTF_CHANNEL} pts | "
            f"Position: {position:.2f} | Slope: {slope:.2f}/bar"
        )
        return score, channel_data

    # ═══════════════════════════════════════════════════════════════════
    # TARGET GENERATION
    # ═══════════════════════════════════════════════════════════════════

    def _generate_micro_targets(
        self,
        tick_buffer: deque,
        entry:       float,
        direction:   str,
        tier:        str,
        liq_result:  dict,
    ) -> tuple[float, float]:
        """
        TP/SL generation using tick volatility as the floor and liquidation
        structure as the anchor.

        Priority:
          1. Structural TP — nearest swing high above (LONG) or swing low below (SHORT),
             placed at EXTENDED_LIQ_TP_RATIO (80%) of the distance to avoid setting TP
             directly at a defended level.
          2. Structural SL — nearest swing low below (LONG) or swing high above (SHORT),
             placed 0.05% beyond the level so a single wick doesn't stop out.
          3. RR validation — structural targets only accepted if RR >= EXTENDED_MIN_RR.
          4. Wick-out guard — structural SL rejected if tighter than 30% of micro_range
             (prevents SL being so close that normal candle noise triggers it).
          5. Tick-based fallback — used for TP or SL individually if structural
             equivalent fails any check. Not an all-or-nothing fallback.
        """
        # ── Tick-based floor ──────────────────────────────────────────────────────
        ticks = list(tick_buffer)
        if len(ticks) >= TICK_WINDOW_FOR_RANGE:
            recent_prices = [t["price"] for t in ticks[-TICK_WINDOW_FOR_RANGE:]]
        else:
            recent_prices = [t["price"] for t in ticks]

        micro_range = (
            max(recent_prices) - min(recent_prices)
            if recent_prices else entry * MIN_RANGE_PCT
        )
        micro_range = max(micro_range, entry * MIN_RANGE_PCT)

        if tier == "STRONG":
            tp_mult, sl_mult = STRONG_TP_MULT, STRONG_SL_MULT
        else:
            tp_mult, sl_mult = SCALP_TP_MULT, SCALP_SL_MULT

        # Tick-based baseline — used as fallback for either TP or SL
        if direction == "LONG":
            base_tp = entry + (micro_range * tp_mult)
            base_sl = entry - (micro_range * sl_mult)
        else:
            base_tp = entry - (micro_range * tp_mult)
            base_sl = entry + (micro_range * sl_mult)

        buy_side  = liq_result.get("buy_side",  [])
        sell_side = liq_result.get("sell_side", [])

        # No structural data — return tick-based immediately
        if not buy_side and not sell_side:
            scoring_logger.info(
                f"  Targets          — TP: {base_tp:.2f} | SL: {base_sl:.2f} | "
                f"Method: tick_only (no structural levels)"
            )
            return base_tp, base_sl

        # ── Structural TP ─────────────────────────────────────────────────────────
        # LONG TP target: nearest swing high above entry.
        #   Shorts have stops just above this level. When price breaks through,
        #   those stops fire as market buys — cascading the move further.
        #   Place at 80% of the distance so TP is hit before the level itself
        #   is fully defended by the remaining shorts.
        #
        # SHORT TP target: nearest swing low below entry (mirror logic).
        structural_tp = None

        if direction == "LONG":
            tp_candidates = [l for l in buy_side if l > entry]
            if tp_candidates:
                nearest_above = min(tp_candidates)
                structural_tp = entry + (nearest_above - entry) * EXTENDED_LIQ_TP_RATIO

        else:
            tp_candidates = [l for l in sell_side if l < entry]
            if tp_candidates:
                nearest_below = max(tp_candidates)
                structural_tp = entry - (entry - nearest_below) * EXTENDED_LIQ_TP_RATIO

        # ── Structural SL ─────────────────────────────────────────────────────────
        # LONG SL anchor: nearest swing low below entry.
        #   Place SL 0.05% below it — if price closes below this swing low,
        #   the support structure is broken and the trade thesis is invalid.
        #
        # SHORT SL anchor: nearest swing high above entry (mirror logic).
        structural_sl = None

        if direction == "LONG":
            sl_candidates = [l for l in sell_side if l < entry]
            if sl_candidates:
                nearest_below = max(sl_candidates)
                structural_sl = nearest_below * (1 - 0.0005)

        else:
            sl_candidates = [l for l in buy_side if l > entry]
            if sl_candidates:
                nearest_above = min(sl_candidates)
                structural_sl = nearest_above * (1 + 0.0005)

        # ── Select final TP ───────────────────────────────────────────────────────
        # Use structural TP only if RR >= EXTENDED_MIN_RR when combined with
        # whichever SL will be used. Falls back to tick-based TP individually.
        final_tp = base_tp
        tp_method = "tick_based"

        if structural_tp is not None:
            sl_for_rr = structural_sl if structural_sl is not None else base_sl
            sl_dist   = abs(entry - sl_for_rr)
            tp_dist   = abs(structural_tp - entry)

            if sl_dist > 0 and tp_dist / sl_dist >= EXTENDED_MIN_RR:
                final_tp  = structural_tp
                tp_method = "structural"

        # ── Select final SL ───────────────────────────────────────────────────────
        # Use structural SL only if it is not tighter than 30% of micro_range.
        # Below that threshold, a single candle wick stops the trade out before
        # the setup has time to develop — tick-based SL is safer in that case.
        final_sl = base_sl
        sl_method = "tick_based"

        if structural_sl is not None:
            min_sl_dist = micro_range * 0.3
            if abs(entry - structural_sl) >= min_sl_dist:
                final_sl  = structural_sl
                sl_method = "structural"

        scoring_logger.info(
            f"  Targets          — TP: {final_tp:.2f} ({tp_method}) | "
            f"SL: {final_sl:.2f} ({sl_method}) | "
            f"RR: {abs(final_tp - entry) / abs(entry - final_sl):.2f}"
            if abs(entry - final_sl) > 0 else
            f"  Targets          — TP: {final_tp:.2f} | SL: {final_sl:.2f} | RR: N/A"
        )
        return final_tp, final_sl