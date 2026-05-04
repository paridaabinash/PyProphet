"""
Centralised configuration for the v2 Microstructure Exploitation Engine.
All tunables in one place — no magic numbers scattered across files.
"""
import os

# ─── MODE MATRIX ─────────────────────────────────────────────────────
# Valid brain modes: "pandas" (HFT scalp), "claude" (intraday)
# Valid exchange modes: "testnet", "live"
VALID_BRAIN_MODES = ("pandas", "claude")
VALID_EXCHANGE_MODES = ("testnet", "live")
BLOCKED_COMBINATIONS: set[tuple[str, str]] = set()

# Runtime state — mutable, changed via /api/mode endpoint
_current_brain_mode: str = os.getenv("BRAIN_MODE", "pandas")
_current_exchange_mode: str = os.getenv("EXCHANGE_MODE", "testnet")


def get_brain_mode() -> str:
    return _current_brain_mode


def get_exchange_mode() -> str:
    return _current_exchange_mode


def set_mode(brain: str, exchange: str) -> tuple[bool, str]:
    """Validate and set the active mode. Returns (success, message)."""
    global _current_brain_mode, _current_exchange_mode

    if brain not in VALID_BRAIN_MODES:
        return False, f"Invalid brain mode: {brain}. Valid: {VALID_BRAIN_MODES}"
    if exchange not in VALID_EXCHANGE_MODES:
        return False, f"Invalid exchange mode: {exchange}. Valid: {VALID_EXCHANGE_MODES}"
    if (brain, exchange) in BLOCKED_COMBINATIONS:
        return False, f"Blocked: {brain} + {exchange} is not permitted."

    _current_brain_mode = brain
    _current_exchange_mode = exchange
    return True, f"Mode set to {brain} + {exchange}"


# ─── API KEYS (from .env) ────────────────────────────────────────────
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
BINANCE_TESTNET_API_KEY = os.getenv("BINANCE_TESTNET_API_KEY", "")
BINANCE_TESTNET_SECRET = os.getenv("BINANCE_TESTNET_SECRET", "")
BINANCE_LIVE_API_KEY = os.getenv("BINANCE_LIVE_API_KEY", "")
BINANCE_LIVE_SECRET = os.getenv("BINANCE_LIVE_SECRET", "")

# ─── SYMBOL ──────────────────────────────────────────────────────────
SYMBOL = os.getenv("SYMBOL", "BTCUSDT")
KLINE_INTERVAL = "1m"

# ─── DATA STREAMS ────────────────────────────────────────────────────
TICK_BUFFER_SIZE = 50
# v2: increased from 3 to 10 to give OB Delta Flow a 1s observation window.
# Spoof detection still uses the most recent 3 snapshots (300ms).
OB_SNAPSHOT_HISTORY = 10
OB_STALENESS_MS = 500
HISTORICAL_CANDLES = 300
HISTORICAL_CANDLES_5M = 100
HISTORICAL_CANDLES_15M = 100
HISTORICAL_CANDLES_1H = 100

# ─── SCORING THROTTLE ────────────────────────────────────────────────
SCORING_THROTTLE_S = 2.0
SIGNAL_COOLDOWN_S = 30.0

# ─── LAYER 0 — HARD GATES ────────────────────────────────────────────
PRICE_ACTION_MIN_RANGE_PCT = 0.0008
VOLATILITY_ATR_PERIOD = 14
VOLATILITY_AVG_PERIOD = 50
VOLATILITY_RATIO_MIN = 0.5
VOLATILITY_RATIO_MAX = 2.0
SPREAD_MAX_PCT = 0.025               # % of mid price (3-snapshot averaged)
TICK_STALENESS_MS = 2000
CANDLE_STALENESS_S = 90

# ─── LAYER 1 — REGIME CONTEXT ────────────────────────────────────────
HTF_EMA_15M_FAST = 8
HTF_EMA_15M_SLOW = 21
HTF_EMA_1H = 50

VOL_REGIME_LOW_MAX = 0.8
VOL_REGIME_HIGH_MIN = 1.5

LS_OVERLEVERAGED_LONG = 3.0
LS_OVERLEVERAGED_SHORT = 0.33

MACRO_PROXIMITY_PCT = 0.003          # 0.3% from 24h high/low
MACRO_LOOKBACK_1M_CANDLES = 1440      # 24h on 1m

# Bias modifier clamping — prevents regime context from overwhelming the score
BIAS_MODIFIER_MIN = 0.7
BIAS_MODIFIER_MAX = 1.4

# ─── LAYER 2 — MICROSTRUCTURE SCORING WEIGHTS ────────────────────────
# Tier 1 — Truly unavailable to chart-readers (67 pts)
WEIGHT_OB_PRESSURE = 25
WEIGHT_OB_DELTA_FLOW = 15
WEIGHT_TICK_AGGRESSION = 12
WEIGHT_TRADE_SIZE_SKEW = 5
WEIGHT_SPOOF_PENALTY = 10            # applied as NEGATIVE up to -10

# Tier 2 — Event detection (25 pts)
WEIGHT_LIQUIDATION = 15
WEIGHT_SWEEP_BONUS = 10

# Total raw score (spoof penalty is deducted on top, not part of max)
RAW_SCORE_TOTAL = 92

# OB Pressure level weights (best level = strongest execution intent)
OB_PRESSURE_LEVEL_WEIGHTS = (5, 3, 2, 1, 1)

# Spoof detection
SPOOF_WALL_THRESHOLD_BTC = 5.0
SPOOF_WINDOW_SNAPSHOTS = 3           # 300ms window

# Trade size skew thresholds
TRADE_SIZE_LARGE_MULT = 3.0          # x median = "large"

# ─── LAYER 3 — TIER QUALIFICATION ────────────────────────────────────
# Regime-aware thresholds against normalized score (0-100)
TIER_HTF_ALIGNED_EXTENDED = 65
TIER_HTF_ALIGNED_STRONG = 55
TIER_HTF_ALIGNED_SCALP = 45
TIER_HTF_AGAINST_SCALP = 60
TIER_NEUTRAL_STRONG = 60
TIER_NEUTRAL_SCALP = 50

# ─── LAYER 4 — TARGET GENERATION ─────────────────────────────────────
# v2.1 (post-bulk-analysis A1/A2): SCALP/STRONG use fixed-percentage TP/SL
# calibrated to the empirical edge horizon (≤0.20% in 3 min). EXTENDED uses
# percentage-based trail with activation > distance to lock in a profit floor.
# See .agent/rules/v2_bulk_analysis_report.md sections A1/A2.

SCALP_TP_PCT = 0.0015                # was 0.0012 — 0.15% clears fee gate with margin
SCALP_SL_PCT = 0.0008                # 0.08%
STRONG_TP_PCT = 0.0020               # 0.20% — edge boundary upper limit
STRONG_SL_PCT = 0.0012               # 0.12%

# EXTENDED — percentage-based trail. activate > distance ⇒ ≥0.05% locked profit.
TRAIL_ACTIVATE_PCT = 0.0025          # 0.25% favorable move before trail arms
TRAIL_DISTANCE_PCT = 0.0020          # 0.20% trail-behind distance
EXTENDED_INITIAL_SL_PCT = 0.0020     # 0.20% initial SL before activation

# Structural cap — when a liquidation cluster sits between entry and the
# percentage TP, pull TP closer to (level_distance × ratio). Never widens.
STRUCTURAL_TP_CAP_RATIO = 0.6

# Liquidation structural anchor params (LIQ_SL_BUFFER_PCT still used for
# liquidation cluster scoring; the ratio/depth constants below are retained
# for backtest/analysis tooling but are no longer applied to live placement).
LIQ_PROXIMITY_MAX_PCT = 0.02
LIQ_SL_BUFFER_PCT = 0.0005           # 0.05% beyond level
LIQ_TP_DEPTH_RATIO_BASE = 0.6        # legacy — superseded by STRUCTURAL_TP_CAP_RATIO
LIQ_TP_DEPTH_RATIO_GAIN = 0.2        # legacy — unused after A1
LIQ_OI_VELOCITY_MULT_MAX = 1.3
LIQ_OI_VELOCITY_GAIN = 3000

# Score-scaled TP multiplier ranges per tier — retained as telemetry only.
# Live SCALP/STRONG/EXTENDED TPs no longer scale with tp_mult; the value is
# still computed and persisted for offline correlation analysis.
TP_MULT_SCALP_MIN = 1.0
TP_MULT_SCALP_MAX = 1.3
TP_MULT_STRONG_MIN = 1.3
TP_MULT_STRONG_MAX = 1.7
TP_MULT_EXTENDED_MIN = 1.7
TP_MULT_EXTENDED_MAX = 2.5

# Legacy ATR-based trail/SL params — superseded by the *_PCT constants above.
# Kept defined so any cfg.X consumer (notably backtest_v2 documentation rows)
# can still reference them without ImportError.
TRAIL_ACTIVATE_ATR_MULT = 0.5
TRAIL_DISTANCE_ATR_MULT = 0.7
SL_MIN_DISTANCE_ATR_FRAC = 0.3
SL_FALLBACK_ATR_MULT = 1.0

# ─── LAYER 5 — SAFETY & EXECUTION ────────────────────────────────────
# Calibrated to Binance Futures USDT-M VIP0 taker (0.05% per side base).
# With 10% BNB fee discount enabled (BNB held in account), effective rate
# is 0.045% per side = 0.09% round-trip on a complete buy+sell cycle.
#
# Maker (limit) fees would be 5x lower (0.018% per side = 0.036% round-trip)
# but the bot uses market orders for immediate fills on time-sensitive
# microstructure signals — limit orders introduce fill-selection bias that
# destroys signal value. Taker rate is the architecturally correct choice.
BINANCE_FEE_PCT = 0.00045            # was 0.001 — production-calibrated taker w/ BNB
FEE_VIABILITY_MULT = 2.5             # unchanged — keeps 2.5× margin over actual fee
# Effective fee gate: TP must be >= entry × 0.00045 × 2.5 = 0.1125% of entry

# ─── TIME LIMITS PER TIER ────────────────────────────────────────────
SCALP_TIME_LIMIT_S = 180
STRONG_TIME_LIMIT_S = 300
EXTENDED_TIME_LIMIT_S = 600

# ─── MID-TRADE INVERSION DETECTION ───────────────────────────────────
MID_TRADE_INVERSION_ENABLED = True
MID_TRADE_INVERSION_THRESHOLD = 60.0      # opposing direction normalized score
MID_TRADE_INVERSION_MARGIN = 5.0          # opposing must beat same-direction by this much
MID_TRADE_INVERSION_CYCLES = 3            # consecutive scoring cycles required
MID_TRADE_SPOOF_INSTANT_EXIT = -8.0       # spoof penalty severity for instant exit
MID_TRADE_HTF_FLIP_BIAS_THRESHOLD = 0.85  # bias modifier below this = HTF flip

# ─── OPEN INTEREST DATA ─────────────────────────────────────────────
OI_CACHE_TTL_S = 30
OI_HISTORY_SIZE = 30
BINANCE_FUTURES_OI_URL = "https://fapi.binance.com/fapi/v1/openInterest"
BINANCE_FUTURES_LS_URL = "https://fapi.binance.com/futures/data/topLongShortPositionRatio"

# ─── WEBSOCKET URLS ──────────────────────────────────────────────────
BINANCE_WS_BASE = "wss://stream.binance.com:9443/ws"
BINANCE_TESTNET_WS_BASE = "wss://testnet.binance.vision/ws"
KLINE_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_{KLINE_INTERVAL}"
KLINE_5M_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_5m"
KLINE_15M_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_15m"
KLINE_1H_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_1h"
ORDERBOOK_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@depth5@100ms"
BINANCE_REST_URL = "https://api.binance.com/api/v3/klines"

# ─── LIFECYCLE ────────────────────────────────────────────────────────
LIFECYCLE_POLL_FAST_S = 2
LIFECYCLE_POLL_SLOW_S = 10

# ─── PAPER TRADING ────────────────────────────────────────────────────
TRADE_AMOUNT_USDT = float(os.getenv("TRADE_AMOUNT_USDT", "100.0"))
SIMULATED_FEE_PCT = float(os.getenv("SIMULATED_FEE_PCT", "0.00045"))  # was 0.001
STARTING_BALANCE_USDT = float(os.getenv("STARTING_BALANCE_USDT", "10000.0"))
MAX_CONCURRENT_TRADES = int(os.getenv("MAX_CONCURRENT_TRADES", "1"))

# ─── RECORD-AND-REPLAY ────────────────────────────────────────────────
# Capture every raw ingestion input (klines, depth5, OI, L/S) into the
# raw_market_events table during live runs. The replay engine consumes
# these rows to re-drive the brain over the same MarketState live saw.
RAW_EVENT_RECORDING_ENABLED = os.getenv("RAW_EVENT_RECORDING_ENABLED", "true").lower() == "true"
RAW_EVENT_FLUSH_INTERVAL_S = float(os.getenv("RAW_EVENT_FLUSH_INTERVAL_S", "2.0"))
RAW_EVENT_FLUSH_BATCH_SIZE = int(os.getenv("RAW_EVENT_FLUSH_BATCH_SIZE", "500"))
RAW_EVENT_QUEUE_MAX = int(os.getenv("RAW_EVENT_QUEUE_MAX", "5000"))
RAW_EVENT_RETENTION_DAYS = int(os.getenv("RAW_EVENT_RETENTION_DAYS", "30"))

# ─── DATABASE ─────────────────────────────────────────────────────────
DATABASE_POOL_SIZE = 10
DATABASE_MAX_OVERFLOW = 20
