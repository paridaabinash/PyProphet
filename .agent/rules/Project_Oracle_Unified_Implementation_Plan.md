# 🔮 Project Oracle — Unified Implementation Plan
### Claude AI × Binance × Multi-Mode Trading Engine
**Version 2.0 · March 2026 · Confidential — Personal Use Only**

---

| Stat | Value |
|---|---|
| 🧠 Brain Modes | 3 — Claude AI / Pandas/TA / Random (dev) |
| 🏦 Exchange Modes | 2 — Binance Testnet / Live |
| 💰 Est. Monthly Cost | ~$10–15 (Claude API + VPS hosting) |
| 🛠️ Backend | Python 3.12 + FastAPI |
| 🖥️ Frontend | Angular 19 + TradingView lightweight-charts |
| 🗄️ Database | PostgreSQL + TimescaleDB extension |

---

## Table of Contents

1. [System Overview & Vision](#1-system-overview--vision)
2. [Technology Stack](#2-technology-stack)
3. [Full System Architecture](#3-full-system-architecture)
4. [Brain Modes — Detailed Specification](#4-brain-modes--detailed-specification)
5. [Exchange Modes](#5-exchange-modes)
6. [Database Schema — Full Multi-Mode Design](#6-database-schema--full-multi-mode-design)
7. [Backend Engine — FastAPI Design](#7-backend-engine--fastapi-design)
8. [Frontend — Angular 19 Dashboard](#8-frontend--angular-19-dashboard)
9. [Trade Lifecycle & Active Monitoring](#9-trade-lifecycle--active-monitoring)
10. [Data Pipeline & WebSocket Architecture](#10-data-pipeline--websocket-architecture)
11. [Infrastructure & Docker Setup](#11-infrastructure--docker-setup)
12. [Phase-by-Phase Implementation Plan](#12-phase-by-phase-implementation-plan)
13. [Full Cost Summary](#13-full-cost-summary)
14. [Risk Management](#14-risk-management)
15. [Launch Checklists](#15-launch-checklists)

---

## 1. System Overview & Vision

Project Oracle is a modular, multi-mode algorithmic trading platform that unifies three distinct intelligence engines — **Claude AI**, **Pandas/TA algorithm**, and a **Random signal generator** — with two exchange environments — **Binance Testnet** and **Live** — under a single Angular 19 dashboard.

Every combination of brain mode and exchange mode is independently tracked in PostgreSQL, enabling direct side-by-side performance comparison, backtesting, and forensic analysis.

### 1.1 The Mode Matrix — Core Concept

The entire system is governed by two independent toggle switches: **BRAIN MODE** and **EXCHANGE MODE**. Any combination is valid and all produce independently queryable data.

| | 🧪 Exchange: Testnet (Fake Money) | 💰 Exchange: Live (Real Money) |
|---|---|---|
| **🤖 Brain: Claude AI** | **Mode A** — Claude + Testnet · Primary validation mode | **Mode B** — Claude + Live · Production AI trading |
| **📊 Brain: Pandas/TA** | **Mode C** — Pandas + Testnet · Algorithm paper test | **Mode D** — Pandas + Live · Algorithm live trading |
| **🎲 Brain: Random (Dev)** | **Mode E** — Random + Testnet · Dev/UI testing only | 🚫 **BLOCKED** — Never allowed on live |

> **🔑 Key Design Principle:** Each mode combination writes to its own isolated PostgreSQL table namespace. This guarantees that Claude signals, Pandas signals, and Random signals never contaminate each other's analytics. The Angular dashboard can load any mode's data independently or overlay them for direct comparison. Random mode is a developer feature only — it is hard-blocked from the Live exchange in the UI, the backend validation layer, and at the database constraint level.

---

## 2. Technology Stack

| Layer | Technology | Purpose | Cost |
|---|---|---|---|
| Backend Engine | Python 3.12 + FastAPI | Async API, WebSocket broadcaster, mode orchestration | Free |
| Brain: Pandas | pandas + pandas_ta | Technical indicator engine (EMA, RSI, MACD, ADX, ATR) | Free |
| Brain: Claude AI | Anthropic API (Haiku 4.5) | LLM-based signal generation & contextual analysis | ~$8–10/month |
| Brain: Random | Python random module | Dev-only signal generator for UI/DB testing | Free |
| Data Pipeline | Binance WebSocket + REST | Live kline stream + order execution | Free |
| Message Broker | Redis (Pub/Sub) | Decouples ingestion from heavy calculation | Free |
| Frontend | Angular 19 | 3-panel real-time dashboard with mode toggle controls | Free |
| Charts | TradingView lightweight-charts | Zero-latency candlestick, volume, signal overlays | Free |
| Database | PostgreSQL + TimescaleDB | Time-series optimised, separated per-mode tables | Free |
| DB Admin | PGAdmin | Web GUI for database management | Free |
| Containerisation | Docker + Docker Compose | Reproducible environment across dev and prod | Free |
| Reverse Proxy | Nginx | WebSocket upgrade, load balancing, SSL termination | Free |
| NLP Sentiment | VADER (nltk) | Crypto news sentiment scoring (−1 to +1) | Free |
| Pattern Detection | SciPy + TA-Lib | Geometric peak/trough & candlestick pattern matching | Free |
| Hosting (VPS) | Any Linux VPS | 24/7 bot operation | $4–6/month |

---

## 3. Full System Architecture

### 3.1 Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                     PROJECT ORACLE — FULL ARCHITECTURE                      │
└─────────────────────────────────────────────────────────────────────────────┘

  EXCHANGE LAYER              BACKEND ENGINE                FRONTEND (Angular 19)
  ──────────────              ──────────────────            ──────────────────────

  Binance WebSocket ───────► Redis Pub/Sub ──────► FastAPI Orchestrator
  (kline_1m stream)           (price channel)        │
                                                      ├── BRAIN ROUTER ◄── Mode Toggle
  Binance REST API ◄────────────────────────────────  │      │
  (order execution)                                   │      ├── [Claude AI Brain]
                                                      │      │    Anthropic API
  Binance Testnet ◄─────────────────────────────────  │      ├── [Pandas/TA Brain]
  (fake money env)                                    │      │    pandas + pandas_ta
                                                      │      └── [Random Brain]  DEV
                                                      │
                                                      ├── DB WRITER ──► PostgreSQL
                                                      │    (mode-namespaced tables)
                                                      │
                                                      ├── /ws/dashboard ──► app-chart
                                                      │    (signal packets)   app-chat
                                                      │
                                                      └── /ws/logs ──────► app-logs
                                                           (log daemon)    (terminal)

  Angular UI hooks DIRECTLY into Binance WebSocket for zero-latency chart paint
  (bypasses Python backend for chart ticks — backend only receives closed candles)
```

### 3.2 Brain Router — Shared Interface Contract

All three brain modules implement an identical interface. This means the Brain Router, DB Writer, and Angular UI never need to know which brain is active — the output shape is always the same.

```python
# brain/interface.py — All brains must implement this contract
from abc import ABC, abstractmethod
from dataclasses import dataclass

@dataclass
class SignalResult:
    action:        str    # 'BUY' | 'SELL' | 'HOLD'
    score:         float  # 0.0 – 100.0  (probability %)
    entry:         float
    stop_loss:     float
    take_profit:   float
    reason:        str    # max 120 characters
    brain_mode:    str    # 'claude' | 'pandas' | 'random'
    exchange_mode: str    # 'testnet' | 'live'

class BrainBase(ABC):
    @abstractmethod
    async def evaluate(self, candles: list, indicators: dict) -> SignalResult: ...
```

---

## 4. Brain Modes — Detailed Specification

### 4.1 Brain Mode: Pandas/TA Algorithm 📊

Your core proprietary algorithm. Runs deterministically on every closed candle and produces a 0–100% probability score using a 2-layer gatekeeping + scoring system.

#### Layer 1: Gatekeepers (Hard Filters)

| Filter | Indicator | Condition | Effect if Failed |
|---|---|---|---|
| Macro Regime | 1H 200 EMA | Price above = LONG regime, below = SHORT | Direction flipped, not killed |
| Chop Filter | ADX (1m/5m) | ADX < 20 = sideways market | Engine sleeps, no signal emitted |

#### Layer 2: Scoring Engine (100 Points Total)

| Component | Weight | Indicator / Method | Scoring Logic |
|---|---|---|---|
| Trend Alignment | 25 pts | 200 EMA | Price above EMA in LONG → full 25 pts |
| Support / Resistance | 20 pts | K-Means Clustering | Price at cluster node → full 20 pts |
| Momentum & Reversal | 20 pts | RSI | RSI < 35 (LONG) or > 65 (SHORT) → 20 pts |
| Market Sentiment | 15 pts | VADER NLP on news | Bullish score for LONG → scaled 0–15 |
| Chart Patterns | 10 pts | SciPy + TA-Lib | Pattern match % × 10 pts |
| Psychological Round Numbers | 10 pts | Modulo math | Price within 0.5% of round # → 10 pts |
| **Signal Threshold** | — | Total Score | **Signal emitted only if score ≥ 70 pts** |

#### ATR-Based Dynamic Targets

```python
atr   = df['ATR'].iloc[-1]
entry = df['close'].iloc[-1]

stop_loss   = entry - (1.5 * atr)   # For LONG
take_profit = entry + (3.0 * atr)   # For LONG  →  2:1 reward/risk
```

---

### 4.2 Brain Mode: Claude AI 🤖

Claude replaces the Pandas scoring engine as the decision layer. The same pre-processed indicators (EMA, RSI, MACD, ADX, ATR) and candle history are packaged into a structured prompt. Claude returns a JSON object matching the same `SignalResult` interface, so the rest of the pipeline is completely unchanged.

#### Claude Prompt Design

```
SYSTEM PROMPT  (cached — 90% cost reduction on repeat calls)
──────────────────────────────────────────────────────────────
You are Project Oracle's trading analysis engine for {SYMBOL}.
Your task: analyse the provided market data and return ONLY a valid JSON object.
Rules:
  - Signal threshold: only output BUY or SELL if confidence >= 0.70
  - Otherwise output HOLD
  - score must be 0.0 to 100.0 (maps directly to percentage)
  - stop_loss and take_profit must be absolute price values, not percentages
  - reason must be under 120 characters

USER PROMPT  (per candle — variable cost)
──────────────────────────────────────────
Pair: BTCUSDT | Regime: LONG | ADX: 28.4 (trending)
Last 20 candles (OHLCV): [...]
Current Indicators:
  200 EMA: 67,420  |  RSI(14): 38.2  |  MACD: +12.4
  ATR(14): 340     |  VWAP: 67,890   |  Volume: 142 BTC
K-Means Support Nodes: [66,200, 67,100, 68,400]
VADER Sentiment Score: +0.42 (mildly bullish)

Respond ONLY with JSON:
{"action": "BUY|SELL|HOLD", "score": 0.0-100.0,
 "entry": 0.0, "stop_loss": 0.0, "take_profit": 0.0, "reason": "..."}
```

#### Model Comparison

| Model | $/MTok In | $/MTok Out | Cost/Day (1m) | Cost/Month | Recommended For |
|---|---|---|---|---|---|
| **Haiku 4.5** ✅ | $1.00 | $5.00 | ~$0.29 | ~$8.70 | **Production bot** |
| Sonnet 4.6 | $3.00 | $15.00 | ~$0.86 | ~$26 | Deeper analysis / research |
| Opus 4.6 | $15.00 | $75.00 | ~$4.30 | ~$129 | Not recommended for bots |

> **💡 Prompt Caching — 90% Cost Reduction:** The system prompt never changes between calls. Anthropic's prompt caching charges cache hits at 0.1× the base price. On Haiku 4.5 this reduces the system prompt cost from $1.00/MTok to $0.10/MTok, dropping the effective monthly cost to ~$2–3/month for the cached portion. Implement by passing the system prompt as a `{type: 'text', cache_control: {type: 'ephemeral'}}` block.

---

### 4.3 Brain Mode: Random Signal Generator (Developer Only) 🎲

The Random brain exists purely to let developers test the database schema, Angular chart rendering, signal cards, backtesting queries, and analytics dashboards before any real algorithm is connected.

```python
# brain/random_brain.py
import random
from .interface import BrainBase, SignalResult

class RandomBrain(BrainBase):
    async def evaluate(self, candles, indicators) -> SignalResult:
        entry  = candles[-1]['close']
        atr    = indicators.get('atr', entry * 0.005)
        action = random.choices(['BUY','SELL','HOLD'], weights=[35, 35, 30])[0]
        score  = round(random.uniform(55, 95), 1) if action != 'HOLD' else round(random.uniform(20, 60), 1)
        return SignalResult(
            action=action, score=score, entry=entry,
            stop_loss=entry - 1.5*atr, take_profit=entry + 3*atr,
            reason='[RANDOM DEV SIGNAL — NOT A REAL TRADE]',
            brain_mode='random', exchange_mode='testnet'
        )
```

> **🚨 Random Mode Safety Locks — 3 Independent Guards:**
> - **Backend guard:** If `EXCHANGE_MODE == 'live'` AND `BRAIN_MODE == 'random'`, FastAPI raises a 403 and refuses to process
> - **Frontend guard:** Angular hard-disables the "Random" option when Exchange Mode is set to Live
> - **Database guard:** DB writer rejects any row where `brain_mode='random'` AND `exchange_mode='live'`

---

## 5. Exchange Modes

### 5.1 Testnet vs Live Configuration

| Config Item | Testnet Value | Live Value |
|---|---|---|
| REST Base URL | `https://testnet.binance.vision` | `https://api.binance.com` |
| WebSocket Base URL | `wss://testnet.binance.vision/ws/` | `wss://stream.binance.com:9443/ws/` |
| API Key Source | testnet.binance.vision (GitHub login) | binance.com → API Management |
| Funds | Fake USDT / BTC (reset periodically) | Real money |
| Trade Fee | Simulated 0.1% | Real 0.1% (0.075% with BNB) |
| Data saved to | Tables prefixed: `testnet_*` | Tables prefixed: `live_*` |

### 5.2 Environment Variable Switching

```ini
# .env — single file controls entire system behaviour

# ── Exchange Mode ──────────────────────────────────────
EXCHANGE_MODE=testnet           # 'testnet' | 'live'

# ── Brain Mode ─────────────────────────────────────────
BRAIN_MODE=claude               # 'claude' | 'pandas' | 'random'

# ── Binance Keys (Testnet) ─────────────────────────────
BINANCE_TESTNET_API_KEY=xxxxx
BINANCE_TESTNET_SECRET=xxxxx

# ── Binance Keys (Live) ────────────────────────────────
BINANCE_LIVE_API_KEY=xxxxx
BINANCE_LIVE_SECRET=xxxxx

# ── Claude ─────────────────────────────────────────────
ANTHROPIC_API_KEY=sk-ant-xxxxx

# ── Database ───────────────────────────────────────────
DATABASE_URL=postgresql://user:pass@pyprophet-db-1:5432/oracle

# ── Trading Config ─────────────────────────────────────
SYMBOL=BTCUSDT
TRADE_AMOUNT_USDT=50
SIGNAL_THRESHOLD=70
```

---

## 6. Database Schema — Full Multi-Mode Design

Each mode combination writes to its own table namespace. All tables use TimescaleDB's `create_hypertable()` on the timestamp column for 10–100× faster time-series queries.

### 6.1 Table Naming Convention

```sql
-- Naming pattern:  {brain_mode}_{exchange_mode}_{table_type}
-- Brain modes:     claude | pandas | random
-- Exchange modes:  testnet | live
-- Table types:     signals | trades

-- Full matrix of tables:
claude_testnet_signals        claude_testnet_trades
claude_live_signals           claude_live_trades
pandas_testnet_signals        pandas_testnet_trades
pandas_live_signals           pandas_live_trades
random_testnet_signals        random_testnet_trades   -- DEV ONLY, auto-truncated weekly

-- Plus shared reference tables:
mode_sessions                 -- tracks mode switches with timestamps
backtesting_runs              -- stores bulk backtesting job results
```

### 6.2 Signals Table Schema

```sql
CREATE TABLE claude_testnet_signals (   -- repeat for each mode combination
    signal_id          BIGSERIAL PRIMARY KEY,
    timestamp          TIMESTAMPTZ NOT NULL,
    pair               VARCHAR(20) NOT NULL,          -- e.g. 'BTC/USDT'
    direction          VARCHAR(10) NOT NULL,          -- 'LONG' | 'SHORT'
    probability_score  DECIMAL(5,2) NOT NULL,         -- 0.00 – 100.00
    suggested_entry    DECIMAL(18,8) NOT NULL,
    suggested_tp       DECIMAL(18,8) NOT NULL,
    suggested_sl       DECIMAL(18,8) NOT NULL,
    atr_value          DECIMAL(18,8),
    ema_200_value      DECIMAL(18,8),
    rsi_value          DECIMAL(8,4),
    adx_value          DECIMAL(8,4),
    sentiment_score    DECIMAL(5,4),                  -- VADER: -1.0 to +1.0
    brain_mode         VARCHAR(20) NOT NULL,          -- 'claude'|'pandas'|'random'
    exchange_mode      VARCHAR(20) NOT NULL,          -- 'testnet'|'live'
    raw_brain_output   JSONB,                         -- full Claude JSON / pandas dict
    CONSTRAINT chk_no_random_live
        CHECK NOT (brain_mode = 'random' AND exchange_mode = 'live')
);

SELECT create_hypertable('claude_testnet_signals', 'timestamp');
```

### 6.3 Trades Table Schema

```sql
CREATE TABLE claude_testnet_trades (
    trade_id            BIGSERIAL PRIMARY KEY,
    signal_id           BIGINT REFERENCES claude_testnet_signals(signal_id),
    status              VARCHAR(30) NOT NULL,
        -- 'Active' | 'Closed_TP' | 'Closed_SL' | 'Closed_Manual'
        -- 'Closed_Invalidated' | 'Closed_TimeLimit' | 'Closed_PatternBreak'
    invalidation_reason VARCHAR(50),                  -- NULL if not invalidated
    actual_entry        DECIMAL(18,8),
    actual_tp           DECIMAL(18,8),
    actual_sl           DECIMAL(18,8),
    close_price         DECIMAL(18,8),
    amount_usdt         DECIMAL(18,8),
    leverage            SMALLINT DEFAULT 1,
    realized_pnl        DECIMAL(18,8),
    opened_at           TIMESTAMPTZ NOT NULL,
    closed_at           TIMESTAMPTZ,
    duration_minutes    INTEGER,
    execution_slippage  DECIMAL(8,6),    -- (actual_entry - suggested_entry) / suggested_entry
    brain_mode          VARCHAR(20) NOT NULL,
    exchange_mode       VARCHAR(20) NOT NULL
);

SELECT create_hypertable('claude_testnet_trades', 'opened_at');
```

### 6.4 Random Mode — Temporary Table Policy

> **🗑️ Random Mode Data Lifecycle:**
> - `random_testnet_signals` and `random_testnet_trades` are marked as temporary developer tables
> - A PGAdmin scheduled job runs every Monday at 00:00 UTC to auto-truncate both tables
> - In the Angular UI, any chart or report displaying random mode data shows a prominent **"DEV DATA — NOT REAL"** banner
> - Random mode data is excluded from all aggregate comparison charts unless the developer explicitly enables **"Show Random"** in the dashboard settings panel

---

## 7. Backend Engine — FastAPI Design

### 7.1 Project Structure

```
project-oracle/
├── .env
├── docker-compose.yml
├── .devcontainer/devcontainer.json
├── backend/
│   ├── main.py                  # FastAPI app + lifespan manager
│   ├── config.py                # Mode config, env vars, safety locks
│   ├── brain/
│   │   ├── interface.py         # BrainBase ABC + SignalResult dataclass
│   │   ├── router.py            # Brain Router — delegates to correct brain
│   │   ├── claude_brain.py      # Claude AI implementation
│   │   ├── pandas_brain.py      # Pandas/TA implementation
│   │   └── random_brain.py      # Random signal generator (DEV)
│   ├── exchange/
│   │   ├── binance_stream.py    # WebSocket listener (warm-up + live)
│   │   ├── trade_executor.py    # REST API order placement
│   │   └── safety_locks.py      # Mode combination validation
│   ├── indicators/
│   │   ├── calculator.py        # pandas_ta indicator pipeline
│   │   ├── kmeans_sr.py         # K-Means support/resistance
│   │   ├── sentiment.py         # VADER NLP news pipeline
│   │   └── patterns.py          # SciPy + TA-Lib patterns
│   ├── database/
│   │   ├── connection.py        # SQLAlchemy async engine
│   │   ├── schema.py            # Table definitions (all mode combos)
│   │   └── writer.py            # Mode-aware DB writer
│   ├── websockets/
│   │   ├── dashboard_ws.py      # /ws/dashboard broadcaster
│   │   └── logs_ws.py           # /ws/logs terminal streamer
│   └── api/
│       ├── mode_control.py      # PATCH /api/mode — hot-switch brain/exchange
│       ├── signals.py           # GET /api/signals?brain=&exchange=
│       └── analytics.py         # GET /api/analytics/compare
├── frontend/                    # Angular 19 workspace
└── database/
    ├── init.sql                 # Full schema creation + hypertables
    └── migrations/
```

### 7.2 Hot Mode Switching API

Modes can be switched at runtime without restarting the server. The Angular UI sends a PATCH request and the Brain Router picks up the new mode on the next candle close.

```json
// PATCH /api/mode — request body
{
  "brain_mode":    "claude",    // 'claude' | 'pandas' | 'random'
  "exchange_mode": "testnet"    // 'testnet' | 'live'
}

// Success response
{
  "status":           "ok",
  "active_brain":     "claude",
  "active_exchange":  "testnet",
  "table_namespace":  "claude_testnet",
  "safety_check":     "PASSED"
}

// Safety rejection (random + live attempt)
{
  "status":  "error",
  "code":    403,
  "message": "Random brain mode is not permitted on Live exchange."
}
```

---

## 8. Frontend — Angular 19 Dashboard

### 8.1 Component Overview

| Component | Panel | Responsibility |
|---|---|---|
| `app-mode-control` | Top Bar | Brain mode toggle, Exchange mode toggle, active mode badge |
| `app-chart` | Left (main) | TradingView lightweight-charts: candles, volume, signal overlays |
| `app-chat` | Center | Signal cards, trade input form, active trade status, scoring breakdown |
| `app-logs` | Right | Dark terminal — live `/ws/logs` stream, severity colour coding |
| `app-analytics` | Separate page | Multi-mode comparison charts, backtesting results, mode performance |
| `app-comparison` | Separate page | Overlay chart: Claude vs Pandas vs Random on same price chart |

### 8.2 Mode Control Bar — UI Design

```
BRAIN MODE toggle group (radio buttons):
  [ 🤖 Claude AI ]  [ 📊 Pandas/TA ]  [ 🎲 Random (dev) ]

EXCHANGE MODE toggle group (radio buttons):
  [ 🧪 Testnet ]  [ 💰 Live ]

Active mode status badge (updates on selection):
  ● Writing to: claude_testnet_signals   [yellow pulsing dot = testnet]
  ● Writing to: claude_live_signals      [green pulsing dot = live]

Safety lock indicator:
  When Exchange = Live → Random option is greyed out with tooltip:
  "Random mode is disabled on Live exchange for safety."
```

### 8.3 Analytics & Comparison Dashboard

| Chart / Report | Data Source | Purpose |
|---|---|---|
| Win Rate Comparison | All `*_trades` tables | Bar chart: Claude vs Pandas win % side-by-side |
| Signal Frequency | All `*_signals` tables | How often each brain fires actionable signals (≥70%) |
| Score Distribution | `probability_score` column | Histogram of signal confidence per brain mode |
| Execution Slippage | `execution_slippage` col | Average slippage: live vs testnet per brain mode |
| PnL Curve | `*_trades.realized_pnl` | Cumulative profit/loss curve per mode over time |
| Invalidation Breakdown | `invalidation_reason` col | Pie chart: why mid-trades failed per mode |
| Theoretical vs Actual | `signals JOIN trades` | Did suggested TP hit before SL? vs actual user results |
| Claude vs Pandas Overlay | Both signal tables | Same price chart with both brain's signals plotted |
| Testnet vs Live Drift | testnet + live tables | Are live results worse than testnet? Quantify the gap |
| Random Baseline (dev) | `random_testnet_*` | What does a random strategy look like? (benchmark floor) |

---

## 9. Trade Lifecycle & Active Monitoring

### 9.1 Signal-to-Close Flow

```
1.  Binance WebSocket → candle closes (x: true)
     ↓
2.  Redis publishes to 'closed_candle' channel
     ↓
3.  FastAPI subscribes → runs indicator pipeline (pandas_ta)
     ↓
4.  Brain Router → delegates to active brain (Claude / Pandas / Random)
     ↓
5.  SignalResult returned → score checked against threshold (≥70)
     ↓
6.  If actionable: DB Writer saves to {brain}_{exchange}_signals
     ↓
7.  /ws/dashboard broadcasts signal packet to Angular
     ↓
8.  Angular shows signal card with pre-filled Entry / SL / TP
     ↓
9.  User optionally adjusts values → clicks 'Execute Trade'
     ↓
10. Trade locked (1 Active Trade per pair rule enforced)
     ↓
11. Active monitoring loop continues scoring every candle:
    - Time limit check (expected completion window)
    - Spike / volatility detection
    - Pattern break / volume drop penalty
     ↓
12. Trade resolves via one of:
    (a) Price hits TP → Closed_TP
    (b) Price hits SL → Closed_SL
    (c) User clicks Close → Closed_Manual
    (d) Score drops <50% → Closed_Invalidated (auto)
     ↓
13. DB Writer updates {brain}_{exchange}_trades with outcome
```

### 9.2 Mid-Trade Re-Evaluation Events

| Event | Trigger Condition | Action | DB Log |
|---|---|---|---|
| Time Limit | Expected duration elapsed, TP not hit | Re-score; if <70% abort trade | `invalidation_reason = 'Time_Limit_Exceeded'` |
| Price Spike | Counter-trend move >1.5×ATR in 1 bar | Immediate re-score, alert UI | `invalidation_reason = 'Price_Spike'` |
| Pattern Break | Structural pattern no longer holds | Score penalty applied, warn UI | `invalidation_reason = 'Pattern_Break'` |
| Volume Drop | Volume <30% of 20-bar avg & VWAP flip | Score penalty applied, warn UI | `invalidation_reason = 'Volume_Drop'` |
| Auto-Abort | Re-evaluated score drops below 50% | Auto-close trade immediately | `status = 'Closed_Invalidated'` |

---

## 10. Data Pipeline & WebSocket Architecture

### 10.1 Backend Warm-Up Sequence

```python
# On FastAPI lifespan startup:

# 1. Fetch last 300 1m klines via Binance REST /api/v3/klines
#    → Populate initial pandas DataFrame (df)
#    → Ensures 200 EMA is accurate from second one

# 2. Calculate all indicators on full 300-bar history:
df.ta.ema(length=200, append=True)   # EMA 200
df.ta.rsi(length=14, append=True)    # RSI
df.ta.macd(append=True)              # MACD
df.ta.adx(length=14, append=True)    # ADX
df.ta.atr(length=14, append=True)    # ATR
df.ta.vwap(append=True)              # VWAP

# 3. Start Redis connection

# 4. Start Binance WebSocket listener
#    → Incoming ticks published to Redis 'ticks' channel
#    → Closed candles published to Redis 'closed_candle' channel

# 5. FastAPI subscribes to 'closed_candle'
#    → Append new candle to df (use deque maxlen=300 ring buffer)
#    → Recalculate indicators incrementally
#    → Call Brain Router
```

### 10.2 Reconnection & Gap Filling

```python
# binance_stream.py — reconnection logic
async def stream_with_reconnect():
    while True:
        try:
            async with websockets.connect(WS_URL) as ws:
                last_candle_time = df.index[-1]
                async for msg in ws:
                    process_message(json.loads(msg))
        except (ConnectionError, websockets.exceptions.ConnectionClosed):
            logger.warning('WebSocket dropped. Reconnecting...')
            await fill_gap(last_candle_time)  # fetch missed candles via REST
            await asyncio.sleep(2)

async def fill_gap(since: datetime):
    missed = await binance_rest.get_klines(symbol=SYMBOL, since=since)
    for candle in missed:
        df.loc[candle['time']] = candle   # stitch back into DataFrame
    logger.info(f'Gap filled: {len(missed)} candles restored')
```

---

## 11. Infrastructure & Docker Setup

### 11.1 Docker Compose — External Services

```yaml
# docker-compose.yml
version: '3.9'
services:

  pyprophet-db-1:
    image: timescale/timescaledb:latest-pg15
    container_name: pyprophet-db-1
    environment:
      POSTGRES_DB: oracle
      POSTGRES_USER: oracle_user
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./database/init.sql:/docker-entrypoint-initdb.d/init.sql
    networks: [pyprophet_default]
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    container_name: pyprophet-redis
    networks: [pyprophet_default]
    restart: unless-stopped

  pgadmin:
    image: dpage/pgadmin4
    ports: ['5050:80']
    environment:
      PGADMIN_DEFAULT_EMAIL: admin@oracle.local
      PGADMIN_DEFAULT_PASSWORD: ${PGADMIN_PASSWORD}
    networks: [pyprophet_default]

networks:
  pyprophet_default:
    driver: bridge

volumes:
  pgdata:
```

### 11.2 Dev Container

```json
// .devcontainer/devcontainer.json
{
  "name": "Project Oracle Dev",
  "image": "mcr.microsoft.com/devcontainers/python:1-3.12-bullseye",
  "features": {
    "ghcr.io/devcontainers/features/node:1": { "version": "20" }
  },
  "runArgs": ["--network=pyprophet_default"],
  "forwardPorts": [8000, 4200, 5050],
  "postCreateCommand": "pip install -r backend/requirements.txt && cd frontend && npm install",
  "customizations": {
    "vscode": {
      "extensions": ["ms-python.python", "angular.ng-template"]
    }
  }
}
```

### 11.3 Nginx WebSocket Configuration

```nginx
# nginx.conf — required for WebSocket upgrade
location /ws/ {
    proxy_pass         http://fastapi:8000;
    proxy_http_version 1.1;
    proxy_set_header   Upgrade    $http_upgrade;
    proxy_set_header   Connection 'upgrade';
    proxy_set_header   Host       $host;
    proxy_cache_bypass $http_upgrade;
    proxy_read_timeout 86400s;   # Keep WebSocket alive
}
```

---

## 12. Phase-by-Phase Implementation Plan

| Phase | Name | Duration | Primary Goal | Modes Active |
|---|---|---|---|---|
| Phase 1 | Foundation | Week 1–2 | Docker, DB schema, WebSocket warm-up, indicator pipeline | Random + Testnet |
| Phase 2 | Pandas Brain | Week 3–4 | Full scoring engine, signal generation, UI cards | Pandas + Testnet |
| Phase 3 | Claude Brain | Week 5–6 | Claude integration, prompt design, cost validation | Claude + Testnet |
| Phase 4 | Analytics Layer | Week 7–8 | Multi-mode comparison dashboard, backtesting engine | All 3 + Testnet |
| Phase 5 | Live Graduation | Month 3 | First real money trades, conservative sizing | Claude/Pandas + Live |
| Phase 6 | Optimisation | Month 4+ | Prompt refinement, indicator tuning, scaling | Full matrix |

### Phase 1 — Foundation & Infrastructure (Week 1–2)

- **Docker Compose up:** TimescaleDB + Redis + PGAdmin running and healthy
- **Database init:** Run `init.sql` to create all 10 mode-namespaced table pairs
- **Binance connection:** WebSocket stream connects, warm-up 300 candles loads successfully
- **Indicator pipeline:** `pandas_ta` calculates EMA/RSI/MACD/ADX/ATR on warm-up data correctly
- **Random brain activated** to test full pipeline end-to-end (WebSocket → Brain → DB → Angular)
- **Angular scaffold:** 3-panel layout renders, connects to `/ws/dashboard` and `/ws/logs`
- **Goal:** Random signals flowing end-to-end, appearing in Angular charts and DB tables

### Phase 2 — Pandas Brain (Week 3–4)

- Implement K-Means support/resistance clustering on 30-day historical data
- Implement VADER sentiment pipeline (poll CryptoPanic API every 15 minutes)
- Implement SciPy peak/trough pattern detection + TA-Lib candlestick patterns
- Wire all scoring components into the 2-layer gatekeeper + scoring engine
- Run Pandas + Testnet for 2 full weeks, log all signals to `pandas_testnet_signals`
- Validate: signal threshold filtering working (only ≥70 scores broadcast to UI)
- **Goal:** 100+ paper trades with documented PnL in `pandas_testnet_trades`

### Phase 3 — Claude Brain Integration (Week 5–6)

- Set up Anthropic API key, configure prompt caching for system prompt
- Implement `claude_brain.py` with identical `SignalResult` interface as pandas brain
- Run Claude + Testnet **in parallel** alongside Pandas + Testnet (both active simultaneously)
- Monitor: are Claude signals correlated with Pandas? Where do they diverge?
- Validate JSON parsing is robust (add try/except with fallback to HOLD on parse failure)
- Track: Claude API cost per day — ensure within expected $0.29/day budget
- **Goal:** Both brains running, both writing to separate tables, analytics overlay working

### Phase 4 — Analytics Layer (Week 7–8)

- Build the Angular analytics page with multi-mode comparison charts
- Implement CRON-based backtesting engine (runs at 02:00 UTC daily)
- Build: Claude vs Pandas signal overlay on TradingView chart
- Build: win rate, PnL curve, slippage, and invalidation breakdown charts
- Implement "Show Random Baseline" toggle for comparison floor reference
- Validate all reports are reading from correct table namespaces
- **Goal:** Full analytics dashboard operational, all 3 brain modes comparable side-by-side

### Phase 5 — Live Graduation (Month 3)

> **⚠️ Live Graduation Requirements — ALL must pass before switching to Live:**
>
> - ✅ At least 100 testnet trades logged for the brain mode you plan to go live with
> - ✅ Positive theoretical win rate over 2+ continuous weeks on testnet
> - ✅ Stop-loss logic tested: simulated SL hit scenarios resolve correctly
> - ✅ Anthropic monthly spend cap set to $20 in [platform.anthropic.com](https://platform.anthropic.com) console
> - ✅ Binance Live API key created with: Spot Trading enabled, Withdrawals **DISABLED**, IP whitelisted
> - ✅ Starting capital: $50–$100 maximum real money
> - ✅ First 48 hours monitored manually — no automated scaling

---

## 13. Full Cost Summary

### 13.1 Claude API Cost by Candle Interval

| Interval | Calls/Day | Cost/Day | Cost/Month | Free $5 Lasts | Recommendation |
|---|---|---|---|---|---|
| 1 minute | 1,440 | $0.29 | $8.70 | 17 days | Production (active monitoring) |
| **5 minutes** ✅ | **288** | **$0.06** | **$1.80** | **83 days** | **Recommended for testnet phase** |
| 15 minutes | 96 | $0.02 | $0.60 | 250+ days | Strategy research / development |

### 13.2 Total Monthly Cost

| Cost Item | Detail | Monthly Cost |
|---|---|---|
| Claude Haiku 4.5 (1m candles) | With prompt caching: ~70% reduction | ~$3–4 |
| Claude Haiku 4.5 (5m candles) | Recommended for most use cases | ~$0.60–1 |
| Binance API | No API cost — only trade fees (0.1%) | $0 |
| VPS Hosting | 2GB RAM Linux VPS | $4–6 |
| PostgreSQL / Redis / Nginx | Self-hosted on VPS | $0 |
| **Total (5m candles + VPS)** | | **~$5–7/month** |
| **Total (1m candles + VPS)** | | **~$8–12/month** |

---

## 14. Risk Management

### 14.1 System-Level Safety Rules

> **🚨 Non-Negotiable Rules — Hardcoded, Not Configurable:**
>
> 1. Random brain mode is permanently blocked from Live exchange — 3 independent guards
> 2. 1 active trade per pair at any time — enforced by database unique constraint
> 3. Binance API key must **NEVER** have withdrawal permissions enabled
> 4. Binance API key must be IP-whitelisted to your server's IP only
> 5. Anthropic API monthly spend cap must be set before live trading begins
> 6. All API keys stored in `.env` only — never hardcoded, never in git history
> 7. Hard stop-loss is enforced in `trade_executor.py` regardless of brain output

### 14.2 Position Sizing by Mode

| Mode | Max Per Trade | Stop Loss | Take Profit | Notes |
|---|---|---|---|---|
| Testnet (any brain) | Unlimited fake USDT | 1.5× ATR | 3.0× ATR | No real risk — explore freely |
| Live: Claude | 1–2% of capital | 1.5× ATR | 3.0× ATR | Start at $50 max per trade |
| Live: Pandas/TA | 1–2% of capital | 1.5× ATR | 3.0× ATR | Same as Claude |
| Live: Random | **BLOCKED** | — | — | Hard-blocked in all layers |

### 14.3 When to Pause Live Trading

- 3 consecutive losing trades in any live mode → auto-pause, alert sent to `/ws/logs`
- Claude API returns non-JSON 3 times in a row → fallback to HOLD, alert logged
- Binance WebSocket disconnects and gap-fill detects >5 missed candles
- Score drops below 50% on every signal for 30+ consecutive minutes
- BTC price move >5% in under 10 minutes (flash crash / pump detection)

---

## 15. Launch Checklists

### ✅ Phase 1 — Foundation Ready

- [ ] Docker Compose up — TimescaleDB, Redis, PGAdmin all healthy
- [ ] `init.sql` executed — all 10 signal + trade table pairs created with hypertables
- [ ] Binance Testnet API key created at testnet.binance.vision (GitHub login)
- [ ] WebSocket warm-up confirmed — 300 candles loaded on startup
- [ ] Indicator pipeline validated — EMA/RSI/MACD/ADX/ATR correct on test data
- [ ] Random brain activated — signals flowing to Angular and DB
- [ ] Angular 3-panel layout rendering — chart, chat, logs panels all visible

### ✅ Phase 2–3 — Algorithm & Claude Ready

- [ ] Pandas scoring engine producing signals — scores 0–100 correctly weighted
- [ ] VADER sentiment pipeline fetching and scoring news — no null values
- [ ] K-Means clustering running on 30-day historical data from PostgreSQL
- [ ] Claude API key stored in `.env` — never hardcoded
- [ ] Claude brain returning valid JSON on every call — error handling tested
- [ ] Prompt caching configured — cache hit visible in Anthropic console logs
- [ ] Both brains running simultaneously on testnet — writing to separate tables
- [ ] Analytics comparison chart loading both brain's data correctly

### ✅ Phase 5 — Live Trading Ready

- [ ] 100+ testnet trades logged for the chosen brain mode
- [ ] Testnet win rate positive over 2+ continuous weeks
- [ ] Anthropic monthly spend cap set to $20 in `platform.anthropic.com` console
- [ ] Binance LIVE API key created — Withdrawals **DISABLED** — IP whitelisted
- [ ] Trade executor tested with minimum order size first ($10 test trade)
- [ ] Auto-invalidation logic tested — confirmed it fires correctly
- [ ] Starting capital loaded — $50–$100 maximum real funds
- [ ] First 48 hours: manual monitoring only, no config changes

---

> **✅ You Are Ready to Build**
>
> Follow this plan phase by phase. Use Random mode first to validate your full pipeline. Run Pandas and Claude in parallel on testnet for at least 4 weeks before going live. The analytics comparison dashboard will tell you objectively which brain performs better. Respect the safety locks — they exist to protect your capital, not to slow you down.
>
> **Good luck with Project Oracle.** 🔮
