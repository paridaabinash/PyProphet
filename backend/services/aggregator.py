"""
Aggregator — statistical analysis engine (Section 16.3).

Reads backtest_events and produces the structured improvement report
described in Section 16.5:
  Section A — Strong Signals (action recommended)
  Section B — Weak Signals (monitor, do not act yet)
  Section C — Threshold Analysis
  Section D — Unexplained Residual (candidate new components)

All conclusions require a minimum sample size per volatility regime
and cross-regime consistency before becoming action items.
"""
from __future__ import annotations

import logging
from collections import defaultdict

from sqlalchemy import select, func, and_

from backend.config import (
    BACKTEST_MIN_EVENTS_PER_REGIME,
    SCALP_THRESHOLD, STRONG_THRESHOLD,
)
from backend.database import AsyncSessionLocal
from backend.models import BacktestEvent
from backend.enums import (
    BacktestMode, Direction, SignalTier, VolRegime, TimeSession,
    SuppressionReason, BacktestOutcome, AutopsyVariant,
)

logger = logging.getLogger(__name__)

# Component keys as stored in the JSONB field
COMPONENT_KEYS = [
    "ob_imbalance_pts", "tick_momentum_pts", "liquidation_pts",
    "micro_sr_pts", "body_pressure_pts", "body_accel_pts",
    "wick_rejection_pts", "volume_confirm_pts", "htf_channel_pts",
]

# Current weight for each component (for deriving proposals)
CURRENT_WEIGHTS = {
    "ob_imbalance_pts": 25,
    "tick_momentum_pts": 20,
    "liquidation_pts": 15,
    "micro_sr_pts": 12,
    "body_pressure_pts": 10,
    "body_accel_pts": 8,
    "wick_rejection_pts": 8,
    "volume_confirm_pts": 7,
    "htf_channel_pts": 5,
}


async def generate_report(session_filter: str | None = None) -> dict:
    """
    Generate the full aggregator report.

    Args:
        session_filter: if set, only analyse events from this session_id prefix

    Returns a structured dict matching the Section 16.5 report format.
    """
    events = await _fetch_events(session_filter)

    if not events:
        return {
            "status": "no_data",
            "message": "No backtest events found. Run the backtest engine for at least 1 hour.",
            "sections": {},
        }

    # Split events by outcome type (include near-miss in the counts)
    tp_events = [e for e in events if e["outcome"] in ("WOULD_TP", "MISSED_WOULD_TP")]
    sl_events = [e for e in events if e["outcome"] in ("WOULD_SL", "MISSED_WOULD_SL")]
    expire_events = [e for e in events if e["outcome"] in ("WOULD_EXPIRE", "MISSED_WOULD_EXPIRE")]
    near_miss_events = [e for e in events if e["mode"] == "NEAR_MISS"]

    total = len(events)
    tp_count = len(tp_events)
    sl_count = len(sl_events)

    # Build report sections
    section_a, section_b = _analyse_components(tp_events, sl_events)
    section_suppression = _analyse_suppression_reasons(events)
    section_c = _analyse_thresholds(events)
    section_d = _analyse_residuals(tp_events, sl_events, events)
    section_e = _analyse_near_misses(near_miss_events)
    section_diagnostics = _analyse_diagnostics(events)

    # Summary stats
    missed_opp_events = [e for e in events if e["mode"] == "MISSED_OPP"]
    autopsy_events = [e for e in events if e["mode"] == "SL_AUTOPSY"]

    return {
        "status": "ok",
        "summary": {
            "total_events": total,
            "tp_count": tp_count,
            "sl_count": sl_count,
            "expire_count": len(expire_events),
            "overall_tp_rate": round(tp_count / max(tp_count + sl_count, 1) * 100, 1),
            "missed_opp_events": len(missed_opp_events),
            "sl_autopsy_events": len(autopsy_events),
            "near_miss_events": len(near_miss_events),
            "sessions_analysed": len(set(e["session_id"] for e in events)),
        },
        "sections": {
            "A_strong_signals": section_a,
            "B_weak_signals": section_b,
            "S_suppression_analysis": section_suppression,
            "C_threshold_analysis": section_c,
            "D_residual_analysis": section_d,
            "E_near_miss_analysis": section_e,
            "F_diagnostics": section_diagnostics,
        },
    }


async def _fetch_events(session_filter: str | None) -> list[dict]:
    """Fetch all backtest events as dicts."""
    async with AsyncSessionLocal() as session:
        q = select(BacktestEvent)
        if session_filter:
            q = q.where(BacktestEvent.session_id.like(f"{session_filter}%"))
        q = q.order_by(BacktestEvent.created_at)

        result = await session.execute(q)
        rows = result.scalars().all()

        return [
            {
                "id": r.id,
                "session_id": r.session_id,
                "mode": BacktestMode.get_str(r.mode),
                "direction": Direction.get_str(r.direction),
                "entry_price": r.entry_price,
                "score": r.score,
                "signal_tier": SignalTier.get_str(r.signal_tier),
                "vol_regime": VolRegime.get_str(r.vol_regime),
                "time_of_day_session": TimeSession.get_str(r.time_of_day_session),
                "suppression_reason": SuppressionReason.get_str(r.suppression_reason),
                "outcome": BacktestOutcome.get_str(r.outcome),
                "component_scores": r.component_scores or {},
                "autopsy_variant": AutopsyVariant.get_str(r.autopsy_variant),
            }
            for r in rows
        ]


def _analyse_components(tp_events: list[dict], sl_events: list[dict]) -> tuple[list, list]:
    """
    Analysis 1 & 2 — per-component delta scoring with regime breakdown.

    Returns (strong_signals, weak_signals).
    """
    strong_signals = []
    weak_signals = []

    for comp_key in COMPONENT_KEYS:
        # Overall delta
        tp_scores = [e["component_scores"].get(comp_key, 0) or 0 for e in tp_events if e["component_scores"]]
        sl_scores = [e["component_scores"].get(comp_key, 0) or 0 for e in sl_events if e["component_scores"]]

        if not tp_scores or not sl_scores:
            continue

        tp_avg = sum(tp_scores) / len(tp_scores)
        sl_avg = sum(sl_scores) / len(sl_scores)
        delta = round(tp_avg - sl_avg, 2)

        # Regime breakdown
        regimes = {}
        for regime in ("LOW", "MEDIUM", "HIGH"):
            tp_r = [e["component_scores"].get(comp_key, 0) or 0
                     for e in tp_events if e.get("vol_regime") == regime and e.get("component_scores")]
            sl_r = [e["component_scores"].get(comp_key, 0) or 0
                     for e in sl_events if e.get("vol_regime") == regime and e.get("component_scores")]

            n = len(tp_r) + len(sl_r)
            if tp_r and sl_r:
                r_delta = round(sum(tp_r) / len(tp_r) - sum(sl_r) / len(sl_r), 2)
            else:
                r_delta = None

            regimes[regime] = {"delta": r_delta, "n": n}

        # Check cross-regime consistency
        regime_deltas = [regimes[r]["delta"] for r in regimes if regimes[r]["delta"] is not None]
        all_positive = all(d > 0 for d in regime_deltas) if regime_deltas else False
        all_negative = all(d < 0 for d in regime_deltas) if regime_deltas else False
        consistent_direction = all_positive or all_negative

        # Check minimum sample size
        regime_ns = [regimes[r]["n"] for r in regimes]
        sufficient_regimes = sum(1 for n in regime_ns if n >= BACKTEST_MIN_EVENTS_PER_REGIME)

        current_weight = CURRENT_WEIGHTS.get(comp_key, 0)

        entry = {
            "component": comp_key,
            "current_weight": current_weight,
            "tp_avg": round(tp_avg, 2),
            "sl_avg": round(sl_avg, 2),
            "delta": delta,
            "regimes": regimes,
            "n_tp": len(tp_scores),
            "n_sl": len(sl_scores),
        }

        # Strong signal: abs(delta) >= 2.0, consistent across 2+ regimes, sufficient samples
        if abs(delta) >= 2.0 and consistent_direction and sufficient_regimes >= 2:
            # Propose weight change
            if delta < 0:
                proposed = max(0, current_weight + int(delta))
            else:
                proposed = current_weight + max(1, int(delta / 2))

            entry["proposed_weight"] = proposed
            entry["confidence"] = "HIGH" if sufficient_regimes >= 3 else "MEDIUM"
            entry["action"] = "REDUCE" if delta < 0 else "INCREASE"
            strong_signals.append(entry)
        elif abs(delta) >= 1.0:
            if not consistent_direction:
                entry["reason"] = "regime_inconsistency"
            elif sufficient_regimes < 2:
                entry["reason"] = "insufficient_sample_size"
            else:
                entry["reason"] = "delta_too_small"
            entry["confidence"] = "LOW"
            weak_signals.append(entry)

    # Sort by absolute delta (largest first)
    strong_signals.sort(key=lambda x: abs(x["delta"]), reverse=True)
    weak_signals.sort(key=lambda x: abs(x["delta"]), reverse=True)

    return strong_signals, weak_signals


def _analyse_suppression_reasons(events: list[dict]) -> dict:
    """
    Section S — Suppression Reason Analysis (Section 16.5a).

    Cross-tabulates suppression_reason × outcome to identify which guard
    is costing the most profitable missed trades. This is the centrepiece
    of the missed-opportunity analysis.

    "When MISSED_WOULD_TP events cluster around one specific suppression
    reason, that reason is the highest-priority investigation target."
    """
    missed_events = [e for e in events if e["mode"] == "MISSED_OPP"]
    if not missed_events:
        return {"total_missed": 0, "by_reason": [], "by_reason_and_regime": []}

    # Count by suppression_reason
    reason_counts: dict[str, dict[str, int]] = defaultdict(lambda: {
        "total": 0, "tp": 0, "sl": 0, "expire": 0,
    })
    for e in missed_events:
        reason = e.get("suppression_reason") or "UNKNOWN"
        reason_counts[reason]["total"] += 1
        if "TP" in e["outcome"]:
            reason_counts[reason]["tp"] += 1
        elif "SL" in e["outcome"]:
            reason_counts[reason]["sl"] += 1
        else:
            reason_counts[reason]["expire"] += 1

    total_missed = len(missed_events)
    total_missed_tp = sum(1 for e in missed_events if "TP" in e["outcome"])

    by_reason = []
    for reason, counts in sorted(reason_counts.items(), key=lambda x: x[1]["tp"], reverse=True):
        tp_rate = round(counts["tp"] / max(counts["total"], 1) * 100, 1)
        pct_of_all_missed_tp = round(counts["tp"] / max(total_missed_tp, 1) * 100, 1)

        # Determine action recommendation
        if counts["tp"] > counts["sl"] and pct_of_all_missed_tp >= 30:
            action = f"HIGH PRIORITY — this guard costs {pct_of_all_missed_tp}% of missed TPs"
        elif counts["tp"] > counts["sl"]:
            action = "monitor — guard is costing some valid trades"
        elif counts["sl"] > counts["tp"]:
            action = "guard is working correctly — blocks more losers than winners"
        else:
            action = "neutral"

        by_reason.append({
            "reason": reason,
            "total": counts["total"],
            "tp": counts["tp"],
            "sl": counts["sl"],
            "expire": counts["expire"],
            "tp_rate": tp_rate,
            "pct_of_all_missed_tp": pct_of_all_missed_tp,
            "action": action,
        })

    # Cross-tabulate by reason × vol_regime
    regime_cross: dict[str, dict[str, dict[str, int]]] = defaultdict(
        lambda: defaultdict(lambda: {"tp": 0, "sl": 0, "total": 0})
    )
    for e in missed_events:
        reason = e.get("suppression_reason") or "UNKNOWN"
        regime = e.get("vol_regime") or "UNKNOWN"
        regime_cross[reason][regime]["total"] += 1
        if "TP" in e["outcome"]:
            regime_cross[reason][regime]["tp"] += 1
        elif "SL" in e["outcome"]:
            regime_cross[reason][regime]["sl"] += 1

    by_reason_and_regime = []
    for reason, regimes in regime_cross.items():
        for regime, counts in regimes.items():
            if counts["total"] > 0:
                by_reason_and_regime.append({
                    "reason": reason,
                    "regime": regime,
                    "total": counts["total"],
                    "tp": counts["tp"],
                    "sl": counts["sl"],
                    "tp_rate": round(counts["tp"] / max(counts["total"], 1) * 100, 1),
                })

    return {
        "total_missed": total_missed,
        "total_missed_tp": total_missed_tp,
        "by_reason": by_reason,
        "by_reason_and_regime": by_reason_and_regime,
    }


def _analyse_thresholds(events: list[dict]) -> list[dict]:
    """
    Section C — Threshold Analysis.
    Groups events by score bucket, calculates TP rate at each.
    """
    buckets = [
        (60, 63), (63, 66), (66, 70), (70, 75), (75, 100),
    ]

    results = []
    for low, high in buckets:
        bucket_events = [
            e for e in events
            if e.get("score") is not None
            and low <= e["score"] < high
            and e["outcome"] in ("WOULD_TP", "WOULD_SL", "MISSED_WOULD_TP", "MISSED_WOULD_SL")
        ]

        n = len(bucket_events)
        if n == 0:
            results.append({
                "bucket": f"{low}-{high}",
                "tp_rate": None,
                "n": 0,
                "action": "no_data",
            })
            continue

        tp_n = sum(1 for e in bucket_events if "TP" in e["outcome"])
        tp_rate = round(tp_n / n * 100, 1)

        # Action recommendation
        if tp_rate < 40:
            action = f"below_breakeven — consider raising SCALP_THRESHOLD to {high}"
        elif tp_rate < 50:
            action = "marginal — monitor"
        elif tp_rate < 60:
            action = "acceptable"
        elif tp_rate < 70:
            action = "good"
        else:
            action = "strong — threshold correctly placed"

        results.append({
            "bucket": f"{low}-{high}",
            "tp_rate": tp_rate,
            "n": n,
            "tp_count": tp_n,
            "sl_count": n - tp_n,
            "action": action,
        })

    return results


def _analyse_residuals(tp_events: list[dict], sl_events: list[dict], all_events: list[dict]) -> dict:
    """
    Section D — Unexplained Residual Analysis (Section 16.5b).

    Identifies patterns in confidently-scored trades that still hit SL.
    Performs data-driven clustering to find WHERE unexplained losses concentrate,
    then surfaces candidate new components with evidence from the data.
    """
    # Focus on high-confidence SL events (score >= 70 but still lost)
    confident_sl = [
        e for e in sl_events
        if e.get("score") is not None and e["score"] >= 70
    ]

    total_sl = len(sl_events)
    confident_sl_count = len(confident_sl)

    # ── Data-driven clustering analysis ──

    # Analyse time-of-day clustering
    tod_counts: dict[str, int] = defaultdict(int)
    for e in confident_sl:
        tod = e.get("time_of_day_session", "UNKNOWN")
        tod_counts[tod] += 1

    # Analyse vol regime clustering
    vol_counts: dict[str, int] = defaultdict(int)
    for e in confident_sl:
        vol = e.get("vol_regime", "UNKNOWN")
        vol_counts[vol] += 1

    # ── Residual variance approximation (Analysis 3) ──
    # Calculate how much of the outcome variance the current components explain.
    # We use the component scores on TP vs SL to estimate predictive power.
    explained_pct = _estimate_explained_variance(tp_events, sl_events)

    # ── Component clustering on confident SL events ──
    # Find which components were scoring HIGH on trades that still lost
    misleading_components = _find_misleading_components(confident_sl)

    # ── Suppression-aware clustering ──
    # For MISSED_OPP events, cluster by suppression_reason to find data-driven insights
    missed_events = [e for e in all_events if e["mode"] == "MISSED_OPP"]
    suppression_insights = _cluster_missed_by_suppression(missed_events)

    # Analyse SL autopsy variant patterns (A hits SL but B/C might not)
    autopsy_insights = _analyse_autopsy_variants(sl_events)

    # ── Candidate components — structural + data-driven ──
    candidates = []

    # Structural candidates (Section 16.7 Failure Mode 3)
    candidates.append({
        "name": "OB snapshot age as continuous score",
        "description": "Replace binary 500ms gate with proportional penalty. "
                       "Fresh OB (<150ms) = no penalty. Aging OB (280-490ms) = -3 to -8 pts.",
        "evidence": "Structural — binary cliff-edge at 500ms ignores gradual staleness degradation.",
        "status": "candidate",
        "source": "structural",
    })

    candidates.append({
        "name": "8-second candle-open blackout",
        "description": "Suppress scoring in first 8 seconds after candle open. "
                       "Body Pressure and Body Acceleration are unreliable in this window.",
        "evidence": "Structural — partial candle body is a spread-wide stub for first 8 seconds.",
        "status": "candidate",
        "source": "structural",
    })

    candidates.append({
        "name": "Tick cadence deceleration",
        "description": "Add negative component when tick frequency is falling while "
                       "tick momentum magnitude is positive. Momentum measures magnitude, "
                       "not cadence — they are different signals.",
        "evidence": "Structural — a move losing energy is not captured by magnitude-only momentum.",
        "status": "candidate",
        "source": "structural",
    })

    # Data-driven candidates from clustering analysis
    if misleading_components:
        for comp_name, avg_on_sl, avg_on_tp in misleading_components[:3]:
            candidates.append({
                "name": f"{comp_name} formula review",
                "description": f"This component averages {avg_on_sl:.1f} pts on confident SL trades "
                               f"vs {avg_on_tp:.1f} pts on TP trades. It is actively misleading "
                               f"the scorer into taking bad direction calls.",
                "evidence": f"Data-driven — {comp_name} scores high on losing trades "
                            f"(score >= 70 that still hit SL). This is Section 16.7 Failure Mode 1.",
                "status": "investigate",
                "source": "data_driven",
            })

    return {
        "total_sl_events": total_sl,
        "confident_sl_events": confident_sl_count,
        "explained_variance_pct": explained_pct,
        "time_of_day_clustering": dict(tod_counts),
        "vol_regime_clustering": dict(vol_counts),
        "misleading_components": misleading_components,
        "suppression_insights": suppression_insights,
        "autopsy_insights": autopsy_insights,
        "candidate_components": candidates,
    }


def _estimate_explained_variance(tp_events: list[dict], sl_events: list[dict]) -> float | None:
    """
    Approximate how much of outcome variance is explained by current components.

    Uses the average absolute delta between TP and SL component scores as a proxy
    for explained variance. Returns a percentage 0-100 or None if insufficient data.
    """
    if len(tp_events) < 20 or len(sl_events) < 20:
        return None

    total_delta = 0.0
    counted = 0

    for comp_key in COMPONENT_KEYS:
        tp_scores = [e["component_scores"].get(comp_key, 0) or 0
                     for e in tp_events if e.get("component_scores")]
        sl_scores = [e["component_scores"].get(comp_key, 0) or 0
                     for e in sl_events if e.get("component_scores")]

        if tp_scores and sl_scores:
            tp_avg = sum(tp_scores) / len(tp_scores)
            sl_avg = sum(sl_scores) / len(sl_scores)
            max_weight = CURRENT_WEIGHTS.get(comp_key, 10)
            # Normalize delta by component weight to get discriminative power
            if max_weight > 0:
                total_delta += abs(tp_avg - sl_avg) / max_weight
                counted += 1

    if counted == 0:
        return None

    # Rough estimate: avg normalized discrimination × 100, capped at 100
    avg_discrimination = total_delta / counted
    explained_pct = min(round(avg_discrimination * 100, 1), 100.0)
    return explained_pct


def _find_misleading_components(confident_sl: list[dict]) -> list[tuple[str, float, float]]:
    """
    Find components that score high on confident SL events.

    Returns list of (component_name, avg_on_confident_sl, avg_on_all_sl)
    sorted by misleading degree (highest first).
    """
    if len(confident_sl) < 10:
        return []

    results = []
    for comp_key in COMPONENT_KEYS:
        scores = [e["component_scores"].get(comp_key, 0) or 0
                  for e in confident_sl if e.get("component_scores")]
        if not scores:
            continue

        avg_score = sum(scores) / len(scores)
        max_weight = CURRENT_WEIGHTS.get(comp_key, 10)

        # Flag if the component is contributing > 60% of its max on losing trades
        if max_weight > 0 and avg_score > max_weight * 0.6:
            results.append((comp_key, round(avg_score, 1), round(max_weight, 1)))

    results.sort(key=lambda x: x[1], reverse=True)
    return results


def _cluster_missed_by_suppression(missed_events: list[dict]) -> dict:
    """
    Cluster MISSED_WOULD_TP events by suppression_reason to find
    which guard is costing the most profitable trades.
    """
    missed_tp = [e for e in missed_events if "TP" in e.get("outcome", "")]
    if not missed_tp:
        return {"total_missed_tp": 0, "dominant_reason": None, "breakdown": {}}

    reason_counts: dict[str, int] = defaultdict(int)
    for e in missed_tp:
        reason = e.get("suppression_reason") or "UNKNOWN"
        reason_counts[reason] += 1

    total = len(missed_tp)
    dominant = max(reason_counts.items(), key=lambda x: x[1]) if reason_counts else (None, 0)
    dominant_pct = round(dominant[1] / max(total, 1) * 100, 1) if dominant[0] else 0

    return {
        "total_missed_tp": total,
        "dominant_reason": dominant[0],
        "dominant_pct": dominant_pct,
        "breakdown": {k: {"count": v, "pct": round(v / max(total, 1) * 100, 1)}
                      for k, v in sorted(reason_counts.items(), key=lambda x: x[1], reverse=True)},
    }


def _analyse_autopsy_variants(sl_events: list[dict]) -> dict:
    """
    Analyse SL autopsy events to detect entry timing patterns.
    - If variant A hits SL but B hits TP → signal fired too late
    - If variant A hits SL but C hits TP → signal fired too early
    - If all variants hit SL → setup was wrong
    """
    # Group autopsy events by trade_id equivalent (session + signal_timestamp + direction)
    grouped: dict[str, dict[str, str]] = defaultdict(dict)
    for e in sl_events:
        if e.get("autopsy_variant") is None:
            continue
        key = f"{e['session_id']}_{e.get('entry_price', 0):.2f}_{e['direction']}"
        grouped[key][e["autopsy_variant"]] = e["outcome"]

    too_late = 0
    too_early = 0
    setup_wrong = 0
    total_autopsies = 0

    for key, variants in grouped.items():
        if "A" not in variants:
            continue
        total_autopsies += 1

        a_sl = "SL" in variants.get("A", "")
        b_tp = "TP" in variants.get("B", "")
        c_tp = "TP" in variants.get("C", "")

        if a_sl:
            if b_tp:
                too_late += 1
            elif c_tp:
                too_early += 1
            elif not b_tp and not c_tp:
                setup_wrong += 1

    return {
        "total_autopsies": total_autopsies,
        "too_late": too_late,
        "too_late_pct": round(too_late / max(total_autopsies, 1) * 100, 1),
        "too_early": too_early,
        "too_early_pct": round(too_early / max(total_autopsies, 1) * 100, 1),
        "setup_wrong": setup_wrong,
        "setup_wrong_pct": round(setup_wrong / max(total_autopsies, 1) * 100, 1),
        "interpretation": {
            "too_late": "Variant B (1 candle earlier) would have hit TP — signal fires too late. "
                        "A scoring component should register higher 1 candle before signal.",
            "too_early": "Variant C (1 candle later) would have hit TP — signal fires too early. "
                         "Consider adding a confirmation gate to Layer 1.",
            "setup_wrong": "All 3 variants hit SL — the setup itself was wrong. "
                           "Check which components scored high on these trades.",
        },
    }


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION E — NEAR-MISS ANALYSIS
# ═══════════════════════════════════════════════════════════════════════════════

def _analyse_near_misses(near_miss_events: list[dict]) -> dict:
    """
    Section E — Near-Miss Analysis (Architecture.md 16.5b Section E).

    Analyses events where the score was 45–59 (passed Layer 1 but missed threshold).
    Identifies which components scored 0 on profitable near-misses, revealing
    systematic blind spots in the scoring algorithm.
    """
    if not near_miss_events:
        return {
            "total": 0, "tp_count": 0, "sl_count": 0, "expire_count": 0,
            "tp_rate": None, "zero_components": [], "gap_analysis": [],
        }

    nm_tp = [e for e in near_miss_events if "TP" in (e["outcome"] or "")]
    nm_sl = [e for e in near_miss_events if "SL" in (e["outcome"] or "")]
    nm_expire = [e for e in near_miss_events if "EXPIRE" in (e["outcome"] or "")]

    total = len(near_miss_events)
    tp_count = len(nm_tp)
    sl_count = len(nm_sl)
    tp_rate = round(tp_count / max(tp_count + sl_count, 1) * 100, 1)

    # Find which components scored 0 on near-miss WOULD_TP events
    zero_components = []
    if nm_tp:
        for comp_key in COMPONENT_KEYS:
            zero_count = 0
            for e in nm_tp:
                cs = e.get("component_scores") or {}
                score = cs.get(comp_key)
                if score is not None and score < 0.5:  # effectively zero
                    zero_count += 1

            if zero_count > 0:
                max_weight = CURRENT_WEIGHTS.get(comp_key, 0)
                # Compute avg value on all TP events (not just near-miss) for comparison
                avg_on_tp = _avg_component_on_tp(comp_key, nm_tp)
                zero_components.append({
                    "component": comp_key,
                    "zero_count": zero_count,
                    "pct_of_near_miss_tp": round(zero_count / max(tp_count, 1) * 100, 1),
                    "max_possible_pts": max_weight,
                    "avg_on_tp_when_nonzero": avg_on_tp,
                })

        zero_components.sort(key=lambda x: x["pct_of_near_miss_tp"], reverse=True)

    # Gap analysis — for each near-miss TP, show score + gap + which components were 0
    gap_analysis = []
    for e in nm_tp[:20]:  # cap at 20 for report size
        cs = e.get("component_scores") or {}
        score = e.get("score") or 0
        zero_comps = [k for k in COMPONENT_KEYS if (cs.get(k) or 0) < 0.5]
        potential_gain = sum(CURRENT_WEIGHTS.get(k, 0) for k in zero_comps)
        gap_analysis.append({
            "score": round(score, 1),
            "gap_to_threshold": round(SCALP_THRESHOLD - score, 1),
            "zero_components": zero_comps,
            "potential_gain_pts": potential_gain,
            "hypothetical_score": round(score + potential_gain * 0.7, 1),  # assume 70% of max
            "outcome": e["outcome"],
            "resolution_time_s": cs.get("resolution_time_s"),
            "mfe_pct": cs.get("max_favorable_excursion_pct"),
        })

    return {
        "total": total,
        "tp_count": tp_count,
        "sl_count": sl_count,
        "expire_count": len(nm_expire),
        "tp_rate": tp_rate,
        "zero_components": zero_components,
        "gap_analysis": gap_analysis,
    }


def _avg_component_on_tp(comp_key: str, tp_events: list[dict]) -> float:
    """Average non-zero component score on TP events."""
    values = []
    for e in tp_events:
        cs = e.get("component_scores") or {}
        v = cs.get(comp_key)
        if v is not None and v > 0.5:
            values.append(v)
    return round(sum(values) / max(len(values), 1), 1)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION F — DIAGNOSTICS (Signal Clustering + Loss Streaks + TP Speed)
# ═══════════════════════════════════════════════════════════════════════════════

def _analyse_diagnostics(events: list[dict]) -> dict:
    """
    Section F — Mode 4 diagnostic patterns (Architecture.md 16.2 Mode 4).

    - TP Speed Analysis: fast vs slow TP resolution times
    - Signal Clustering: 3+ missed-opps within 2 minutes all hitting SL
    - Consecutive Loss Streaks: 5+ SL in same vol regime / time session
    """
    result = {
        "tp_speed": _analyse_tp_speed(events),
        "partial_moves": _analyse_partial_moves(events),
        "signal_clusters": _detect_signal_clusters(events),
        "loss_streaks": _detect_loss_streaks(events),
    }
    return result


def _analyse_tp_speed(events: list[dict]) -> dict:
    """TP Speed Analysis — fast (<30s) vs slow (>120s) resolution."""
    tp_events = [
        e for e in events
        if "TP" in (e["outcome"] or "") and e.get("component_scores")
    ]
    if not tp_events:
        return {"total_tp": 0, "fast_tp": 0, "slow_tp": 0, "avg_speed_s": None, "by_regime": {}}

    speeds = []
    fast_count = 0
    slow_count = 0
    regime_speeds: dict[str, list[float]] = defaultdict(list)

    for e in tp_events:
        cs = e.get("component_scores") or {}
        speed = cs.get("resolution_time_s")
        if speed is None:
            continue

        speeds.append(speed)
        regime = e.get("vol_regime") or "UNKNOWN"
        regime_speeds[regime].append(speed)

        if speed < 30:
            fast_count += 1
        elif speed > 120:
            slow_count += 1

    avg_speed = round(sum(speeds) / max(len(speeds), 1), 1) if speeds else None

    by_regime = {}
    for regime, regime_sp in regime_speeds.items():
        by_regime[regime] = {
            "avg_speed_s": round(sum(regime_sp) / len(regime_sp), 1),
            "fast_count": sum(1 for s in regime_sp if s < 30),
            "slow_count": sum(1 for s in regime_sp if s > 120),
            "n": len(regime_sp),
        }

    return {
        "total_tp": len(speeds),
        "fast_tp": fast_count,
        "slow_tp": slow_count,
        "avg_speed_s": avg_speed,
        "fast_pct": round(fast_count / max(len(speeds), 1) * 100, 1),
        "slow_pct": round(slow_count / max(len(speeds), 1) * 100, 1),
        "by_regime": by_regime,
    }


def _analyse_partial_moves(events: list[dict]) -> dict:
    """Partial Move on Expiry — distinguish 'almost won' from 'went sideways'."""
    expire_events = [
        e for e in events
        if "EXPIRE" in (e["outcome"] or "") and e.get("component_scores")
    ]
    if not expire_events:
        return {"total_expires": 0, "high_mfe_count": 0, "low_mfe_count": 0}

    high_mfe = 0  # MFE >= 60% of TP distance → "almost won"
    low_mfe = 0   # MFE < 20% → "went sideways"
    mid_mfe = 0

    for e in expire_events:
        cs = e.get("component_scores") or {}
        mfe = cs.get("max_favorable_excursion_pct")
        if mfe is None:
            continue

        # Compare MFE to the TP distance (entry→TP as %)
        entry = e.get("entry_price") or 0
        tp = e.get("tp_price") or 0  # not in fetched dict currently — use mfe directly
        # MFE is already a pct of entry — a rough proxy:
        # if MFE > 0.06% it moved meaningfully toward TP
        if mfe >= 0.06:
            high_mfe += 1
        elif mfe < 0.02:
            low_mfe += 1
        else:
            mid_mfe += 1

    return {
        "total_expires": len(expire_events),
        "high_mfe_count": high_mfe,
        "high_mfe_pct": round(high_mfe / max(len(expire_events), 1) * 100, 1),
        "low_mfe_count": low_mfe,
        "low_mfe_pct": round(low_mfe / max(len(expire_events), 1) * 100, 1),
        "mid_mfe_count": mid_mfe,
        "interpretation": {
            "high_mfe": "Price moved >60% toward TP then retraced — time limit may be too short.",
            "low_mfe": "Price barely moved — setup was correctly marginal or market was stagnant.",
        },
    }


def _detect_signal_clusters(events: list[dict]) -> list[dict]:
    """
    Signal Clustering Detection — 3+ missed-opps within 2 minutes all hitting SL.
    Indicates the algorithm was confidently wrong about a regime shift.
    """
    missed_sl = sorted(
        [e for e in events if e["mode"] == "MISSED_OPP" and "SL" in (e["outcome"] or "")],
        key=lambda e: e.get("id", 0),
    )
    if len(missed_sl) < 3:
        return []

    clusters = []
    window_s = 120  # 2 minutes

    i = 0
    while i < len(missed_sl):
        cluster = [missed_sl[i]]
        j = i + 1
        while j < len(missed_sl):
            # Use IDs as proxy for temporal ordering (monotonic)
            id_gap = missed_sl[j]["id"] - missed_sl[i]["id"]
            # Each backtest event is roughly 60s apart (1 candle), so 2 events = ~2 min
            if id_gap <= 3:
                cluster.append(missed_sl[j])
                j += 1
            else:
                break

        if len(cluster) >= 3:
            # All same direction?
            directions = set(e.get("direction") for e in cluster)
            vol_regimes = set(e.get("vol_regime") for e in cluster)
            clusters.append({
                "size": len(cluster),
                "direction": list(directions),
                "vol_regime": list(vol_regimes),
                "session_id": cluster[0].get("session_id"),
                "same_direction": len(directions) == 1,
                "interpretation": "Algorithm was confidently wrong about direction — "
                                  "possible regime shift the scorer cannot detect."
                                  if len(directions) == 1 else
                                  "Mixed direction cluster — market was choppy, scorer overfit.",
            })
            i = j  # skip past cluster
        else:
            i += 1

    return clusters[:10]  # cap output


def _detect_loss_streaks(events: list[dict]) -> list[dict]:
    """
    Consecutive Loss Streak Detection — 5+ WOULD_SL in same vol regime + time session.
    Eliminates randomness — 5 in a row in the same conditions is a pattern.
    """
    # Group events by (vol_regime, time_of_day_session) and look for SL streaks
    sl_events = [e for e in events if "SL" in (e["outcome"] or "")]
    if len(sl_events) < 5:
        return []

    # Sort by session_id + id for temporal ordering
    sl_events.sort(key=lambda e: (e.get("session_id", ""), e.get("id", 0)))

    streaks = []
    current_streak = []

    for e in sl_events:
        key = (e.get("vol_regime"), e.get("time_of_day_session"))

        if current_streak and (current_streak[-1].get("vol_regime"), current_streak[-1].get("time_of_day_session")) == key:
            current_streak.append(e)
        else:
            if len(current_streak) >= 5:
                streaks.append(_summarize_streak(current_streak))
            current_streak = [e]

    if len(current_streak) >= 5:
        streaks.append(_summarize_streak(current_streak))

    return streaks[:10]


def _summarize_streak(streak: list[dict]) -> dict:
    """Summarize a loss streak into a report-friendly dict."""
    # Find most common high-scoring components in the streak
    comp_totals: dict[str, float] = defaultdict(float)
    for e in streak:
        cs = e.get("component_scores") or {}
        for k in COMPONENT_KEYS:
            comp_totals[k] += cs.get(k) or 0

    top_comps = sorted(comp_totals.items(), key=lambda x: x[1], reverse=True)[:3]

    return {
        "length": len(streak),
        "vol_regime": streak[0].get("vol_regime"),
        "time_session": streak[0].get("time_of_day_session"),
        "session_id": streak[0].get("session_id"),
        "top_scoring_components": [{"component": k, "total_pts": round(v, 1)} for k, v in top_comps],
        "interpretation": f"{len(streak)} consecutive SL events in "
                          f"{streak[0].get('vol_regime', '?')} vol / {streak[0].get('time_of_day_session', '?')} session — "
                          f"systematic blind spot for this condition.",
    }
