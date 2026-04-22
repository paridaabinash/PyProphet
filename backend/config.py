"""
Centralised configuration for the HFT Scalp Engine.
All tunables in one place — no magic numbers scattered across files.
"""
import os

# ─── MODE MATRIX ─────────────────────────────────────────────────────
# Valid brain modes: "pandas" (HFT scalp), "claude" (intraday), "random" (dev)
# Valid exchange modes: "testnet", "live"
VALID_BRAIN_MODES = ("pandas", "claude", "random")
VALID_EXCHANGE_MODES = ("testnet", "live")
BLOCKED_COMBINATIONS = {("random", "live")}  # Hard-blocked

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
OB_SNAPSHOT_HISTORY = 3
OB_STALENESS_MS = 500
HISTORICAL_CANDLES = 300

# ─── SCORING THROTTLE ────────────────────────────────────────────────
SCORING_THROTTLE_S = 2.0
SIGNAL_COOLDOWN_S = 30.0

# ─── LAYER 1: GATEKEEPERS ────────────────────────────────────────────
MICRO_TREND_CANDLES = 5
MICRO_TREND_MIN_PAIRS = 3
VOLATILITY_ATR_PERIOD = 14
VOLATILITY_AVG_PERIOD = 50
VOLATILITY_RATIO_MIN = 0.5
VOLATILITY_RATIO_MAX = 3.0
SPREAD_MAX_PCT = 0.05

# ─── LAYER 2: SCORING WEIGHTS ────────────────────────────────────────
WEIGHT_OB_IMBALANCE = 25
WEIGHT_TICK_MOMENTUM = 20
WEIGHT_LIQUIDATION = 15
WEIGHT_MICRO_SR = 12
WEIGHT_CANDLE_BODY = 10
WEIGHT_BODY_ACCEL = 8
WEIGHT_WICK_REJECTION = 8
WEIGHT_SWEEP_BONUS = 15
WEIGHT_VOLUME_CONFIRM = 7
WEIGHT_HTF_CHANNEL = 5
RAW_SCORE_TOTAL = 110

# ─── SIGNAL TIERS ────────────────────────────────────────────────────
STRONG_THRESHOLD = 75
SCALP_THRESHOLD = 60

# ─── TARGET GENERATION ───────────────────────────────────────────────
STRONG_TP_MULT = 1.5
STRONG_SL_MULT = 0.75
SCALP_TP_MULT = 1.0
SCALP_SL_MULT = 0.5
EXTENDED_SL_MULT = 0.75
EXTENDED_LIQ_TP_RATIO = 0.8      # TP at 80% of the distance to liquidation zone
EXTENDED_MIN_RR = 2.0             # Minimum risk:reward for extended TP
MIN_RANGE_PCT = 0.0008
TICK_WINDOW_FOR_RANGE = 20

# ─── SAFETY GUARDS ───────────────────────────────────────────────────
BINANCE_FEE_PCT = 0.001
FEE_VIABILITY_MULT = 2.5
SCALP_TIME_LIMIT_S = 180
STRONG_TIME_LIMIT_S = 300
EXTENDED_TIME_LIMIT_S = 600

# ─── 1H EMA CACHE ────────────────────────────────────────────────────
HTF_EMA_CACHE_TTL_S = 300
HTF_EMA_LENGTH = 200
HTF_EMA_CANDLES = 250

# ─── LIQUIDATION ESTIMATION ─────────────────────────────────────────
LIQ_PROXIMITY_MAX_PCT = 0.02     # Only consider swing levels within 2% of price
LIQ_OI_GROWTH_BONUS = 1.3        # Score multiplier when OI is growing 2%+
LIQ_SCORE_THRESHOLD_FOR_EXTENDED = 10  # Min liquidation score to qualify for EXTENDED tier

# ─── OPEN INTEREST DATA ─────────────────────────────────────────────
OI_CACHE_TTL_S = 30               # Refresh open interest every 30 seconds
OI_HISTORY_SIZE = 30              # ~30 readings = ~15 min window
BINANCE_FUTURES_OI_URL = "https://fapi.binance.com/fapi/v1/openInterest"
BINANCE_FUTURES_LS_URL = "https://fapi.binance.com/futures/data/topLongShortPositionRatio"

# ─── HTF TREND CHANNEL ──────────────────────────────────────────────
HTF_CHANNEL_CANDLES_1M = 60       # 60 × 1m candles = four 15m bars for regression
HTF_CHANNEL_BLOCK_UPPER = 0.85   # Block LONG if price above this channel position
HTF_CHANNEL_BLOCK_LOWER = 0.15   # Block SHORT if price below this channel position
HTF_CHANNEL_BONUS_UPPER = 0.7    # Full bonus for SHORT above this
HTF_CHANNEL_BONUS_LOWER = 0.3    # Full bonus for LONG below this

# ─── WEBSOCKET URLS ──────────────────────────────────────────────────
BINANCE_WS_BASE = "wss://stream.binance.com:9443/ws"
BINANCE_TESTNET_WS_BASE = "wss://testnet.binance.vision/ws"
KLINE_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_{KLINE_INTERVAL}"
KLINE_5M_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_5m"
ORDERBOOK_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@depth5@100ms"
BINANCE_REST_URL = "https://api.binance.com/api/v3/klines"

# ─── HTF 5M CANDLES ──────────────────────────────────────────────────
HISTORICAL_CANDLES_5M = 100      # 100 × 5m = ~8.3 hours of structural context

# ─── LIFECYCLE ────────────────────────────────────────────────────────
LIFECYCLE_POLL_FAST_S = 2
LIFECYCLE_POLL_SLOW_S = 10

# ─── PAPER TRADING ────────────────────────────────────────────────────
TRADE_AMOUNT_USDT = float(os.getenv("TRADE_AMOUNT_USDT", "100.0"))
SIMULATED_FEE_PCT = float(os.getenv("SIMULATED_FEE_PCT", "0.001"))  # 0.1% per side
STARTING_BALANCE_USDT = float(os.getenv("STARTING_BALANCE_USDT", "10000.0"))
MAX_CONCURRENT_TRADES = int(os.getenv("MAX_CONCURRENT_TRADES", "5"))

# ─── DATABASE ─────────────────────────────────────────────────────────
DATABASE_POOL_SIZE = 10
DATABASE_MAX_OVERFLOW = 20

# ─── BACKTEST ENGINE (Section 16) ────────────────────────────────────
BACKTEST_TRIGGER_INTERVAL_H = 1         # Run backtest engine every N hours
BACKTEST_MIN_EVENTS_PER_REGIME = 50     # Min events before aggregator draws conclusions
BACKTEST_VOL_LOW_MAX = 0.8             # ATR ratio ceiling for LOW vol regime
BACKTEST_VOL_HIGH_MIN = 2.0            # ATR ratio floor for HIGH vol regime
BACKTEST_CANDLE_OPEN_BLACKOUT_S = 8    # Candidate gate — suppress scoring first N sec after candle open
BACKTEST_OB_AGE_PENALTY_START_MS = 150 # OB age above which penalty begins (candidate)
BACKTEST_OB_AGE_PENALTY_MAX_MS = 490   # OB age at which penalty is maximum (candidate)
BACKTEST_NEAR_MISS_LOWER = 45.0        # Min normalized score to classify as near-miss (Mode 3)
