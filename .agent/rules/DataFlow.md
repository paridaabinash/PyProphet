# 🔀 PyProphet — Data Flow Documentation

## Table of Contents
1. [High-Level Design (HLD)](#high-level-design)
2. [Low-Level Design (LLD)](#low-level-design)
   - [Flow 1: Server Startup & Warm-Up](#flow-1-server-startup--warm-up)
   - [Flow 2: HFT Tick Ingestion & Scoring](#flow-2-hft-tick-ingestion--scoring)
   - [Flow 3: Dynamic Indicator Pipeline](#flow-3-dynamic-indicator-pipeline)
   - [Flow 4: Historical Data REST Proxy](#flow-4-historical-data-rest-proxy)
   - [Flow 5: Trade Lifecycle Monitoring](#flow-5-trade-lifecycle-monitoring)
   - [Flow 6: Frontend Chart Rendering](#flow-6-frontend-chart-rendering)
   - [Flow 7: Log Streaming Pipeline](#flow-7-log-streaming-pipeline)
   - [Flow 8: Signal Card Rendering](#flow-8-signal-card-rendering)
   - [Flow 9: Mode Matrix & Hot-Switching](#flow-9-mode-matrix--hot-switching)
   - [Flow 10: Paper Trading & Performance Analytics](#flow-10-paper-trading--performance-analytics)
3. [Docker Infrastructure & Container Networking](#docker-infrastructure--container-networking)

---

## High-Level Design

### System Overview Diagram

```
                ┌─────────────────────────────────────────────────────────────────┐
                │                       BINANCE EXCHANGE                          │
                │                                                                 │
                │   REST API (1H EMA)    WS: kline_1m       WS: depth5@100ms     │
                │   api.binance.com      stream.binance.com  stream.binance.com   │
                └──────┬─────────────────────┬──────────────────┬────────────────┘
                       │                     │                  │
          ┌────────────┼─────────────────────┼──────────────────┼──────────────┐
          │  BACKEND   │   (Python/FastAPI)   │                  │              │
          │            ▼                     ▼                  ▼              │
          │   ┌──────────────┐   ┌────────────────────┐  ┌────────────────┐   │
          │   │htf_ema_cache │   │  kline_ws()        │  │ orderbook_ws() │   │
          │   │_loop()       │   │  candles_buffer     │  │ ob_snapshots   │   │
          │   │refresh 5min  │   │  deque(maxlen=300)  │  │ deque(maxlen=3)│   │
          │   └──────┬───────┘   └─────────┬──────────┘  └───────┬────────┘   │
          │          │                     │                      │            │
          │          │              ┌──────▼──────────────────────▼─────┐      │
          │          └─────────────►│         MarketState               │      │
          │                         │  tick_buffer (deque, last 50)     │      │
          │                         │  candles_buffer / ob_snapshots    │      │
          │                         │  htf_ema (cached float)           │      │
          │                         └──────────────────┬────────────────┘      │
          │                                            │ (scoring_loop, 2s)    │
          │                                            ▼                       │
          │                                  ┌──────────────────┐              │
          │                                  │   Brain Router   │              │
          │                                  │  get_brain_mode()│              │
          │                                  │  ├ pandas (HFT)  │              │
          │                                  │  ├ claude (AI)   │              │
          │                                  │  └ random (dev)  │              │
          │                                  └────────┬─────────┘              │
          │                                           │                        │
          │                                           ▼                        │
          │                             ┌─────────────────────────┐            │
          │                             │    PandasScalpBrain      │            │
          │                             │  Layer 1: 3 Gatekeepers  │            │
          │                             │  Layer 2: 10 Scorers     │            │
          │                             │  (110 raw → 100 norm)    │            │
          │                             │  Safety Locks            │            │
          │                             └───────────┬─────────────┘            │
          │                                         │ (score ≥ 60)             │
          │                                         ▼                          │
          │                             ┌─────────────────────────┐            │
          │                             │     _emit_signal()       │            │
          │                             │  concurrent limit check  │            │
          │                             │  AppSignal + UserTrade   │            │
          │                             │  (amount_usdt=100)       │            │
          │                             └───────┬─────────┬────────┘            │
          │                                     │         │                     │
          │                                     ▼         ▼                     │
          │                           ┌──────────────┐  ┌──────────────────┐   │
          │                           │  PostgreSQL  │  │ /ws/dashboard    │   │
          │                           │  app_signals │  │  signal_packet   │   │
          │                           │  user_trades │  │  + indicator_upd │   │
          │                           │  mode_session│  └────────┬─────────┘   │
          │                           └──────────────┘           │             │
          │                                                       │             │
          │    ┌──────────────────────────────────────────────────┘             │
          │    │   REST APIs: /api/mode, /api/trades,                           │
          │    │   /api/equity-curve, /api/analytics                            │
          └────┼───────────────────────────────────────────────────────────────┘
               │
  ┌────────────┼────────────────────────────────────────────────────────────┐
  │  FRONTEND  │   (Angular 19)                                             │
  │            ▼                                                            │
  │   ┌──────────────────────────────────────┐                              │
  │   │        app-mode-control              │  ◄── GET/PATCH /api/mode     │
  │   │  Brain toggle + Exchange toggle      │                              │
  │   └──────────────────────────────────────┘                              │
  │                                                                         │
  │   ┌────────────────────────────────────────────────────────┐            │
  │   │  View Tabs: [CHART] [TRADES]                           │            │
  │   └────────────────────────────────────────────────────────┘            │
  │                                                                         │
  │   CHART VIEW:                                                           │
  │   ┌──────────────────────────────────────────────────────────┐          │
  │   │                   app-chart                              │          │
  │   │   Binance WS (live ticks) + Backend /ws/dash + /api/klines│         │
  │   │   [lightweight-charts] Candles + Volume + MA overlays    │          │
  │   └─────────────────────────┬────────────────────────────────┘          │
  │                              │ CustomEvent('pyprophet-signal')           │
  │                              ▼                                          │
  │   ┌──────────────────────────────────────────────────────────┐          │
  │   │   app-chat (Signal Feed)                                 │          │
  │   │   Cards: direction badge, tier badge, score, ENTRY/TP/SL │          │
  │   │   OB imbalance gauge, tick momentum, mode footer         │          │
  │   └──────────────────────────────────────────────────────────┘          │
  │   ┌──────────────────────────────────────────────────────────┐          │
  │   │   app-logs  ◄── /ws/logs (log strings)                   │          │
  │   └──────────────────────────────────────────────────────────┘          │
  │                                                                         │
  │   TRADES VIEW:                                                          │
  │   ┌──────────────────────────────────────────────────────────┐          │
  │   │   app-trades                                             │          │
  │   │   Stats bar: Balance, P&L, Win Rate, Profit Factor…     │          │
  │   │   Equity curve (LightweightCharts area series)           │          │
  │   │   Trade history table (paginated)                        │          │
  │   │   ◄── GET /api/trades, /api/analytics, /api/equity-curve│          │
  │   └──────────────────────────────────────────────────────────┘          │
  └─────────────────────────────────────────────────────────────────────────┘
```

### Data Channels Summary

| Channel | Type | From → To | Payload | Purpose |
|---|---|---|---|---|
| Binance REST (warm-up) | HTTP GET | Backend → Binance | JSON array of klines | 300-candle warm-up on startup |
| Binance REST (1H EMA) | HTTP GET | Backend → Binance | 250 × 1H klines | Cached 1H 200 EMA, refreshed every 5 min |
| Binance WS `kline_1m` | WebSocket | Binance → Backend | `{k: {o,h,l,c,v,x,t}}` | Live candle ticks → `candles_buffer` deque |
| Binance WS `depth5@100ms` | WebSocket | Binance → Backend | `{bids, asks}` top-5 OB | Order book snapshots → `ob_snapshots` deque |
| Binance WS (frontend) | WebSocket | Binance → Angular | Same kline payload | Zero-latency chart tick painting |
| `/ws/dashboard` | WebSocket | Backend → Angular | Signal JSON or `indicator_update` | Signals + live MA values |
| `/ws/logs` | WebSocket | Backend → Angular | Plain text strings | Scoring engine log stream |
| `/api/klines` | HTTP GET | Angular → Backend | JSON array with indicator columns | Historical candles + computed MAs |
| `/api/config/indicators` | HTTP GET | Angular → Backend | `indicators.json` contents | Dynamic checkbox schema |
| `/api/mode` GET | HTTP GET | Angular → Backend | `{brain_mode, exchange_mode}` | Read current mode matrix state |
| `/api/mode` PATCH | HTTP PATCH | Angular → Backend | `{brain_mode?, exchange_mode?}` | Hot-switch brain or exchange mode |
| `/api/trades` | HTTP GET | Angular → Backend | Paginated trade history JSON | Trade history for TRADES tab table |
| `/api/analytics` | HTTP GET | Angular → Backend | USDT metrics JSON | Stats bar: balance, P&L, win rate, etc. |
| `/api/equity-curve` | HTTP GET | Angular → Backend | Chronological `{closed_at, balance}` | Equity curve chart data |
| PostgreSQL | TCP | Backend → Database | ORM-mapped rows | Signals, trades, mode sessions persistence |

---

## Low-Level Design

---

### Flow 1: Server Startup & Warm-Up

**Purpose:** Bootstrap the backend, initialise the database, and pre-load 300 historical candles so indicators like the 200 EMA are accurate from second one.

```
uvicorn backend.main:app
         │
         ▼
    FastAPI lifespan() context manager
         │
         ├── 1. Configure Python logging
         │       logging.getLogger("backend.services.scoring")
         │       Attach: WebSocketLogHandler → /ws/logs broadcast
         │       Attach: StreamHandler → sys.stdout (terminal)
         │
         ├── 2. Create DB tables
         │       SQLAlchemy: engine.begin() → Base.metadata.create_all()
         │       Library: sqlalchemy.ext.asyncio.create_async_engine
         │       Driver: asyncpg (async PostgreSQL adapter)
         │       Creates: app_signals, user_trades, mode_sessions tables if not exist
         │       ⚠️  Does NOT add columns to existing tables — run ALTER TABLE manually
         │           for new columns (amount_usdt, quantity, fee_usdt, etc.)
         │
         ├── 3. asyncio.create_task(kline_ws())
         │       Streams btcusdt@kline_1m → candles_buffer deque(maxlen=300)
         │       Also populates tick_buffer from close prices
         │
         ├── 4. asyncio.create_task(orderbook_ws())
         │       Streams btcusdt@depth5@100ms → ob_snapshots deque(maxlen=3)
         │
         ├── 5. asyncio.create_task(scoring_loop())
         │       Fires brain_evaluate() every 2s with MD5 change detection
         │       (see Flow 2)
         │
         ├── 6. asyncio.create_task(htf_ema_cache_loop())
         │       Fetches 250 × 1H candles from Binance REST every 5 min
         │       Stores latest 200 EMA into MarketState.htf_ema
         │       Prevents per-tick REST calls that would block the hot path
         │
         └── 7. asyncio.create_task(monitor_active_trades())
                 Starts the lifecycle monitoring loop (see Flow 5)
```

**Libraries and their roles:**

| Library | Import | Role in this flow |
|---|---|---|
| `fastapi` | `FastAPI`, `@asynccontextmanager` | ASGI framework, lifespan context manager |
| `sqlalchemy` | `create_async_engine`, `Base` | ORM engine creation + table auto-generation |
| `asyncpg` | *(implicit driver)* | Async PostgreSQL wire protocol implementation |
| `requests` | `requests.get()` | Synchronous HTTP GET to Binance REST API |
| `pandas` | `pd.to_datetime()` | Millisecond timestamp → Python datetime conversion |
| `collections` | `deque(maxlen=300)` | Fixed-size ring buffer for rolling candle window |
| `logging` | `getLogger`, `Handler` | Python standard logging + custom WebSocket handler |
| `asyncio` | `create_task` | Background coroutine scheduling |

---

### Flow 2: HFT Tick Ingestion & Scoring

**Purpose:** Two concurrent WebSocket streams (candles + order book) populate a shared `MarketState`. A 2-second scoring loop reads from it, runs the HFT brain, and emits a trade signal if score ≥ 60.

```
── STREAM A: kline_ws()  [backend/services/ingestion.py] ──────────────────────
websockets.connect("wss://stream.binance.com:9443/ws/btcusdt@kline_1m")
    │
    ▼  (every ~250ms, a kline tick arrives)
    kline = json.loads(msg)['k']
    close_price = float(kline['c'])
    │
    ├── market_state.tick_buffer.append(close_price)    ← deque(maxlen=50)
    │
    └── IF kline['x'] == True (candle closed):
            Build candle dict {timestamp, open, high, low, close, volume}
            market_state.candles_buffer.append(candle)  ← deque(maxlen=300)

── STREAM B: orderbook_ws()  [backend/services/ingestion.py] ──────────────────
websockets.connect("wss://stream.binance.com:9443/ws/btcusdt@depth5@100ms")
    │
    ▼  (every 100ms, a depth snapshot arrives)
    snapshot = { bids: [[price,qty]×5], asks: [[price,qty]×5] }
    market_state.ob_snapshots.append(snapshot)          ← deque(maxlen=3)
    ↑ Averaging 3 snapshots mitigates OB spoofing

── HTF CACHE: htf_ema_cache_loop()  ────────────────────────────────────────────
Every 5 minutes:
    requests.get(Binance /klines?interval=1h&limit=250)
    df → ta.ema(close, length=200) → last value
    market_state.htf_ema = float(latest_ema)
    ↑ Cached to avoid blocking the hot path with REST calls on every tick

── SCORING LOOP: scoring_loop()  ───────────────────────────────────────────────
Every 2 seconds:
    │
    ├── 1. Build snapshot from MarketState:
    │       df = pd.DataFrame(list(candles_buffer))        ← up to 300 rows
    │       ticks = list(tick_buffer)                      ← up to 50 prices
    │       avg_ob = average(ob_snapshots[-3:])            ← averaged OB
    │       htf_ema = market_state.htf_ema
    │
    ├── 2. MD5 change detection:
    │       state_hash = md5(str(df.iloc[-1]) + str(ticks[-1]))
    │       IF hash unchanged → skip (no new data since last check)
    │
    └── 3. brain_evaluate(df, ticks, avg_ob, htf_ema)
               │
               ▼   Brain Router reads get_brain_mode() on every call
               │
               ├── IF mode == "pandas":
               │       PandasScalpBrain.evaluate()
               │           │
               │           ├── LAYER 1 — GATEKEEPERS (any fail → return None):
               │           │       ① ADX Chop Filter:
               │           │             ta.adx(high, low, close, length=14)
               │           │             IF ADX_14 < 20 → choppy market, kill
               │           │       ② Macro Trend (HTF EMA):
               │           │             IF htf_ema is None → skip (not warmed up)
               │           │             IF price > ema → direction = "LONG"
               │           │             IF price < ema → direction = "SHORT"
               │           │       ③ OB Staleness Guard:
               │           │             IF last ob snapshot > 5s old → kill
               │           │
               │           ├── LAYER 2 — 10 SCORERS (raw pts, total 110 possible):
               │           │       ① OB Imbalance       (20 pts): avg bid/ask qty ratio
               │           │       ② Tick Momentum      (15 pts): (|late|-|early|)/(|late|+|early|)
               │           │       ③ Micro Swing S/R    (15 pts): price proximity to swing nodes
               │           │       ④ Candle Body Press  (10 pts): body/range ratio
               │           │       ⑤ Body Acceleration  (10 pts): body growth rate vs prior 3
               │           │       ⑥ Wick Rejection     (10 pts): wick-to-body ratio at extremes
               │           │       ⑦ Volume Confirm     (10 pts): last vol vs 20-bar avg
               │           │       ⑧ Consec Closes      ( 8 pts): 3-of-4 consecutive pairs
               │           │       ⑨ Round Numbers      ( 6 pts): price near $1000/$500 level
               │           │       ⑩ Engulfing/Inside   ( 6 pts): candle pattern match
               │           │
               │           ├── Normalise: score = round(raw_pts / 1.1)   (→ 0–100)
               │           │
               │           ├── Tier classification:
               │           │       score ≥ 75 → signal_tier = "STRONG"
               │           │       score ≥ 60 → signal_tier = "SCALP"
               │           │       else       → return None (below threshold)
               │           │
               │           ├── Safety Locks:
               │           │       Frequency throttle: 30s cooldown per direction
               │           │       Fee viability: min P&L target must exceed 2× fees
               │           │
               │           └── Micro-range targets (last 20 ticks, not ATR):
               │                   LONG:  TP = max(ticks[-20]) + buffer
               │                          SL = min(ticks[-20]) - buffer
               │                   SHORT: TP = min(ticks[-20]) - buffer
               │                          SL = max(ticks[-20]) + buffer
               │
               ├── IF mode == "claude" → claude_brain.evaluate() (stub, returns None)
               └── IF mode == "random" → random_brain.evaluate() (dev/testing)

── SIGNAL EMISSION: _emit_signal()  ────────────────────────────────────────────
(called when brain returns a valid result)
    │
    ├── 1. Concurrent trade limit check:
    │       SELECT COUNT(*) FROM user_trades
    │       WHERE status='ACTIVE' AND brain_mode=X AND exchange_mode=Y
    │       IF count >= MAX_CONCURRENT_TRADES (5) → return (skip)
    │
    ├── 2. Compute position sizing:
    │       quantity = TRADE_AMOUNT_USDT / entry_price    ← e.g. 100 / 67000 = 0.00149
    │
    ├── 3. Single batched DB transaction:
    │       session.add(AppSignal(pair, direction, score, entry, tp, sl,
    │                             signal_tier, ob_imbalance, tick_momentum,
    │                             brain_mode, exchange_mode))
    │       await session.flush()   ← gets signal.id without committing
    │       session.add(UserTrade(signal_id, status="ACTIVE", entry, tp, sl,
    │                             amount_usdt=100.0, quantity=0.00149,
    │                             opened_at=utcnow(), brain_mode, exchange_mode))
    │       await session.commit()
    │
    └── 4. WebSocket broadcast:
            manager.broadcast({
                id, pair, direction, score, entry, tp, sl,
                signal_tier, ob_imbalance, tick_momentum,
                brain_mode, exchange_mode, amount_usdt
            })
```

**Libraries and their roles:**

| Library | Function Used | What It Does Here |
|---|---|---|
| `websockets` | `websockets.connect()` | Async WebSocket client — two persistent connections (kline + depth) |
| `pandas` | `pd.DataFrame()`, `pd.to_datetime()` | Converts candles deque to DataFrame for indicator math |
| `pandas_ta` | `ta.adx()`, `ta.ema()` | ADX (trend strength gatekeeper), 1H 200 EMA (macro direction) |
| `hashlib` | `md5()` | Fingerprints last candle + tick to skip re-scoring unchanged market state |
| `requests` | `requests.get()` | Fetches 1H candles for HTF EMA cache every 5 min |
| `sqlalchemy` | `AsyncSession.add()`, `.flush()`, `.commit()` | Batched ORM transaction: signal + trade in single commit |
| `json` | `json.loads()`, `json.dumps()` | Deserialises Binance WS messages, serialises broadcast payloads |

---

### Flow 3: Dynamic Indicator Pipeline

**Purpose:** On every closed candle, read `indicators.json`, calculate the configured Moving Averages using `pandas-ta`, and broadcast live values to the Angular chart.

```
(triggered inside binance_ws_ingestion, after candle close)
    │
    ├── 1. Read config:
    │       open("indicators.json") → json.load()
    │       Returns: [{ id: "ma_20", type: "sma", length: 20, color: "#2962FF" }, ...]
    │
    ├── 2. For each indicator in config:
    │       IF type == "sma":
    │           df[ind["id"]] = ta.sma(df['close'], length=ind["length"])
    │           Library: pandas_ta.sma() — Simple Moving Average
    │           Math: SMA(n) = (C₁ + C₂ + ... + Cₙ) / n
    │
    │       IF type == "ema":
    │           df[ind["id"]] = ta.ema(df['close'], length=ind["length"])
    │           Library: pandas_ta.ema() — Exponential Moving Average
    │           Math: EMA(t) = α × C(t) + (1-α) × EMA(t-1), where α = 2/(n+1)
    │
    ├── 3. Extract latest row:
    │       latest_row = df.iloc[-1]
    │       For each indicator: check pd.notna(latest_row[ind["id"]])
    │       Skip if NaN (not enough data for the window length)
    │
    ├── 4. Build broadcast payload:
    │       {
    │           "type": "indicator_update",
    │           "time": int(kline['t'] / 1000),    ← Unix seconds for lightweight-charts
    │           "ma_20": 87432.15,
    │           "ma_50": 86890.42,
    │           "ma_200": 84210.88
    │       }
    │
    └── 5. manager.broadcast(indicator_payload)
            Sent to ALL /ws/dashboard connections
            Angular chart.ts receives → updates each LineSeries
```

**Key detail:** The `time` field is converted from Binance's millisecond timestamp to Unix seconds (`kline['t'] / 1000`) because `lightweight-charts` expects seconds.

---

### Flow 4: Historical Data REST Proxy

**Purpose:** When the Angular chart loads or changes interval, it fetches historical candles with pre-computed indicator values from the backend.

```
Angular chart.ts                              Backend analytics.py
    │                                              │
    │  GET /api/klines?symbol=BTCUSDT              │
    │      &interval=1h&limit=300                  │
    │ ─────────────────────────────────────────►    │
    │                                              │
    │                       1. Proxy to Binance REST:
    │                          requests.get("https://api.binance.com/api/v3/klines",
    │                              params={symbol, interval, limit})
    │                          Returns: [[t,o,h,l,c,v,...], ...]
    │                              │
    │                       2. Build DataFrame:
    │                          pd.DataFrame(data, columns=['t','o','h','l','c','v',...])
    │                          pd.to_numeric() on OHLCV columns
    │                              │
    │                       3. Load indicators.json:
    │                          For each {type, length, id}:
    │                              ta.sma(df['c'], length) or ta.ema(df['c'], length)
    │                              Appends column to DataFrame
    │                              │
    │                       4. NaN → None:
    │                          df.where(pd.notnull(df), None)
    │                          Ensures clean JSON serialisation
    │                              │
    │                       5. Format for lightweight-charts:
    │                          For each row → {
    │                              time: t/1000,   ← Unix seconds
    │                              open, high, low, close, volume,
    │                              ma_20: 87432.15,     ← dynamic
    │                              ma_50: 86890.42,     ← dynamic
    │                              ma_200: null          ← null if NaN
    │                          }
    │                              │
    │  ◄───────────────────────────┘
    │  JSON array (300 objects)
    │
    ▼
    Parse response:
        formattedCandles = data.map(d => ({time, open, high, low, close}))
        formattedVolume = data.map(d => ({time, value, color}))
        candleSeries.setData(formattedCandles)      [lightweight-charts]
        volumeSeries.setData(formattedVolume)        [lightweight-charts]
        
        For each indicator in indicatorsConfig:
            filter data where d[ind.id] !== null
            indicatorSeries[ind.id].setData([{time, value}])  [lightweight-charts]
```

---

### Flow 5: Trade Lifecycle Monitoring

**Purpose:** Continuously scan the database for active trades, check live prices against TP/SL levels, auto-close trades that hit targets, and compute USDT P&L with fee deduction.

```
monitor_active_trades()   [backend/services/lifecycle.py]
    │
    └── INFINITE LOOP:
            │
            ├── 1. Query active trades:
            │       AsyncSessionLocal() → SQLAlchemy async session
            │       SELECT * FROM user_trades WHERE status = 'ACTIVE'
            │       Library: sqlalchemy.select().where()
            │
            ├── 2. Adaptive sleep interval:
            │       IF any HFT trades (signal_tier = SCALP or STRONG):
            │           await asyncio.sleep(2)   ← fast polling for HFT positions
            │       ELSE:
            │           await asyncio.sleep(10)  ← slow polling for legacy trades
            │
            ├── 3. Fetch live price (if active trades exist):
            │       asyncio.to_thread(requests.get,
            │           "https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT")
            │       current_price = float(resp.json()["price"])
            │
            ├── 4. For each active trade:
            │       │
            │       ├── Load related signal (SQLAlchemy lazy load):
            │       │       Gets: direction, expected_timeframe_mins, timestamp,
            │       │             signal_tier, ob_imbalance
            │       │
            │       ├── Check TP:
            │       │       LONG:  current_price >= trade.actual_tp → _close_trade(..., "CLOSED_TP")
            │       │       SHORT: current_price <= trade.actual_tp → _close_trade(..., "CLOSED_TP")
            │       │
            │       ├── Check SL:
            │       │       LONG:  current_price <= trade.actual_sl → _close_trade(..., "CLOSED_SL")
            │       │       SHORT: current_price >= trade.actual_sl → _close_trade(..., "CLOSED_SL")
            │       │
            │       └── Check Time Decay:
            │               opened = trade.opened_at or signal.timestamp
            │               elapsed_mins = (utcnow() - opened).total_seconds() / 60
            │               IF elapsed > expected_timeframe_mins:
            │                   _close_trade(..., "INVALIDATED", reason="TIME_LIMIT_EXCEEDED")
            │
            └── 5. session.commit()
                    Persists all status changes in a single transaction

── _close_trade() helper  [backend/services/lifecycle.py] ─────────────────────
def _close_trade(trade, signal, close_price, status, reason=None):
    │
    ├── trade.status = status          (CLOSED_TP | CLOSED_SL | INVALIDATED)
    ├── trade.close_price = close_price
    ├── trade.closed_at = datetime.utcnow()
    ├── IF reason: trade.invalidation_reason = reason
    │
    ├── Price-delta P&L (backward compat):
    │       LONG:  price_pnl = close_price - trade.actual_entry_price
    │       SHORT: price_pnl = trade.actual_entry_price - close_price
    │       trade.realized_pnl = price_pnl
    │
    └── USDT P&L with fee deduction (only if quantity + amount_usdt populated):
            gross_pnl_usdt = price_pnl × trade.quantity
            entry_fee = trade.amount_usdt × SIMULATED_FEE_PCT    ← 0.1%
            exit_value = trade.amount_usdt + gross_pnl_usdt
            exit_fee   = abs(exit_value) × SIMULATED_FEE_PCT     ← 0.1%
            trade.fee_usdt          = round(entry_fee + exit_fee, 6)
            trade.realized_pnl_usdt = round(gross_pnl_usdt - trade.fee_usdt, 6)

Example (LONG, BTC @ $67,000, TP hit @ $67,120):
    quantity        = 100 / 67000  = 0.001493
    gross_pnl_usdt  = 120 × 0.001493 = $0.179
    entry_fee       = 100 × 0.001    = $0.10
    exit_fee        = 100.179 × 0.001 = $0.100
    fee_usdt        = $0.200
    realized_pnl_usdt = $0.179 - $0.200 = -$0.021  (narrow scalp, net loss after fees)
```

---

### Flow 6: Frontend Chart Rendering

**Purpose:** The Angular chart component orchestrates 3 independent data sources and renders candlesticks, volumes, indicator overlays, and signal price lines.

```
chart.ts ngAfterViewInit()
    │
    ├── 1. initChart()
    │       createChart(container, options)     [lightweight-charts]
    │       chart.addCandlestickSeries()        → candleSeries
    │       chart.addHistogramSeries()          → volumeSeries  (overlay mode)
    │       new ResizeObserver()                → responsive resize
    │
    ├── 2. loadIndicatorsConfig()                              ← ASYNC
    │       fetch("http://localhost:8000/api/config/indicators")
    │       Response: [{id, type, length, color, lineWidth}, ...]
    │       │
    │       For each indicator:
    │           chart.addLineSeries({color, lineWidth, visible: false})
    │           indicatorSeries[ind.id] = lineSeries
    │           indicatorVisibility[ind.id] = false
    │       │
    │       Angular template renders checkboxes via @for loop:
    │           <input type="checkbox"> <span>{{ ind.id | uppercase }}</span>
    │
    ├── 3. fetchHistoricalData()                               ← ASYNC
    │       fetch("/api/klines?symbol=BTCUSDT&interval=1h&limit=300")
    │       candleSeries.setData(candles)       [lightweight-charts]
    │       volumeSeries.setData(volumes)        [lightweight-charts]
    │       indicatorSeries[id].setData(data)    [lightweight-charts]
    │
    ├── 4. connectBinanceWs()
    │       new WebSocket("wss://stream.binance.com:9443/ws/btcusdt@kline_1h")
    │       onmessage:
    │           candleSeries.update({time, open, high, low, close})
    │           volumeSeries.update({time, value, color})
    │       ↑ This is DIRECT Binance → Angular (no backend involved)
    │       ↑ Provides zero-latency live tick updates
    │
    └── 5. connectBackendWs()
            new WebSocket("ws://localhost:8000/ws/dashboard")
            onmessage:
                │
                ├── IF payload.type === "indicator_update":
                │       For each indicator:
                │           indicatorSeries[id].update({time, value})
                │       ↑ Updates MA lines in real-time
                │
                └── ELSE (signal packet):
                        drawAnalysisLines(payload)
                        │   candleSeries.createPriceLine({price: entry, title: "ENTRY"})
                        │   candleSeries.createPriceLine({price: tp, title: "TP"})
                        │   candleSeries.createPriceLine({price: sl, title: "SL"})
                        │
                        window.dispatchEvent(
                            new CustomEvent('pyprophet-signal', {detail: payload})
                        )
                        ↑ Dispatches to app-chat via DOM CustomEvent
```

**Libraries and their roles:**

| Library | API Used | What It Does Here |
|---|---|---|
| `lightweight-charts` | `createChart()`, `addCandlestickSeries()`, `addLineSeries()`, `addHistogramSeries()`, `createPriceLine()` | Renders the entire financial chart: candles, volume bars, MA lines, and horizontal Entry/TP/SL markers |
| `@angular/core` | `ViewChild`, `AfterViewInit`, `OnDestroy` | Lifecycle hooks for chart creation and cleanup |
| `@angular/common` | `CommonModule`, `UpperCasePipe` | Template `uppercase` pipe for indicator labels |
| `ResizeObserver` | Browser API | Dynamically resizes chart when panel is dragged via `angular-split` |

---

### Flow 7: Log Streaming Pipeline

**Purpose:** Route Python scoring engine logs from the backend to the Angular terminal viewer in real-time.

```
Backend (main.py lifespan)                        Frontend (logs.ts)
    │                                                  │
    ├── WebSocketLogHandler(loop)                      ├── new WebSocket("/ws/logs")
    │   Extends: logging.Handler                       │
    │   Attached to: "backend.services.scoring"        │
    │                                                  │
    │   When any scoring_logger.info() fires:          │
    │       handler.emit(record)                       │
    │           msg = self.format(record)               │
    │           Format: '[HH:MM:SS] LEVEL: message'    │
    │           asyncio.run_coroutine_threadsafe(       │
    │               log_manager.broadcast(msg), loop)   │
    │                   │                              │
    │                   ▼                              │
    │           LogConnectionManager.broadcast()        │
    │               For each /ws/logs connection:       │
    │                   await ws.send_text(msg)  ──────►  ws.onmessage:
    │                                                  │      logs.push(msg.trim())
    │                                                  │      if logs.length > 200:
    │                                                  │          logs.shift()
    │                                                  │      scrollToBottom()
    │                                                  │
    │                                                  │  Rendered via @for loop:
    │                                                  │      <pre>{{ log }}</pre>
```

**Key detail:** `asyncio.run_coroutine_threadsafe()` is used because `logging.Handler.emit()` may be called from non-async contexts, but the WebSocket broadcast is async. This bridges the sync→async gap safely.

---

### Flow 8: Signal Card Rendering

**Purpose:** When a trade signal is broadcast, the Chart component dispatches a DOM CustomEvent that the Chat component listens to, rendering a styled signal card.

```
chart.ts (backend WS message)         chat.ts (CustomEvent listener)
    │                                      │
    │  payload = {                         │
    │    id: 42,                           │
    │    pair: "BTCUSDT",                  │
    │    direction: "LONG",                │
    │    score: 85,                        │
    │    entry: 87000.00,                  │
    │    tp: 87140.00,    ← micro-range    │
    │    sl: 86920.00,    ← micro-range    │
    │    signal_tier: "STRONG",            │
    │    ob_imbalance: 0.42,               │
    │    tick_momentum: 3.7,               │
    │    brain_mode: "pandas",             │
    │    exchange_mode: "testnet",         │
    │    amount_usdt: 100.0               │
    │  }                                   │
    │                                      │
    │  window.dispatchEvent(               │
    │    new CustomEvent(                  │
    │      'pyprophet-signal',             │
    │      {detail: payload}               │
    │    )                                 │
    │  )  ─────────────────────────────►   │
    │                                      │  onSignal(event):
    │                                      │      messages.push(event.detail)
    │                                      │      cdr.detectChanges()
    │                                      │          ↑ Manual change detection
    │                                      │          because the event happens
    │                                      │          outside Angular's zone
    │                                      │
    │                                      │  Template renders signal card:
    │                                      │      [LONG] BTCUSDT [STRONG]  85/100
    │                                      │      ENTRY $87,000  TP $87,140  SL $86,920
    │                                      │      SIZE $100.00
    │                                      │      OB IMBALANCE ████░░ +0.420
    │                                      │      TICK MOMENTUM 3.7
    │                                      │      pandas/testnet  #42
```

**Key detail:** `ChangeDetectorRef.detectChanges()` is required because `window.addEventListener` fires outside Angular's Zone.js change detection cycle — without it, the template wouldn't update.

TP/SL are now **micro-range** targets derived from the last 20 ticks (price extremes), not ATR-multiplied levels. This makes targets tighter and more relevant for 1-2 minute HFT scalps.

---

### Flow 9: Mode Matrix & Hot-Switching

**Purpose:** Allow the operator to switch brain (Pandas/Claude/Random) and exchange (Testnet/Live) modes at runtime without restarting the backend. Mode changes persist to DB for audit.

```
Frontend: mode-control.ts             Backend: api/mode_control.py
    │                                      │
    │  User clicks "PANDAS" button         │
    │  (or "TESTNET" → "LIVE")             │
    │                                      │
    │  PATCH /api/mode                     │
    │  { "brain_mode": "pandas" }  ──────► │
    │                                      │  1. Validate combo:
    │                                      │       IF brain_mode="random" AND
    │                                      │          exchange_mode="live" → 403 Blocked
    │                                      │
    │                                      │  2. config.set_mode(brain, exchange)
    │                                      │       _current_brain_mode = "pandas"
    │                                      │       _current_exchange_mode = "testnet"
    │                                      │       ↑ In-memory state, hot-switch
    │                                      │
    │                                      │  3. Write audit trail to DB:
    │                                      │       INSERT mode_sessions (
    │                                      │           brain_mode, exchange_mode,
    │                                      │           started_at=utcnow())
    │                                      │
    │  ◄──────────────────────────────────  │  4. Return:
    │  { brain_mode: "pandas",             │       { brain_mode, exchange_mode,
    │    exchange_mode: "testnet" }         │         blocked_combos: ["random+live"] }
    │                                      │
    │  UI updates button highlights        │
    │  IF exchange_mode="live":            │
    │      show pulsing red dot            │

Brain Router reads mode on every scoring cycle:
    scoring_loop() → brain_evaluate()
        brain_mode = config.get_brain_mode()   ← reads _current_brain_mode
        │
        ├── "pandas" → PandasScalpBrain (lazy-instantiated singleton)
        ├── "claude" → ClaudeBrain (stub)
        └── "random" → RandomBrain (dev testing)

All signals + trades written with brain_mode + exchange_mode fields:
    AppSignal(brain_mode="pandas", exchange_mode="testnet", ...)
    UserTrade(brain_mode="pandas", exchange_mode="testnet", ...)
    ↑ Enables filtering analytics by mode for independent backtest comparison
```

---

### Flow 10: Paper Trading & Performance Analytics

**Purpose:** Every signal that passes scoring opens a $100 USDT paper position. When the lifecycle monitor closes it at TP/SL, USDT P&L is computed with fee deduction and saved. Analytics endpoints aggregate this history for the TRADES tab.

```
── POSITION LIFECYCLE ──────────────────────────────────────────────────────────

Signal fires (_emit_signal):
    trade = UserTrade(
        status="ACTIVE",
        amount_usdt=100.0,
        quantity=100.0 / entry_price,    ← e.g. 0.001493 BTC
        opened_at=utcnow(),
        brain_mode="pandas",
        exchange_mode="testnet"
    )

TP/SL hit (_close_trade):
    trade.status = "CLOSED_TP" or "CLOSED_SL"
    trade.closed_at = utcnow()
    trade.realized_pnl_usdt = gross_pnl - round_trip_fees
    trade.fee_usdt = entry_fee + exit_fee   ← 0.1% per side

── REST API: /api/analytics  ───────────────────────────────────────────────────

GET /api/analytics?brain=pandas&exchange=testnet

SQL aggregates (no full table scan):
    total_pnl_usdt    = SUM(realized_pnl_usdt)  WHERE status IN (TP, SL)
    total_fees_usdt   = SUM(fee_usdt)
    wins              = COUNT WHERE status='CLOSED_TP'
    losses            = COUNT WHERE status='CLOSED_SL'
    win_rate          = wins / (wins + losses) × 100
    avg_win_usdt      = AVG(realized_pnl_usdt) WHERE status='CLOSED_TP'
    avg_loss_usdt     = AVG(realized_pnl_usdt) WHERE status='CLOSED_SL'
    profit_factor     = SUM(wins) / abs(SUM(losses))
    max_drawdown_usdt = Python loop over ordered P&L: running peak − current
    avg_duration_s    = AVG(EXTRACT(epoch FROM closed_at - opened_at))
    current_balance   = STARTING_BALANCE_USDT + total_pnl_usdt

Response:
    {
      "data": {
        "win_rate_percentage": 58.3,
        "trade_breakdown": { wins_tp: 7, losses_sl: 5, active_mid_trade: 1, auto_invalidated: 2 },
        "usdt_metrics": {
          "starting_balance": 10000.0,
          "total_pnl_usdt": -2.45,
          "total_fees_usdt": 4.20,
          "current_balance_usdt": 9997.55,
          "profit_factor": 1.35,
          "avg_win_usdt": 0.82,
          "avg_loss_usdt": -1.10,
          "max_drawdown_usdt": -5.20,
          "avg_trade_duration_s": 95
        }
      }
    }

── REST API: /api/trades  ──────────────────────────────────────────────────────

GET /api/trades?brain=pandas&exchange=testnet&limit=200&offset=0

JOIN user_trades + app_signals to include: pair, direction, signal_tier, score
ORDER BY id DESC (newest first)

Response:
    {
      "trades": [{
        "id": 42, "direction": "LONG", "status": "CLOSED_TP",
        "signal_tier": "STRONG", "score": 85,
        "entry_price": 67000.50, "close_price": 67120.30,
        "amount_usdt": 100.0, "realized_pnl_usdt": 0.14,
        "fee_usdt": 0.20, "opened_at": "...", "closed_at": "..."
      }],
      "pagination": { "total": 150, "limit": 200, "offset": 0 }
    }

── REST API: /api/equity-curve  ────────────────────────────────────────────────

GET /api/equity-curve?brain=pandas&exchange=testnet

Chronological closed trades only (CLOSED_TP + CLOSED_SL), ordered by closed_at:
    cumulative_pnl computed via Python accumulator loop
    balance = STARTING_BALANCE_USDT + cumulative_pnl at each point

Response:
    [
      { "closed_at": "2026-04-01T12:02:30Z", "pnl": 0.14,  "cumulative_pnl": 0.14,  "balance": 10000.14 },
      { "closed_at": "2026-04-01T12:05:10Z", "pnl": -1.10, "cumulative_pnl": -0.96, "balance": 9999.04 }
    ]

── FRONTEND: app-trades (TRADES view tab)  ─────────────────────────────────────

ngOnInit():
    await Promise.all([
        fetch('/api/trades?limit=200')    → this.trades
        fetch('/api/analytics')           → this.metrics (stats bar)
    ])

ngAfterViewInit():
    initEquityChart()    ← LightweightCharts area series, dark theme
    loadEquityCurve()    ← fetch /api/equity-curve → equitySeries.setData()

Stats bar rendered from this.metrics.usdt_metrics:
    BALANCE | P&L | WIN RATE | PROFIT FACTOR | FEES | MAX DD | AVG DURATION

Trade table rows coloured by status:
    CLOSED_TP   → green left border (row-win)
    CLOSED_SL   → red left border (row-loss)
    INVALIDATED → gray, 0.7 opacity (row-invalidated)
    ACTIVE      → accent blue left border (row-active)
```

---

## Docker Infrastructure & Container Networking

### Container Inventory

We run **3 Docker containers** in development. Each has a distinct role:

| # | Container Name | Image | Role | Exposed Port |
|---|---|---|---|---|
| 1 | `pyprophet-dev-container` | `mcr.microsoft.com/devcontainers/python:1-3.12-bullseye` | **Dev Environment** — VS Code attaches here. Runs `uvicorn`, Python, Node.js, Angular CLI. Your code lives here. | `8000` (FastAPI), `4200` (Angular) |
| 2 | `pyprophet-db-1` | `postgres:15` | **Database** — PostgreSQL instance storing `app_signals` and `user_trades` tables. | `5433 → 5432` (host → container) |
| 3 | `pyprophet-pgadmin-1` | `dpage/pgadmin4` | **DB Admin UI** — Web GUI for inspecting PostgreSQL tables/rows. | `5050 → 80` (host → container) |

### Who Creates What

```
docker-compose.yml     →  Creates containers 2 and 3 (db + pgadmin)
                           Network created: pyprophet_default

devcontainer.json      →  Creates container 1 (dev environment)
                           Joins network: pyprophet_default (via --network runArg)
```

### Network Topology

All 3 containers sit on a single Docker bridge network called `pyprophet_default`. This allows them to reference each other by **service name** instead of IP address.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                      Docker Network: pyprophet_default                       │
│                      Driver: bridge                                          │
│                                                                              │
│   ┌─────────────────────────┐                                                │
│   │  pyprophet-dev-container│                                                │
│   │  (VS Code Dev Container)│                                                │
│   │                         │                                                │
│   │  Runs:                  │       DNS: "db" resolves to 172.18.0.x         │
│   │   • uvicorn (port 8000) │──────────────────────┐                         │
│   │   • ng serve (port 4200)│                      │                         │
│   │                         │                      │                         │
│   │  Connects via:          │                      │                         │
│   │   postgresql+asyncpg:// │                      │                         │
│   │     pyprophet_user:     │                      │                         │
│   │     pyprophet_password  │                      │                         │
│   │     @db:5432/           │                      │                         │
│   │     pyprophet_db        │                      │                         │
│   └─────────────────────────┘                      │                         │
│                                                    │                         │
│   ┌─────────────────────────┐                      │                         │
│   │  pyprophet-db-1         │◄─────────────────────┘                         │
│   │  (PostgreSQL 15)        │                                                │
│   │                         │◄─────────────────────┐                         │
│   │  Internal port: 5432    │                      │                         │
│   │  Host-mapped:   5433    │                      │                         │
│   └─────────────────────────┘                      │                         │
│                                                    │                         │
│   ┌─────────────────────────┐                      │                         │
│   │  pyprophet-pgadmin-1    │──────────────────────┘                         │
│   │  (pgAdmin 4)            │   Connects to "db:5432" via internal network   │
│   │                         │                                                │
│   │  Internal port: 80      │                                                │
│   │  Host-mapped:   5050    │                                                │
│   └─────────────────────────┘                                                │
│                                                                              │
└──────────────────────────────────────────────────────────────────────────────┘
        │              │              │
        │ :8000        │ :5433        │ :5050
        ▼              ▼              ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                         HOST MACHINE (Windows 11)                            │
│                         Docker Desktop for Windows                           │
│                                                                              │
│   Browser access:                                                            │
│     http://localhost:8000      →  FastAPI (Swagger docs at /docs)             │
│     http://localhost:4200      →  Angular frontend                            │
│     http://localhost:5050      →  pgAdmin web GUI                             │
│     localhost:5433             →  Direct PostgreSQL access (e.g. DBeaver)     │
│                                                                              │
│   VS Code:                                                                   │
│     "Dev Containers: Reopen in Container"                                    │
│     Attaches to pyprophet-dev-container                                      │
│     Terminal runs inside the Linux container                                  │
└──────────────────────────────────────────────────────────────────────────────┘
```

### How VS Code Connects (Dev Container Workflow)

```
1. Developer opens PyProphet folder in VS Code on Windows
        │
2. VS Code detects .devcontainer/devcontainer.json
        │
3. Prompt: "Reopen in Container" → User clicks yes
        │
4. Docker Desktop creates pyprophet-dev-container:
        │   Image: mcr.microsoft.com/devcontainers/python:1-3.12-bullseye
        │   Network: pyprophet_default (--network flag in runArgs)
        │   Volume-mounts: D:\Personal\Projects\PyProphet → /workspaces/PyProphet
        │
5. postCreateCommand executes:
        │   pip install -r requirements.txt
        │   (installs FastAPI, pandas, pandas_ta, SQLAlchemy, etc.)
        │
6. VS Code Server installs inside the container:
        │   Extensions: Python, Pylance, Black formatter
        │
7. VS Code terminal is now a Linux bash shell INSIDE the container
        │   pwd → /workspaces/PyProphet
        │   python --version → 3.12.x
        │
8. Developer runs:
        uvicorn backend.main:app --reload     (starts FastAPI on :8000)
        cd frontend && npx ng serve           (starts Angular on :4200)
        │
9. forwardPorts: [8000, 5432, 4200] in devcontainer.json
        VS Code automatically tunnels these ports from container → host
        So http://localhost:8000 on Windows reaches the container's :8000
```

### Key Networking Lessons Learned

| Problem | Root Cause | Solution |
|---|---|---|
| `Name or service not known` | Dev container was on the default `bridge` network, not `pyprophet_default` | Added `--network pyprophet_default` to `devcontainer.json` `runArgs` |
| `TimeoutError` (SSL handshake) | `asyncpg` tries SSL by default; Postgres container has no SSL cert | Changed DB URL hostname to `db:5432` (same network, no SSL needed) |
| pgAdmin crash loop | `admin@pyprophet.local` rejected — `.local` is a reserved DNS domain | Changed to `admin@pyprophet.com` |
| `ModuleNotFoundError: No module named 'app'` | Missing `__init__.py` files in Python package directories | Created `__init__.py` in `backend/`, `backend/api/`, `backend/services/`, `backend/crons/` |

---

### How This Changes in Production

In production, the dev container disappears. The FastAPI backend becomes its own standalone Docker container with a proper `Dockerfile`.

```
DEVELOPMENT (current)                          PRODUCTION (future)
─────────────────────                          ─────────────────────

┌──────────────────────┐                       ┌───────────────────────┐
│ pyprophet-dev-        │                       │ pyprophet-backend     │
│ container             │                       │ (custom Dockerfile)   │
│                       │                       │                       │
│ • Source code mounted │                       │ • Source code BAKED   │
│   as a Docker volume  │                       │   INTO the image      │
│ • pip install on boot │                       │ • pip install during   │
│ • uvicorn --reload    │                       │   docker build        │
│ • Manual start/stop   │                       │ • gunicorn + uvicorn  │
│                       │                       │   workers             │
│ • Angular dev server  │                       │ • Angular is ng build │
│   (port 4200)         │                       │   → static files      │
└──────────────────────┘                       │   served by Nginx     │
                                               └───────────────────────┘

┌──────────────────────┐                       ┌───────────────────────┐
│ pyprophet-db-1        │                       │ Managed PostgreSQL    │
│ (postgres:15)         │                       │ (AWS RDS / Supabase)  │
│                       │                       │                       │
│ • Data in Docker vol  │                       │ • Auto-backups        │
│ • No backup strategy  │                       │ • HA replication      │
│ • Single instance     │                       │ • Connection pooling  │
└──────────────────────┘                       └───────────────────────┘

┌──────────────────────┐                       ┌───────────────────────┐
│ pyprophet-pgadmin-1   │                       │ REMOVED               │
│ (pgAdmin 4)           │                       │ (replaced by RDS      │
│                       │                       │  console or DBeaver   │
│ • Dev-only tool       │                       │  VPN connection)      │
└──────────────────────┘                       └───────────────────────┘

NETWORK:                                       NETWORK:
  pyprophet_default (bridge)                     VPC private subnet
  All containers on same bridge                  Backend + DB in
                                                 same private network
                                                 Nginx reverse proxy
                                                 with SSL termination
                                                 on public subnet
```

**Key production changes:**

| Aspect | Development | Production |
|---|---|---|
| **Backend startup** | `uvicorn backend.main:app --reload` | `gunicorn -w 4 -k uvicorn.workers.UvicornWorker backend.main:app` |
| **Frontend** | `ng serve` (live dev server on :4200) | `ng build --configuration=production` → static files served by Nginx |
| **Database** | Docker container `postgres:15` on local volume | Managed service (AWS RDS / Supabase) with auto-backups and replication |
| **pgAdmin** | Runs as a container for visual DB inspection | Removed entirely — use cloud console or VPN + DBeaver |
| **Networking** | Docker bridge network `pyprophet_default` | AWS VPC private subnets with security groups |
| **SSL** | None (all HTTP) | Nginx reverse proxy with Let's Encrypt SSL termination |
| **Scaling** | Single instance of everything | Kubernetes pods or ECS tasks with auto-scaling |
| **Code delivery** | Volume-mounted from host for hot reload | Baked into Docker image via `COPY . /app` in Dockerfile |
