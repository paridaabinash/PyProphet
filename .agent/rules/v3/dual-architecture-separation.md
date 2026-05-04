# Dual Architecture Separation — v2 Microstructure & v3 Swing

A specification for separating the existing v2 microstructure bot and the new v3
swing bot into cleanly isolated architectures within a single codebase, with
clean mode switching and complete database separation.

---

## Goals

1. **Preserve v2 exactly as it works today.** Zero behavior changes during refactor.
2. **Build v3 independently.** No risk of breaking v2 while developing v3.
3. **Clean mode switching.** Bot restart triggers full state flush and reinitialization
   for the active mode's data requirements.
4. **Complete database separation.** v2 and v3 each have their own scoring snapshots
   table; only universal entities (signals, trades) are shared.
5. **Shared backtesting framework.** A single replay/backtest engine consumes data
   from either architecture's tables via a unified interface.
6. **Remove `random` and `claude` modes entirely.** Two architectures only:
   `microstructure_v2` and `swing_v3`.

---

## PART 1 — Code Organization

### 1.1 Directory Structure

```
backend/brain/
├── __init__.py
├── interface.py                       # SHARED — BrainResult dataclass
├── market_state.py                    # SHARED — buffers for both modes
├── scoring_detail.py                  # SHARED base class
├── router.py                          # Dispatches to v2 or v3 brain
│
├── microstructure_v2/                 # EXISTING BOT (mostly moved as-is)
│   ├── __init__.py
│   ├── pandas_brain.py                # Existing pandas_brain.py moved here
│   ├── regime.py                      # v2's existing regime layer
│   ├── components/                    # OB pressure, tick aggression, etc.
│   │   ├── __init__.py
│   │   ├── ob_pressure.py
│   │   ├── ob_delta_flow.py
│   │   ├── tick_aggression.py
│   │   ├── trade_size_skew.py
│   │   ├── spoof_penalty.py
│   │   ├── liquidation_proximity.py
│   │   └── sweep_event.py
│   ├── targets.py                     # v2's TP/SL geometry (fixed pct + trail)
│   └── scoring_detail_v2.py           # v2-specific ScoringDetail subclass
│
├── swing_v3/                          # NEW BOT (built incrementally)
│   ├── __init__.py
│   ├── swing_brain.py                 # New brain class
│   ├── regime.py                      # v3's MTF regime
│   ├── structural.py                  # Structural level detection
│   ├── setups/                        # Setup A/B/C scoring
│   │   ├── __init__.py
│   │   ├── trend_continuation.py
│   │   ├── sweep_reversal.py
│   │   └── range_reversion.py
│   ├── targets.py                     # v3's structural TP/SL
│   └── scoring_detail_v3.py           # v3-specific ScoringDetail subclass
│
└── shared/                            # Things both bots use
    ├── __init__.py
    ├── safety_locks.py                # Cooldown, fee viability, OB freshness
    └── mid_trade_inversion.py         # Works at any timeframe
```

### 1.2 What Moves Where (v2 Migration)

These are the file moves required to extract the existing v2 code:

| Current Location | New Location |
|------------------|--------------|
| `backend/brain/pandas_brain.py` | `backend/brain/microstructure_v2/pandas_brain.py` |
| `backend/brain/regime.py` | `backend/brain/microstructure_v2/regime.py` |
| (component scoring inside `pandas_brain.py`) | Split into `microstructure_v2/components/*.py` |
| (target generation inside `pandas_brain.py`) | `microstructure_v2/targets.py` |
| `backend/brain/safety_locks.py` | `backend/brain/shared/safety_locks.py` |

The file moves are mechanical; behavior must remain identical. After moves, run a
parity check: take the same `MarketState` snapshot, evaluate via old code path and
via new code path, verify identical `ScoringDetail` output.

### 1.3 What Gets Built Fresh (v3)

Everything under `backend/brain/swing_v3/` is new code, built per the v3 swing
architecture document. v2 files are never edited during v3 development.

---

## PART 2 — Configuration Separation

### 2.1 Single Config File, Two Sub-Classes

Keep `config.py` as a single file but split arch-specific values into nested classes:

```python
# backend/config.py

# ─── MODE MATRIX ──────────────────────────────────────────────
VALID_BRAIN_MODES = ("microstructure_v2", "swing_v3")  # ← only two modes
VALID_EXCHANGE_MODES = ("testnet", "live")

_current_brain_mode: str = os.getenv("BRAIN_MODE", "microstructure_v2")
_current_exchange_mode: str = os.getenv("EXCHANGE_MODE", "testnet")

def get_brain_mode() -> str:
    return _current_brain_mode

def set_mode(brain: str, exchange: str) -> tuple[bool, str]:
    """Validate and set the active mode. Triggers restart signal."""
    global _current_brain_mode, _current_exchange_mode
    if brain not in VALID_BRAIN_MODES:
        return False, f"Invalid brain mode: {brain}. Valid: {VALID_BRAIN_MODES}"
    if exchange not in VALID_EXCHANGE_MODES:
        return False, f"Invalid exchange mode: {exchange}. Valid: {VALID_EXCHANGE_MODES}"
    
    _current_brain_mode = brain
    _current_exchange_mode = exchange
    return True, f"Mode set to {brain} + {exchange}. RESTART REQUIRED."


# ─── SHARED CONFIG ────────────────────────────────────────────
SYMBOL = os.getenv("SYMBOL", "BTCUSDT")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
BINANCE_TESTNET_API_KEY = os.getenv("BINANCE_TESTNET_API_KEY", "")
# ... other API keys ...

BINANCE_FEE_PCT = 0.00045
FEE_VIABILITY_MULT = 2.5
SIMULATED_FEE_PCT = 0.00045
TRADE_AMOUNT_USDT = float(os.getenv("TRADE_AMOUNT_USDT", "100.0"))
MAX_CONCURRENT_TRADES = int(os.getenv("MAX_CONCURRENT_TRADES", "1"))

LIFECYCLE_POLL_FAST_S = 2
LIFECYCLE_POLL_SLOW_S = 10

# Safety/cooldown shared across both architectures
SIGNAL_COOLDOWN_S = 30.0
OB_STALENESS_MS = 500

# OI and L/S endpoints — shared
OI_CACHE_TTL_S = 30
OI_HISTORY_SIZE = 30
BINANCE_FUTURES_OI_URL = "https://fapi.binance.com/fapi/v1/openInterest"
BINANCE_FUTURES_LS_URL = "https://fapi.binance.com/futures/data/topLongShortPositionRatio"

# Database — shared
DATABASE_POOL_SIZE = 10
DATABASE_MAX_OVERFLOW = 20

# WebSocket base URLs — shared, the per-mode URLs are constructed in each config class
BINANCE_WS_BASE = "wss://stream.binance.com:9443/ws"
BINANCE_TESTNET_WS_BASE = "wss://testnet.binance.vision/ws"
BINANCE_REST_URL = "https://api.binance.com/api/v3/klines"


# ─── MICROSTRUCTURE V2 CONFIG ─────────────────────────────────
class V2Config:
    """All v2-specific constants. v2 brain reads only from this class."""
    
    # Data streams
    TICK_BUFFER_SIZE = 50
    OB_SNAPSHOT_HISTORY = 10
    HISTORICAL_CANDLES_1M = 300
    HISTORICAL_CANDLES_5M = 100
    
    # Throttling
    SCORING_THROTTLE_S = 2.0
    TICK_STALENESS_MS = 2000
    CANDLE_STALENESS_S = 90
    
    # Layer 0 gates
    PRICE_ACTION_MIN_RANGE_PCT = 0.0008
    VOLATILITY_ATR_PERIOD = 14
    VOLATILITY_AVG_PERIOD = 50
    VOLATILITY_RATIO_MIN = 0.5
    VOLATILITY_RATIO_MAX = 2.0
    SPREAD_MAX_PCT = 0.025
    
    # Layer 1 regime
    HTF_EMA_15M_FAST = 8
    HTF_EMA_15M_SLOW = 21
    HTF_EMA_1H = 50
    VOL_REGIME_LOW_MAX = 0.8
    VOL_REGIME_HIGH_MIN = 1.5
    LS_OVERLEVERAGED_LONG = 3.0
    LS_OVERLEVERAGED_SHORT = 0.33
    MACRO_PROXIMITY_PCT = 0.003
    BIAS_MODIFIER_MIN = 0.7
    BIAS_MODIFIER_MAX = 1.4
    
    # Layer 2 weights
    WEIGHT_OB_PRESSURE = 25
    WEIGHT_OB_DELTA_FLOW = 15
    WEIGHT_TICK_AGGRESSION = 12
    WEIGHT_TRADE_SIZE_SKEW = 5
    WEIGHT_SPOOF_PENALTY = 10
    WEIGHT_LIQUIDATION = 15
    WEIGHT_SWEEP_BONUS = 10
    RAW_SCORE_TOTAL = 92
    
    OB_PRESSURE_LEVEL_WEIGHTS = (5, 3, 2, 1, 1)
    SPOOF_WALL_THRESHOLD_BTC = 5.0
    SPOOF_WINDOW_SNAPSHOTS = 3
    TRADE_SIZE_LARGE_MULT = 3.0
    
    # Layer 3 tier qualification
    TIER_HTF_ALIGNED_EXTENDED = 65
    TIER_HTF_ALIGNED_STRONG = 55
    TIER_HTF_ALIGNED_SCALP = 45
    TIER_HTF_AGAINST_SCALP = 60
    TIER_NEUTRAL_STRONG = 60
    TIER_NEUTRAL_SCALP = 50
    
    # Layer 4 targets
    SCALP_TP_PCT = 0.0015
    SCALP_SL_PCT = 0.0008
    STRONG_TP_PCT = 0.0020
    STRONG_SL_PCT = 0.0012
    EXTENDED_INITIAL_SL_PCT = 0.0020
    TRAIL_ACTIVATE_PCT = 0.0025
    TRAIL_DISTANCE_PCT = 0.0020
    STRUCTURAL_TP_CAP_RATIO = 0.6
    
    # Time limits
    SCALP_TIME_LIMIT_S = 180
    STRONG_TIME_LIMIT_S = 300
    EXTENDED_TIME_LIMIT_S = 600
    
    # Mid-trade inversion (v2-tuned thresholds)
    MID_TRADE_INVERSION_THRESHOLD = 60.0
    MID_TRADE_INVERSION_MARGIN = 5.0
    MID_TRADE_INVERSION_CYCLES = 3
    MID_TRADE_SPOOF_INSTANT_EXIT = -8.0
    MID_TRADE_HTF_FLIP_BIAS_THRESHOLD = 0.85
    
    # WebSocket URLs (constructed)
    KLINE_1M_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_1m"
    KLINE_5M_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_5m"
    KLINE_15M_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_15m"
    KLINE_1H_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_1h"
    ORDERBOOK_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@depth5@100ms"


# ─── SWING V3 CONFIG ──────────────────────────────────────────
class V3Config:
    """All v3-specific constants. v3 brain reads only from this class."""
    
    # Data streams
    HISTORICAL_CANDLES_15M = 200
    HISTORICAL_CANDLES_1H = 200
    HISTORICAL_CANDLES_4H = 100
    HISTORICAL_CANDLES_1D = 60
    
    # Layer 0 gates
    DAILY_VOLATILITY_MIN_PCT = 0.005   # 0.5% daily ATR min
    DAILY_VOLATILITY_MAX_PCT = 0.08    # 8% daily ATR max
    SPREAD_MAX_PCT = 0.025
    CANDLE_STALENESS_15M_S = 90
    CANDLE_STALENESS_1H_S = 360
    CANDLE_STALENESS_4H_S = 1440
    CANDLE_STALENESS_1D_S = 7200
    
    # Layer 1 MTF regime
    EMA_FAST = 20
    EMA_SLOW = 50
    MTF_STRENGTH_THRESHOLD_ATR = 0.5
    MARKET_PHASE_TRENDING_RATIO = 0.10
    MARKET_PHASE_RANGING_RATIO = 0.05
    MARKET_PHASE_LOOKBACK_1H = 48
    
    # Layer 2 structural
    SWING_PIVOT_N_BARS = 5
    ORDER_BLOCK_MIN_MOVE_ATR = 2.0
    ORDER_BLOCK_LOOKBACK = 30
    FIB_LOOKBACK_1H = 24
    BB_PERIOD = 20
    BB_STDDEV = 2
    
    # Layer 3 setup weights (max points per setup)
    SETUP_TREND_CONT_MAX = 35
    SETUP_SWEEP_REV_MAX = 35
    SETUP_RANGE_REV_MAX = 30
    
    # Layer 4 tier qualification
    SWING_STRONG_THRESHOLD = 75
    SWING_NORMAL_THRESHOLD = 65
    SCALP_REV_THRESHOLD = 75
    
    # Layer 5 targets
    MIN_RR = 1.8
    SCALP_REV_MIN_RR = 1.5
    MAX_RR = 3.5
    SL_BUFFER_ATR_MULT = 0.5
    TP_LEVEL_APPROACH_RATIO = 0.85
    
    # Trail (SWING_STRONG only)
    TRAIL_ACTIVATE_SL_MULT = 1.5
    TRAIL_DISTANCE_SL_MULT = 1.0
    
    # Time limits
    SWING_STRONG_TIME_LIMIT_S = 8 * 3600
    SWING_NORMAL_TIME_LIMIT_S = 4 * 3600
    SCALP_REV_TIME_LIMIT_S = 1 * 3600
    
    # Mid-trade inversion (v3-tuned for swing horizons)
    MID_TRADE_INVERSION_THRESHOLD = 70.0
    MID_TRADE_INVERSION_MARGIN = 10.0
    MID_TRADE_INVERSION_CYCLES = 2
    MID_TRADE_HTF_FLIP_BIAS_THRESHOLD = 0.80
    
    # WebSocket URLs
    KLINE_15M_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_15m"
    KLINE_1H_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_1h"
    KLINE_4H_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_4h"
    KLINE_1D_WS_URL = f"{BINANCE_WS_BASE}/{SYMBOL.lower()}@kline_1d"


def get_active_config():
    """Returns the V2Config or V3Config class based on current brain mode."""
    mode = get_brain_mode()
    if mode == "microstructure_v2":
        return V2Config
    elif mode == "swing_v3":
        return V3Config
    raise ValueError(f"Unknown brain mode: {mode}")
```

### 2.2 Removed From Config

The following must be deleted entirely from config.py:

```python
# DELETE — random and claude modes are removed
# VALID_BRAIN_MODES = ("pandas", "claude", "random")  ← old
# BLOCKED_COMBINATIONS = {("random", "live")}          ← old
# All references to "claude" or "random" anywhere in config.py
```

---

## PART 3 — Brain Router

A single dispatch point that selects the active brain based on mode.

```python
# backend/brain/router.py

from backend.config import get_brain_mode
from backend.brain.market_state import MarketState
from backend.brain.scoring_detail import ScoringDetail
from backend.brain.microstructure_v2.pandas_brain import MicrostructureV2Brain
from backend.brain.swing_v3.swing_brain import SwingV3Brain

# Brain instances are stateless — keep singletons to avoid re-initialization cost
_v2_brain = MicrostructureV2Brain()
_v3_brain = SwingV3Brain()


async def evaluate(state: MarketState) -> ScoringDetail:
    """
    Routes evaluation to the active brain. Called from ingestion's scoring_loop().
    """
    mode = get_brain_mode()
    
    if mode == "microstructure_v2":
        return await _v2_brain.evaluate(state)
    elif mode == "swing_v3":
        return await _v3_brain.evaluate(state)
    else:
        raise ValueError(
            f"Unknown brain mode '{mode}'. Valid modes: microstructure_v2, swing_v3"
        )
```

The router is the only place where mode-based dispatching happens. Everything
upstream (ingestion, lifecycle) and downstream (persistence, broadcast) is
mode-agnostic.

---

## PART 4 — Mode Switching Behavior

### 4.1 The Decision: Restart Required, Not Hot Switch

**Mode switches require a bot restart.** This is a deliberate choice; the
alternative (hot switching with state flush) introduces complexity and risk for
zero practical benefit.

Reasons restart is the right approach:

1. **WebSocket connections are mode-specific.** v2 needs tick + OB streams; v3
   needs 4H + 1D streams. Switching modes requires opening different streams and
   closing irrelevant ones. Doing this at runtime means racing conditions where
   data arrives mid-switch and corrupts the new mode's buffers.

2. **Historical warmup is mode-specific.** v3 needs 60 daily candles fetched on
   startup. v2 doesn't. Triggering a fresh REST warmup mid-runtime means
   coordinating with active scoring loops to ensure no evaluation runs against
   half-populated buffers.

3. **Active trades complicate switches.** If v2 has an active EXTENDED trade with
   a 600s time limit and you switch to v3 mid-trade, the lifecycle monitor needs
   to honor the trade's original architecture for exit logic. Easier to require
   "no active trades when switching" than to support both architectures' lifecycle
   logic in parallel.

4. **Mode switches are rare.** Realistically you'll switch modes once a week
   maximum during development. A 30-second restart is acceptable.

### 4.2 Switch Workflow

The mode switch flow:

```
┌────────────────────────────────────────────────────────────────┐
│ 1. User calls /api/mode endpoint with new mode                  │
│                                                                 │
│    POST /api/mode                                               │
│    { "brain": "swing_v3", "exchange": "testnet" }               │
└────────────────────────────────┬───────────────────────────────┘
                                 │
                                 ▼
┌────────────────────────────────────────────────────────────────┐
│ 2. API endpoint validates the request                           │
│    • Mode is in VALID_BRAIN_MODES                               │
│    • No active trades exist (block switch if any are open)      │
│    • No pending signals in flight                               │
└────────────────────────────────┬───────────────────────────────┘
                                 │
                                 ▼
┌────────────────────────────────────────────────────────────────┐
│ 3. Set environment variable for next process                    │
│    • Update DB record of current mode (for persistence)         │
│    • Set BRAIN_MODE env var via systemd/process manager         │
│    • OR: write to a mode_state.json file read at startup        │
└────────────────────────────────┬───────────────────────────────┘
                                 │
                                 ▼
┌────────────────────────────────────────────────────────────────┐
│ 4. Trigger graceful restart                                     │
│    • Send SIGTERM to bot process                                │
│    • Bot drains in-flight tasks (max 30s grace period)          │
│    • Process manager (systemd/pm2) auto-restarts                │
└────────────────────────────────┬───────────────────────────────┘
                                 │
                                 ▼
┌────────────────────────────────────────────────────────────────┐
│ 5. Bot starts with new mode                                     │
│    • Reads BRAIN_MODE env (or mode_state.json)                  │
│    • Initializes only the buffers/streams for active mode       │
│    • Fetches historical warmup for active mode's timeframes     │
│    • Connects only to required WebSockets                       │
│    • Begins evaluation loop with active brain                   │
└────────────────────────────────────────────────────────────────┘
```

### 4.3 Active Trade Guard

The mode switch endpoint MUST refuse to switch if any trade is currently active:

```python
# backend/api/mode.py

@router.post("/mode")
async def switch_mode(request: ModeSwitchRequest):
    # Check for active trades
    async with AsyncSessionLocal() as session:
        active_count = await session.execute(
            select(func.count(UserTrade.id))
            .where(UserTrade.status == TradeStatus.to_int("ACTIVE"))
        )
        n_active = active_count.scalar() or 0
        
        if n_active > 0:
            return {
                "success": False,
                "message": f"Cannot switch mode while {n_active} trade(s) are active. "
                           f"Wait for trades to close or close them manually first."
            }
    
    # Validate and set the mode
    success, message = set_mode(request.brain, request.exchange)
    if not success:
        return {"success": False, "message": message}
    
    # Persist mode for next startup
    await persist_mode_state(request.brain, request.exchange)
    
    # Trigger restart
    await schedule_restart(grace_period_s=10)
    
    return {
        "success": True,
        "message": f"Mode set to {request.brain}. Bot will restart in 10s.",
        "restart_eta_s": 10
    }
```

### 4.4 State Flush On Restart

On restart, the bot's `MarketState` is created fresh in memory. There's no
persistence of buffers across runs — the historical warmup re-fetches everything
needed from REST on startup. This is intentional:

- **Stale data risk eliminated.** No chance of mixing old-mode buffers with new-mode
  evaluation logic.
- **Recovery is identical to first-run.** No special "post-mode-switch" code path.
- **Memory footprint stays predictable.** No cumulative state buildup.

The cost: warmup takes 10-30 seconds depending on REST API response times. This
is acceptable for a switch that happens at most weekly.

### 4.5 Persistence Of Mode Across Restarts

Bot must remember which mode it was in if the process crashes/restarts unexpectedly:

```python
# backend/services/mode_persistence.py

import json
from pathlib import Path

MODE_STATE_FILE = Path("/var/lib/btcbot/mode_state.json")

def load_mode_state() -> tuple[str, str]:
    """Load saved mode from disk. Returns (brain_mode, exchange_mode)."""
    if MODE_STATE_FILE.exists():
        try:
            data = json.loads(MODE_STATE_FILE.read_text())
            return data.get("brain", "microstructure_v2"), data.get("exchange", "testnet")
        except Exception:
            pass
    return "microstructure_v2", "testnet"  # default

def save_mode_state(brain: str, exchange: str):
    MODE_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    MODE_STATE_FILE.write_text(json.dumps({"brain": brain, "exchange": exchange}))
```

On bot startup, `load_mode_state()` is called before any other initialization.
This means: a crash during v3 mode means restart resumes in v3 mode automatically.

---

## PART 5 — Ingestion Adaptation

`ingestion.py` becomes mode-aware at the top level only. Each WebSocket coroutine
is mode-specific.

```python
# backend/services/ingestion.py

async def binance_ws_ingestion():
    """Top-level ingestion coordinator. Starts mode-specific streams."""
    # Step 1: Mode-aware historical warmup
    fetch_historical_warmup()
    
    # Step 2: Always-on streams (mode-agnostic)
    tasks = [
        scoring_loop(),       # Calls router.evaluate()
        oi_cache_loop(),      # OI/L-S ratio shared
    ]
    
    # Step 3: Mode-specific streams
    mode = get_brain_mode()
    
    if mode == "microstructure_v2":
        tasks.extend([
            kline_1m_ws(),     # tick buffer + 1m candles
            kline_5m_ws(),
            orderbook_ws(),    # depth5@100ms
        ])
    elif mode == "swing_v3":
        tasks.extend([
            kline_15m_ws(),
            kline_1h_ws(),
            kline_4h_ws(),
            kline_1d_ws(),
            # No tick stream, no OB stream — v3 doesn't use them
        ])
    
    await asyncio.gather(*tasks)


def fetch_historical_warmup():
    """Mode-aware: only warm up buffers the active mode needs."""
    mode = get_brain_mode()
    
    if mode == "microstructure_v2":
        _warmup_v2_buffers()
    elif mode == "swing_v3":
        _warmup_v3_buffers()


def _warmup_v2_buffers():
    """Fetch 1m and 5m historical for v2."""
    rows_1m = fetch_klines(SYMBOL, "1m", V2Config.HISTORICAL_CANDLES_1M)
    for k in rows_1m:
        market_state.candles_buffer_1m.append(_parse_candle(k))
    
    rows_5m = fetch_klines(SYMBOL, "5m", V2Config.HISTORICAL_CANDLES_5M)
    for k in rows_5m:
        market_state.candles_buffer_5m.append(_parse_candle(k))


def _warmup_v3_buffers():
    """Fetch 15m, 1h, 4h, 1d historical for v3."""
    for tf, count, buffer in [
        ("15m", V3Config.HISTORICAL_CANDLES_15M, market_state.candles_buffer_15m),
        ("1h",  V3Config.HISTORICAL_CANDLES_1H,  market_state.candles_buffer_1h),
        ("4h",  V3Config.HISTORICAL_CANDLES_4H,  market_state.candles_buffer_4h),
        ("1d",  V3Config.HISTORICAL_CANDLES_1D,  market_state.candles_buffer_1d),
    ]:
        rows = fetch_klines(SYMBOL, tf, count)
        for k in rows:
            buffer.append(_parse_candle(k))
```

Code paths for unused buffers in either mode simply don't run. v2 mode never
touches `candles_buffer_4h`. v3 mode never touches `tick_buffer`.

---

## PART 6 — MarketState Adaptation

Single class with ALL buffers, but only the active mode's buffers get populated.
Empty unused buffers are harmless.

```python
# backend/brain/market_state.py

class MarketState:
    def __init__(self):
        # ───── v2-specific buffers ─────
        self.tick_buffer = deque(maxlen=V2Config.TICK_BUFFER_SIZE)
        self.orderbook_snapshots = deque(maxlen=V2Config.OB_SNAPSHOT_HISTORY)
        self.candles_buffer_1m = deque(maxlen=V2Config.HISTORICAL_CANDLES_1M)
        self.candles_buffer_5m = deque(maxlen=V2Config.HISTORICAL_CANDLES_5M)
        
        # ───── v3-specific buffers ─────
        self.candles_buffer_15m = deque(maxlen=V3Config.HISTORICAL_CANDLES_15M)
        self.candles_buffer_1h = deque(maxlen=V3Config.HISTORICAL_CANDLES_1H)
        self.candles_buffer_4h = deque(maxlen=V3Config.HISTORICAL_CANDLES_4H)
        self.candles_buffer_1d = deque(maxlen=V3Config.HISTORICAL_CANDLES_1D)
        
        # ───── Shared state ─────
        self.current_price = 0.0
        self.partial_candle = None
        self.open_interest = 0.0
        self.oi_history = deque(maxlen=OI_HISTORY_SIZE)
        self.long_short_ratio = 1.0
        
        # Freshness tracking — last message timestamps per stream
        self.last_tick_time = 0.0
        self.last_ob_msg_time = 0.0
        self.last_kline_1m_msg_time = 0.0
        self.last_kline_15m_msg_time = 0.0
        self.last_kline_1h_msg_time = 0.0
        self.last_kline_4h_msg_time = 0.0
        self.last_kline_1d_msg_time = 0.0
        
        # Cross-architecture: latest scoring detail (for mid-trade inversion)
        self.latest_scoring_detail = None
        self.latest_scoring_time = 0.0
        self.latest_regime = None
    
    # Accessor methods are mode-agnostic — each brain calls only the ones it needs
    def get_candles_df_1m(self) -> pd.DataFrame:
        return pd.DataFrame(list(self.candles_buffer_1m))
    
    def get_candles_df_5m(self) -> pd.DataFrame:
        return pd.DataFrame(list(self.candles_buffer_5m))
    
    def get_candles_df_15m(self) -> pd.DataFrame:
        return pd.DataFrame(list(self.candles_buffer_15m))
    
    def get_candles_df_1h(self) -> pd.DataFrame:
        return pd.DataFrame(list(self.candles_buffer_1h))
    
    def get_candles_df_4h(self) -> pd.DataFrame:
        return pd.DataFrame(list(self.candles_buffer_4h))
    
    def get_candles_df_1d(self) -> pd.DataFrame:
        return pd.DataFrame(list(self.candles_buffer_1d))
```

Memory cost of unused buffers: deques are empty until populated, so the cost is
just the dataclass overhead — negligible.

---

## PART 7 — Database Schema Separation

### 7.1 Strategy: Fully Separate Tables Per Architecture

Both architectures get their own scoring snapshot table with their own column
schema. Universal entities (`app_signals`, `user_trades`) gain an
`architecture_version` column to filter/route correctly.

### 7.2 v2 Table (Renamed Existing)

```sql
-- Rename existing table
ALTER TABLE scoring_snapshots RENAME TO v2_scoring_snapshots;

-- Existing columns are preserved exactly — no schema changes needed
-- The table already has all v2-specific columns:
--   gate_micro_trend_*, gate_volatility_ratio, gate_spread_pct,
--   score_ob_imbalance, score_tick_momentum, score_micro_sr,
--   score_candle_body, score_body_accel, score_wick_rejection,
--   score_volume_confirm, score_liquidation, score_htf_channel,
--   raw_total, normalized_score, ob_imbalance_value, tick_momentum_value,
--   etc.

-- Update FK constraint name for clarity
ALTER TABLE v2_scoring_snapshots
  RENAME CONSTRAINT scoring_snapshots_signal_id_fkey
  TO v2_scoring_snapshots_signal_id_fkey;

-- Index for performance
CREATE INDEX IF NOT EXISTS idx_v2_snap_timestamp ON v2_scoring_snapshots(timestamp);
CREATE INDEX IF NOT EXISTS idx_v2_snap_outcome ON v2_scoring_snapshots(outcome);
CREATE INDEX IF NOT EXISTS idx_v2_snap_signal_id ON v2_scoring_snapshots(signal_id);
```

### 7.3 v3 Table (Brand New)

```sql
CREATE TABLE v3_scoring_snapshots (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    pair VARCHAR(20) NOT NULL,
    current_price DOUBLE PRECISION NOT NULL,
    outcome INTEGER NOT NULL,
    direction INTEGER,
    
    -- Layer 0 gates
    gate_data_freshness_ok BOOLEAN,
    gate_volatility_daily_pct DOUBLE PRECISION,
    gate_spread_pct DOUBLE PRECISION,
    gate_cooldown_remaining_s DOUBLE PRECISION,
    
    -- Layer 1 MTF regime
    trend_1d VARCHAR(10),
    trend_1d_strength DOUBLE PRECISION,
    trend_4h VARCHAR(10),
    trend_4h_strength DOUBLE PRECISION,
    trend_1h VARCHAR(10),
    trend_1h_strength DOUBLE PRECISION,
    mtf_alignment VARCHAR(20),
    mtf_strength DOUBLE PRECISION,
    market_phase VARCHAR(15),
    market_phase_efficiency DOUBLE PRECISION,
    volatility_regime VARCHAR(15),
    session VARCHAR(15),
    in_kill_zone BOOLEAN,
    ls_ratio DOUBLE PRECISION,
    ls_extreme VARCHAR(25),
    near_24h_high BOOLEAN,
    near_24h_low BOOLEAN,
    bias_modifier_long DOUBLE PRECISION,
    bias_modifier_short DOUBLE PRECISION,
    
    -- Layer 2 structural levels
    nearest_swing_high_1h DOUBLE PRECISION,
    nearest_swing_low_1h DOUBLE PRECISION,
    nearest_swing_high_4h DOUBLE PRECISION,
    nearest_swing_low_4h DOUBLE PRECISION,
    range_high_24h DOUBLE PRECISION,
    range_low_24h DOUBLE PRECISION,
    fib_50 DOUBLE PRECISION,
    fib_618 DOUBLE PRECISION,
    bb_upper_1h DOUBLE PRECISION,
    bb_lower_1h DOUBLE PRECISION,
    bb_width_pct DOUBLE PRECISION,
    
    -- Layer 3 setup scores (per direction)
    score_trend_cont_long DOUBLE PRECISION,
    score_trend_cont_short DOUBLE PRECISION,
    score_sweep_rev_long DOUBLE PRECISION,
    score_sweep_rev_short DOUBLE PRECISION,
    score_range_rev_long DOUBLE PRECISION,
    score_range_rev_short DOUBLE PRECISION,
    
    -- Setup component breakdowns (top setup only)
    best_setup_type VARCHAR(20),
    setup_score_mtf DOUBLE PRECISION,
    setup_score_pullback DOUBLE PRECISION,
    setup_score_reversal DOUBLE PRECISION,
    setup_score_volume DOUBLE PRECISION,
    setup_score_volatility DOUBLE PRECISION,
    
    -- Aggregates
    long_raw_total DOUBLE PRECISION,
    short_raw_total DOUBLE PRECISION,
    long_normalized DOUBLE PRECISION,
    short_normalized DOUBLE PRECISION,
    raw_total DOUBLE PRECISION,
    normalized_score DOUBLE PRECISION,
    
    -- Tier and target placement
    tier VARCHAR(20),
    sl_distance_pct DOUBLE PRECISION,
    tp_distance_pct DOUBLE PRECISION,
    rr_ratio DOUBLE PRECISION,
    exit_strategy VARCHAR(15),
    
    -- Optional FK to signal (NULL for non-emitting cycles)
    signal_id INTEGER,
    
    CONSTRAINT v3_scoring_snapshots_signal_id_fkey
        FOREIGN KEY (signal_id) REFERENCES app_signals(id)
        ON DELETE SET NULL
);

CREATE INDEX idx_v3_snap_timestamp ON v3_scoring_snapshots(timestamp);
CREATE INDEX idx_v3_snap_outcome ON v3_scoring_snapshots(outcome);
CREATE INDEX idx_v3_snap_signal_id ON v3_scoring_snapshots(signal_id);
CREATE INDEX idx_v3_snap_setup ON v3_scoring_snapshots(best_setup_type);
CREATE INDEX idx_v3_snap_market_phase ON v3_scoring_snapshots(market_phase);
```

### 7.4 Shared Tables — Schema Adjustments

```sql
-- app_signals: gain architecture_version column
ALTER TABLE app_signals 
    ADD COLUMN architecture_version VARCHAR(10) NOT NULL DEFAULT 'v2';

-- Backfill existing rows
UPDATE app_signals SET architecture_version = 'v2' WHERE architecture_version IS NULL;

-- Index for queries that filter by architecture
CREATE INDEX idx_signals_arch ON app_signals(architecture_version);

-- v3-specific columns might be NULL on v2 signals (and vice versa).
-- Add nullable columns to support both architectures' metadata:
ALTER TABLE app_signals ADD COLUMN setup_type VARCHAR(20);  -- v3 only
ALTER TABLE app_signals ADD COLUMN trail_activate_distance DOUBLE PRECISION;
ALTER TABLE app_signals ADD COLUMN trail_distance DOUBLE PRECISION;


-- user_trades: also gain architecture_version (denormalized for query speed)
ALTER TABLE user_trades 
    ADD COLUMN architecture_version VARCHAR(10) NOT NULL DEFAULT 'v2';

UPDATE user_trades SET architecture_version = 
    (SELECT architecture_version FROM app_signals WHERE app_signals.id = user_trades.signal_id);

CREATE INDEX idx_trades_arch ON user_trades(architecture_version);

-- Existing trail/exit columns stay; both architectures use them when applicable
```

### 7.5 Persistence Routing

The persistence layer routes based on the active brain mode:

```python
# backend/services/persistence.py

async def persist_scoring_snapshot(detail: ScoringDetail):
    """Route to the correct table based on detail's architecture."""
    arch = detail.architecture_version  # 'v2' or 'v3'
    
    async with AsyncSessionLocal() as session:
        if arch == 'v2':
            snap = V2ScoringSnapshot(
                pair=SYMBOL,
                current_price=detail.current_price,
                outcome=ScoringOutcome.to_int(detail.outcome),
                direction=Direction.get_int(detail.direction),
                gate_micro_trend_hh=detail.gate_micro_trend_hh,
                # ... v2-specific fields
            )
        elif arch == 'v3':
            snap = V3ScoringSnapshot(
                pair=SYMBOL,
                current_price=detail.current_price,
                outcome=ScoringOutcome.to_int(detail.outcome),
                direction=Direction.get_int(detail.direction),
                trend_1d=detail.trend_1d,
                trend_4h=detail.trend_4h,
                mtf_alignment=detail.mtf_alignment,
                # ... v3-specific fields
            )
        else:
            raise ValueError(f"Unknown architecture: {arch}")
        
        session.add(snap)
        await session.commit()


async def persist_signal(result: dict, arch: str):
    """Persist app_signal with architecture tag."""
    async with AsyncSessionLocal() as session:
        signal = AppSignal(
            pair=SYMBOL,
            architecture_version=arch,
            direction=Direction.to_int(result["direction"]),
            probability_score=int(result["score"]),
            suggested_entry_price=result["entry"],
            suggested_tp=result["tp"],
            suggested_sl=result["sl"],
            signal_tier=SignalTier.to_int(result["signal_tier"]),
            setup_type=result.get("setup_type"),  # v3 only, NULL for v2
            # ...
        )
        session.add(signal)
        await session.flush()
        return signal.id
```

### 7.6 Why Separate Tables Win Over Other Approaches

The alternative of a single wide table with NULLs for unused columns or a JSONB
details column was considered and rejected:

- **Wide table:** ~70 columns, 30+ NULL on every row. Query plans get worse,
  indexes bloat, schema migrations affect both architectures.
- **JSONB:** loses structured querying. Backtesting analysis would need to parse
  JSON for every row. Index strategy gets complex.
- **Separate tables:** clean column sets, smaller indexes, schema changes
  contained per architecture, analysis queries naturally segregated.

Separate tables is the right answer here.

---

## PART 8 — Backtesting Framework (Architecture-Agnostic)

### 8.1 Goal: Single Backtest Engine, Two Architectures

The backtest engine must replay scoring decisions against historical price action
identically regardless of which architecture produced the snapshot. This requires
a unified interface.

### 8.2 The Unified Snapshot Reader

```python
# backend/backtest/snapshot_reader.py

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator

@dataclass
class UnifiedScoringRow:
    """
    Architecture-agnostic representation of a scoring snapshot.
    Both v2 and v3 snapshots get mapped into this shape.
    """
    # Universal fields
    timestamp: pd.Timestamp
    pair: str
    current_price: float
    outcome: str
    direction: str | None
    architecture_version: str
    
    # Score (normalized 0-100)
    normalized_score: float | None
    raw_total: float | None
    
    # Tier (architecture's own tier name)
    tier: str | None
    
    # TP/SL distances (architecture-agnostic)
    sl_distance_pct: float | None
    tp_distance_pct: float | None
    rr_ratio: float | None
    
    # Outcome data for trades that emitted
    signal_id: int | None
    
    # Architecture-specific bag for deep analysis
    arch_specific: dict


class SnapshotReader(ABC):
    """Reads scoring snapshots from the appropriate table."""
    
    @abstractmethod
    async def read_window(
        self, start: pd.Timestamp, end: pd.Timestamp
    ) -> Iterator[UnifiedScoringRow]:
        ...


class V2SnapshotReader(SnapshotReader):
    async def read_window(self, start, end):
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(V2ScoringSnapshot)
                .where(V2ScoringSnapshot.timestamp >= start)
                .where(V2ScoringSnapshot.timestamp <= end)
                .order_by(V2ScoringSnapshot.timestamp)
            )
            for snap in result.scalars():
                yield UnifiedScoringRow(
                    timestamp=snap.timestamp,
                    pair=snap.pair,
                    current_price=snap.current_price,
                    outcome=ScoringOutcome.get_str(snap.outcome),
                    direction=Direction.get_str(snap.direction),
                    architecture_version='v2',
                    normalized_score=snap.normalized_score,
                    raw_total=snap.raw_total,
                    tier=getattr(snap, 'tier', None),
                    sl_distance_pct=None,  # v2 uses fixed pct from config
                    tp_distance_pct=None,
                    rr_ratio=None,
                    signal_id=snap.signal_id,
                    arch_specific={
                        'score_ob_pressure': snap.score_ob_pressure_long or snap.score_ob_pressure_short,
                        'score_tick_aggression': snap.score_tick_aggression_long or snap.score_tick_aggression_short,
                        # ... other v2 fields
                    }
                )


class V3SnapshotReader(SnapshotReader):
    async def read_window(self, start, end):
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(V3ScoringSnapshot)
                .where(V3ScoringSnapshot.timestamp >= start)
                .where(V3ScoringSnapshot.timestamp <= end)
                .order_by(V3ScoringSnapshot.timestamp)
            )
            for snap in result.scalars():
                yield UnifiedScoringRow(
                    timestamp=snap.timestamp,
                    pair=snap.pair,
                    current_price=snap.current_price,
                    outcome=ScoringOutcome.get_str(snap.outcome),
                    direction=Direction.get_str(snap.direction),
                    architecture_version='v3',
                    normalized_score=snap.normalized_score,
                    raw_total=snap.raw_total,
                    tier=snap.tier,
                    sl_distance_pct=snap.sl_distance_pct,
                    tp_distance_pct=snap.tp_distance_pct,
                    rr_ratio=snap.rr_ratio,
                    signal_id=snap.signal_id,
                    arch_specific={
                        'best_setup_type': snap.best_setup_type,
                        'mtf_alignment': snap.mtf_alignment,
                        'market_phase': snap.market_phase,
                        # ... other v3 fields
                    }
                )


def get_reader_for(arch: str) -> SnapshotReader:
    if arch == 'v2':
        return V2SnapshotReader()
    elif arch == 'v3':
        return V3SnapshotReader()
    raise ValueError(f"Unknown architecture: {arch}")
```

### 8.3 The Unified Replay Engine

The replay engine works identically for both architectures because it operates on
`UnifiedScoringRow` and `klines`:

```python
# backend/backtest/replay.py

@dataclass
class ReplayResult:
    n_signals: int
    n_tp: int
    n_sl: int
    n_invalidated: int
    n_trail_pos: int
    n_trail_neg: int
    win_rate: float
    avg_pnl_pct: float
    total_pnl_pct: float


async def replay_window(
    arch: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
    klines_1m: pd.DataFrame,
) -> ReplayResult:
    """
    Replays signals emitted during a window. Walks each signal forward through
    klines_1m to determine TP/SL/expire outcome and computes P&L.
    
    Works identically for v2 and v3 because:
    - Both architectures emit signals with entry/tp/sl/tier/time_limit_s
    - Forward-walk through 1m klines is architecture-agnostic
    - P&L calculation is universal
    """
    reader = get_reader_for(arch)
    
    n_signals = 0
    n_tp = 0
    n_sl = 0
    n_invalidated = 0
    n_trail_pos = 0
    n_trail_neg = 0
    pnls = []
    
    async for row in reader.read_window(start, end):
        if row.outcome not in ('SIGNAL_SCALP', 'SIGNAL_STRONG', 'SIGNAL_EXTENDED',
                                'SIGNAL_SWING_STRONG', 'SIGNAL_SWING_NORMAL', 
                                'SIGNAL_SCALP_REV'):
            continue
        n_signals += 1
        
        # Get the signal's TP/SL from app_signals
        signal = await fetch_signal(row.signal_id)
        if not signal:
            continue
        
        # Forward-walk through 1m klines
        outcome, exit_price, exit_time = forward_walk(
            klines_1m,
            entry_time=row.timestamp,
            entry_price=signal.suggested_entry_price,
            tp=signal.suggested_tp,
            sl=signal.suggested_sl,
            direction=row.direction,
            time_limit_s=signal.trade_duration_s,
            exit_strategy=signal.exit_strategy,
            trail_activate=signal.trail_activate_distance,
            trail_distance=signal.trail_distance,
        )
        
        # Compute P&L
        if row.direction == 'LONG':
            pnl_pct = (exit_price - signal.suggested_entry_price) / signal.suggested_entry_price * 100
        else:
            pnl_pct = (signal.suggested_entry_price - exit_price) / signal.suggested_entry_price * 100
        
        # Subtract round-trip fees
        pnl_pct -= (BINANCE_FEE_PCT * 2 * 100)
        
        pnls.append(pnl_pct)
        
        if outcome == 'TP':
            n_tp += 1
        elif outcome == 'SL':
            n_sl += 1
        elif outcome == 'TRAIL_POS':
            n_trail_pos += 1
        elif outcome == 'TRAIL_NEG':
            n_trail_neg += 1
        else:
            n_invalidated += 1
    
    win_rate = (n_tp + n_trail_pos) / n_signals if n_signals > 0 else 0
    avg_pnl = sum(pnls) / len(pnls) if pnls else 0
    
    return ReplayResult(
        n_signals=n_signals,
        n_tp=n_tp,
        n_sl=n_sl,
        n_invalidated=n_invalidated,
        n_trail_pos=n_trail_pos,
        n_trail_neg=n_trail_neg,
        win_rate=win_rate,
        avg_pnl_pct=avg_pnl,
        total_pnl_pct=sum(pnls),
    )


def forward_walk(klines, entry_time, entry_price, tp, sl, direction,
                 time_limit_s, exit_strategy, trail_activate, trail_distance):
    """
    Architecture-agnostic forward-walk simulator.
    Works for both v2 fixed-TP and v3 structural-TP and trailing exits.
    """
    end_time = entry_time + pd.Timedelta(seconds=time_limit_s)
    in_window = klines[(klines.index >= entry_time) & (klines.index <= end_time)]
    
    if exit_strategy == 'trailing':
        return _forward_walk_trailing(in_window, entry_price, sl, direction,
                                       trail_activate, trail_distance)
    else:
        return _forward_walk_fixed(in_window, entry_price, tp, sl, direction)


def _forward_walk_fixed(klines_window, entry, tp, sl, direction):
    for ts, candle in klines_window.iterrows():
        if direction == 'LONG':
            if candle['high'] >= tp:
                return 'TP', tp, ts
            if candle['low'] <= sl:
                return 'SL', sl, ts
        else:
            if candle['low'] <= tp:
                return 'TP', tp, ts
            if candle['high'] >= sl:
                return 'SL', sl, ts
    last = klines_window.iloc[-1]
    return 'EXPIRED', last['close'], last.name


def _forward_walk_trailing(klines_window, entry, initial_sl, direction,
                            activate_dist, trail_dist):
    sl = initial_sl
    activated = False
    high_water = entry
    low_water = entry
    
    for ts, candle in klines_window.iterrows():
        if direction == 'LONG':
            if candle['high'] > high_water:
                high_water = candle['high']
            
            favorable = high_water - entry
            if not activated and favorable >= activate_dist:
                activated = True
            
            if activated:
                new_sl = high_water - trail_dist
                if new_sl > sl:
                    sl = new_sl
            
            if candle['low'] <= sl:
                outcome = 'TRAIL_POS' if sl > entry else 'TRAIL_NEG'
                return outcome, sl, ts
        else:
            # mirror logic for SHORT
            if candle['low'] < low_water:
                low_water = candle['low']
            favorable = entry - low_water
            if not activated and favorable >= activate_dist:
                activated = True
            if activated:
                new_sl = low_water + trail_dist
                if new_sl < sl:
                    sl = new_sl
            if candle['high'] >= sl:
                outcome = 'TRAIL_POS' if sl < entry else 'TRAIL_NEG'
                return outcome, sl, ts
    
    last = klines_window.iloc[-1]
    return 'EXPIRED', last['close'], last.name
```

### 8.4 Cross-Architecture Comparison Reports

Because the replay engine produces `ReplayResult` for both architectures, you can
compare them on the same data window:

```python
async def compare_architectures(start, end, klines_1m):
    v2_result = await replay_window('v2', start, end, klines_1m)
    v3_result = await replay_window('v3', start, end, klines_1m)
    
    print(f"Window: {start} to {end}")
    print(f"\n{'Metric':<25} {'v2':>12} {'v3':>12} {'Δ':>10}")
    print(f"{'-'*25} {'-'*12} {'-'*12} {'-'*10}")
    print(f"{'Signals emitted':<25} {v2_result.n_signals:>12} {v3_result.n_signals:>12}")
    print(f"{'Win rate':<25} {v2_result.win_rate*100:>10.1f}% {v3_result.win_rate*100:>10.1f}% "
          f"{(v3_result.win_rate - v2_result.win_rate)*100:>+8.1f}pp")
    print(f"{'Avg P&L %':<25} {v2_result.avg_pnl_pct:>+11.4f}% {v3_result.avg_pnl_pct:>+11.4f}% "
          f"{(v3_result.avg_pnl_pct - v2_result.avg_pnl_pct):>+8.4f}%")
    print(f"{'Total P&L %':<25} {v2_result.total_pnl_pct:>+11.2f}% {v3_result.total_pnl_pct:>+11.2f}% "
          f"{(v3_result.total_pnl_pct - v2_result.total_pnl_pct):>+8.2f}%")
```

This gives you direct empirical comparison: same time window, same price data,
different architectures, different outcomes. The data tells you which one works
better for your situation.

---

## PART 9 — Removal Of `random` And `claude` Modes

### 9.1 What To Delete (Code)

Search the codebase for these patterns and delete:

```python
# In backend/config.py:
# DELETE these lines:
#   "claude" entries in VALID_BRAIN_MODES
#   "random" entries in VALID_BRAIN_MODES
#   BLOCKED_COMBINATIONS = {("random", "live")}
#   ANTHROPIC_API_KEY (if only used by claude mode)

# In backend/brain/router.py (or wherever dispatching happens):
# DELETE these branches:
#   elif mode == "claude": ...
#   elif mode == "random": ...

# Files/directories to delete:
#   backend/brain/claude_brain.py (if exists)
#   backend/brain/random_brain.py (if exists)
#   backend/brain/claude/ (if directory exists)
#   Any prompts/templates only used by claude mode

# In backend/api/mode.py (or equivalent):
# DELETE any UI logic that exposes claude/random as options
```

### 9.2 What To Delete (Database)

```sql
-- If any rows were created under claude or random brain modes, decide:
-- Option A: keep them for historical record (recommended — analytics value)
-- Option B: delete them entirely

-- For Option A, just leave them. The brain_mode column in user_trades and
-- app_signals will retain the historical values.

-- For Option B (clean slate):
DELETE FROM scoring_snapshots WHERE 
    signal_id IN (SELECT id FROM app_signals WHERE brain_mode IN (
        SELECT id FROM brain_mode_enum WHERE name IN ('claude', 'random')
    ));
DELETE FROM user_trades WHERE brain_mode IN (
    SELECT id FROM brain_mode_enum WHERE name IN ('claude', 'random')
);
DELETE FROM app_signals WHERE brain_mode IN (
    SELECT id FROM brain_mode_enum WHERE name IN ('claude', 'random')
);

-- If brain_mode is stored as integer enum, find its mapping:
SELECT * FROM brain_mode_enum;
```

### 9.3 What To Update

```python
# backend/enums.py — update the BrainMode enum
class BrainMode:
    _MAP = {
        "microstructure_v2": 0,
        "swing_v3": 1,
        # OLD entries removed:
        # "pandas": 0,    ← was the old name; rename DB rows: pandas → microstructure_v2
        # "claude": 1,    ← deleted
        # "random": 2,    ← deleted
    }
```

If your DB has integer-encoded brain modes for old `pandas` rows, run a migration:

```sql
-- Migrate "pandas" rows to "microstructure_v2"
UPDATE app_signals SET architecture_version = 'v2' WHERE brain_mode = 0;
UPDATE user_trades SET architecture_version = 'v2' WHERE brain_mode = 0;
-- (assuming "pandas" was id 0 in the old enum)

-- Then update the enum mapping in code to use new names
```

### 9.4 Configuration File Cleanup

After deletion, the env-driven mode default should be:

```bash
# In .env file:
BRAIN_MODE=microstructure_v2      # was: BRAIN_MODE=pandas
EXCHANGE_MODE=testnet

# Delete if only used by claude:
# ANTHROPIC_API_KEY=...
```

Keep `ANTHROPIC_API_KEY` only if some other (non-claude-brain) feature uses it.

---

## PART 10 — Refactoring Sequence

The whole separation can be done in a sequence of small, individually-verifiable
steps. Each step should leave the bot in a working state.

### Step 1 — Code Reorganization (1-2 hours)

Move v2 files into the new directory structure. No behavior changes.

```
1.1 Create directories:
    backend/brain/microstructure_v2/
    backend/brain/microstructure_v2/components/
    backend/brain/swing_v3/
    backend/brain/shared/

1.2 Move files:
    pandas_brain.py → microstructure_v2/pandas_brain.py
    regime.py → microstructure_v2/regime.py
    safety_locks.py → shared/safety_locks.py

1.3 Update imports throughout codebase to reference new paths.

1.4 Verify v2 still runs identically:
    - Start bot in microstructure_v2 mode
    - Run for 30 minutes
    - Confirm same trades fire as before
    - Check scoring_snapshots rows look identical
```

### Step 2 — Remove `random` And `claude` Modes (30 min)

Per Part 9 above. Clean removal of dead code paths.

### Step 3 — Config Separation (1 hour)

```
3.1 Refactor config.py to have V2Config and V3Config nested classes.
3.2 Update v2 brain to read from V2Config (e.g., V2Config.SCALP_TP_PCT).
3.3 Verify v2 still runs identically.
```

### Step 4 — Database Schema Migration (1 hour)

```
4.1 Run SQL: ALTER TABLE scoring_snapshots RENAME TO v2_scoring_snapshots
4.2 Update v2 ScoringSnapshot model to point at renamed table
4.3 Add architecture_version column to app_signals + user_trades, default 'v2'
4.4 Backfill existing rows with 'v2'
4.5 Verify v2 still writes/reads correctly.
```

### Step 5 — Router Introduction (30 min)

```
5.1 Create backend/brain/router.py with evaluate() dispatch
5.2 Update ingestion.py scoring_loop() to call router.evaluate()
5.3 Keep v3 placeholder that raises NotImplementedError if selected
5.4 Verify v2 still runs through router.
```

### Step 6 — V3 Skeleton (30 min)

```
6.1 Create empty swing_v3/swing_brain.py with class skeleton
6.2 Create empty regime.py, structural.py, setups/, targets.py
6.3 Add v3 to VALID_BRAIN_MODES
6.4 Confirm v3 skeleton doesn't break v2 in any way
```

**At this point, v2 is preserved exactly as before, fully isolated, and v3 is
ready to receive incremental development.**

### Step 7+ — V3 Implementation (multi-week)

Build v3 per the v3 swing architecture document, phase by phase. Each phase is
independently testable. v2 is never touched.

### Step 8 — Database Schema For v3 (1 hour)

After v3 brain is mostly built, add the v3_scoring_snapshots table per Part 7
above. Update v3 ScoringSnapshot model. Verify v3 writes to its own table.

### Step 9 — Backtesting Framework (1-2 days)

Implement the unified snapshot reader and replay engine per Part 8. Test with
both v2 historical data and v3 historical data.

---

## PART 11 — Operational Notes

### 11.1 Log Files Per Architecture

Both architectures should log to separate files for clean debugging:

```python
# backend/logging.py
def get_logger_for_mode(mode: str):
    if mode == "microstructure_v2":
        return logging.getLogger("v2.scoring")
    elif mode == "swing_v3":
        return logging.getLogger("v3.scoring")
    return logging.getLogger("scoring")

# In handler config:
# v2.log → microstructure_v2 logs
# v3.log → swing_v3 logs
```

### 11.2 Monitoring & Alerts

Each architecture has its own KPIs:
- v2: trades/day count, tier mix, OB pressure utilization
- v3: setup distribution, MTF alignment %, structural placement accuracy

Dashboard should filter by architecture. Don't average metrics across architectures
— they're not comparable that way.

### 11.3 Deployment Considerations

If running in production:
- Use systemd or pm2 to manage bot process
- Ensure restart-on-failure with mode persistence file
- Health check endpoint reports active architecture
- Alerts on architecture mismatch (mode file says v3, env var says v2 → block start)

---

## PART 12 — Summary

This separation gives you:

1. **v2 untouched and preserved.** All your existing work stays exactly as it is.
2. **v3 independent development.** Build the new architecture without risk.
3. **Clean mode switching via restart.** No hot-switch complexity, predictable
   state transitions.
4. **Complete database separation.** v2_scoring_snapshots and v3_scoring_snapshots
   each have their own optimal schema.
5. **Shared backtesting framework.** Single replay engine works on both via
   UnifiedScoringRow interface.
6. **Removed dead modes.** No more `random` or `claude`, simpler codebase.
7. **A/B comparison capability.** Run replay against same time window for both
   architectures and let data decide which works better.

Total refactoring effort to reach Step 6 (v3 skeleton ready): about 4-5 hours of
careful work with no behavior changes. From there, v3 development happens cleanly
on top of stable v2.

The most important thing this gets you: **the ability to develop v3 fearlessly.**
Knowing v2 won't break means you can experiment with v3 aggressively, fail fast
on ideas that don't work, and iterate without anxiety about regressions in your
working bot.
