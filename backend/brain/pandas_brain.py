"""
PandasScalpBrain — v2 Microstructure Exploitation Engine.

Layer 0  — Hard gates (direction-agnostic)
Layer 1  — Regime context (non-scoring)
Layer 2  — Microstructure scoring (dual direction LONG + SHORT)
Layer 3  — Tier qualification (regime-aware)
Layer 4  — Target generation (score-scaled TP, structural SL)
Layer 5  — Safety & execution (re-checks at emission)

Every scored component exists for a documented market-mechanics reason.
"""
from __future__ import annotations

import logging
from collections import deque

import pandas as pd
import pandas_ta as ta

from backend.core import clock

from backend.config import (
    # Layer 0
    PRICE_ACTION_MIN_RANGE_PCT,
    VOLATILITY_ATR_PERIOD, VOLATILITY_AVG_PERIOD,
    VOLATILITY_RATIO_MIN, VOLATILITY_RATIO_MAX,
    SPREAD_MAX_PCT,
    OB_STALENESS_MS, TICK_STALENESS_MS, CANDLE_STALENESS_S,
    SIGNAL_COOLDOWN_S,
    # Layer 2 weights
    WEIGHT_OB_PRESSURE, WEIGHT_OB_DELTA_FLOW,
    WEIGHT_TICK_AGGRESSION, WEIGHT_TRADE_SIZE_SKEW,
    WEIGHT_SPOOF_PENALTY, WEIGHT_LIQUIDATION, WEIGHT_SWEEP_BONUS,
    RAW_SCORE_TOTAL,
    OB_PRESSURE_LEVEL_WEIGHTS, SPOOF_WALL_THRESHOLD_BTC, SPOOF_WINDOW_SNAPSHOTS,
    TRADE_SIZE_LARGE_MULT,
    # Layer 3
    TIER_HTF_ALIGNED_EXTENDED, TIER_HTF_ALIGNED_STRONG, TIER_HTF_ALIGNED_SCALP,
    TIER_HTF_AGAINST_SCALP, TIER_NEUTRAL_STRONG, TIER_NEUTRAL_SCALP,
    # Layer 4
    LIQ_PROXIMITY_MAX_PCT, LIQ_SL_BUFFER_PCT,
    LIQ_OI_VELOCITY_MULT_MAX, LIQ_OI_VELOCITY_GAIN,
    TP_MULT_SCALP_MIN, TP_MULT_SCALP_MAX,
    TP_MULT_STRONG_MIN, TP_MULT_STRONG_MAX,
    TP_MULT_EXTENDED_MIN, TP_MULT_EXTENDED_MAX,
    SCALP_TP_PCT, SCALP_SL_PCT,
    STRONG_TP_PCT, STRONG_SL_PCT,
    TRAIL_ACTIVATE_PCT, TRAIL_DISTANCE_PCT, EXTENDED_INITIAL_SL_PCT,
    STRUCTURAL_TP_CAP_RATIO,
    # Time limits
    SCALP_TIME_LIMIT_S, STRONG_TIME_LIMIT_S, EXTENDED_TIME_LIMIT_S,
)
from backend.brain.interface import BrainResult
from backend.brain.market_state import MarketState
from backend.brain.regime import RegimeProfile, compute_regime_profile
from backend.brain.scoring_detail import (
    ScoringDetail,
    OUTCOME_GATE_PRICE_ACTION, OUTCOME_GATE_VOLATILITY, OUTCOME_GATE_SPREAD,
    OUTCOME_GATE_DATA_STALE, OUTCOME_GATE_COOLDOWN,
    OUTCOME_SCORE_BELOW_THRESHOLD,
    OUTCOME_SAFETY_FEE, OUTCOME_SAFETY_OB_STALE,
    OUTCOME_SIGNAL_SCALP, OUTCOME_SIGNAL_STRONG, OUTCOME_SIGNAL_EXTENDED,
    OUTCOME_INSUFFICIENT_DATA,
)
from backend.exchange.safety_locks import (
    check_fee_viability, check_orderbook_staleness,
    last_signal_time, mark_signal_emitted,
)

scoring_logger = logging.getLogger("backend.services.scoring")


_TIER_TIME_LIMIT = {
    "SCALP": SCALP_TIME_LIMIT_S,
    "STRONG": STRONG_TIME_LIMIT_S,
    "EXTENDED": EXTENDED_TIME_LIMIT_S,
}

_TIER_OUTCOME = {
    "SCALP": OUTCOME_SIGNAL_SCALP,
    "STRONG": OUTCOME_SIGNAL_STRONG,
    "EXTENDED": OUTCOME_SIGNAL_EXTENDED,
}


class PandasScalpBrain:
    """v2 Microstructure Exploitation Engine."""

    async def evaluate(self, state: MarketState, replay_mode: bool = False) -> ScoringDetail:
        df_1m = state.get_candles_df()
        price = state.current_price

        if len(df_1m) < VOLATILITY_AVG_PERIOD + VOLATILITY_ATR_PERIOD or price <= 0:
            return ScoringDetail(outcome=OUTCOME_INSUFFICIENT_DATA, current_price=price)

        scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        scoring_logger.info("LAYER 0: HARD GATES")
        scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        # ─── Layer 0: cooldown (moved here from Layer 5) ───────────────
        if not replay_mode:
            elapsed = clock.get().time() - last_signal_time()
            if last_signal_time() > 0 and elapsed < SIGNAL_COOLDOWN_S:
                remaining = SIGNAL_COOLDOWN_S - elapsed
                scoring_logger.info(f"  [GATE] Cooldown — {remaining:.0f}s remaining")
                return ScoringDetail(
                    outcome=OUTCOME_GATE_COOLDOWN,
                    current_price=price,
                    gate_cooldown_remaining_s=remaining,
                )

        # ─── Layer 0: data freshness ───────────────────────────────────
        ob_age = state.orderbook_age_ms()
        tick_age = state.tick_age_ms()
        candle_age = state.latest_closed_candle_age_s()
        fresh = (
            ob_age <= OB_STALENESS_MS
            and tick_age <= TICK_STALENESS_MS
            and candle_age <= CANDLE_STALENESS_S
        )
        if not fresh:
            now = clock.get().time()
            ob_msg_age = (now - state.last_ob_msg_time) * 1000 if state.last_ob_msg_time > 0 else -1
            kline_msg_age = (now - state.last_kline_1m_msg_time) * 1000 if state.last_kline_1m_msg_time > 0 else -1
            scoring_logger.info(
                f"  [GATE] Data stale — "
                f"OB:{ob_age:.0f}ms (ws_msg:{ob_msg_age:.0f}ms ago) "
                f"Tick:{tick_age:.0f}ms "
                f"Candle:{candle_age:.0f}s (kline_msg:{kline_msg_age:.0f}ms ago)"
            )
            return ScoringDetail(
                outcome=OUTCOME_GATE_DATA_STALE,
                current_price=price,
                gate_data_freshness_ok=False,
            )

        # ─── Layer 0: price action exists ─────────────────────────────
        pa_passed, pa_range_pct = self._gate_price_action_exists(df_1m)
        if not pa_passed:
            scoring_logger.info(
                f"  [GATE] Price action — range {pa_range_pct:.4f}% < min "
                f"{PRICE_ACTION_MIN_RANGE_PCT*100:.4f}%"
            )
            return ScoringDetail(
                outcome=OUTCOME_GATE_PRICE_ACTION,
                current_price=price,
                gate_price_action_range_pct=pa_range_pct,
                gate_data_freshness_ok=True,
            )

        # ─── Layer 0: volatility ──────────────────────────────────────
        vol_passed, vol_ratio = self._gate_volatility(df_1m)
        if not vol_passed:
            scoring_logger.info(
                f"  [GATE] Volatility — ratio {vol_ratio} outside "
                f"[{VOLATILITY_RATIO_MIN}, {VOLATILITY_RATIO_MAX}]"
            )
            return ScoringDetail(
                outcome=OUTCOME_GATE_VOLATILITY,
                current_price=price,
                gate_price_action_range_pct=pa_range_pct,
                gate_volatility_ratio=vol_ratio,
                gate_data_freshness_ok=True,
            )

        # ─── Layer 0: spread ──────────────────────────────────────────
        spread_passed, spread_pct = self._gate_spread(state.orderbook_snapshots)
        if not spread_passed:
            scoring_logger.info(
                f"  [GATE] Spread — {spread_pct:.4f}% > max {SPREAD_MAX_PCT}%"
            )
            return ScoringDetail(
                outcome=OUTCOME_GATE_SPREAD,
                current_price=price,
                gate_price_action_range_pct=pa_range_pct,
                gate_volatility_ratio=vol_ratio,
                gate_spread_pct=spread_pct,
                gate_data_freshness_ok=True,
            )

        scoring_logger.info(
            f"  [GATES PASSED] Range:{pa_range_pct:.4f}% Vol:{vol_ratio:.2f} "
            f"Spread:{spread_pct:.4f}%"
        )

        # ─── Layer 1: regime context ──────────────────────────────────
        scoring_logger.info("LAYER 1: REGIME CONTEXT")
        regime = compute_regime_profile(state)

        base_detail = dict(
            current_price=price,
            gate_price_action_range_pct=pa_range_pct,
            gate_volatility_ratio=vol_ratio,
            gate_spread_pct=spread_pct,
            gate_data_freshness_ok=True,
            htf_trend=regime.htf_trend,
            htf_strength=regime.htf_strength,
            volatility_regime=regime.volatility_regime,
            session=regime.session,
            in_kill_zone=regime.in_kill_zone,
            ls_ratio=regime.ls_ratio,
            ls_extreme=regime.ls_extreme,
            near_24h_high=regime.near_24h_high,
            near_24h_low=regime.near_24h_low,
            bias_modifier_long=regime.bias_modifier["LONG"],
            bias_modifier_short=regime.bias_modifier["SHORT"],
        )

        # ─── Layer 2: dual-direction microstructure scoring ───────────
        scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        scoring_logger.info(f"LAYER 2: MICROSTRUCTURE SCORING (max {RAW_SCORE_TOTAL} pts)")
        scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        long_breakdown, long_raw, liq_levels_long = self._score_direction(
            "LONG", state, df_1m, price,
        )
        short_breakdown, short_raw, liq_levels_short = self._score_direction(
            "SHORT", state, df_1m, price,
        )

        long_norm_base = (long_raw / RAW_SCORE_TOTAL) * 100
        short_norm_base = (short_raw / RAW_SCORE_TOTAL) * 100
        long_norm = max(0.0, min(long_norm_base * regime.bias_modifier["LONG"], 100.0))
        short_norm = max(0.0, min(short_norm_base * regime.bias_modifier["SHORT"], 100.0))

        scoring_logger.info(
            f"  [TOTALS] LONG raw:{long_raw:.1f} norm:{long_norm:.1f} | "
            f"SHORT raw:{short_raw:.1f} norm:{short_norm:.1f}"
        )

        score_detail = dict(
            score_ob_pressure_long=long_breakdown["ob_pressure"],
            score_ob_pressure_short=short_breakdown["ob_pressure"],
            score_ob_delta_flow_long=long_breakdown["ob_delta"],
            score_ob_delta_flow_short=short_breakdown["ob_delta"],
            score_tick_aggression_long=long_breakdown["tick_aggression"],
            score_tick_aggression_short=short_breakdown["tick_aggression"],
            score_trade_size_skew_long=long_breakdown["trade_size_skew"],
            score_trade_size_skew_short=short_breakdown["trade_size_skew"],
            score_spoof_long=long_breakdown["spoof"],
            score_spoof_short=short_breakdown["spoof"],
            score_liquidation_long=long_breakdown["liquidation"],
            score_liquidation_short=short_breakdown["liquidation"],
            score_sweep_long=long_breakdown["sweep"],
            score_sweep_short=short_breakdown["sweep"],
            long_raw_total=long_raw,
            short_raw_total=short_raw,
            long_normalized=long_norm,
            short_normalized=short_norm,
            liq_zones=liq_levels_long,
        )

        # ─── Layer 3: pick higher-scoring direction, qualify tier ──────
        if long_norm >= short_norm:
            direction = "LONG"
            chosen_norm = long_norm
            chosen_raw = long_raw
            liq_levels = liq_levels_long
        else:
            direction = "SHORT"
            chosen_norm = short_norm
            chosen_raw = short_raw
            liq_levels = liq_levels_short

        tier = self._qualify_tier(chosen_norm, regime, direction)

        if tier is None:
            scoring_logger.info(
                f"  [NO TRADE] {direction} score {chosen_norm:.1f} fails tier qualification"
            )
            return ScoringDetail(
                outcome=OUTCOME_SCORE_BELOW_THRESHOLD,
                direction=direction,
                raw_total=chosen_raw,
                normalized_score=chosen_norm,
                **base_detail,
                **score_detail,
            )

        # ─── Layer 4: target generation ───────────────────────────────
        atr = self._compute_atr(df_1m)
        targets = self._generate_targets(price, direction, tier, chosen_norm, atr, liq_levels)
        tp = targets["tp"]
        sl = targets["sl"]

        # ─── Layer 5: safety & execution ──────────────────────────────
        if not replay_mode:
            # Fee viability — skip when no fixed TP (EXTENDED trailing)
            if tp is not None:
                fee_ok, fee_reason = check_fee_viability(price, tp)
                if not fee_ok:
                    scoring_logger.info(f"  [SAFETY] {fee_reason}")
                    return ScoringDetail(
                        outcome=OUTCOME_SAFETY_FEE,
                        direction=direction,
                        raw_total=chosen_raw,
                        normalized_score=chosen_norm,
                        tier=tier,
                        **base_detail,
                        **score_detail,
                    )

            # OB freshness re-check at emission time
            ob_ok, ob_reason = check_orderbook_staleness(state)
            if not ob_ok:
                scoring_logger.info(f"  [SAFETY] {ob_reason}")
                return ScoringDetail(
                    outcome=OUTCOME_SAFETY_OB_STALE,
                    direction=direction,
                    raw_total=chosen_raw,
                    normalized_score=chosen_norm,
                    tier=tier,
                    **base_detail,
                    **score_detail,
                )

        time_limit = _TIER_TIME_LIMIT[tier]

        reason = (
            f"OB:{long_breakdown['ob_pressure'] if direction=='LONG' else short_breakdown['ob_pressure']:.0f} "
            f"Δ:{long_breakdown['ob_delta'] if direction=='LONG' else short_breakdown['ob_delta']:.0f} "
            f"Tick:{long_breakdown['tick_aggression'] if direction=='LONG' else short_breakdown['tick_aggression']:.0f} "
            f"Skew:{long_breakdown['trade_size_skew'] if direction=='LONG' else short_breakdown['trade_size_skew']:.0f} "
            f"Liq:{long_breakdown['liquidation'] if direction=='LONG' else short_breakdown['liquidation']:.0f} "
            f"Sweep:{long_breakdown['sweep'] if direction=='LONG' else short_breakdown['sweep']:.0f} "
            f"Spoof:{long_breakdown['spoof'] if direction=='LONG' else short_breakdown['spoof']:.0f}"
        )

        brain_result: BrainResult = {
            "direction": direction,
            "score": chosen_norm,
            "signal_tier": tier,
            "entry": price,
            "tp": tp,
            "sl": sl,
            "time_limit_s": time_limit,
            "reason": reason,
            "exit_strategy": targets["exit_strategy"],
            "tp_multiplier": targets["tp_multiplier"],
            "trail_activate_distance": targets.get("trail_activate_distance"),
            "trail_distance": targets.get("trail_distance"),
            "ob_imbalance": 0.0,
            "tick_momentum": 0.0,
        }

        if not replay_mode:
            tp_str = f"{tp:.2f}" if tp is not None else "TRAIL"
            scoring_logger.info(
                f"  >>> {tier} {chosen_norm:.0f}% {direction} | "
                f"Entry:{price:.2f} TP:{tp_str} SL:{sl:.2f} | TimeLimit:{time_limit}s"
            )
            mark_signal_emitted()

        return ScoringDetail(
            outcome=_TIER_OUTCOME[tier],
            direction=direction,
            raw_total=chosen_raw,
            normalized_score=chosen_norm,
            tier=tier,
            brain_result=brain_result,
            **base_detail,
            **score_detail,
        )

    # ═══════════════════════════════════════════════════════════════════
    # LAYER 0 — HARD GATES
    # ═══════════════════════════════════════════════════════════════════

    def _gate_price_action_exists(self, df: pd.DataFrame) -> tuple[bool, float]:
        """5-candle range / close >= PRICE_ACTION_MIN_RANGE_PCT."""
        last_5 = df.tail(5)
        rng = float(last_5["high"].max() - last_5["low"].min())
        close = float(df["close"].iloc[-1])
        if close <= 0:
            return False, 0.0
        range_pct = rng / close
        return range_pct >= PRICE_ACTION_MIN_RANGE_PCT, range_pct

    def _gate_volatility(self, df: pd.DataFrame) -> tuple[bool, float | None]:
        """ATR ratio in [0.5, 2.0]. Average excludes the current bar."""
        atr_series = ta.atr(df["high"], df["low"], df["close"], length=VOLATILITY_ATR_PERIOD)
        if atr_series is None or atr_series.empty:
            return False, None
        atr_current = atr_series.iloc[-1]
        if len(atr_series) < 2:
            return False, None
        atr_avg = atr_series.iloc[:-1].rolling(VOLATILITY_AVG_PERIOD).mean().iloc[-1]
        if pd.isna(atr_current) or pd.isna(atr_avg) or atr_avg == 0:
            return False, None
        ratio = float(atr_current) / float(atr_avg)
        if ratio < VOLATILITY_RATIO_MIN or ratio > VOLATILITY_RATIO_MAX:
            return False, ratio
        return True, ratio

    def _gate_spread(self, snapshots: deque) -> tuple[bool, float | None]:
        """3-snapshot averaged spread vs mid price, < SPREAD_MAX_PCT (0.025%)."""
        if len(snapshots) < 3:
            return False, None
        spreads_pct = []
        for snap in list(snapshots)[-3:]:
            if not snap["bids"] or not snap["asks"]:
                return False, None
            best_bid = snap["bids"][0][0]
            best_ask = snap["asks"][0][0]
            mid = (best_bid + best_ask) / 2.0
            if mid <= 0:
                return False, None
            spreads_pct.append((best_ask - best_bid) / mid * 100)
        avg_spread_pct = sum(spreads_pct) / len(spreads_pct)
        return avg_spread_pct < SPREAD_MAX_PCT, avg_spread_pct

    # ═══════════════════════════════════════════════════════════════════
    # LAYER 2 — MICROSTRUCTURE SCORING (per direction)
    # ═══════════════════════════════════════════════════════════════════

    def _score_direction(
        self,
        direction: str,
        state: MarketState,
        df_1m: pd.DataFrame,
        price: float,
    ) -> tuple[dict, float, dict]:
        """
        Score one direction across all Layer 2 components.
        Returns (breakdown_dict, raw_total, liq_levels_dict).
        liq_levels carries the swing-pivot lists and direction-specific
        nearest_above/nearest_below used by target generation.
        """
        breakdown = {
            "ob_pressure": 0.0,
            "ob_delta": 0.0,
            "tick_aggression": 0.0,
            "trade_size_skew": 0.0,
            "spoof": 0.0,
            "liquidation": 0.0,
            "sweep": 0.0,
        }

        breakdown["ob_pressure"], _ = self._score_ob_pressure(state.orderbook_snapshots, direction)
        breakdown["ob_delta"], _ = self._score_ob_delta_flow(state.orderbook_snapshots, direction)
        breakdown["tick_aggression"], _ = self._score_tick_aggression(state.tick_buffer, direction)
        breakdown["trade_size_skew"], _ = self._score_trade_size_skew(state.tick_buffer, direction)
        breakdown["spoof"], _ = self._score_spoof_penalty(state.orderbook_snapshots, direction)

        liq_score, liq_zones = self._score_liquidation(price, direction, state, state.get_htf_df_5m(), df_1m)
        breakdown["liquidation"] = liq_score
        breakdown["sweep"] = self._score_sweep_event(df_1m, direction)

        raw_total = (
            breakdown["ob_pressure"]
            + breakdown["ob_delta"]
            + breakdown["tick_aggression"]
            + breakdown["trade_size_skew"]
            + breakdown["spoof"]            # negative penalty
            + breakdown["liquidation"]
            + breakdown["sweep"]
        )
        raw_total = max(0.0, raw_total)

        scoring_logger.info(
            f"  [{direction}] OB:{breakdown['ob_pressure']:.1f} "
            f"Δ:{breakdown['ob_delta']:.1f} "
            f"Tick:{breakdown['tick_aggression']:.1f} "
            f"Skew:{breakdown['trade_size_skew']:.1f} "
            f"Liq:{breakdown['liquidation']:.1f} "
            f"Sweep:{breakdown['sweep']:.1f} "
            f"Spoof:{breakdown['spoof']:.1f} "
            f"= {raw_total:.1f}"
        )
        return breakdown, raw_total, liq_zones

    # ─── Tier 1: OB Pressure Index (25 pts) ──────────────────────────
    def _score_ob_pressure(self, snapshots: deque, direction: str) -> tuple[float, dict]:
        """
        Per-level weighted imbalance with stability check (3-snapshot agreement).
        Levels close to top of book carry execution intent — weighted higher.
        """
        if len(snapshots) < 3:
            return 0.0, {}

        weights = list(OB_PRESSURE_LEVEL_WEIGHTS)
        recent3 = list(snapshots)[-3:]
        snap_imbalances = []
        for snap in recent3:
            bids = snap["bids"][:5]
            asks = snap["asks"][:5]
            weighted_bid = sum(qty * w for (_, qty), w in zip(bids, weights))
            weighted_ask = sum(qty * w for (_, qty), w in zip(asks, weights))
            total = weighted_bid + weighted_ask
            if total == 0:
                snap_imbalances.append(0.0)
            else:
                snap_imbalances.append((weighted_bid - weighted_ask) / total)

        signs = [1 if x > 0 else (-1 if x < 0 else 0) for x in snap_imbalances]
        if not (signs[0] == signs[1] == signs[2]) or signs[0] == 0:
            return 0.0, {"stable": False, "raw": snap_imbalances}

        avg = sum(snap_imbalances) / 3
        if direction == "LONG":
            score_pct = max(0.0, avg)
        else:
            score_pct = max(0.0, -avg)
        return min(score_pct * WEIGHT_OB_PRESSURE, WEIGHT_OB_PRESSURE), {"stable": True, "raw": avg}

    # ─── Tier 1: OB Delta Flow (15 pts) ──────────────────────────────
    def _score_ob_delta_flow(self, snapshots: deque, direction: str) -> tuple[float, dict]:
        """Detects absorption / pulling between oldest and newest snapshot in buffer."""
        if len(snapshots) < 3:
            return 0.0, {}

        snaps = list(snapshots)
        s_old = snaps[0]
        s_new = snaps[-1]

        bid_old = sum(qty for _, qty in s_old["bids"][:3])
        bid_new = sum(qty for _, qty in s_new["bids"][:3])
        ask_old = sum(qty for _, qty in s_old["asks"][:3])
        ask_new = sum(qty for _, qty in s_new["asks"][:3])

        bid_delta = (bid_new - bid_old) / max(bid_old, 0.01)
        ask_delta = (ask_new - ask_old) / max(ask_old, 0.01)

        if direction == "LONG":
            absorption = max(0.0, bid_delta) + max(0.0, -ask_delta)
        else:
            absorption = max(0.0, ask_delta) + max(0.0, -bid_delta)

        absorption_capped = min(absorption, 0.5)
        score = (absorption_capped / 0.5) * WEIGHT_OB_DELTA_FLOW
        return score, {"bid_delta": bid_delta, "ask_delta": ask_delta}

    # ─── Tier 1: Tick Aggression (12 pts) ────────────────────────────
    def _score_tick_aggression(self, tick_buffer: deque, direction: str) -> tuple[float, dict]:
        """Volume-weighted aggression ratio + arrival rate component."""
        ticks = list(tick_buffer)
        if len(ticks) < 20:
            return 0.0, {}

        recent = ticks[-30:]
        up_vol = 0.0
        down_vol = 0.0
        for i in range(1, len(recent)):
            delta = recent[i]["price"] - recent[i - 1]["price"]
            if delta > 0:
                up_vol += recent[i]["volume"]
            elif delta < 0:
                down_vol += recent[i]["volume"]

        total = up_vol + down_vol
        if total == 0:
            return 0.0, {}

        aggression = (up_vol - down_vol) / total
        if direction == "LONG":
            agg_aligned = max(0.0, aggression)
        else:
            agg_aligned = max(0.0, -aggression)

        now = ticks[-1]["timestamp"]
        last_5s = [t for t in ticks if now - t["timestamp"] < 5]
        last_30s = [t for t in ticks if now - t["timestamp"] < 30]

        if len(last_30s) < 5:
            arrival_factor = 0.5
        else:
            rate_5s = len(last_5s) / 5
            rate_30s = len(last_30s) / 30
            arrival_factor = min(1.0, rate_5s / max(rate_30s, 0.1) / 2)

        score_pct = 0.7 * agg_aligned + 0.3 * arrival_factor
        score = min(score_pct * WEIGHT_TICK_AGGRESSION, WEIGHT_TICK_AGGRESSION)
        return score, {"aggression": aggression, "arrival_factor": arrival_factor}

    # ─── Tier 1: Trade Size Skew (5 pts) ─────────────────────────────
    def _score_trade_size_skew(self, tick_buffer: deque, direction: str) -> tuple[float, dict]:
        """Detect institutional fragmentation pattern (chart-invisible)."""
        last_n = list(tick_buffer)[-30:]
        if len(last_n) < 20:
            return 0.0, {}

        sizes = sorted(t["volume"] for t in last_n)
        median_size = sizes[len(sizes) // 2]
        if median_size == 0:
            return 0.0, {}

        aligned_small = 0
        aligned_large = 0
        for i in range(1, len(last_n)):
            delta = last_n[i]["price"] - last_n[i - 1]["price"]
            aligned = (
                (delta > 0 and direction == "LONG")
                or (delta < 0 and direction == "SHORT")
            )
            if not aligned:
                continue
            if last_n[i]["volume"] > TRADE_SIZE_LARGE_MULT * median_size:
                aligned_large += 1
            else:
                aligned_small += 1

        if aligned_small >= 8 and aligned_large >= 1:
            score = float(WEIGHT_TRADE_SIZE_SKEW)              # 5.0
        elif aligned_small >= 5 and aligned_large >= 1:
            score = WEIGHT_TRADE_SIZE_SKEW * 0.7               # 3.5
        elif aligned_small >= 5:
            score = WEIGHT_TRADE_SIZE_SKEW * 0.4               # 2.0
        else:
            score = 0.0

        return score, {
            "aligned_small": aligned_small,
            "aligned_large": aligned_large,
            "median_size": median_size,
        }

    # ─── Tier 1: Spoof Detection (-10 penalty) ───────────────────────
    def _score_spoof_penalty(self, snapshots: deque, direction: str) -> tuple[float, dict]:
        """Penalty proportional to vanished wall size relative to remaining depth."""
        if len(snapshots) < SPOOF_WINDOW_SNAPSHOTS:
            return 0.0, {}

        snaps = list(snapshots)
        s_old = snaps[-SPOOF_WINDOW_SNAPSHOTS]
        s_new = snaps[-1]

        vanished_bid = 0.0
        for (price_old, qty_old), (price_new, qty_new) in zip(s_old["bids"], s_new["bids"]):
            if qty_old > SPOOF_WALL_THRESHOLD_BTC and qty_new < qty_old * 0.3:
                vanished_bid = max(vanished_bid, qty_old - qty_new)

        vanished_ask = 0.0
        for (price_old, qty_old), (price_new, qty_new) in zip(s_old["asks"], s_new["asks"]):
            if qty_old > SPOOF_WALL_THRESHOLD_BTC and qty_new < qty_old * 0.3:
                vanished_ask = max(vanished_ask, qty_old - qty_new)

        total_bid_depth = sum(qty for _, qty in s_new["bids"])
        total_ask_depth = sum(qty for _, qty in s_new["asks"])

        penalty = 0.0
        if direction == "LONG" and vanished_bid > 0 and total_bid_depth > 0:
            relative_severity = vanished_bid / (total_bid_depth + vanished_bid)
            penalty = -min(relative_severity * (WEIGHT_SPOOF_PENALTY * 2), WEIGHT_SPOOF_PENALTY)
        elif direction == "SHORT" and vanished_ask > 0 and total_ask_depth > 0:
            relative_severity = vanished_ask / (total_ask_depth + vanished_ask)
            penalty = -min(relative_severity * (WEIGHT_SPOOF_PENALTY * 2), WEIGHT_SPOOF_PENALTY)

        return penalty, {
            "vanished_bid": vanished_bid,
            "vanished_ask": vanished_ask,
            "total_bid_depth": total_bid_depth,
            "total_ask_depth": total_ask_depth,
        }

    # ─── Tier 2: Liquidation Proximity (15 pts) ───────────────────────
    def _find_htf_liquidity_levels(
        self, df: pd.DataFrame, swing_n: int = 5
    ) -> tuple[list[float], list[float]]:
        if df.empty:
            return [], []
        buy_side: list[float] = []
        sell_side: list[float] = []
        highs = df["high"].values
        lows = df["low"].values
        for i in range(swing_n, len(df) - swing_n):
            if highs[i] == highs[i - swing_n: i + swing_n + 1].max():
                buy_side.append(float(highs[i]))
            if lows[i] == lows[i - swing_n: i + swing_n + 1].min():
                sell_side.append(float(lows[i]))
        return buy_side, sell_side

    def _distance_to_score(self, distance_pct: float) -> float:
        if distance_pct >= LIQ_PROXIMITY_MAX_PCT:
            return 0.0
        return 1.0 - (distance_pct / LIQ_PROXIMITY_MAX_PCT)

    def _oi_velocity_directional(
        self, state: MarketState, direction: str, df_1m: pd.DataFrame
    ) -> float:
        if len(state.oi_history) < 3:
            return 0.0
        recent = list(state.oi_history)[-3:]
        if recent[0] == 0:
            return 0.0
        span_s = 60.0
        oi_velocity_pct = ((recent[-1] - recent[0]) / recent[0]) / span_s
        if oi_velocity_pct <= 0:
            return 0.0

        if len(df_1m) < 2:
            return 0.0
        price_then = df_1m["close"].iloc[-3] if len(df_1m) >= 3 else df_1m["close"].iloc[-2]
        price_now = df_1m["close"].iloc[-1]
        price_change = price_now - price_then

        if direction == "LONG" and price_change > 0:
            return oi_velocity_pct
        if direction == "SHORT" and price_change < 0:
            return oi_velocity_pct
        return 0.0

    def _score_liquidation(
        self,
        price: float,
        direction: str,
        state: MarketState,
        df_5m: pd.DataFrame,
        df_1m: pd.DataFrame,
    ) -> tuple[float, dict]:
        """Liquidation Proximity (15 pts) with directional OI velocity bonus."""
        result = {
            "buy_side": [],
            "sell_side": [],
            "nearest_below": None,
            "nearest_above": None,
            "below_score": 0.0,
            "above_score": 0.0,
            "final_score": 0.0,
        }

        buy_side, sell_side = self._find_htf_liquidity_levels(df_5m, swing_n=5)
        if not buy_side and not sell_side:
            return 0.0, result

        result["buy_side"] = buy_side
        result["sell_side"] = sell_side

        below_score = 0.0
        above_score = 0.0
        nearest_below = None
        nearest_above = None

        if direction == "LONG":
            candidates = [l for l in sell_side if l < price]
            if candidates:
                nearest_below = max(candidates)
                dist = (price - nearest_below) / price
                below_score = self._distance_to_score(dist) * WEIGHT_LIQUIDATION * 0.6
            candidates = [l for l in buy_side if l > price]
            if candidates:
                nearest_above = min(candidates)
                dist = (nearest_above - price) / price
                above_score = self._distance_to_score(dist) * WEIGHT_LIQUIDATION * 0.4
        else:
            candidates = [l for l in buy_side if l > price]
            if candidates:
                nearest_above = min(candidates)
                dist = (nearest_above - price) / price
                above_score = self._distance_to_score(dist) * WEIGHT_LIQUIDATION * 0.6
            candidates = [l for l in sell_side if l < price]
            if candidates:
                nearest_below = max(candidates)
                dist = (price - nearest_below) / price
                below_score = self._distance_to_score(dist) * WEIGHT_LIQUIDATION * 0.4

        result["nearest_below"] = nearest_below
        result["nearest_above"] = nearest_above
        result["below_score"] = round(below_score, 2)
        result["above_score"] = round(above_score, 2)

        score = below_score + above_score

        # Directional OI velocity multiplier
        oi_v = self._oi_velocity_directional(state, direction, df_1m)
        if oi_v > 0 and score > 0:
            multiplier = min(1.0 + (oi_v * LIQ_OI_VELOCITY_GAIN), LIQ_OI_VELOCITY_MULT_MAX)
            score *= multiplier

        score = min(score, WEIGHT_LIQUIDATION)
        result["final_score"] = round(score, 2)
        return score, result

    # ─── Tier 2: Sweep Event (10 pts) ─────────────────────────────────
    def _score_sweep_event(self, df: pd.DataFrame, direction: str) -> float:
        """
        Liquidity sweep: wick takes out prior 5-candle extreme,
        body closes against the wick (reversal confirmation).
        """
        if len(df) < 6:
            return 0.0
        current = df.iloc[-1]
        prior_5 = df.iloc[-6:-1]
        body_bullish = current["close"] > current["open"]
        body_bearish = current["close"] < current["open"]

        if direction == "SHORT":
            if current["high"] > prior_5["high"].max() and body_bearish:
                return float(WEIGHT_SWEEP_BONUS)
        elif direction == "LONG":
            if current["low"] < prior_5["low"].min() and body_bullish:
                return float(WEIGHT_SWEEP_BONUS)
        return 0.0

    # ═══════════════════════════════════════════════════════════════════
    # LAYER 3 — TIER QUALIFICATION
    # ═══════════════════════════════════════════════════════════════════

    def _qualify_tier(self, adjusted: float, regime: RegimeProfile, direction: str) -> str | None:
        """Regime-aware tier qualification matrix."""
        htf_aligned = (
            (direction == "LONG" and regime.htf_trend == "UP")
            or (direction == "SHORT" and regime.htf_trend == "DOWN")
        )
        htf_against = (
            (direction == "LONG" and regime.htf_trend == "DOWN")
            or (direction == "SHORT" and regime.htf_trend == "UP")
        )

        if htf_aligned:
            if adjusted >= TIER_HTF_ALIGNED_EXTENDED:
                return "EXTENDED"
            if adjusted >= TIER_HTF_ALIGNED_STRONG:
                return "STRONG"
            if adjusted >= TIER_HTF_ALIGNED_SCALP:
                return "SCALP"
        elif htf_against:
            if adjusted >= TIER_HTF_AGAINST_SCALP:
                return "SCALP"
        else:
            if adjusted >= TIER_NEUTRAL_STRONG:
                return "STRONG"
            if adjusted >= TIER_NEUTRAL_SCALP:
                return "SCALP"
        return None

    # ═══════════════════════════════════════════════════════════════════
    # LAYER 4 — TARGET GENERATION
    # ═══════════════════════════════════════════════════════════════════

    def _compute_atr(self, df: pd.DataFrame) -> float:
        atr_series = ta.atr(df["high"], df["low"], df["close"], length=VOLATILITY_ATR_PERIOD)
        if atr_series is None or atr_series.empty or pd.isna(atr_series.iloc[-1]):
            return float(df["close"].iloc[-1]) * PRICE_ACTION_MIN_RANGE_PCT
        return float(atr_series.iloc[-1])

    def _tp_score_multiplier(self, score: float, tier: str) -> float:
        """Linear interpolation within the tier's normalized score band."""
        if tier == "SCALP":
            normalized = max(0.0, min((score - TIER_HTF_ALIGNED_SCALP) / 9, 1.0))
            return TP_MULT_SCALP_MIN + normalized * (TP_MULT_SCALP_MAX - TP_MULT_SCALP_MIN)
        if tier == "STRONG":
            normalized = max(0.0, min((score - TIER_HTF_ALIGNED_STRONG) / 9, 1.0))
            return TP_MULT_STRONG_MIN + normalized * (TP_MULT_STRONG_MAX - TP_MULT_STRONG_MIN)
        if tier == "EXTENDED":
            normalized = max(0.0, min((score - TIER_HTF_ALIGNED_EXTENDED) / 35, 1.0))
            return TP_MULT_EXTENDED_MIN + normalized * (TP_MULT_EXTENDED_MAX - TP_MULT_EXTENDED_MIN)
        return 1.0

    def _generate_targets(
        self,
        entry: float,
        direction: str,
        tier: str,
        score: float,
        atr: float,
        liq_levels: dict,
    ) -> dict:
        """
        Fixed-percentage TP/SL geometry (v2.1 / A1+A2).

        - SCALP/STRONG: TP/SL set as % of entry. A liquidation cluster between
          entry and the percentage TP CAPS the TP closer (never widens it).
        - EXTENDED: percentage-based trail. activate(0.25%) > distance(0.20%)
          guarantees ≥0.05% locked profit once the trail arms.

        `tp_mult` is computed from score for telemetry only — it no longer
        scales prices. `atr` is unused but retained in the signature for API
        compatibility (callers still pass it).
        """
        tp_mult = self._tp_score_multiplier(score, tier)

        # ── EXTENDED: percentage trail with fixed initial SL ──────────
        if tier == "EXTENDED":
            if direction == "LONG":
                sl = entry * (1 - EXTENDED_INITIAL_SL_PCT)
            else:
                sl = entry * (1 + EXTENDED_INITIAL_SL_PCT)
            return {
                "tp": None,
                "sl": sl,
                "trail_activate_distance": entry * TRAIL_ACTIVATE_PCT,
                "trail_distance": entry * TRAIL_DISTANCE_PCT,
                "exit_strategy": "trailing",
                "tp_multiplier": tp_mult,
            }

        # ── SCALP / STRONG: fixed-percentage TP/SL with structural cap
        if tier == "SCALP":
            tp_pct, sl_pct = SCALP_TP_PCT, SCALP_SL_PCT
        else:  # STRONG
            tp_pct, sl_pct = STRONG_TP_PCT, STRONG_SL_PCT

        tp_distance = entry * tp_pct
        sl_distance = entry * sl_pct

        if direction == "LONG":
            buy_side = liq_levels.get("buy_side", []) if liq_levels else []
            candidates = [l for l in buy_side if l > entry]
            if candidates:
                structural_cap = (min(candidates) - entry) * STRUCTURAL_TP_CAP_RATIO
                if structural_cap > 0:
                    tp_distance = min(tp_distance, structural_cap)
            tp = entry + tp_distance
            sl = entry - sl_distance
        else:
            sell_side = liq_levels.get("sell_side", []) if liq_levels else []
            candidates = [l for l in sell_side if l < entry]
            if candidates:
                structural_cap = (entry - max(candidates)) * STRUCTURAL_TP_CAP_RATIO
                if structural_cap > 0:
                    tp_distance = min(tp_distance, structural_cap)
            tp = entry - tp_distance
            sl = entry + sl_distance

        return {
            "tp": tp,
            "sl": sl,
            "exit_strategy": "fixed",
            "tp_multiplier": tp_mult,
        }
