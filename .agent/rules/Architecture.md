# Project Oracle: Real-Time HFT Scalping & Backtesting Architecture Blueprint

## 1. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Backend Engine** | Python 3.12 + FastAPI | Async API, WebSocket broadcasting, brain mode orchestration |
| **Brain: Pandas Scalp** | `pandas` + `pandas_ta` | HFT scalp scoring engine — tick-level order book + price action |
| **Brain: Claude AI** | Anthropic API (Haiku 4.5) | LLM-based signal generation (future — Intraday mode only) |
| **Brain: Random** | Python `random` module | Dev-only signal generator for UI/DB testing |
| **Legacy Engine** | `scoring.py` (preserved) | Original lagging-indicator engine (ADX, RSI, VADER) — kept for Intraday/Claude mode |
| **Frontend UI** | Angular 19 + `angular-split` | 3-panel resizable real-time dashboard |
| **Charts** | TradingView `lightweight-charts` | Zero-latency candlestick, volume, indicator overlays |
| **Dynamic Indicators** | `indicators.json` + `pandas-ta` | Configuration-driven chart overlays (SMA/EMA lines) |
| **Database** | PostgreSQL + TimescaleDB | Time-series optimised, mode-namespaced signal/trade tables |
| **Message Broker** | Redis (Pub/Sub) | Decouples ingestion from heavy calculation (future) |
| **Containerisation** | Docker + Docker Compose | Reproducible environment across dev and prod |
| **Reverse Proxy** | Nginx | WebSocket upgrade, load balancing, SSL termination |
| **Configuration** | `backend/config.py` | Single source of truth for all tunables — zero magic numbers |

---

## 2. Project Structure

```
project-oracle/
├── .env                           # Exchange/Brain mode config + API keys
├── .devcontainer/devcontainer.json # VS Code Dev Container specification
├── docker-compose.yml             # PostgreSQL + Redis + PGAdmin
├── indicators.json                # Dynamic Indicator Config (SMA/EMA lines)
├── requirements.txt               # Python dependencies
│
├── backend/                       # Python FastAPI Engine
│   ├── main.py                    # FastAPI app + lifespan manager
│   ├── config.py                  # Centralised HFT tunables (all constants)
│   ├── database.py                # SQLAlchemy async engine + session
│   ├── models.py                  # ORM table definitions (with HFT fields)
│   ├── api/
│   │   ├── analytics.py           # /api/analytics, /api/klines, /api/config/indicators
│   │   ├── ws.py                  # /ws/dashboard signal broadcaster
│   │   └── logger_ws.py           # /ws/logs terminal streamer
│   ├── services/
│   │   ├── ingestion.py           # Dual Binance WS (kline + order book) + scoring loop
│   │   ├── scoring.py             # Legacy scoring engine (preserved for Intraday/Claude)
│   │   └── lifecycle.py           # Active trade monitoring (TP/SL/time decay, fast polling)
│   ├── brain/                     # Multi-brain module
│   │   ├── __init__.py
│   │   ├── market_state.py        # Shared MarketState dataclass (candles, ticks, OB)
│   │   ├── interface.py           # BrainInterface protocol + BrainResult TypedDict
│   │   ├── router.py              # Brain Router — delegates to active brain
│   │   ├── pandas_brain.py        # HFT Scalp Engine (9-component scorer)
│   │   ├── claude_brain.py        # Claude AI implementation (future)
│   │   └── random_brain.py        # Random signal generator (future, DEV ONLY)
│   ├── exchange/                   # Trade execution & safety
│   │   ├── __init__.py
│   │   ├── safety_locks.py        # 4 safety guards (throttle, fee, staleness, time)
│   │   └── trade_executor.py      # REST API order placement (future)
│   ├── static/                    # Legacy static HTML dashboard
│   └── templates/                 # Legacy index.html
│
├── frontend/                      # Angular 19 Workspace
│   ├── src/app/
│   │   ├── chart/chart.ts         # TradingView chart + tier-styled signal lines
│   │   ├── chat/chat.ts           # Signal cards with tier badges + OB gauge
│   │   └── logs/logs.ts           # Dark terminal — live /ws/logs stream
│   ├── src/styles.css             # Global design system
│   └── README.md                  # Frontend-specific documentation
│
└── database/                      # SQL init scripts (future)
    ├── init.sql                   # Full schema creation + hypertables
    └── migrations/
```

---

## 3. The Mode Matrix — Multi-Brain, Multi-Exchange Architecture

### 3.1 Core Concept

The system is governed by two independent toggle switches: **BRAIN MODE** and **EXCHANGE MODE**. Any combination is valid and all produce independently queryable data.

| | Testnet | Live |
|---|---|---|
| **Brain: Pandas Scalp** | Mode A — Scalp + Testnet | Mode B — Scalp + Live |
| **Brain: Claude AI (future)** | Mode C — Claude + Testnet | Mode D — Claude + Live |
| **Brain: Random (future)** | Mode E — Random + Testnet (dev) | **BLOCKED** |

> **Key Design Principle:** Each mode combination writes to its own isolated PostgreSQL table namespace. Random mode is permanently hard-blocked from the Live exchange.

### 3.2 Brain Router — Shared Interface Contract

All brain modules implement the `BrainInterface` protocol. The router, DB writer, and Angular UI never need to know which brain is active — the output shape is always the same.

**`BrainResult` TypedDict** (`backend/brain/interface.py`):

```python
class BrainResult(TypedDict):
    direction: str       # "LONG" | "SHORT"
    score: float         # 0.0 – 100.0 (normalized)
    signal_tier: str     # "STRONG" | "SCALP"
    ob_imbalance: float  # Order book imbalance at signal time (-1 to +1)
    tick_momentum: float # Tick momentum score for analytics
    entry: float         # Entry price
    tp: float            # Take profit
    sl: float            # Stop loss
    time_limit_s: int    # Max trade duration in seconds
    reason: str          # Human-readable signal breakdown
```

### 3.3 Brain Mode Split — Scalp vs Intraday

| | **Scalp Mode (Pandas Brain)** | **Intraday Mode (Claude Brain, future)** |
|---|---|---|
| Trade duration | 1–3 candles (1–3 min) | 15 min to multi-hour |
| Direction source | Micro Trend — last 5 candles | 1H 200 EMA |
| Layer 1 regime | Micro trend + Volatility + Spread | 1H 200 EMA + ADX |
| Scoring engine | 9-component tick-level | Legacy 6-component (scoring.py) |
| TP/SL | Micro-range based (tick buffer) | ATR(14) based |
| Claude API | Not used (too slow) | Primary signal source |

---

## 4. Data Pipeline & WebSocket Architecture

### 4.1 Data Flow

```
EXCHANGE LAYER              BACKEND ENGINE                   FRONTEND (Angular 19)
──────────────              ───────────────────────          ──────────────────────

Binance Kline WS ──────► MarketState                        Angular hooks DIRECTLY
(btcusdt@kline_1m)         ├── candles_buffer (300 deque)   into Binance WS for
  Every tick:              ├── tick_buffer (50 deque)        zero-latency chart
  → tick_buffer            ├── current_price                painting.
  → partial_candle         └── partial_candle
  On x:true only:
  → candles_buffer
  → indicator broadcast

Binance Depth WS ──────► MarketState
(btcusdt@depth5@100ms)     └── orderbook_snapshots (3 deque, anti-spoof)

OI Cache Loop ─────────► MarketState
(every 30s REST)           ├── open_interest (float)
  /fapi/v1/openInterest    ├── long_short_ratio (float)
  /futures/data/topLSR     └── oi_history (30 deque, ~15 min window)

EMA Cache Loop ────────► MarketState
(every 5 min REST)         └── htf_ema_cached (1H 200 EMA)

Scoring Loop ──────────► Brain Router ──► PandasScalpBrain
(every 2s, throttled)      │                 ├── Layer 1 Gates
                           │                 ├── Layer 2 Scoring (110→100 pts)
                           │                 └── Safety Locks
                           │
                           ├── DB Writer ──► PostgreSQL (AppSignal + UserTrade)
                           │
                           ├── /ws/dashboard ──► app-chart, app-chat
                           │    (signal packets + indicator_update)
                           │
                           └── /ws/logs ──────► app-logs (terminal)
```

### 4.2 Startup Pipeline

1. **Warm-up:** Python fetches the last 300 k-lines via Binance REST API to populate `MarketState.candles_buffer`.
2. **Five concurrent tasks** launch via `asyncio.gather()`:
   - `kline_ws()` — Listens to 1m kline stream. Feeds tick buffer on every message, appends closed candles on `x: true`, broadcasts indicator updates.
   - `orderbook_ws()` — Listens to `depth5@100ms`. Stores last 3 snapshots with float-converted prices/quantities and timestamps.
   - `scoring_loop()` — Polls every 0.5s but only runs scoring if: (a) at least 2s since last score, (b) order book hash changed OR tick buffer has new data. Routes through `brain/router.py`.
   - `oi_cache_loop()` — Fetches open interest + long/short ratio every 30s via Binance Futures REST. Populates `MarketState.open_interest`, `long_short_ratio`, and `oi_history` deque for liquidation scoring.
   - `htf_ema_cache_loop()` — Fetches 1H 200 EMA every 5 minutes. Writes to `MarketState.htf_ema_cached`. Eliminates REST hammering at tick-level scoring.
3. **Frontend Chart:** Angular hooks directly into Binance WebSocket for zero-latency tick painting, bypassing Python entirely.
4. **Historical Data Proxy:** The `/api/klines` endpoint fetches Binance history, dynamically injects `pandas-ta` indicator values from `indicators.json`.

### 4.3 FastAPI Endpoints

| Endpoint | Purpose |
|---|---|
| `/ws/dashboard` | Broadcasts signal packets (with tier/OB/momentum) + live `indicator_update` payloads |
| `/ws/logs` | Routes `logging.getLogger()` output to the Angular terminal viewer |
| `/api/config/indicators` | Serves `indicators.json` schema to the frontend |
| `/api/klines` | Binance proxy with dynamically computed indicator overlays |
| `/api/analytics` | Dashboard stats (signals, win rate, trade breakdown) |

---

## 5. Dynamic Indicators — Configuration-Driven Architecture

### 5.1 Overview

The system uses `indicators.json` as the single source of truth for chart overlays. Adding a new indicator requires zero code changes — just edit the JSON file and restart.

### 5.2 `indicators.json` Schema

```json
[
  { "id": "ma_20",  "type": "sma", "length": 20,  "color": "#2962FF", "lineWidth": 2 },
  { "id": "ma_50",  "type": "sma", "length": 50,  "color": "#FF9800", "lineWidth": 2 },
  { "id": "ma_200", "type": "sma", "length": 200, "color": "#E0E0E0", "lineWidth": 2 }
]
```

**Supported types:** `sma` (Simple Moving Average), `ema` (Exponential Moving Average).

### 5.3 Pipeline Flow

1. **Backend:** On every candle close, `ingestion.py::_broadcast_indicators()` reads `indicators.json`, computes each indicator via `pandas-ta`, and broadcasts via `/ws/dashboard` as `indicator_update` packets.
2. **REST Proxy:** The `/api/klines` endpoint injects the same indicator values into historical candle payloads.
3. **Frontend:** Angular fetches the schema from `/api/config/indicators`, dynamically creates `chart.addLineSeries()` instances, and renders toggle checkboxes. The UI draws whatever the backend tells it to.

---

## 6. The HFT Scalp Scoring Engine (2-Layer System)

The `PandasScalpBrain` (`backend/brain/pandas_brain.py`) scores continuously at a throttled 2-second interval using tick-level and order book data. A signal is dispatched only if the normalized score meets the tier threshold AND passes all safety guards.

### Layer 1: Gatekeepers (All Must Pass)

| Gate | Method | Data Source | Replaces |
|---|---|---|---|
| **Micro Trend** | HH/HL consecutive-pair check on last 5 candles. Requires 3-of-4 pairs matching. Returns LONG/SHORT/None. | Last 5 closed 1m candles | 1H 200 EMA (for scalp) |
| **Volatility Gate** | `ATR_current / ATR_50_avg` must be in [0.5, 3.0]. Too quiet = can't clear fees. Too chaotic = flash spike. | ATR(14) series | ADX(14) chop filter |
| **Spread Gate** | Best ask - best bid must be < 0.05% of bid. Rejects abnormally wide spreads. | Latest order book snapshot | New (no predecessor) |

### Layer 2: Scoring Engine (110 Raw Points, Normalized to 100)

| Component | Weight | Data Source | Lag | Key Detail |
|---|---|---|---|---|
| **Order Book Imbalance** | 25 pts | Order book depth stream | ~100ms | Averages last 3 snapshots (anti-spoof) |
| **Tick Momentum** | 20 pts | Tick buffer (last 20 ticks) | ~1–5 sec | Bounded `(|late|-|early|)/(|late|+|early|)` formula |
| **Liquidation Proximity** | 15 pts | Estimated liq zones + OI data | ~30s | Scores proximity to aligned liquidation clusters across leverage tiers (10x–125x). OI growth gives 1.3x bonus. |
| **Micro Swing S/R** | 12 pts | Last 10 closed 1m candles | ~10 min | Distance-from-swing scoring (15% = full, 30% = half) |
| **Candle Body Pressure** | 10 pts | Current partial candle | Real-time | Body/range ratio aligned with direction |
| **Body Acceleration** | 8 pts | Last 5 candles | ~5 min | Late body avg / early body avg (expanding = energy) |
| **Wick Rejection** | 8 pts | Last 3 candles | ~3 min | Lower wick ratio (LONG) or upper wick ratio (SHORT) |
| **Volume Confirmation** | 7 pts | Last 5 candles | ~5 min | Up-volume vs down-volume ratio |
| **HTF Trend Channel** | 5 pts | Last 60 1m candles (linear regression) | ~60 min | Channel position scoring. LONG near bottom = full pts, SHORT near top = full pts. Blocks trades at channel extremes. |

**Normalization:** `final_score = (raw_total / 110) * 100`

### Signal Tiers

| Tier | Threshold | TP/SL | Time Limit | Condition |
|---|---|---|---|---|
| **EXTENDED** | Normalized >= 75 AND liq_score >= 10 | TP = 80% distance to liquidation zone, SL = 0.75x micro range | 600s (10 min) | STRONG upgraded when liquidation target exists beyond base TP with R:R >= 2:1 |
| **STRONG** | Normalized >= 75 | TP = 1.5x micro range, SL = 0.75x (2:1) | 300s (5 min) | High score, no viable liquidation extension |
| **SCALP** | Normalized >= 60 | TP = 1.0x micro range, SL = 0.5x (2:1) | 180s (3 min) | Moderate score |
| No Trade | Below 60 | — | — | — |

### Micro-Range Target Generation

```python
# Uses last 20 ticks from tick_buffer to determine current micro volatility
micro_range = max(recent_prices) - min(recent_prices)
micro_range = max(micro_range, entry * 0.0008)  # Floor: covers 2x Binance fee

# LONG example:
tp = entry + (micro_range * tp_mult)
sl = entry - (micro_range * sl_mult)
```

### Extended Target Generation (Liquidation-Based)

```python
# When STRONG tier + liquidation score >= 10:
# 1. Find liquidation zones beyond the base TP
# 2. Set extended TP at 80% of distance to nearest aligned liq zone
# 3. Validate R:R >= 2:1, else stay at STRONG tier
extended_tp = entry + (liq_distance * 0.8)  # LONG example
# Time limit extends to 600s (10 min) to allow price to reach liq zone
```

---

## 7. Safety Guards (`backend/exchange/safety_locks.py`)

Four guards run AFTER scoring produces a result, BEFORE signal emission. All must pass.

| Guard | Logic | Purpose |
|---|---|---|
| **Frequency Throttle** | Max 1 signal per 30 seconds | Prevents overtrading at tick-level scoring |
| **Fee Viability** | `|TP - entry| > entry * 0.001 * 2.5` | Ensures TP clears 2.5x round-trip Binance fees |
| **Order Book Staleness** | Reject if latest OB snapshot > 500ms old | Prevents trading on stale data |
| **Time Limit** | Passed into `BrainResult.time_limit_s` | Enforced by lifecycle monitor |

---

## 8. Centralised Configuration (`backend/config.py`)

All tunables live in one file. No magic numbers scattered across the codebase.

| Category | Key Constants |
|---|---|
| **Data Streams** | `TICK_BUFFER_SIZE=50`, `OB_SNAPSHOT_HISTORY=3`, `OB_STALENESS_MS=500`, `HISTORICAL_CANDLES=300` |
| **Scoring Throttle** | `SCORING_THROTTLE_S=2.0`, `SIGNAL_COOLDOWN_S=30` |
| **Layer 1 Gates** | `MICRO_TREND_CANDLES=5`, `MICRO_TREND_MIN_PAIRS=3`, `VOL_RATIO_MIN=0.5`, `VOL_RATIO_MAX=3.0`, `SPREAD_MAX_PCT=0.05` |
| **Layer 2 Weights** | OB=25, Tick=20, Liq=15, SR=12, Body=10, Accel=8, Wick=8, Vol=7, Channel=5 (110 raw) |
| **Signal Tiers** | `STRONG_THRESHOLD=75`, `SCALP_THRESHOLD=60` |
| **Targets** | `STRONG_TP_MULT=1.5`, `STRONG_SL_MULT=0.75`, `SCALP_TP_MULT=1.0`, `SCALP_SL_MULT=0.5`, `EXTENDED_SL_MULT=0.75`, `EXTENDED_LIQ_TP_RATIO=0.8`, `MIN_RANGE_PCT=0.0008` |
| **Safety** | `BINANCE_FEE_PCT=0.001`, `FEE_VIABILITY_MULT=2.5`, `SCALP_TIME_LIMIT_S=180`, `STRONG_TIME_LIMIT_S=300`, `EXTENDED_TIME_LIMIT_S=600` |
| **Liquidation** | `LIQ_LEVERAGE_TIERS=[10,25,50,100,125]`, `LIQ_MAINTENANCE_MARGIN=0.004`, `LIQ_PROXIMITY_MAX_PCT=0.03`, `LIQ_OI_GROWTH_BONUS=1.3`, `LIQ_SCORE_THRESHOLD_FOR_EXTENDED=10` |
| **Open Interest** | `OI_CACHE_TTL_S=30`, `OI_HISTORY_SIZE=30` |
| **HTF Channel** | `HTF_CHANNEL_CANDLES_1M=60`, `HTF_CHANNEL_BLOCK_UPPER=0.85`, `HTF_CHANNEL_BLOCK_LOWER=0.15`, `HTF_CHANNEL_BONUS_UPPER=0.7`, `HTF_CHANNEL_BONUS_LOWER=0.3` |
| **EMA Cache** | `HTF_EMA_CACHE_TTL_S=300`, `HTF_EMA_LENGTH=200` |
| **Lifecycle** | `LIFECYCLE_POLL_FAST_S=2`, `LIFECYCLE_POLL_SLOW_S=10` |

---

## 9. Database Schema

### 9.1 Table Naming Convention

```sql
-- Pattern: {brain_mode}_{exchange_mode}_{table_type}
-- Examples:
pandas_testnet_signals     pandas_testnet_trades
pandas_live_signals        pandas_live_trades
claude_testnet_signals     claude_testnet_trades
random_testnet_signals     random_testnet_trades   -- DEV ONLY
```

### 9.2 Current Tables

**`app_signals`** — The Brain's output

| Column | Type | Description |
|---|---|---|
| `id` | PK | Unique identifier |
| `pair` | VARCHAR (indexed) | e.g., BTCUSDT |
| `timestamp` | DATETIME | Signal generation time |
| `direction` | VARCHAR | LONG / SHORT |
| `probability_score` | INTEGER | 0–100 (normalized) |
| `suggested_entry_price` | FLOAT | Entry price |
| `suggested_tp` / `suggested_sl` | FLOAT | Take profit / Stop loss |
| `expected_timeframe_mins` | INTEGER | Legacy time limit (minutes) |
| `signal_tier` | VARCHAR (nullable) | STRONG / SCALP |
| `ob_imbalance` | FLOAT (nullable) | Order book imbalance at signal time (-1 to +1) |
| `tick_momentum` | FLOAT (nullable) | Tick momentum score for analytics |
| `trade_duration_s` | INTEGER (nullable) | HFT time limit in seconds |

**`user_trades`** — Execution & Lifecycle

| Column | Type | Description |
|---|---|---|
| `id` | PK | Unique identifier |
| `signal_id` | FK | Links to `app_signals` |
| `status` | VARCHAR | ACTIVE / CLOSED_TP / CLOSED_SL / INVALIDATED |
| `invalidation_reason` | VARCHAR (nullable) | TIME_LIMIT_SCALP / TIME_LIMIT_STRONG / TIME_LIMIT_EXCEEDED |
| `actual_entry/tp/sl` | FLOAT | Trade parameters |
| `close_price` | FLOAT (nullable) | Final close price |
| `realized_pnl` | FLOAT (nullable) | Profit/loss calculation |

---

## 10. Trade Lifecycle & Active Monitoring

1. **Signal:** Scoring loop produces a `BrainResult` that passes all safety guards
2. **Auto-Execute:** `ingestion.py::_emit_signal()` saves `AppSignal` + auto-creates `UserTrade` with status ACTIVE
3. **Broadcast:** Signal payload (with `signal_tier`, `ob_imbalance`, `tick_momentum`) sent via `/ws/dashboard`
4. **Mid-Trade Monitoring:** `lifecycle.py::monitor_active_trades()` runs continuously:
   - **Fast polling (2s)** for SCALP/STRONG tier trades
   - **Slow polling (10s)** for legacy trades
   - Uses `market_state.current_price` (streamed) instead of REST API calls
   - **TP/SL check:** Auto-closes at take profit or stop loss
   - **Time decay:** Seconds-based for HFT (`trade_duration_s`), minutes-based for legacy (`expected_timeframe_mins`)
5. **Trade Resolution:**
   - Auto-trigger: Price hits TP or SL
   - Auto-invalidation: SCALP > 180s or STRONG > 300s without TP hit

---

## 11. Frontend Dashboard — Angular 19

### 11.1 Component Architecture

| Component | Panel | Responsibility |
|---|---|---|
| `app-chart` | Left (60%) | TradingView charts: candles, volume, dynamic indicator overlays, tier-styled signal price lines |
| `app-chat` | Top-Right | Signal cards with tier badges (STRONG gold / SCALP blue), OB imbalance gauge, tick momentum score |
| `app-logs` | Bottom-Right | Dark terminal — live `/ws/logs` stream with severity colour coding |
| `app-mode-control` | Top Bar *(future)* | Brain mode toggle, Exchange mode toggle, active mode badge |

### 11.2 Signal Card Display

Each signal card shows:
- **Pair + Tier Badge** — STRONG (gold gradient) or SCALP (blue gradient)
- **Direction + Score** — LONG/SHORT with normalized score /100
- **Entry / TP / SL** — Monospace formatted prices
- **OB Imbalance Gauge** — Horizontal bar from -1 (sellers) to +1 (buyers), green/red fill
- **Tick Momentum** — Numeric display

### 11.3 Chart Signal Lines

- **STRONG tier:** Solid 2px gold entry line, 2px TP/SL lines
- **SCALP tier:** Dashed 1px blue entry line, 1px TP/SL lines
- TP/SL colours: LONG TP = blue, LONG SL = red (inverted for SHORT)

### 11.4 UI Features

* **`angular-split`** — Drag-to-resize panels (Chart, Chat, Logs)
* **Dynamic Indicator Checkboxes** — Auto-generated from `indicators.json`
* **Time Interval Filters** — 1m, 1h, 4h, 1d buttons
* **Smart Auto-Scroll** — Log viewer scrolls automatically but pauses when user scrolls up

---

## 12. Infrastructure & Containerisation (Docker)

### 12.1 Docker Compose — External Services

`docker-compose.yml` orchestrates:
1. **PostgreSQL (`pyprophet-db-1`)** — Live relational database on internal bridge network
2. **PGAdmin** — Web GUI for database management on port 5050
3. **Redis** *(future)* — Pub/Sub message broker for decoupled ingestion

### 12.2 VS Code Dev Container

`.devcontainer/devcontainer.json` teleports VS Code into an isolated Linux sandbox:
* **OS:** Microsoft `python:1-3.12-bullseye` Debian image
* **Node:** `ghcr.io/devcontainers/features/node:1` for Angular 19 builds
* **Network:** Mapped into `pyprophet_default` bridge network
* **Exposed Ports:** `8000` (FastAPI), `4200` (Angular), `5050` (PGAdmin)
* **Startup:** `uvicorn backend.main:app --host 0.0.0.0 --port 8000`

---

## 13. Phase-by-Phase Implementation Plan

| Phase | Name | Status | Primary Goal |
|---|---|---|---|
| Phase 1 | Foundation | Done | Docker, DB, WebSocket warm-up, indicator pipeline |
| Phase 2 | Legacy Pandas Brain | Done | Original scoring engine (ADX, RSI, VADER mocked) |
| Phase 2.5 | HFT Foundation | Done | Config centralisation, brain/ scaffold, MarketState |
| Phase 3 | HFT Ingestion | Done | Dual WS (kline + order book), tick buffer, scoring loop, EMA cache |
| Phase 3.5 | Scalp Scoring Engine | Done | 9-component scorer, micro-range targets, signal tiers |
| Phase 4 | Safety Layer | Done | Frequency throttle, fee guard, OB staleness, time limits |
| Phase 5 | Frontend HFT | Done | Tier badges, OB gauge, tier-styled chart lines |
| Phase 6 | Claude Brain | Future | Claude integration, prompt design, Intraday mode |
| Phase 7 | Analytics Layer | Future | Multi-mode comparison dashboard, backtesting |
| Phase 8 | Live Graduation | Future | First real scalp trades, conservative sizing |

---

## 14. What Was Preserved (Legacy)

| Component | File | Purpose |
|---|---|---|
| Original scoring engine | `backend/services/scoring.py` | ADX + 1H EMA + RSI + mocked VADER/patterns — kept for future Intraday/Claude mode |
| Dynamic indicator pipeline | `indicators.json` | Unchanged — still drives chart overlays |
| Docker Compose setup | `docker-compose.yml` | No changes |
| Dev Container config | `.devcontainer/` | No changes |
| Angular panel layout | `angular-split` | No changes |
| TradingView integration | `chart.ts` base | Only styling additions |
| `/ws/logs` terminal | `logger_ws.py` + `logs.ts` | No changes |

---

## 15. Risk Management

### Non-Negotiable Safety Rules

1. Random brain mode is permanently blocked from Live exchange (future: 3 independent guards)
2. 1 active trade per pair at any time — database unique constraint
3. Binance API key must **NEVER** have withdrawal permissions
4. Binance API key must be IP-whitelisted
5. Anthropic API monthly spend cap set before live trading
6. All API keys in `.env` only — never hardcoded, never in git
7. Hard stop-loss enforced regardless of brain output
8. **Frequency throttle:** Max 1 signal per 30 seconds (prevents overtrading)
9. **Fee viability guard:** TP must clear 2.5x round-trip Binance fees
10. **Order book staleness guard:** Reject signals if OB data > 500ms old
11. **Time limits:** SCALP = 180s, STRONG = 300s auto-close

### When to Pause Live Trading

* 3 consecutive losing trades in any live mode -> auto-pause
* Claude API returns non-JSON 3 times -> fallback to HOLD
* WebSocket gap-fill detects >5 missed candles
* BTC price move >5% in under 10 minutes (flash crash detection)
* ATR volatility ratio > 3.0 (volatility gate blocks scoring automatically)

---

---

# Section 16: Backtesting & Algorithm Self-Improvement Engine

> **Scope:** This section describes two interconnected subsystems that run in parallel with the HFT engine. Neither interferes with signal emission, trade execution, or any live data pipeline. Together they form a complete self-improvement loop: capture everything the algorithm does (including every rejection), analyse it rigorously, and produce evidence-backed proposals for improving the scoring algorithm over time. All conclusions are human-reviewed before any change is made to `config.py`.

---

## 16.1 Design Philosophy

The goal of this system is not to make every trade profitable — that is impossible in any market. No algorithm predicts every candle direction correctly and no backtesting system changes that. What backtesting changes is your ability to find **conditions where your probability of being right is meaningfully above the breakeven threshold your RR ratio requires.**

With a 2:1 reward-to-risk ratio, you only need to be right 33.4% of the time to break even before fees. If the backtest system can help you identify conditions where your TP rate is consistently 55–60% instead of 40%, that is a profitable algorithm — not because it wins every trade, but because it wins enough of the right ones at the right ratio.

The way this is achieved is not by reacting to individual trades. One missed big candle does not mean the algorithm is broken. One SL hit does not mean a component needs to be changed. The system accumulates evidence across **hundreds of trades in multiple sessions**, finds patterns that hold consistently, and surfaces them as proposals. You decide which proposals to accept.

The goal is to improve the **profit-to-loss ratio of the algorithm over time** through evidence, not instinct.

Three hard constraints govern every decision this system makes:

**Constraint 1 — Minimum sample size before any conclusion.** No recommendation is generated with fewer than 50 events in a given volatility regime. One bad session, one flash spike, one unusual hour of volume — none of these should ever change a working algorithm. The system waits until the pattern is statistically consistent before surfacing it.

**Constraint 2 — Cross-regime consistency before acting.** A component that appears problematic in medium-volatility but performs well in low-volatility is not a problem to fix — it is a context-sensitive signal. The system flags this and monitors it rather than proposing a weight change. Only components that are consistently problematic across at least two of three volatility regimes (LOW / MEDIUM / HIGH) qualify as action items.

**Constraint 3 — No automatic changes.** This system produces proposals, not mutations. A human reads the report and decides which proposals to accept. The report includes confidence levels and regime breakdowns so the decision is informed, not blind. `config.py` is never touched programmatically.

---

## 16.1a Two Subsystems — How They Fit Together

The backtest system has two independent subsystems that feed the same improvement loop:

**Subsystem 1 — Real-Time Scoring Capture (`ScoringSnapshot` + `opportunity_analyzer`)**

Every 2 seconds, the live scoring loop evaluates the market. Before this system existed, it returned `BrainResult | None` — and every `None` was silently discarded. Gate blocks, low scores, safety throttles left zero trace. You could not answer the question "why did the algorithm fire nothing for 45 minutes?"

Now every evaluation returns a `ScoringDetail` dataclass and is persisted as a `ScoringSnapshot` row — regardless of outcome. A background task (`opportunity_analyzer`) annotates each rejection 3 minutes later: "did the price move after this rejection? Was this a real missed opportunity or did the guard correctly save us?"

**Layman example:** You watch BTC for an hour. Nothing fires. You look at the DB: 1,800 ScoringSnapshot rows. 1,200 show `GATE_MICRO_TREND` (no clear direction in last 5 candles). 400 show `SCORE_BELOW_THRESHOLD` (components didn't align). 180 show `SAFETY_COOLDOWN` (score was good but throttled). 20 show `SAFETY_OB_STALE`. The opportunity_analyzer flagged 8 of those 180 cooldown-blocked moments as `was_opportunity=True` because price moved >0.06% in the right direction afterward. Now you know: the cooldown blocked 8 real opportunities this hour.

**Subsystem 2 — Hourly Replay Engine (`backtest_engine` + `aggregator`)**

After each hour, the backtest engine does something different from real-time capture. It takes the hour's candles and **re-runs the full scoring brain in `replay_mode`** — without safety checks, without cooldown, without OB staleness gates. This produces a clean read of what the algorithm WOULD have scored at every candle, uncontaminated by live system state.

The difference is fundamental: ScoringSnapshots record what the live system actually did at each 2-second tick (including being blocked by a stale OB or running cooldown). The backtest engine's replay shows what the brain's scoring math produces on historical candles without any guards interfering — and then cross-references against ScoringSnapshots to determine which guard caused each suppression.

**Layman example:** The same hour. The backtest engine slides across 60 candles, runs the brain on each. At candle 23, the replay brain scores 72 (SCALP tier). But the live system emitted nothing. The engine looks up the ScoringSnapshot near that timestamp: `outcome=SAFETY_COOLDOWN`. It records: "MISSED_OPP, score=72, suppression_reason=COOLDOWN." Then it forward-simulates using the real candles that followed candle 23 and finds price hit TP in 90 seconds. Final record: `MISSED_WOULD_TP, suppression_reason=COOLDOWN`. The cooldown cost you a winning trade.

---

## 16.2 Two Replay Modes

After each 1-hour compute window, the backtest engine activates and runs two independent analyses on the closed candles from that session.

### Mode 1 — Missed Opportunity Scan

**Purpose:** Find moments where the scoring algorithm produced a valid score — above 60 or 75 — but no signal was ever emitted. Understand why each moment was suppressed. Determine, using real candle data that followed, whether that suppressed trade would have been profitable.

**The most important thing to understand about this scan:** Re-running the same candle data through the same scoring algorithm with the same weights produces **identical scores** to what the live system produced. This is expected and correct — it is not a bug. The scores are not different on replay. The replay is not looking for moments where the algorithm would have scored differently.

What the replay is looking for is this: **the live scoring loop produces a valid score every 2 seconds, but a valid score does not guarantee a signal.** Four separate guards can suppress a signal even when the score is above the threshold:

1. **30-second cooldown** — a signal fired within the last 30 seconds, so this score is discarded regardless of its value.
2. **OB staleness guard** — the order book snapshot at this moment was older than 500ms, so the signal is rejected.
3. **Spread gate** — the bid-ask spread at this moment was too wide, so the signal is rejected.
4. **Fee viability guard** — the TP distance at this moment would not clear 2.5x round-trip fees, so the signal is rejected.

In a typical hour, the algorithm might score above 60 thirty to fifty times. Due to the 30-second cooldown alone, only 10–15 of those ever become signals. The other 20–35 were suppressed. The missed opportunity scan identifies every one of those suppressed moments, records **which guard caused the suppression**, and then passes each to `forward_simulator.py` to find out what the market actually did afterward.

**The practical framing:** You end an hour and look at the chart. You see a massive clean candle — strong body, high volume, obvious move. Your algorithm fired nothing. There are only a handful of reasons why:

- The score genuinely never crossed 60. One or more components disagreed with what your eye sees. Your eye saw the completed candle — the algorithm evaluated it tick by tick in real time, before the candle finished forming.
- The score did cross 60 but the cooldown was still running from a signal 20 seconds earlier.
- The score crossed 60 but the OB snapshot was 480ms old at that exact moment.
- The score crossed 60 but the spread was briefly wide at that tick.

The missed opportunity scan tells you exactly which of these happened for every missed candle across the entire session. Over 50+ sessions, you stop guessing and start seeing a pattern — "the cooldown is responsible for 60% of my missed big moves."

**How the engine works step by step:**

1. Pulls the last hour's closed candles from TimescaleDB and builds synthetic `MarketState` snapshots from them.
2. Slides a 2-second window across the entire hour — exactly as the live scoring loop evaluated it.
3. At each step, runs the full `PandasScalpBrain` scoring (Layer 1 and Layer 2). The score produced is identical to what the live system produced at that moment.
4. Checks: did the live system emit a signal within the 30-second cooldown window around this moment? If yes — correctly handled, skip. If no, and the score crossed 60 or 75 — flagged as a missed opportunity.
5. Records which of the four guards caused the suppression. This is stored in `suppression_reason` on the `backtest_events` row.
6. Passes the flagged moment to `forward_simulator.py` with the entry price, direction, TP, SL, and time limit that would have been set at that moment.

**What this reveals:** Which specific guard is costing you the most valid signals, and whether those suppressed signals would have been profitable. If `MISSED_WOULD_TP` events are predominantly caused by the cooldown, the cooldown duration may be too conservative. If `MISSED_WOULD_TP` events are predominantly caused by the OB staleness guard, the 500ms threshold may be rejecting valid data. The suppression reason is what makes the conclusion actionable — not just "you missed a trade" but "this specific guard missed this specific trade that would have won."

### Mode 2 — SL Autopsy Scan

**Purpose:** For every trade that closed as `CLOSED_SL`, determine whether the stop-loss was placed incorrectly, the entry was poorly timed, or the setup was genuinely wrong at signal time.

**How it works:** The engine queries all `CLOSED_SL` trades from the session. For each trade, it replays the candle sequence starting 5 candles before the signal timestamp. It then runs three variants of the entry:

- **Variant A:** The original entry at the exact signal timestamp with the original SL/TP placement.
- **Variant B:** Entry 1 candle earlier (was the setup actually stronger 60 seconds prior?).
- **Variant C:** Entry 1 candle later (had the setup not yet fully formed and needed one more confirmation candle?).

All three variants use identical SL and TP multipliers from `config.py`. The forward simulator walks candles forward from each variant entry and records the outcome for each.

**What this reveals:**
- If Variant A hits SL but Variant B would have hit TP — the issue is **entry timing**. The signal fired one candle too late. This points to a scoring component that should have registered higher one candle earlier.
- If all three variants hit SL — the **setup itself was wrong**. The scoring components were aligned but the trade was a genuine loser. This is useful information: which components were scoring high on this trade?
- If Variant A hits SL but Variant C would have hit TP — the signal fired **one candle too early**. A confirmation gate in Layer 1 may need to be added or tightened.

### Mode 3 — Near-Miss Analysis

**Purpose:** Find moments where the score was close to threshold (45–59) but not quite high enough to fire, and determine whether those near-miss setups would have been profitable. This is the mode that answers the question: "I can see that candle on the chart — why didn't the algorithm fire?"

**Why this matters:** Modes 1 and 2 only examine events that scored above 60 (Mode 1) or trades that actually closed as SL (Mode 2). But the most common case in a quiet hour is that **every candle scored below 60**. The backtest engine writes zero events. You look at the chart and see strong directional candles. The backtest tells you nothing.

The reason is subtle: your eye sees the completed 1-minute candle — a full green body with high volume. The algorithm evaluated it tick by tick over 60 seconds, and at most of those ticks, the candle was still forming. At the 30-second mark, Body Pressure might be 0 because the candle hadn't formed a directional body yet. OB Imbalance might be 0 because at that exact 2-second tick the order book was balanced — even though aggregate volume over the candle was strongly directional. Tick Momentum might be 0 because fewer than 10 ticks had arrived.

Near-miss analysis captures these moments. A score of 52 where OB Imbalance scored 0 and Tick Momentum scored 0 — but the trade would have hit TP in 80 seconds — tells you that 2 of 9 components were blind at that moment, and those 2 components alone would have pushed the score to 92.

**How it works:**

1. During Mode 1's candle slide, when `outcome = SCORE_BELOW_THRESHOLD` and the normalized score is between `BACKTEST_NEAR_MISS_LOWER` (default 45) and `SCALP_THRESHOLD` (60):
2. The direction is already known (Layer 1 gates passed). TP/SL are calculated using default SCALP multipliers.
3. Forward-simulate using real subsequent candles → `NEAR_MISS_WOULD_TP | NEAR_MISS_WOULD_SL | NEAR_MISS_WOULD_EXPIRE`.
4. Store full component breakdown. The key data: which components scored 0 or near-0?

**Layman example:** Hour passes, zero signals, zero missed-opps. You open the BACKTEST tab: 12 near-miss events. 8 of them would have hit TP. On 6 of those 8, OB Imbalance was 0 (book looked balanced at the tick) and Tick Momentum was 0 (< 10 ticks in buffer). The near-miss scored 48. With those two components at their TP-event average (18 + 14 = 32 additional points), the score would have been 80 — STRONG tier. The algorithm wasn't wrong about the market; it was blind to it at that specific 2-second window.

**What this reveals over time:** If OB Imbalance scores 0 on 77% of near-miss WOULD_TP events, the formula has a systematic blind spot. It measures instantaneous book balance (a single snapshot), not the directional flow visible on the chart (aggregate volume). This is Section 16.7 Failure Mode 1 — the formula is measuring the wrong thing.

### Mode 4 — Additional Diagnostic Scenarios

Beyond the three core modes, the backtest engine tracks several cross-cutting patterns:

**TP Speed Analysis.** A trade hitting TP in 12 seconds vs 170 seconds are both WOULD_TP, but the speed reveals setup quality. Fast TPs (< 30s) indicate strong directional conviction at entry. Slow TPs (> 120s) indicate the market drifted into TP rather than driving there. If slow TPs cluster in LOW volatility, the algorithm is correct but should expect slower resolution. If slow TPs cluster in HIGH volatility, the TP distance may be set too conservatively.

**Partial Move on Expiry.** Currently, `WOULD_EXPIRE` treats "price moved 80% toward TP then retraced" the same as "price went flat." The forward simulator can record `max_favorable_excursion_pct` — the furthest price traveled toward TP before the trade expired. An expiry where price reached 80% of TP is a fundamentally different setup than an expiry where price moved < 10%. High MFE expiries suggest the time limit is too short; low MFE expiries suggest the setup was correctly marginal.

**Signal Clustering Detection.** If the backtest engine finds 3+ missed opportunities within 2 minutes, all in the same direction, all hitting SL — that is a pattern: the algorithm was confidently wrong about a regime shift. These clusters should be flagged separately as they indicate a market regime the algorithm cannot detect.

**Consecutive Loss Streak Detection.** If 5+ consecutive WOULD_SL events appear in the same vol regime and time-of-day session, it indicates the algorithm has a systematic blind spot for that specific condition. This is more actionable than individual SL events because it eliminates randomness — 5 in a row in the same conditions is a pattern, not noise.

---

## 16.3 New Files & Their Responsibilities

### `backend/brain/scoring_detail.py`

The `ScoringDetail` dataclass — returned by every brain evaluation cycle, regardless of outcome. Before this existed, the brain returned `BrainResult | None` and every `None` was silently discarded. Now every evaluation (gate block, low score, safety rejection, signal) returns a fully populated diagnostic record.

Fields: outcome constant, current_price, direction (None if gate-blocked), all 4 gate diagnostics (micro_trend counts, volatility_ratio, spread_pct), all 10 Layer 2 component scores (None if gate-blocked), raw_total, normalized_score, ob_imbalance_value, tick_momentum_value, brain_result (None for rejections).

### `backend/services/opportunity_analyzer.py`

Background task (runs every 60 seconds). Annotates ScoringSnapshot rows 3+ minutes after they were recorded. For each rejection snapshot, it checks subsequent price movement: did the market move in the inferred direction? By how much? Was this a real missed opportunity (> 0.06% favorable move)?

This is independent of the hourly backtest engine. It provides near-real-time feedback on the live system's rejections, whereas the backtest engine runs a systematic hourly replay.

### `backend/services/backtest_engine.py`

The hourly orchestrator. Triggered after each 1-hour compute window completes.

Responsibilities:
- Pulls the last hour's closed candles (from live buffer or Binance REST fallback).
- Constructs a frozen copy of the current `config.py` parameter set (so the replay uses the exact weights that were live during that session, not any future tuned version).
- Builds synthetic `MarketState` snapshots from historical candle + tick data.
- Runs Mode 1 (missed opportunity scan) across the full hour's candle sequence using `replay_mode=True` — no safety checks, no cooldown contamination from live state.
- Runs Mode 2 (SL autopsy) for every `CLOSED_SL` trade from that session.
- Runs Mode 3 (near-miss analysis) for below-threshold scores in the 45–59 range.
- Pre-fetches ScoringSnapshots for suppression reason cross-referencing.
- Passes all flagged events to `forward_simulator.py`.
- Writes all results to the `backtest_events` table.
- Never touches `app_signals`, `user_trades`, or any live table.

### `backend/services/forward_simulator.py`

A pure deterministic function. Takes a hypothetical entry tuple `(entry_price, direction, tp, sl, time_limit_s)` and a slice of **real historical candles already stored in TimescaleDB**, walks through them sequentially, and returns one outcome.

The key distinction: this is not a simulation in the probabilistic sense. It does not predict, estimate, or approximate. It reads candle data that already happened — real closes, real highs, real lows that occurred after the hypothetical entry moment — and checks whether price touched TP or SL first. The market already resolved this trade. The forward simulator is just reading the resolution.

**Exact mechanism:**
1. Receives the hypothetical entry: price, direction, TP level, SL level, time limit in seconds.
2. Fetches the real candles from TimescaleDB starting at the entry timestamp.
3. Walks each candle forward in sequence. For each candle, checks: did the high touch or exceed TP? Did the low touch or breach SL? (Reversed for SHORT direction.)
4. The first condition that is true determines the outcome. If neither TP nor SL is touched before the time limit elapses, the outcome is EXPIRE.
5. Returns one of three outcomes — described in full in Section 16.5a below.

Additionally records the full component-by-component score breakdown at the moment of entry (what each of the 10 Layer 2 components scored at that specific candle). This per-component breakdown is what makes the aggregator useful — it is stored as a JSONB field in `backtest_events`.

No randomness. No approximation. No prediction. This is pure sequential candle-read arithmetic against data that is already in the database.

### `backend/services/aggregator.py`

The algorithm improvement engine. Runs on demand (or on a scheduled weekly basis) once enough `backtest_events` have accumulated.

Reads the full `backtest_events` table and performs four analyses:

**Analysis 1 — Per-component delta scoring.** For each of the 10 Layer 2 components, computes the average score on `WOULD_TP` outcomes vs `WOULD_SL` outcomes. A large positive delta (component scores higher on TP trades) means the component is genuinely predictive. A large negative delta (component scores higher on SL trades) means the component is adding noise or is actively misleading the scorer.

**Analysis 2 — Regime-conditional breakdown.** Repeats Analysis 1 split by volatility regime (LOW / MEDIUM / HIGH, derived from the ATR ratio at signal time). A component may be predictive in medium volatility but neutral or harmful in high volatility. This split is what prevents a cross-regime average from hiding a regime-specific problem.

**Analysis S — Suppression reason analysis.** Cross-tabulates `suppression_reason × outcome` for all MISSED_OPP events. Identifies which guard (COOLDOWN, OB_STALENESS, SPREAD_GATE, FEE_VIABILITY, LAYER1_GATE) is costing the most profitable missed trades. The dominant suppression reason for MISSED_WOULD_TP events is the highest-priority investigation target. Also breaks down by vol regime to detect regime-conditional guard behaviour.

**Analysis 3 — Residual variance.** After computing the optimal weight adjustments implied by Analyses 1 and 2, estimates what fraction of outcome variance the current components explain. Identifies components that score high on confident SL events (Failure Mode 1 — formula measuring wrong thing). Clusters remaining unexplained losses by measurable conditions (time of day, vol regime, suppression reason) and surfaces data-driven candidate new components alongside structural candidates.

### `backend/api/backtest_report.py`

A new FastAPI endpoint at `/api/backtest/report` that runs the aggregator on demand and returns a structured JSON report. The Angular dashboard renders this report in a dedicated backtest panel (future Phase 7 work).

---

## 16.4 New Database Table: `backtest_events`

This table is completely isolated from all live trading tables. It follows the same naming convention but uses a dedicated prefix.

```sql
CREATE TABLE backtest_events (
    id                  SERIAL PRIMARY KEY,
    session_id          VARCHAR,        -- identifies the 1-hour backtest window
    mode                VARCHAR,        -- 'MISSED_OPP' | 'SL_AUTOPSY' | 'NEAR_MISS'
    signal_timestamp    TIMESTAMPTZ,    -- candle timestamp of the hypothetical entry
    direction           VARCHAR,        -- 'LONG' | 'SHORT'
    entry_price         FLOAT,
    tp_price            FLOAT,
    sl_price            FLOAT,
    score               FLOAT,          -- normalized 0-100 score at entry moment
    signal_tier         VARCHAR,        -- 'STRONG' | 'SCALP'
    vol_regime          VARCHAR,        -- 'LOW' | 'MEDIUM' | 'HIGH' (ATR ratio bucket)
    time_of_day_session VARCHAR,        -- 'ASIAN' | 'EU' | 'US' (purely from candle time)
    suppression_reason  VARCHAR,        -- 'COOLDOWN' | 'OB_STALENESS' | 'SPREAD_GATE'
                                        -- | 'FEE_VIABILITY' | 'LAYER1_GATE' | NULL (for SL_AUTOPSY)
                                        -- Critical: without this column the aggregator cannot tell
                                        -- you WHICH guard caused each missed opportunity.
                                        -- COOLDOWN = 30s throttle still active
                                        -- OB_STALENESS = OB snapshot was > 500ms old
                                        -- SPREAD_GATE = bid-ask spread was too wide
                                        -- FEE_VIABILITY = TP distance did not clear 2.5x fees
                                        -- LAYER1_GATE = micro trend / vol / spread gate blocked scoring
    outcome             VARCHAR,        -- 'WOULD_TP' | 'WOULD_SL' | 'WOULD_EXPIRE'
                                        -- | 'MISSED_WOULD_TP' | 'MISSED_WOULD_SL'
                                        -- | 'MISSED_WOULD_EXPIRE'
                                        -- | 'NEAR_MISS_WOULD_TP' | 'NEAR_MISS_WOULD_SL'
                                        -- | 'NEAR_MISS_WOULD_EXPIRE'
    component_scores    JSONB,          -- full per-component breakdown at entry moment
    config_snapshot     JSONB,          -- frozen config.py weights used for this replay
    autopsy_variant     VARCHAR,        -- NULL for MISSED_OPP; 'A'|'B'|'C' for SL_AUTOPSY
    created_at          TIMESTAMPTZ DEFAULT now()
);
```

The `component_scores` JSONB field stores the full breakdown:

```json
{
  "ob_imbalance_pts": 22,
  "tick_momentum_pts": 14,
  "micro_sr_pts": 10,
  "body_pressure_pts": 6,
  "body_accel_pts": 8,
  "wick_rejection_pts": 7,
  "volume_confirm_pts": 5,
  "consec_closes_pts": 3,
  "round_numbers_pts": 0,
  "engulfing_bonus_pts": 5,
  "raw_total": 80,
  "normalized_score": 72.7
}
```

The `config_snapshot` JSONB stores a copy of the `config.py` constants that were active at replay time, so future re-runs of the aggregator can account for weight changes between sessions.

---

## 16.5a The Three Forward Simulator Outcomes — In Full Detail

Every flagged missed opportunity is resolved by `forward_simulator.py` into one of three outcomes. These outcomes are not predictions — they are the result of reading real candle data that already happened after the hypothetical entry moment. Understanding what each outcome means, and what it implies, is the entire basis of the improvement loop.

**Plain-language scenario to ground this:** Your live algorithm runs for 1 hour and fires zero signals. You look at the chart and see two or three clean setups that moved well. The backtest engine re-runs the hour, finds those moments (scores were 68, 74, 71 — all above 60), confirms each was suppressed by a guard, and passes each to the forward simulator. The forward simulator reads the real candles that followed each of those three moments and returns one outcome per moment. Here is what each outcome means and what to do with it.

---

### `MISSED_WOULD_TP`

**What happened:** Price moved in the predicted direction after the hypothetical entry, reached the TP level, and did so before either the SL was touched or the time limit expired.

**What this means:** The algorithm correctly identified the setup. The score was valid. The market confirmed it. A safety guard or cooldown prevented the signal from firing — and you left a winning trade on the table.

**This is the outcome that drives action.** The next question is always: what does `suppression_reason` say?

- If `suppression_reason = COOLDOWN` — the 30-second throttle was still running from a signal that fired 20–35 seconds earlier. Two genuinely independent setups appeared within the cooldown window and only one fired. If this pattern is consistent across many sessions, the cooldown duration may be too conservative for the frequency at which valid setups appear in your market.
- If `suppression_reason = OB_STALENESS` — the OB snapshot was between 280–490ms old at that exact moment. The staleness guard rejected it. But the trade would have won, meaning the OB data at 480ms was still directionally accurate enough. This is evidence the 500ms binary threshold is occasionally cutting off valid signals. It does not mean remove the guard — it means consider a continuous OB age penalty (see Section 16.7, Failure Mode 3 candidates) rather than a hard cliff.
- If `suppression_reason = LAYER1_GATE` — the micro trend gate returned None and blocked scoring from running at all. But the move happened anyway. This is evidence the micro trend gate is too strict as a hard binary gate (see Section 16.7, Failure Mode 2).

When `MISSED_WOULD_TP` events are the dominant outcome and they cluster around one specific suppression reason, that reason is the highest-priority investigation target.

---

### `MISSED_WOULD_SL`

**What happened:** Price moved against the predicted direction after the hypothetical entry and hit the SL level before the TP was reached or the time limit expired.

**What this means:** This is the most nuanced outcome and must not be interpreted simply as "the guard saved you." Whether the guard saved you or not depends entirely on `suppression_reason`.

**Case 1 — suppression_reason = OB_STALENESS, outcome = MISSED_WOULD_SL:**
The staleness guard rejected a signal, and the trade would have lost. The guard worked correctly. Stale OB data correlated with a bad directional read. This is evidence the staleness guard is performing its function and the threshold is appropriately placed for this type of loss.

**Case 2 — suppression_reason = COOLDOWN, outcome = MISSED_WOULD_SL:**
The cooldown suppressed the signal, and the trade would have lost. But this tells you nothing about whether the cooldown was effective — the cooldown is not designed to filter bad setups, it is designed to prevent overtrading. The SL hit is independent of why the cooldown was running. Do not draw the conclusion that the cooldown "saved" this trade.

**Case 3 — All three SL_AUTOPSY variants (A, B, C) hit SL:**
The setup itself was genuinely wrong. The market moved against the predicted direction regardless of entry timing. This is a real loss scenario, not a guard or timing issue. The more important question in this case is: which components were scoring high at entry? If wick rejection was 7–8 points on most of these losses, that component is misleading the scorer into taking bad direction calls. This feeds directly into the aggregator's per-component delta analysis.

The primary value of `MISSED_WOULD_SL` events is not in the outcome itself but in the `component_scores` JSONB at the moment of that hypothetical entry. High-scoring components on losing hypothetical trades are the components to investigate for weight reduction.

---

### `MISSED_WOULD_EXPIRE`

**What happened:** Neither TP nor SL was reached within the time limit. The market went sideways, ranged, or moved too slowly to resolve the trade in 180 seconds (SCALP) or 300 seconds (STRONG).

**What this means:** The algorithm fired a scorable signal into a low-momentum window. The score crossed the threshold, the setup looked valid, but the market had no intention of moving fast enough to resolve a scalp trade within the HFT time limit.

**This is the least alarming outcome individually but the most revealing in aggregate.** A high proportion of `MISSED_WOULD_EXPIRE` events across a session means the algorithm is consistently finding setups during low-energy market conditions — moments where conditions technically satisfy the scoring criteria but the market has no follow-through.

**What causes this:** Two things working together. First, the micro-range calculation uses the last 20 ticks to estimate current volatility. In a slow market, those 20 ticks span a very small range, producing a very small TP distance. A tiny TP that the market still cannot reach in 180 seconds means the market is genuinely stagnant. Second, the volatility gate floor (ATR ratio >= 0.5) is calibrated to ensure fee clearance, not to ensure the market moves fast enough for a 3-minute scalp. It is possible to be above the volatility floor but still too slow for HFT.

**What to investigate:** Check the ATR ratio at all `MISSED_WOULD_EXPIRE` moments. If they cluster in the 0.5–0.9 range — just above the floor — it is evidence that `VOL_RATIO_MIN` should be raised from 0.5 to 0.9 or 1.0. The algorithm should only fire when there is enough volatility to resolve a scalp trade, not merely enough to clear fees.

---

### Complete Plain-Language Example

One hour. Zero live signals. Three obvious setups visible on the chart.

The backtest engine re-runs the hour. At 14:23, score was 68 — suppressed by cooldown (a signal fired at 14:22:38). At 14:41, score was 74 — suppressed by OB staleness (snapshot was 483ms old). At 14:55, score was 71 — suppressed by cooldown again.

Forward simulator reads the real candles that followed each:

- 14:23 — price hit TP within 90 seconds. `MISSED_WOULD_TP`. Suppression reason: COOLDOWN. The cooldown cost you a winning trade.
- 14:41 — price hit SL within 55 seconds. `MISSED_WOULD_SL`. Suppression reason: OB_STALENESS. The staleness guard rejected this correctly — stale OB, bad directional read, would have lost.
- 14:55 — price went sideways for 3 minutes. `MISSED_WOULD_EXPIRE`. Suppression reason: COOLDOWN. The market had no energy to resolve this trade either way.

After 50 sessions of this data: if MISSED_WOULD_TP with suppression_reason=COOLDOWN consistently makes up 40%+ of all missed events, the cooldown duration is your investigation target. If MISSED_WOULD_SL with suppression_reason=OB_STALENESS consistently makes up 50%+ of staleness-suppressed events, the staleness guard is working and should stay. These are the conclusions that only emerge from large data — not from one hour.

---

## 16.5b The Aggregator Report — How to Read It

The report is structured into four sections, sorted by actionability. This is the document you read when deciding whether to change `config.py`.

### Section A — Strong Signals (Action Recommended)

These are components where the delta is large, consistent across at least two volatility regimes, and backed by n >= 50 events per regime. The report states the exact proposed change.

```
STRONG SIGNAL — ACTION RECOMMENDED
────────────────────────────────────────────────────────────────────
[1] wick_rejection weight: 8 pts → proposed 4 pts
    Reason:  avg 7.1 pts on WOULD_SL trades vs 2.6 pts on WOULD_TP trades
    Delta:   -4.5 (component scores consistently HIGH on losing trades)
    Regimes: LOW vol delta=-4.1 (n=41) | MED vol delta=-4.8 (n=52) | HIGH vol delta=-4.2 (n=38)
    Confidence: HIGH — consistent across all three volatility regimes

[2] ob_imbalance weight: 25 pts → proposed 28 pts
    Reason:  avg 21.4 pts on WOULD_TP trades vs 18.2 pts on WOULD_SL trades
    Delta:   +3.2 (component scores consistently HIGH on winning trades)
    Regimes: LOW vol delta=+2.1 (n=41) | MED vol delta=+4.1 (n=52) | HIGH vol delta=+3.4 (n=38)
    Confidence: HIGH — consistent across all three volatility regimes
```

### Section B — Weak Signals (Monitor, Do Not Act Yet)

These are components where the delta exists but either the sample size is insufficient or the delta reverses in one of the three volatility regimes. Acting on these would be premature.

```
WEAK SIGNAL — MONITOR, DO NOT ACT YET
────────────────────────────────────────────────────────────────────
[3] tick_momentum weight: 20 pts — no change proposed
    Delta:   +2.7 overall — but delta collapses to +0.3 in HIGH volatility regime
    Regimes: LOW vol delta=+3.8 (n=41) | MED vol delta=+3.9 (n=52) | HIGH vol delta=+0.3 (n=38)
    Note:    In HIGH vol, tick momentum is not predictive. Consider regime-conditional
             weighting in a future version rather than changing the global weight.
    Confidence: LOW — regime inconsistency disqualifies global weight change
```

### Section S — Suppression Reason Analysis

This section cross-tabulates `suppression_reason × outcome` for all MISSED_OPP events. It answers the most important operational question: **which guard is costing you the most profitable trades?**

```
SUPPRESSION ANALYSIS — WHICH GUARD COSTS THE MOST TRADES?
────────────────────────────────────────────────────────────────────
Guard          | Total | Would TP | Would SL | TP Rate | % of all Missed TPs | Action
COOLDOWN       |   87  |    38    |    31    |  43.7%  |       61.3%         | HIGH PRIORITY — costs 61% of missed TPs
LAYER1_GATE    |   42  |    12    |    19    |  28.6%  |       19.4%         | Guard working — blocks more losers
OB_STALENESS   |   28  |     8    |    14    |  28.6%  |       12.9%         | Guard working correctly
SPREAD_GATE    |   11  |     3    |     5    |  27.3%  |        4.8%         | Neutral — low volume
FEE_VIABILITY  |    4  |     1    |     2    |  25.0%  |        1.6%         | Neutral

Regime × Reason Breakdown:
COOLDOWN in HIGH vol: TP rate 52% (n=31) — cooldown is especially costly in fast markets
COOLDOWN in LOW vol:  TP rate 33% (n=29) — less costly in slow markets
→ Consider regime-conditional cooldown reduction in HIGH vol sessions.
```

**How to read this:** If COOLDOWN accounts for > 40% of all missed TPs, the 30-second duration is your investigation target. If LAYER1_GATE's SL count exceeds its TP count, the gate is correctly filtering — leave it. The regime breakdown reveals whether a guard's cost is universal or condition-specific.

### Section C — Threshold Analysis

This section evaluates whether the 60 and 75 score thresholds are correctly placed. It groups all backtest events by score bucket (60–63, 63–66, 66–70, 70–75, 75+) and shows the TP rate at each bucket.

```
THRESHOLD ANALYSIS
────────────────────────────────────────────────────────────────────
Score bucket  | TP rate | n    | Action
60 – 63       | 38%     | 47   | Below fee-adjusted breakeven — consider raising SCALP_THRESHOLD to 63
63 – 66       | 52%     | 61   | Marginal — monitor
66 – 70       | 58%     | 74   | Acceptable
70 – 75       | 64%     | 58   | Good
75+           | 71%     | 43   | Strong — STRONG tier threshold correctly placed

Note: With a 2:1 RR ratio, breakeven TP rate = 33.3%. Trades in the 60–63 bucket
are technically profitable in isolation, but their margin above breakeven is thin
enough that fee variance and spread variance can erase it. Raising the threshold
to 63 would discard 47 marginal trades per session and retain the higher-quality pool.
```

### Section D — Unexplained Residual (Candidate New Components)

This is the most important section for long-term algorithm development. After applying the optimal weights implied by Section A, the aggregator calculates what fraction of outcome variance remains unexplained. If this residual clusters around measurable conditions, those conditions are surfaced as candidate new components.

```
UNEXPLAINED RESIDUAL ANALYSIS
────────────────────────────────────────────────────────────────────
After optimal weighting, the model explains 67% of outcome variance.
Remaining 33% is uncorrelated with any current component score.

Clustering analysis on confidently-scored trades (score >= 70) that hit SL:

→ 71% of unexplained losses occurred when OB snapshot age was 280–490ms
  (within the 500ms staleness threshold but approaching its ceiling)
  → Candidate: Add OB snapshot age as a continuous negative score component
    rather than a binary gate. Fresh OB (< 150ms) = no penalty. Aging OB
    (280–490ms) = -3 to -8 pts proportional to age.

→ 58% of unexplained losses occurred within 8 seconds of a new candle open
  (first-tick noise window — the candle body has not yet formed meaningfully)
  → Candidate: Add an 8-second candle-open blackout to Layer 1 gates.
    Reject scoring in the first 8 seconds of any new 1m candle, regardless
    of other component scores. Body Pressure and Body Acceleration are
    unreliable in this window.

→ 44% of unexplained losses occurred when tick arrival rate was decelerating
  despite a positive tick momentum score
  (momentum score measures magnitude, not cadence — they are different signals)
  → Candidate: Add tick cadence deceleration as a standalone negative component.
    If the number of ticks per second is falling while tick momentum is positive,
    the move is losing energy. Score: 0 pts if cadence is stable or accelerating,
    -5 pts if cadence is visibly decelerating in the last 10 ticks.

These are investigative suggestions, not confirmed components. Each candidate
must be validated on at least 2 separate historical sessions before being
added to the scoring engine.
```

### Section E — Near-Miss Analysis

This section analyses NEAR_MISS events (score 45–59 that passed Layer 1 gates but fell below SCALP_THRESHOLD). It answers: "Why did visually obvious setups fail to reach 60?"

```
NEAR-MISS ANALYSIS (Score 45–59, Layer 1 passed)
────────────────────────────────────────────────────────────────────
Total near-misses: 14 | Would TP: 9 (64.3%) | Would SL: 3 | Expire: 2

COMPONENTS THAT SCORED 0 ON NEAR-MISS WOULD-TP EVENTS:
Component          | Scored 0 on | % of near-miss TPs | Max possible pts
OB Imbalance       |    7 of 9   |       77.8%        |      25
Tick Momentum      |    5 of 9   |       55.6%        |      20
Round Number       |    4 of 9   |       44.4%        |       5

GAP ANALYSIS — What If Those Components Had Fired?
Score 48.3 + OB avg on winners (18 pts) + Tick avg on winners (14 pts) = 80.3 → STRONG tier
→ 7 of 9 near-miss WOULD_TP events would have scored ≥ 66 with normal OB + Tick values.

INTERPRETATION:
The OB Imbalance formula measures instantaneous book balance (a single snapshot).
On 78% of profitable near-misses, the book happened to be balanced at that 2-second
tick — but aggregate volume on the candle was strongly directional.
→ This is Failure Mode 1 — the formula is measuring the wrong thing.
   Consider averaging OB over a wider time window or using trade flow instead of
   resting limit order balance.
```

**How to read this:** If one component consistently scores 0 on near-miss WOULD_TP events, it has a systematic blind spot. The gap analysis shows the impact: "if this component had worked, the score would have been X." Over multiple sessions, this identifies which component formula needs investigation first.

---

## 16.6 How to Act on the Report — Exact Workflow

### Step 1 — Read Section A only on first pass

Do not read Sections B, C, D until Section A changes have been implemented and validated. Changing multiple things at once means you cannot isolate the effect of any single change.

### Step 2 — Make exactly one change to `config.py`

If Section A has two strong signals, pick the one with the largest delta and highest confidence. Change only that weight. Leave everything else untouched.

```python
# Example: acting on wick_rejection strong signal
# Before
WICK_REJECTION_WEIGHT = 8

# After
WICK_REJECTION_WEIGHT = 4   # Reduced per backtest report — session batch 2024-xx-xx
                              # Delta was -4.5 across all vol regimes, n=131
```

### Step 3 — Run for 2–3 sessions with the new weight

Do not re-run the aggregator after one session. You need at least 100 new backtest events before the delta shift is meaningful. Two to three sessions (roughly 200–300 events) gives you a clean read.

### Step 4 — Re-run the aggregator and compare

If the change was correct, `wick_rejection`'s delta should shrink toward zero or flip to a small positive. If it does not shrink — if the delta remains large and negative even at weight 4 — the problem is not the weight. The formula itself is wrong (see Section 16.7, Failure Mode 1).

### Step 5 — Validate threshold changes separately

Threshold changes (Section C) are handled as a separate experiment from weight changes. Never change a threshold and a weight in the same session. Thresholds affect signal volume (how many trades fire) while weights affect signal quality (which trades fire). Conflating them makes it impossible to know which change drove an outcome.

### Step 6 — Only after weights and thresholds are stable, investigate residuals

Section D candidates require their own validation cycle. A candidate new component is:

1. Implemented as an isolated function that returns a score but does NOT feed into the live scorer yet.
2. Run in shadow mode — it scores every backtest event but its score is only written to `backtest_events.component_scores` under a `candidate_` prefix.
3. After 2–3 sessions of shadow data, the aggregator evaluates the candidate's delta as if it were a real component.
4. Only if the candidate shows a strong positive delta in shadow mode does it get promoted to the live scorer.

---

## 16.7 The Three Failure Modes of a Scoring Component

Weight tuning alone can improve what you already have. But there are three distinct ways a component can fail, and only one of them is fixed by adjusting weights.

### Failure Mode 1 — The Formula Is Measuring the Wrong Thing

**Symptom:** After reducing the component's weight to near-zero across multiple sessions, the delta signal persists. The component continues to correlate with SL outcomes even when it contributes almost no points to the final score.

**Meaning:** The issue is not how much the component influences the score — it is what the component is measuring. The formula itself is wrong for the HFT timeframe.

**Example:** Wick Rejection currently measures the raw wick ratio of the last 3 candles. In a 1-minute HFT context, a wick on a candle might simply be a single large market order absorbed by limit orders at that level — not a genuine price rejection. The wick appeared and closed within seconds. Raw wick ratio cannot distinguish between a real rejection and a single absorbed order.

**Fix:** Rewrite the formula. Instead of raw wick ratio, condition it on volume: a wick is only counted as rejection if the candle's total volume was above the 20-candle average. A wick formed on low volume is meaningless noise. A wick formed on high volume is a real absorption event.

```python
# Before (measuring the wrong thing)
wick_ratio = lower_wick / candle_range

# After (conditioning on volume)
if candle_volume > avg_volume_20:
    wick_ratio = lower_wick / candle_range   # real rejection
else:
    wick_ratio = 0.0                          # noise — ignore
```

### Failure Mode 2 — A Layer 1 Gate Is Too Strict

**Symptom:** Mode 1 (missed opportunity scan) consistently shows high-quality missed setups clustering around moments when Layer 1 returned `None` — particularly moments when OB imbalance was very strong (>= 0.7) but the Micro Trend gate was not satisfied.

**Meaning:** The Micro Trend gate is blocking valid entries where other signals are strong enough to compensate. As a hard binary gate, it rejects the entire scoring process without considering the strength of other signals.

**Fix:** Convert the Micro Trend gate from a hard binary gate to a scoring component worth 15 points. This allows an exceptionally strong OB imbalance or tick momentum to compensate for a weak micro trend. The two gates that should remain hard binary and unconditional are the Volatility Gate (trading in a flash spike is always wrong) and the Spread Gate (an abnormal spread always means abnormal risk). Trend direction is a probabilistic signal, not a safety disqualifier.

```python
# Before — hard gate, blocks scoring entirely
direction = self._get_micro_trend()
if direction is None:
    return None   # no trade

# After — soft score, contributes to total
micro_trend_pts = 0
direction = self._get_micro_trend()
if direction == intended_direction:
    micro_trend_pts = 15   # strong trend alignment
elif direction is None:
    micro_trend_pts = 5    # sideways — weak but not blocking
else:
    micro_trend_pts = 0    # counter-trend — zero contribution
```

Note: If Micro Trend becomes a score component, the raw total increases from 110 to 125 and the normalization denominator must be updated.

### Failure Mode 3 — A Component That Does Not Exist Yet

**Symptom:** After tuning all weights to their statistically optimal values, the model's explained variance plateaus below what the mathematics of the RR ratio predicts it should be. Section D of the report shows unexplained losses clustering around a measurable condition.

**Meaning:** The current 9 components do not capture all the information in the market data that is relevant to trade outcomes. There is a signal in the data that no current component is measuring.

**Candidates based on residual analysis (see Section D):**

**OB snapshot age as a continuous score (not a binary gate):** The current staleness guard is binary — OB data older than 500ms is rejected, fresher data is fully accepted. But data that is 480ms old is nearly as stale as data that is 510ms old. A continuous penalty — proportional to OB age — would capture the degradation curve rather than treating freshness as a cliff edge.

**8-second candle-open blackout in Layer 1:** The first 8 seconds of a new 1-minute candle contain almost no useful information about the candle's direction. Body Pressure and Body Acceleration both depend on the candle body having formed, and 8 seconds in, the body is often just a spread-wide stub. Adding a hard gate that rejects scoring in the first 8 seconds of any candle would remove a significant source of false positives.

**Tick cadence deceleration:** The current Tick Momentum component measures magnitude — whether later ticks are larger than earlier ticks. It does not measure frequency — whether ticks are arriving faster or slower as time passes. A move that shows positive tick magnitude but decelerating tick frequency is losing energy. The price is still moving in the right direction, but fewer participants are driving it. This is a warning sign that does not currently register in the scorer.

**Candle close position within range:** A candle closing in the top 5% of its range is a stronger bullish signal than a candle closing at 50% of its range, even if both are bullish closes. The Body Pressure component uses body/range ratio but does not weight the close position within the full range. Adding a close-position multiplier would add discrimination between weak and strong closes.

---

## 16.8 What Stays Constant — Things the Backtest Cannot Change

The following are not tunable by the backtest system under any circumstances. They are safety rules, not algorithm parameters.

- The 30-second signal cooldown. This is a safety guard against overtrading, not a signal quality parameter. Reducing it is a risk management decision, not an algorithmic one.
- The fee viability guard. TP must always clear 2.5x round-trip fees. The backtest does not evaluate trades below this threshold.
- The OB staleness hard rejection at 500ms. The continuous scoring component (Section D candidate) is additive — it penalizes aging OB data in scoring. The hard rejection at 500ms remains.
- The 2:1 reward-to-risk ratio on all TP/SL multipliers. The backtest does not experiment with different RR ratios. This ratio is a position sizing assumption built into the risk management framework.
- The time limits (180s SCALP, 300s STRONG). These are risk controls. Adjusting them requires a separate, deliberate risk management review — not an output of algorithmic optimisation.

---

## 16.9 New Project Structure Additions

```
backend/
├── brain/
│   ├── scoring_detail.py      # ScoringDetail dataclass — every eval returns this, never None
│   ├── pandas_brain.py        # evaluate(state, replay_mode=False) — replay_mode skips safety
│   └── interface.py           # BrainInterface protocol returns ScoringDetail
├── services/
│   ├── backtest_engine.py     # Hourly orchestrator — Modes 1, 2, 3 + diagnostics
│   ├── forward_simulator.py   # Deterministic candle-walk TP/SL resolver
│   ├── aggregator.py          # Statistical analysis — Sections A, B, S, C, D, E
│   └── opportunity_analyzer.py # Real-time annotation — 60s loop, enriches ScoringSnapshots
├── api/
│   ├── backtest.py            # /api/snapshots, /api/missed-opportunities, /api/snapshot-summary
│   └── backtest_report.py     # /api/backtest/report, /api/backtest/events, /api/backtest/sessions
├── models.py                  # ScoringSnapshot + BacktestEvent tables
```

```sql
-- Tables (auto-created by SQLAlchemy create_all, new columns via ALTER TABLE migrations)
scoring_snapshots              -- every 2s evaluation (pass AND reject), ~1800 rows/hour
backtest_events                -- hourly replay outcomes (Modes 1-3), never mixed with live tables
```

```
config.py additions:
  BACKTEST_TRIGGER_INTERVAL_H = 1       # Run backtest engine every N hours
  BACKTEST_MIN_EVENTS_PER_REGIME = 50   # Minimum events before aggregator draws conclusions
  BACKTEST_NEAR_MISS_LOWER = 45.0       # Min score to classify as near-miss (Mode 3)
  BACKTEST_VOL_LOW_MAX = 0.8            # ATR ratio ceiling for LOW vol regime
  BACKTEST_VOL_HIGH_MIN = 2.0           # ATR ratio floor for HIGH vol regime
  BACKTEST_CANDLE_OPEN_BLACKOUT_S = 8   # Candidate gate — seconds after candle open to suppress scoring
  BACKTEST_OB_AGE_PENALTY_START_MS = 150  # OB snapshot age above which penalty begins (candidate)
  BACKTEST_OB_AGE_PENALTY_MAX_MS = 490    # OB snapshot age at which penalty is maximum (candidate)
```

---

## 16.10 Session-by-Session Improvement Roadmap

This is the practical sequence for using the backtest system to improve the algorithm over real sessions.

| Sessions | Focus | Expected Outcome |
|---|---|---|
| 1 – 3 | Accumulate baseline backtest events. Do not act on any report yet. | Establish baseline component deltas across vol regimes. Minimum 150 events. |
| 4 – 6 | Act on first strong signal from Section A (largest delta, highest confidence). One weight change only. | Validate that the changed component's delta shrinks toward zero in the new sessions. |
| 7 – 9 | If the first change validated, act on second strong signal. Also review Section C threshold analysis. | Progressive narrowing of the score-outcome gap. May raise SCALP_THRESHOLD by 2–3 pts. |
| 10 – 12 | Review Section B — weak signals may have become strong signals by now. Investigate regime-conditional patterns. | Some components may prove to need regime-conditional weights rather than a single global weight. |
| 13 – 15 | Begin shadow-mode testing of candidate new components from Section D. Do not add them to live scorer yet. | Shadow data accumulates for 2–3 sessions. Candidate components evaluated against real outcomes. |
| 16+ | Promote validated shadow components to live scorer. Re-baseline all weights with the expanded component set. | Algorithm now captures signals it was previously blind to. Full re-calibration cycle begins. |

No component is ever added or changed because a single trade looked like it needed it. Every change requires statistical evidence accumulated across multiple sessions, validated against the cross-regime consistency check, and confirmed by a human review of the aggregator report.

The algorithm improves continuously, one evidence-backed decision at a time.
