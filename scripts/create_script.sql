-- ────────────────────────────────────────────────────────────────────
-- 1. app_signals  — every emitted signal (Layer 4 output)
-- ────────────────────────────────────────────────────────────────────
CREATE TABLE app_signals (
    id                       SERIAL       PRIMARY KEY,
    pair                     VARCHAR,
    timestamp                TIMESTAMP    DEFAULT (NOW() AT TIME ZONE 'utc'),
    direction                SMALLINT,                                -- 0=LONG, 1=SHORT
    probability_score        INTEGER,                                 -- normalized 0-100
    suggested_entry_price    DOUBLE PRECISION,
    suggested_tp             DOUBLE PRECISION,                        -- NULL for trailing exits
    suggested_sl             DOUBLE PRECISION,
    expected_timeframe_mins  INTEGER,
    -- v2 fields
    signal_tier              SMALLINT,                                -- 0=STRONG, 1=SCALP, 2=EXTENDED
    trade_duration_s         INTEGER,
    exit_strategy            VARCHAR      NOT NULL DEFAULT 'fixed',   -- 'fixed' | 'trailing'
    tp_multiplier            DOUBLE PRECISION,
    -- mode matrix
    brain_mode               SMALLINT     NOT NULL DEFAULT 0,
    exchange_mode            SMALLINT     NOT NULL DEFAULT 0
);

CREATE INDEX ix_app_signals_pair          ON app_signals (pair);
CREATE INDEX ix_app_signals_brain_mode    ON app_signals (brain_mode);
CREATE INDEX ix_app_signals_exchange_mode ON app_signals (exchange_mode);
CREATE INDEX ix_signals_mode              ON app_signals (brain_mode, exchange_mode);


-- ────────────────────────────────────────────────────────────────────
-- 2. user_trades  — paper-trading positions opened from signals
-- ────────────────────────────────────────────────────────────────────
CREATE TABLE user_trades (
    id                        SERIAL              PRIMARY KEY,
    signal_id                 INTEGER             REFERENCES app_signals(id),
    status                    SMALLINT,                              -- 0=ACTIVE 1=CLOSED_TP 2=CLOSED_SL 3=INVALIDATED 4=CLOSED_TRAIL
    invalidation_reason       VARCHAR,                               -- 'TIME_LIMIT_*', 'INVALIDATED_SPOOF_*', 'INVALIDATED_INVERSION_*', 'INVALIDATED_HTF_FLIP_*'
    actual_entry_price        DOUBLE PRECISION,
    actual_tp                 DOUBLE PRECISION,                      -- NULL for trailing
    actual_sl                 DOUBLE PRECISION,
    close_price               DOUBLE PRECISION,
    realized_pnl              DOUBLE PRECISION,                      -- raw price delta
    -- paper trading
    amount_usdt               DOUBLE PRECISION,
    quantity                  DOUBLE PRECISION,
    fee_usdt                  DOUBLE PRECISION,
    realized_pnl_usdt         DOUBLE PRECISION,                      -- net of fees
    opened_at                 TIMESTAMP,
    closed_at                 TIMESTAMP,
    -- v2 trailing-stop columns (EXTENDED tier, §3.8)
    exit_strategy             VARCHAR             NOT NULL DEFAULT 'fixed',
    trail_activate_distance   DOUBLE PRECISION,
    trail_distance            DOUBLE PRECISION,
    trail_high_water_mark     DOUBLE PRECISION,                      -- for LONG
    trail_low_water_mark      DOUBLE PRECISION,                      -- for SHORT
    trail_active              BOOLEAN             DEFAULT FALSE,
    -- mode matrix
    brain_mode                SMALLINT            NOT NULL DEFAULT 0,
    exchange_mode             SMALLINT            NOT NULL DEFAULT 0
);

CREATE INDEX ix_user_trades_brain_mode    ON user_trades (brain_mode);
CREATE INDEX ix_user_trades_exchange_mode ON user_trades (exchange_mode);
CREATE INDEX ix_trades_mode               ON user_trades (brain_mode, exchange_mode);


-- ────────────────────────────────────────────────────────────────────
-- 3. scoring_snapshots  — every Layer 0→3 evaluation (~one row / 2s)
-- ────────────────────────────────────────────────────────────────────
CREATE TABLE scoring_snapshots (
    id                            SERIAL              PRIMARY KEY,
    timestamp                     TIMESTAMP           NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc'),
    pair                          VARCHAR             NOT NULL,
    current_price                 DOUBLE PRECISION    NOT NULL,
    outcome                       SMALLINT            NOT NULL,        -- enums.ScoringOutcome
    direction                     SMALLINT,                            -- enums.Direction
    tier                          SMALLINT,                            -- enums.SignalTier

    -- Layer 0 gates
    gate_price_action_range_pct   DOUBLE PRECISION,
    gate_volatility_ratio         DOUBLE PRECISION,
    gate_spread_pct               DOUBLE PRECISION,
    gate_data_freshness_ok        BOOLEAN,
    gate_cooldown_remaining_s     DOUBLE PRECISION,

    -- Layer 1 regime
    htf_trend                     VARCHAR,                             -- 'UP' | 'DOWN' | 'NEUTRAL'
    htf_strength                  DOUBLE PRECISION,
    volatility_regime             VARCHAR,                             -- 'LOW' | 'NORMAL' | 'HIGH'
    session                       VARCHAR,                             -- 'ASIA' | 'EUROPE' | 'US' | 'OVERLAP' | 'QUIET'
    in_kill_zone                  BOOLEAN,
    ls_ratio                      DOUBLE PRECISION,
    ls_extreme                    VARCHAR,                             -- NULL | 'OVERLEVERAGED_LONG' | 'OVERLEVERAGED_SHORT'
    near_24h_high                 BOOLEAN,
    near_24h_low                  BOOLEAN,
    bias_modifier_long            DOUBLE PRECISION,
    bias_modifier_short           DOUBLE PRECISION,

    -- Layer 2 per-direction component scores
    score_ob_pressure_long        DOUBLE PRECISION,
    score_ob_pressure_short       DOUBLE PRECISION,
    score_ob_delta_flow_long      DOUBLE PRECISION,
    score_ob_delta_flow_short     DOUBLE PRECISION,
    score_tick_aggression_long    DOUBLE PRECISION,
    score_tick_aggression_short   DOUBLE PRECISION,
    score_trade_size_skew_long    DOUBLE PRECISION,
    score_trade_size_skew_short   DOUBLE PRECISION,
    score_spoof_long              DOUBLE PRECISION,                    -- negative penalty
    score_spoof_short             DOUBLE PRECISION,                    -- negative penalty
    score_liquidation_long        DOUBLE PRECISION,
    score_liquidation_short       DOUBLE PRECISION,
    score_sweep_long              DOUBLE PRECISION,
    score_sweep_short             DOUBLE PRECISION,

    -- aggregates
    long_raw_total                DOUBLE PRECISION,
    short_raw_total               DOUBLE PRECISION,
    long_normalized               DOUBLE PRECISION,                    -- post bias modifier, 0-100
    short_normalized              DOUBLE PRECISION,
    raw_total                     DOUBLE PRECISION,                    -- chosen direction
    normalized_score              DOUBLE PRECISION,                    -- chosen direction

    -- FK to emitted signal (NULL on rejections)
    signal_id                     INTEGER             REFERENCES app_signals(id)
);

CREATE INDEX ix_snapshots_ts_pair  ON scoring_snapshots (timestamp, pair);
CREATE INDEX ix_snapshots_outcome  ON scoring_snapshots (outcome);


-- ────────────────────────────────────────────────────────────────────
-- 4. mode_sessions  — audit log of brain/exchange mode switches
-- ────────────────────────────────────────────────────────────────────
CREATE TABLE mode_sessions (
    id                      SERIAL      PRIMARY KEY,
    timestamp               TIMESTAMP   DEFAULT (NOW() AT TIME ZONE 'utc'),
    brain_mode              SMALLINT    NOT NULL,
    exchange_mode           SMALLINT    NOT NULL,
    switched_from_brain     SMALLINT,
    switched_from_exchange  SMALLINT
);


-- ────────────────────────────────────────────────────────────────────
-- 5. raw_market_events  — live-captured raw ingestion inputs (replay source)
-- ────────────────────────────────────────────────────────────────────
CREATE TABLE raw_market_events (
    id                SERIAL              PRIMARY KEY,
    captured_at_ms    BIGINT              NOT NULL,                      -- event-time epoch ms (NOT ingest time)
    event_type        SMALLINT            NOT NULL,                      -- 0=KLINE_1M 1=KLINE_5M 2=KLINE_15M 3=KLINE_1H 4=DEPTH5 5=OI 6=LS_RATIO
    payload           JSONB               NOT NULL,                      -- shape varies per event_type, see services/recorder.py
    ingested_at       TIMESTAMP           DEFAULT (NOW() AT TIME ZONE 'utc')
);

CREATE INDEX ix_raw_events_captured_at  ON raw_market_events (captured_at_ms);
CREATE INDEX ix_raw_events_type_time    ON raw_market_events (event_type, captured_at_ms);


-- ────────────────────────────────────────────────────────────────────
-- 6. replay_runs  — metadata for each record-and-replay job
-- ────────────────────────────────────────────────────────────────────
CREATE TABLE replay_runs (
    id                  SERIAL              PRIMARY KEY,
    label               VARCHAR,                                          -- user-supplied free text
    window_start_ms     BIGINT              NOT NULL,
    window_end_ms       BIGINT              NOT NULL,
    brain_mode          SMALLINT            NOT NULL,                     -- enums.BrainMode (replay re-runs against any brain)
    exchange_mode       SMALLINT            NOT NULL,
    config_snapshot     JSONB,                                            -- frozen copy of the config values used
    status              VARCHAR             NOT NULL DEFAULT 'PENDING',   -- 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED'
    progress_pct        DOUBLE PRECISION    NOT NULL DEFAULT 0,
    events_processed    INTEGER             NOT NULL DEFAULT 0,
    ticks_evaluated     INTEGER             NOT NULL DEFAULT 0,
    signals_emitted     INTEGER             NOT NULL DEFAULT 0,
    error_message       VARCHAR,
    created_at          TIMESTAMP           DEFAULT (NOW() AT TIME ZONE 'utc'),
    started_at          TIMESTAMP,
    completed_at        TIMESTAMP
);

CREATE INDEX ix_replay_runs_status      ON replay_runs (status);
CREATE INDEX ix_replay_runs_created_at  ON replay_runs (created_at DESC);


-- ────────────────────────────────────────────────────────────────────
-- 7. Tag existing tables with optional replay_run_id (nullable, NULL = live)
-- ────────────────────────────────────────────────────────────────────
ALTER TABLE app_signals
    ADD COLUMN replay_run_id INTEGER REFERENCES replay_runs(id) ON DELETE CASCADE;
CREATE INDEX ix_app_signals_replay_run_id ON app_signals (replay_run_id);

ALTER TABLE user_trades
    ADD COLUMN replay_run_id INTEGER REFERENCES replay_runs(id) ON DELETE CASCADE;
CREATE INDEX ix_user_trades_replay_run_id ON user_trades (replay_run_id);

ALTER TABLE scoring_snapshots
    ADD COLUMN replay_run_id INTEGER REFERENCES replay_runs(id) ON DELETE CASCADE;
CREATE INDEX ix_scoring_snapshots_replay_run_id ON scoring_snapshots (replay_run_id);
