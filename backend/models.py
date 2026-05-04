from sqlalchemy import Column, Integer, BigInteger, SmallInteger, String, Float, DateTime, Boolean, ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from datetime import datetime
from .database import Base


class AppSignal(Base):
    __tablename__ = "app_signals"

    id = Column(Integer, primary_key=True, index=True)
    pair = Column(String, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    direction = Column(SmallInteger)                       # enums.Direction: 0=LONG, 1=SHORT
    probability_score = Column(Integer)
    suggested_entry_price = Column(Float)
    suggested_tp = Column(Float, nullable=True)            # nullable for trailing exits
    suggested_sl = Column(Float)
    expected_timeframe_mins = Column(Integer)

    # v2 architecture fields
    signal_tier = Column(SmallInteger, nullable=True)      # 0=STRONG, 1=SCALP, 2=EXTENDED
    trade_duration_s = Column(Integer, nullable=True)
    exit_strategy = Column(String, nullable=False, default="fixed")  # "fixed" | "trailing"
    tp_multiplier = Column(Float, nullable=True)

    # Mode Matrix fields
    brain_mode = Column(SmallInteger, nullable=False, default=0, index=True)
    exchange_mode = Column(SmallInteger, nullable=False, default=0, index=True)

    # Replay tagging — NULL = live, otherwise FK to replay_runs.id
    replay_run_id = Column(Integer, ForeignKey("replay_runs.id", ondelete="CASCADE"), nullable=True, index=True)

    # Relationships
    trades = relationship("UserTrade", back_populates="signal")

    __table_args__ = (
        Index('ix_signals_mode', 'brain_mode', 'exchange_mode'),
    )


class UserTrade(Base):
    __tablename__ = "user_trades"

    id = Column(Integer, primary_key=True, index=True)
    signal_id = Column(Integer, ForeignKey("app_signals.id"))
    status = Column(SmallInteger)
    invalidation_reason = Column(String, nullable=True)
    actual_entry_price = Column(Float)
    actual_tp = Column(Float, nullable=True)               # nullable for trailing
    actual_sl = Column(Float)
    close_price = Column(Float, nullable=True)
    realized_pnl = Column(Float, nullable=True)

    # Paper trading fields
    amount_usdt = Column(Float, nullable=True)
    quantity = Column(Float, nullable=True)
    fee_usdt = Column(Float, nullable=True)
    realized_pnl_usdt = Column(Float, nullable=True)
    opened_at = Column(DateTime, nullable=True)
    closed_at = Column(DateTime, nullable=True)

    # ── v2: trailing-stop columns (EXTENDED tier) ──────────────────
    exit_strategy = Column(String, nullable=False, default="fixed")  # "fixed" | "trailing"
    trail_activate_distance = Column(Float, nullable=True)
    trail_distance = Column(Float, nullable=True)
    trail_high_water_mark = Column(Float, nullable=True)   # for LONG
    trail_low_water_mark = Column(Float, nullable=True)    # for SHORT
    trail_active = Column(Boolean, default=False)

    # Mode Matrix fields
    brain_mode = Column(SmallInteger, nullable=False, default=0, index=True)
    exchange_mode = Column(SmallInteger, nullable=False, default=0, index=True)

    # Replay tagging — NULL = live, otherwise FK to replay_runs.id
    replay_run_id = Column(Integer, ForeignKey("replay_runs.id", ondelete="CASCADE"), nullable=True, index=True)

    # Relationships
    signal = relationship("AppSignal", back_populates="trades")

    __table_args__ = (
        Index('ix_trades_mode', 'brain_mode', 'exchange_mode'),
    )


class ModeSession(Base):
    """Tracks mode switches with timestamps for audit trail."""
    __tablename__ = "mode_sessions"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    brain_mode = Column(SmallInteger, nullable=False)
    exchange_mode = Column(SmallInteger, nullable=False)
    switched_from_brain = Column(SmallInteger, nullable=True)
    switched_from_exchange = Column(SmallInteger, nullable=True)


class ScoringSnapshot(Base):
    """
    Records every scoring evaluation (v2 architecture) — signals AND rejections.
    Populated every ~2s by the scoring loop.
    """
    __tablename__ = "scoring_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    pair = Column(String, nullable=False)
    current_price = Column(Float, nullable=False)

    outcome = Column(SmallInteger, nullable=False)          # enums.ScoringOutcome
    direction = Column(SmallInteger, nullable=True)         # enums.Direction
    tier = Column(SmallInteger, nullable=True)              # enums.SignalTier

    # Layer 0 gates
    gate_price_action_range_pct = Column(Float, nullable=True)
    gate_volatility_ratio = Column(Float, nullable=True)
    gate_spread_pct = Column(Float, nullable=True)
    gate_data_freshness_ok = Column(Boolean, nullable=True)
    gate_cooldown_remaining_s = Column(Float, nullable=True)

    # Layer 1 regime
    htf_trend = Column(String, nullable=True)
    htf_strength = Column(Float, nullable=True)
    volatility_regime = Column(String, nullable=True)
    session = Column(String, nullable=True)
    in_kill_zone = Column(Boolean, nullable=True)
    ls_ratio = Column(Float, nullable=True)
    ls_extreme = Column(String, nullable=True)
    near_24h_high = Column(Boolean, nullable=True)
    near_24h_low = Column(Boolean, nullable=True)
    bias_modifier_long = Column(Float, nullable=True)
    bias_modifier_short = Column(Float, nullable=True)

    # Layer 2 component scores per direction
    score_ob_pressure_long = Column(Float, nullable=True)
    score_ob_pressure_short = Column(Float, nullable=True)
    score_ob_delta_flow_long = Column(Float, nullable=True)
    score_ob_delta_flow_short = Column(Float, nullable=True)
    score_tick_aggression_long = Column(Float, nullable=True)
    score_tick_aggression_short = Column(Float, nullable=True)
    score_trade_size_skew_long = Column(Float, nullable=True)
    score_trade_size_skew_short = Column(Float, nullable=True)
    score_spoof_long = Column(Float, nullable=True)
    score_spoof_short = Column(Float, nullable=True)
    score_liquidation_long = Column(Float, nullable=True)
    score_liquidation_short = Column(Float, nullable=True)
    score_sweep_long = Column(Float, nullable=True)
    score_sweep_short = Column(Float, nullable=True)

    long_raw_total = Column(Float, nullable=True)
    short_raw_total = Column(Float, nullable=True)
    long_normalized = Column(Float, nullable=True)
    short_normalized = Column(Float, nullable=True)
    raw_total = Column(Float, nullable=True)
    normalized_score = Column(Float, nullable=True)

    signal_id = Column(Integer, ForeignKey("app_signals.id"), nullable=True)

    # Replay tagging — NULL = live, otherwise FK to replay_runs.id
    replay_run_id = Column(Integer, ForeignKey("replay_runs.id", ondelete="CASCADE"), nullable=True, index=True)

    __table_args__ = (
        Index('ix_snapshots_ts_pair', 'timestamp', 'pair'),
        Index('ix_snapshots_outcome', 'outcome'),
    )


class RawMarketEvent(Base):
    """
    Captured raw inputs from live ingestion — the replay source-of-truth.
    One row per WebSocket message / REST poll. Always-on while live ingestion runs.
    Replay reads these rows in (event_type, captured_at_ms) order to drive the brain.
    """
    __tablename__ = "raw_market_events"

    id = Column(Integer, primary_key=True, index=True)
    captured_at_ms = Column(BigInteger, nullable=False)         # event-time epoch ms (NOT ingest time)
    event_type = Column(SmallInteger, nullable=False)           # 0=KLINE_1M 1=KLINE_5M 2=KLINE_15M 3=KLINE_1H 4=DEPTH5 5=OI 6=LS_RATIO
    payload = Column(JSONB, nullable=False)                     # shape varies per event_type, see services/recorder.py
    ingested_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index('ix_raw_events_captured_at', 'captured_at_ms'),
        Index('ix_raw_events_type_time', 'event_type', 'captured_at_ms'),
    )


class ReplayRun(Base):
    """
    Metadata for one record-and-replay job. AppSignal/UserTrade/ScoringSnapshot rows
    written during a replay carry replay_run_id pointing here. ON DELETE CASCADE means
    deleting a run wipes its tagged output rows automatically.
    """
    __tablename__ = "replay_runs"

    id = Column(Integer, primary_key=True, index=True)
    label = Column(String, nullable=True)                       # user-supplied free text
    window_start_ms = Column(BigInteger, nullable=False)
    window_end_ms = Column(BigInteger, nullable=False)
    brain_mode = Column(SmallInteger, nullable=False)           # enums.BrainMode
    exchange_mode = Column(SmallInteger, nullable=False)
    config_snapshot = Column(JSONB, nullable=True)              # frozen copy of the config values used
    status = Column(String, nullable=False, default="PENDING")  # PENDING | RUNNING | COMPLETED | FAILED | CANCELLED
    progress_pct = Column(Float, nullable=False, default=0.0)
    events_processed = Column(Integer, nullable=False, default=0)
    ticks_evaluated = Column(Integer, nullable=False, default=0)
    signals_emitted = Column(Integer, nullable=False, default=0)
    error_message = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index('ix_replay_runs_status', 'status'),
        Index('ix_replay_runs_created_at', 'created_at'),
    )
