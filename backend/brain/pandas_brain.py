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
    WEIGHT_VOLUME_CONFIRM, WEIGHT_LIQUIDATION, WEIGHT_HTF_CHANNEL,
    RAW_SCORE_TOTAL,
    STRONG_THRESHOLD, SCALP_THRESHOLD,
    STRONG_TP_MULT, STRONG_SL_MULT, SCALP_TP_MULT, SCALP_SL_MULT,
    EXTENDED_SL_MULT, EXTENDED_LIQ_TP_RATIO, EXTENDED_MIN_RR,
    MIN_RANGE_PCT, TICK_WINDOW_FOR_RANGE,
    SCALP_TIME_LIMIT_S, STRONG_TIME_LIMIT_S, EXTENDED_TIME_LIMIT_S,
    LIQ_LEVERAGE_TIERS, LIQ_MAINTENANCE_MARGIN, LIQ_PROXIMITY_MAX_PCT,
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
        liq_score, liq_zones = self._score_liquidation(price, direction, state)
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
            # Layer data for chart overlays
            liq_zones=[{"type": z[0], "price": z[1], "weight": z[2], "leverage": z[3]} for z in liq_zones],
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
        tp, sl = self._generate_micro_targets(state.tick_buffer, price, direction, tier)

        # ─── EXTENDED TIER UPGRADE ────────────────────────────────────
        # If STRONG + liquidation score high enough, try to extend TP to liq zone
        if tier == "STRONG" and liq_score >= LIQ_SCORE_THRESHOLD_FOR_EXTENDED:
            extended_tp = self._try_extend_tp(price, direction, tp, sl, liq_zones)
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
        scoring_logger.info(f"  Wick Rejection   — {score:.1f}/{WEIGHT_WICK_REJECTION} pts | Ratio: {avg_ratio:.2f}")
        return score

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

    def _score_liquidation(
        self, price: float, direction: str, state: MarketState
    ) -> tuple[float, list]:
        """
        Liquidation Proximity (15 pts).
        Estimates liquidation cluster zones from common leverage tiers and scores
        based on whether aligned zones sit in the trade's direction (magnets).
        """
        zones = []
        for leverage in LIQ_LEVERAGE_TIERS:
            long_liq = price * (1 - 1 / leverage + LIQ_MAINTENANCE_MARGIN)
            short_liq = price * (1 + 1 / leverage - LIQ_MAINTENANCE_MARGIN)
            weight = leverage / max(LIQ_LEVERAGE_TIERS)

            if abs(price - long_liq) / price < LIQ_PROXIMITY_MAX_PCT:
                zones.append(("LONG_LIQ", long_liq, weight, leverage))
            if abs(price - short_liq) / price < LIQ_PROXIMITY_MAX_PCT:
                zones.append(("SHORT_LIQ", short_liq, weight, leverage))

        # Find aligned zones: LONG wants short liquidations ABOVE, SHORT wants long liq BELOW
        aligned = [z for z in zones if
            (direction == "LONG" and z[0] == "SHORT_LIQ" and z[1] > price) or
            (direction == "SHORT" and z[0] == "LONG_LIQ" and z[1] < price)]

        if not aligned:
            scoring_logger.info(f"  Liquidation      — 0/{WEIGHT_LIQUIDATION} pts | No aligned zones")
            return 0.0, zones

        nearest = min(aligned, key=lambda z: abs(z[1] - price))
        distance_pct = abs(nearest[1] - price) / price

        if distance_pct < 0.005:
            score = WEIGHT_LIQUIDATION * nearest[2]
        elif distance_pct < 0.015:
            score = (WEIGHT_LIQUIDATION * 0.67) * nearest[2]
        else:
            score = (WEIGHT_LIQUIDATION * 0.33) * nearest[2]

        # OI growth bonus: more open positions = more liquidation fuel
        if len(state.oi_history) >= 5:
            oldest = state.oi_history[-5]
            if oldest > 0:
                oi_trend = state.oi_history[-1] / oldest
                if oi_trend > 1.02:
                    score *= LIQ_OI_GROWTH_BONUS

        score = min(score, WEIGHT_LIQUIDATION)
        scoring_logger.info(
            f"  Liquidation      — {score:.1f}/{WEIGHT_LIQUIDATION} pts | "
            f"Nearest: ${nearest[1]:.0f} ({distance_pct*100:.2f}%) | "
            f"Zones: {len(aligned)} aligned / {len(zones)} total"
        )
        return score, zones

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
        self, tick_buffer: deque, entry: float, direction: str, tier: str
    ) -> tuple[float, float]:
        """Micro-range TP/SL based on recent tick volatility."""
        ticks = list(tick_buffer)
        if len(ticks) >= TICK_WINDOW_FOR_RANGE:
            recent_prices = [t["price"] for t in ticks[-TICK_WINDOW_FOR_RANGE:]]
        else:
            recent_prices = [t["price"] for t in ticks]

        if not recent_prices:
            micro_range = entry * MIN_RANGE_PCT
        else:
            micro_range = max(recent_prices) - min(recent_prices)

        micro_range = max(micro_range, entry * MIN_RANGE_PCT)

        if tier == "STRONG":
            tp_mult, sl_mult = STRONG_TP_MULT, STRONG_SL_MULT
        else:
            tp_mult, sl_mult = SCALP_TP_MULT, SCALP_SL_MULT

        if direction == "LONG":
            tp = entry + (micro_range * tp_mult)
            sl = entry - (micro_range * sl_mult)
        else:
            tp = entry - (micro_range * tp_mult)
            sl = entry + (micro_range * sl_mult)

        return tp, sl

    def _try_extend_tp(
        self, entry: float, direction: str, base_tp: float, base_sl: float,
        liq_zones: list
    ) -> float | None:
        """
        Attempt to extend TP to a nearby liquidation zone for EXTENDED tier.
        Returns the extended TP price, or None if extension isn't viable.
        """
        # Find aligned liq zones beyond the base TP
        beyond_tp = [z for z in liq_zones if
            (direction == "LONG" and z[0] == "SHORT_LIQ" and z[1] > base_tp) or
            (direction == "SHORT" and z[0] == "LONG_LIQ" and z[1] < base_tp)]

        if not beyond_tp:
            return None

        nearest_liq = min(beyond_tp, key=lambda z: abs(z[1] - entry))
        liq_distance = abs(nearest_liq[1] - entry)

        # Set TP at EXTENDED_LIQ_TP_RATIO (80%) of the distance to the liq zone
        if direction == "LONG":
            extended_tp = entry + (liq_distance * EXTENDED_LIQ_TP_RATIO)
        else:
            extended_tp = entry - (liq_distance * EXTENDED_LIQ_TP_RATIO)

        # Recalculate SL for extended tier
        micro_range = abs(base_tp - entry)  # use original micro range
        if direction == "LONG":
            extended_sl = entry - (micro_range * EXTENDED_SL_MULT)
        else:
            extended_sl = entry + (micro_range * EXTENDED_SL_MULT)

        # Validate risk:reward
        sl_distance = abs(entry - extended_sl)
        tp_distance = abs(extended_tp - entry)

        if sl_distance == 0 or tp_distance / sl_distance < EXTENDED_MIN_RR:
            return None

        return extended_tp
