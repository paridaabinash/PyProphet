from sqlalchemy import Column, Integer, SmallInteger, String, Float, DateTime, Boolean, ForeignKey, Index, JSON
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
    suggested_tp = Column(Float)
    suggested_sl = Column(Float)
    expected_timeframe_mins = Column(Integer)

    # HFT Evolution fields
    signal_tier = Column(SmallInteger, nullable=True)      # enums.SignalTier: 0=STRONG, 1=SCALP
    ob_imbalance = Column(Float, nullable=True)
    tick_momentum = Column(Float, nullable=True)
    trade_duration_s = Column(Integer, nullable=True)

    # Mode Matrix fields
    brain_mode = Column(SmallInteger, nullable=False, default=0, index=True)    # enums.BrainMode
    exchange_mode = Column(SmallInteger, nullable=False, default=0, index=True) # enums.ExchangeMode

    # Relationships
    trades = relationship("UserTrade", back_populates="signal")

    __table_args__ = (
        Index('ix_signals_mode', 'brain_mode', 'exchange_mode'),
    )


class UserTrade(Base):
    __tablename__ = "user_trades"

    id = Column(Integer, primary_key=True, index=True)
    signal_id = Column(Integer, ForeignKey("app_signals.id"))
    status = Column(SmallInteger)                           # enums.TradeStatus: 0=ACTIVE, 1=CLOSED_TP, 2=CLOSED_SL, 3=INVALIDATED
    invalidation_reason = Column(String, nullable=True)
    actual_entry_price = Column(Float)
    actual_tp = Column(Float)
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

    # Mode Matrix fields
    brain_mode = Column(SmallInteger, nullable=False, default=0, index=True)
    exchange_mode = Column(SmallInteger, nullable=False, default=0, index=True)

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
    brain_mode = Column(SmallInteger, nullable=False)       # enums.BrainMode
    exchange_mode = Column(SmallInteger, nullable=False)     # enums.ExchangeMode
    switched_from_brain = Column(SmallInteger, nullable=True)
    switched_from_exchange = Column(SmallInteger, nullable=True)


class ScoringSnapshot(Base):
    """
    Records every scoring evaluation — signals emitted AND all rejections.
    Populated every ~2s by the scoring loop. Foundation for backtesting analysis.

    outcome: enums.ScoringOutcome (SmallInteger 0-12)
    direction: enums.Direction (SmallInteger 0-1, nullable)
    """
    __tablename__ = "scoring_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    pair = Column(String, nullable=False)
    current_price = Column(Float, nullable=False)

    # Evaluation outcome classification
    outcome = Column(SmallInteger, nullable=False)          # enums.ScoringOutcome

    # Direction (None if gate-blocked before direction was determined)
    direction = Column(SmallInteger, nullable=True)         # enums.Direction

    # Layer 1 gate diagnostics
    gate_micro_trend_hh = Column(SmallInteger, nullable=True)
    gate_micro_trend_hl = Column(SmallInteger, nullable=True)
    gate_micro_trend_ll = Column(SmallInteger, nullable=True)
    gate_micro_trend_lh = Column(SmallInteger, nullable=True)
    gate_volatility_ratio = Column(Float, nullable=True)
    gate_spread_pct = Column(Float, nullable=True)

    # Layer 2 component scores (None if gate-blocked)
    score_ob_imbalance = Column(Float, nullable=True)
    score_tick_momentum = Column(Float, nullable=True)
    score_micro_sr = Column(Float, nullable=True)
    score_candle_body = Column(Float, nullable=True)
    score_body_accel = Column(Float, nullable=True)
    score_wick_rejection = Column(Float, nullable=True)
    score_volume_confirm = Column(Float, nullable=True)
    score_liquidation = Column(Float, nullable=True)
    score_htf_channel = Column(Float, nullable=True)
    raw_total = Column(Float, nullable=True)
    normalized_score = Column(Float, nullable=True)

    # Raw market values for what-if replay
    ob_imbalance_value = Column(Float, nullable=True)
    tick_momentum_value = Column(Float, nullable=True)

    # FK to the emitted signal (None for rejections)
    signal_id = Column(Integer, ForeignKey("app_signals.id"), nullable=True)

    # ── Opportunity annotation (populated async, 3+ min after timestamp) ──
    price_after_60s = Column(Float, nullable=True)
    price_after_180s = Column(Float, nullable=True)
    max_favorable_move_pct = Column(Float, nullable=True)
    max_adverse_move_pct = Column(Float, nullable=True)
    was_opportunity = Column(Boolean, nullable=True)
    opportunity_pnl_estimate = Column(Float, nullable=True)
    annotated_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index('ix_snapshots_ts_pair', 'timestamp', 'pair'),
        Index('ix_snapshots_outcome', 'outcome'),
        Index('ix_snapshots_annotated', 'annotated_at'),
    )


class BacktestEvent(Base):
    """
    Section 16 backtest results — completely isolated from live tables.

    Each row represents one hypothetical trade evaluated by the backtest engine:
    - Mode 1 (MISSED_OPP=0): valid setup that was not emitted as a signal
    - Mode 2 (SL_AUTOPSY=1): a CLOSED_SL trade replayed with entry variants A/B/C
    - Mode 3 (NEAR_MISS=2): score 45-59 that passed gates but missed threshold

    All enum columns use SmallInteger for storage efficiency. See backend/enums.py.
    """
    __tablename__ = "backtest_events"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, nullable=False, index=True)
    mode = Column(SmallInteger, nullable=False)              # enums.BacktestMode
    signal_timestamp = Column(DateTime, nullable=False)
    direction = Column(SmallInteger, nullable=False)          # enums.Direction
    entry_price = Column(Float, nullable=False)
    tp_price = Column(Float, nullable=False)
    sl_price = Column(Float, nullable=False)
    score = Column(Float, nullable=True)
    signal_tier = Column(SmallInteger, nullable=True)         # enums.SignalTier
    vol_regime = Column(SmallInteger, nullable=True)          # enums.VolRegime
    time_of_day_session = Column(SmallInteger, nullable=True) # enums.TimeSession
    suppression_reason = Column(SmallInteger, nullable=True)  # enums.SuppressionReason
    outcome = Column(SmallInteger, nullable=False)            # enums.BacktestOutcome
    component_scores = Column(JSON, nullable=True)
    config_snapshot = Column(JSON, nullable=True)
    autopsy_variant = Column(SmallInteger, nullable=True)     # enums.AutopsyVariant
    trade_id = Column(Integer, ForeignKey("user_trades.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index('ix_bt_session', 'session_id'),
        Index('ix_bt_mode_outcome', 'mode', 'outcome'),
        Index('ix_bt_vol_regime', 'vol_regime'),
    )
