# Frontend Architecture

This document specifies how the Angular frontend at [frontend/](frontend/) is structured, how data flows from the backend into the UI, and how state should be managed going forward. It is the contract that future changes are measured against.

The current code only partially conforms — the gaps are called out in **§6 Known Issues** and the **migration plan** at the end.

---

## 1. Goals & Non-Goals

**Goals**
- One source of truth per fact. The same value must never live in two places.
- Push beats pull. Use the existing WebSocket(s) for anything the backend already broadcasts; never poll.
- REST is mount-time + user-action only. No background timers re-fetching `/api/...`.
- Components are dumb consumers. They subscribe to streams and render. They never `fetch()` or `new WebSocket()` directly.
- State survives tab switches without keeping components mounted via `[hidden]` hacks.
- Bounded memory: every accumulator (feed, logs, history) has an explicit cap.

**Non-goals**
- No global state framework (NgRx/Akita). Plain Angular DI + RxJS `BehaviorSubject` is enough at this size.
- No SSR/hydration concerns. The app is a client-side dashboard.
- No router-driven state. Tabs are a single `activeView` field on `App`.

---

## 2. Backend Channels (Reality on the Wire)

Verified against the actual code, not assumed.

### 2.1 WebSocket `ws://localhost:8000/ws/dashboard`
Source: [backend/api/ws.py](backend/api/ws.py), broadcaster: [backend/services/ingestion.py](backend/services/ingestion.py).

Two payload shapes coexist on this single socket:

| Trigger | Shape | Notes |
|---|---|---|
| Signal emission ([ingestion.py:464-481](backend/services/ingestion.py#L464-L481)) | `{ id, pair, direction, score, entry, tp, sl, signal_tier, exit_strategy, brain_mode, exchange_mode, amount_usdt, quantity, trade_duration_s, emitted_at }` (no `type` field) | One per emitted signal/trade. Authoritative. |
| Per-cycle layer update ([ingestion.py:290-314](backend/services/ingestion.py#L290-L314)) | `{ type: "layer_update", price, timestamp, liq_zones? }` | Currently dropped by the FE. |

**Not broadcast today (gap):** trade closes (TP / SL / TRAIL / INVALIDATED). Backend only logs and writes DB. The FE infers "trade ended" via the duration-based stale eviction.

### 2.2 WebSocket `ws://localhost:8000/ws/logs`
Plain text log lines, one per message ([backend/api/logger_ws.py](backend/api/logger_ws.py)).

### 2.3 REST endpoints in active use

| Endpoint | Method | Used by | Cadence |
|---|---|---|---|
| `/api/mode` | GET, PATCH | `mode-control`, `trades` | mount + on user toggle |
| `/api/trades?limit=200` | GET | `trades` | mount + manual refresh |
| `/api/analytics` | GET | `trades` | mount + manual refresh |
| `/api/equity-curve` | GET | `trades` | mount + manual refresh |
| `/api/klines?symbol&interval&limit` | GET | `chart` | mount + interval change |
| `/api/backtest/report` | GET | `backtest` | mount + manual refresh |
| `/api/backtest/sessions` | GET | `backtest` | mount |

### 2.4 Third-party
- `wss://stream.binance.com:9443/ws/btcusdt@kline_<interval>` — live candle stream consumed directly by `chart`.

---

## 3. Frontend Component Inventory & Responsibilities

```
App  (root shell, tab switcher)
├─ ModeControl        (top bar — brain/exchange toggles)
└─ View (one of)
   ├─ Chart panel
   │   ├─ Chart       (candles + price-line overlays)
   │   ├─ Chat        (Signal Feed — live signal cards)
   │   └─ Logs        (terminal)
   ├─ Trades          (active trades, history, equity, analytics)
   └─ Backtest        (Section 16 report)
```

### 3.1 [App](frontend/src/app/app.ts)
**Owns:** `activeView`. Eager-injects `LiveTradesService` so the dashboard WS opens at app start regardless of which tab mounts first.
**Renders:** `ModeControl` + the active view.
**State boundary:** none — pure shell.

### 3.2 [ModeControl](frontend/src/app/mode-control/mode-control.ts)
**Owns:** the visual mode toggle.
**Reads:** current mode.
**Writes:** mode via PATCH.
**Today:** holds its own `state` and re-fetches `/api/mode` on its own. Should read from `ModeStore` (§4.3) so changes propagate to other consumers.

### 3.3 [Chart](frontend/src/app/chart/chart.ts)
**Owns:** the lightweight-charts instance, candle / volume series, per-trade price-line overlays (entry / TP / SL).
**Reads:** Binance candles (WS + REST historical), `SignalStore.liveTrades$` (§4.2).
**Writes:** nothing.
**Local state:** `selectedInterval`, `wsConnected`, `tradeLines` map.

### 3.4 [Chat](frontend/src/app/chat/chat.ts) — "Signal Feed"
**Owns:** the scrolling list of signal cards with TTL bars.
**Reads:** `SignalStore.feed$` (§4.2) — bounded, deduped, stale-evicted.
**Writes:** nothing.
**Today:** uses a parallel `messages[]` array fed by a `window.dispatchEvent('pyprophet-signal')` hack and recomputes `_emittedAtMs` / `_durationMs` itself. See **§6 Known Issues**.

### 3.5 [Logs](frontend/src/app/logs/logs.ts)
**Owns:** the rolling 200-line terminal buffer.
**Reads:** `LogStore.lines$` (§4.6).
**Writes:** nothing.
**Today:** holds its own WebSocket and reconnect logic. Lift into `LogsWsService` (§4.1).

### 3.6 [Trades](frontend/src/app/trades/trades.ts)
**Owns:** the active-trades grid, history table, equity chart.
**Reads:** `TradeHistoryStore.{trades, analytics, equity}$`, `ModeStore.state$`.
**Writes:** triggers `TradeHistoryStore.refresh()` on the manual button.
**Today:** keeps itself mounted via `[hidden]` so its data survives tab switches. After the migration the store is the cache, the component can mount/unmount freely.

### 3.7 [Backtest](frontend/src/app/backtest/backtest.ts)
**Owns:** the Section 16 report view.
**Reads:** `BacktestStore.{report, sessions}$`.
**Writes:** triggers `BacktestStore.refreshReport()`.

---

## 4. State-Management Layer

State lives in **services**, not components. Every service is `providedIn: 'root'` (single instance, lives for the app's lifetime). Components inject and subscribe; that's the only contract.

The layer is split into **connections**, **stores**, and the **clock**.

```
┌─────────────────────────────────────────────────────────┐
│                       Components                        │
│  Chart   Chat   Logs   Trades   Backtest   ModeControl │
└────────────┬─────────────┬─────────┬──────────┬─────────┘
             │subscribe    │subscribe│subscribe │subscribe
┌────────────▼─────────────▼─────────▼──────────▼─────────┐
│                        Stores                           │
│  SignalStore  ModeStore  TradeHistoryStore              │
│  BacktestStore   LogStore                               │
└────────────┬─────────────────────────┬──────────────────┘
             │ ingests                 │ on demand
┌────────────▼──────────────────┐  ┌───▼─────────────────┐
│      Connection layer         │  │     REST client     │
│  DashboardWsService           │  │   (fetch wrapper)   │
│  LogsWsService                │  └─────────────────────┘
│  ReconnectingWebSocket (base) │
└───────────────────────────────┘
             │
             ▼
       ws://localhost:8000/ws/...
```

Plus `ClockService.tick$` — a single 1 Hz observable replacing the per-component `setInterval` for countdown UI.

### 4.1 Connection Layer

#### `ReconnectingWebSocket<T>` (base)
- Owns one `WebSocket`.
- `messages$: Observable<T>` (multicasted).
- `connected$: Observable<boolean>`.
- Exponential backoff reconnect (1 s → 2 s → 4 s → … → 10 s cap).
- Closes cleanly on `ngOnDestroy` of the singleton (i.e. effectively never until app teardown).

#### `DashboardWsService extends ReconnectingWebSocket<DashboardEvent>`
- URL: `ws://localhost:8000/ws/dashboard`.
- Demultiplexes by payload shape into:
  - `signals$` — emission payloads (no `type` field).
  - `layers$` — `{type: "layer_update", ...}` (currently no consumer; reserved).
- **Important:** does NOT keep a buffer. Replay/storage is the store's job.

#### `LogsWsService extends ReconnectingWebSocket<string>`
- URL: `ws://localhost:8000/ws/logs`.
- Emits raw lines on `lines$`.

### 4.2 `SignalStore`

The single owner of "what signals/trades has the backend emitted recently". Replaces today's `LiveTradesService`.

```ts
interface LiveTrade {
  id: number;
  direction: 'LONG' | 'SHORT';
  signal_tier: 'EXTENDED' | 'STRONG' | 'SCALP';
  pair: string;
  entry: number;
  tp: number | null;
  sl: number;
  score: number;
  amount_usdt?: number;
  brain_mode?: string;
  exchange_mode?: string;
  ob_imbalance?: number;
  tick_momentum?: number;
  // anchors
  emittedAtMs: number;       // server-derived
  receivedAtMs: number;      // client-derived (used for countdowns to avoid clock skew)
  durationMs: number;
  // derived (recomputed on each clock tick)
  remainingMs: number;
  progressPct: number;       // 0–100
  isStale: boolean;
}
```

**Inputs**
- `DashboardWsService.signals$` → `upsert(payload)`.

**Internal data**
- `Map<id, LiveTrade>` — the canonical store.
- `feedOrder: number[]` — insertion order (oldest → newest), for the chat feed.

**Outputs**
- `liveTrades$: Observable<LiveTrade[]>` — currently active (not stale), capped at `MAX_ACTIVE = 6`, used by **chart overlay logic only** (price lines).
- `feed$: Observable<LiveTrade[]>` — full feed view (active + recently stale), capped at `FEED_MAX = 100`, used by **chat (Signal Feed)**.
- `latest$: Observable<LiveTrade | null>` — convenience for "what was the most recent signal".

**Invariants**
1. **Dedup by `id`.** `upsert(payload)` replaces an existing trade with the same id; it never appends a duplicate.
2. **Bounded.** Both `liveTrades$` (≤ MAX_ACTIVE) and `feed$` (≤ FEED_MAX) drop oldest when capacity is exceeded.
3. **Stale eviction.** A trade is `isStale = true` when `remainingMs <= 0`. It is fully evicted from `liveTrades$` immediately (price lines come off the chart) and from `feed$` after `STALE_LINGER_MS = 15_000` ms (so the user sees a "STALE" card briefly).
4. **Anchored to client receive time, not server emit time.** `remainingMs = durationMs - (now - receivedAtMs)`. Guards against client-side clock skew vs server.
5. **Tick-driven recomputation.** `ClockService.tick$` (1 Hz) drives `recomputeDerived()`, which updates `remainingMs / progressPct / isStale` and emits new snapshots through `liveTrades$` / `feed$`.

**Lifecycle**
- Constructed eagerly by `App`'s injection so the WS connects on boot.
- `ngOnDestroy`: tear down the tick subscription. (Effectively never fires.)

### 4.3 `ModeStore`

```ts
interface ModeState {
  brain_mode: 'pandas' | 'claude' | 'random';
  exchange_mode: 'testnet' | 'live';
  valid_brain_modes: string[];
  valid_exchange_modes: string[];
}
```

**Inputs:** `setMode(brain, exchange)` → `PATCH /api/mode`.
**Outputs:** `state$: BehaviorSubject<ModeState | null>`, `error$: Observable<string>`.
**Behaviour:**
- Mount-time `GET /api/mode` once, cache in `state$`.
- After a successful PATCH, optimistically update `state$` from the response body. No re-fetch.
- No polling.
- Both `ModeControl` and `Trades` subscribe to `state$` → no duplicate fetches, no drift.

### 4.4 `TradeHistoryStore`

Owns the trades-tab cache.

```ts
interface TradesSnapshot {
  trades: Trade[];           // last N (limit=200)
  totalTrades: number;
  activeTrades: Trade[];     // derived: trades.filter(status=ACTIVE)
  metrics: UsdtMetrics;
  breakdown: TradeBreakdown;
  winRate: number;
  closedCount: number;
  equityCurve: EquityPoint[];
  loadedAt: number;
  loading: boolean;
  error: string | null;
}
```

**Inputs**
- `refresh()` — parallel fetch of `/api/trades`, `/api/analytics`, `/api/equity-curve`. Updates `snapshot$`.
- `subscribeToSignalStream()` — appends emission events into `activeTrades` optimistically (so a fresh signal shows up without waiting for the user to click refresh). When `SignalStore` evicts the trade as stale, the store flags `needsRefresh = true` and the UI surfaces a small "refresh recommended" hint.

**Outputs:** `snapshot$: BehaviorSubject<TradesSnapshot>`.

**Behaviour**
- Mount-time `refresh()` if `loadedAt === 0`.
- User-driven `refresh()` on the toolbar button.
- **No polling.** The 1 s timer that was used for live duration UI is replaced by `ClockService.tick$`.
- Survives tab switches: data stays in the store while the component unmounts.
- **Future:** when the backend gains a trade-close broadcast (§6), this store consumes it and drops the optimistic active-trade row, with no REST round-trip.

### 4.5 `BacktestStore`

```ts
interface BacktestState {
  report: BacktestReport | null;
  sessions: SessionSummary[];
  loading: boolean;
  error: string | null;
}
```

**Inputs:** `refreshReport()`, `refreshSessions()`.
**Outputs:** `state$`.
**Behaviour:** mount-time fetch; user-driven refresh; no polling; cached across tab switches.

### 4.6 `LogStore`

**Inputs:** `LogsWsService.lines$` → `append(line)`.
**Outputs:** `lines$: Observable<string[]>` (bounded ring, max 200), `connected$`.
**Behaviour:** drops oldest beyond 200. The component just renders.

### 4.7 `ClockService`

```ts
tick$: Observable<number>;   // emits Date.now() every 1000 ms
```

Single source for any "1 Hz UI refresh". Replaces three independent `setInterval` calls today. Components either subscribe directly (and use OnPush + `markForCheck` on tick) or rely on stores that already use it for derived recomputation.

---

## 5. Data Flow — Worked Examples

### 5.1 New signal arrives
1. Backend emits via `manager.broadcast(payload)` on `/ws/dashboard`.
2. `DashboardWsService` parses → emits on `signals$`.
3. `SignalStore.upsert(payload)` builds a `LiveTrade`, replaces or inserts in the map, trims caps, emits new snapshots on `liveTrades$` and `feed$`.
4. `Chart` (subscribed to `liveTrades$`) reconciles its price-line map: removes lines for trades no longer present, adds lines for new ids.
5. `Chat` (subscribed to `feed$`) renders the new card at the top of the feed.
6. `TradeHistoryStore.subscribeToSignalStream()` optimistically pushes the new trade into `activeTrades` so the Trades tab reflects it without a refresh.

No window events. No polling. No duplicate stores.

### 5.2 Tick — countdown updates
1. `ClockService.tick$` fires (1 Hz).
2. `SignalStore.recomputeDerived()` walks the map, updates `remainingMs / progressPct / isStale`, evicts trades whose stale linger has elapsed, and emits.
3. `Chart` and `Chat` subscriptions receive the new snapshot. With `ChangeDetectionStrategy.OnPush` + `async` pipe (or `markForCheck()`), the bars and TTL labels redraw.

### 5.3 User switches mode
1. `ModeControl` calls `ModeStore.setMode(brain, exchange)`.
2. `ModeStore` does `PATCH /api/mode`, updates `state$` from the response.
3. `Trades` (subscribed to `state$`) re-renders the mode pill. No second `/api/mode` fetch.
4. Backend, on mode change, will start emitting signals tagged with the new `brain_mode / exchange_mode`. Existing live trades retain their original tags.

### 5.4 User opens the Trades tab for the first time
1. `Trades` mounts, subscribes to `TradeHistoryStore.snapshot$`.
2. If `loadedAt === 0`, store calls `refresh()` (4 endpoints in parallel).
3. UI shows "Loading..." until snapshot resolves.
4. On subsequent tab switches, snapshot is cached → instant render. The user can press refresh to repull.

### 5.5 WebSocket disconnects
1. `DashboardWsService` sees `onclose`, sets `connected$ = false`, schedules reconnect with backoff.
2. `SignalStore` keeps existing trades; `ClockService` keeps ticking, so cards naturally age out.
3. UI surfaces a small "disconnected" indicator (read from `connected$`).
4. On reconnect, the FE has missed any signals fired during the outage — there is no replay. Acceptable: signals are short-lived; user can hit Trades' refresh to see anything that closed during the gap.

---

## 6. Known Issues (and how the new architecture fixes them)

| # | Issue today | Fix |
|---|---|---|
| 1 | [chat.ts:316](frontend/src/app/chat/chat.ts#L316) `messages.push(...)` — no dedup by id | `SignalStore.feed$` upserts by id |
| 2 | `messages[]` grows unbounded | `feed$` capped at `FEED_MAX = 100` |
| 3 | STALE cards never evicted in chat | `feed$` drops trades after `STALE_LINGER_MS` (matches chart) |
| 4 | Two parallel stores (chat's `messages` vs `LiveTradesService`) communicating via `window.dispatchEvent` | One `SignalStore`; both Chart and Chat subscribe to it; window event removed |
| 5 | `TIER_FALLBACK_S` constant duplicated in chat and service | Moved into `SignalStore` only |
| 6 | Trades tab kept mounted via `[hidden]` to preserve state | `TradeHistoryStore` is the cache; tab can mount/unmount freely |
| 7 | Three independent 1 Hz `setInterval` calls (chart service, chat, trades) | One `ClockService.tick$` |
| 8 | `Logs` opens its own WS with bespoke reconnect | `LogsWsService` + shared `ReconnectingWebSocket` base |
| 9 | `ModeControl` and `Trades` each fetch `/api/mode` independently | `ModeStore` is the only fetcher; both subscribe to `state$` |
| 10 | TTL countdown anchored to `emitted_at` (server time) → vulnerable to client clock skew | Anchor to `receivedAtMs` (client time) |
| 11 | No way for the FE to know a trade closed early (TP/SL/TRAIL hit before duration) | **Backend gap.** Recommend adding a `trade_close` broadcast on `/ws/dashboard`; until then, use stale-eviction + Trades manual refresh |

---

## 7. Re-Verification — Edge Cases

The design above was checked against:

- **Same `id` re-emitted.** `SignalStore.upsert(id)` replaces in-place in the map; `feed$` reflects the update without a duplicate card. ✓
- **WebSocket flap.** Trades age out via tick-driven eviction even with no fresh data. On reconnect, no replay needed for active state. Trades-tab refresh covers history backfill. ✓
- **Tab unmount/remount.** Stores are `providedIn: 'root'` → component lifecycle does not affect data lifetime. ✓
- **Trade closed before duration elapses.** Documented as known limitation in §6 #11; mitigated by user-triggered refresh. The architectural fix is a backend broadcast.
- **Clock skew between server and client.** Avoided by anchoring countdowns to `receivedAtMs`. The server-side `emitted_at` is kept as metadata for display only.
- **High-frequency signal storms.** Bounded buffers + OnPush + `trackBy: trade.id` in `*ngFor`. The chart price-line reconciliation is O(active) which is ≤ MAX_ACTIVE = 6.
- **Mode flipped during an active trade.** The trade carries its own `brain_mode / exchange_mode` snapshot — display stays consistent. New signals start using the new mode.
- **Backtest report is large.** Cached in store, fetched on demand only. No polling.
- **Two browser tabs open.** Each tab is independent — that's fine; the backend broadcasts to all WS subscribers, so both tabs see the same live trades.

No silent assumptions were left in. Any item that depends on a backend change is flagged as a backend gap, not hidden behind frontend cleverness.

---

## 8. The Rules (Cheat Sheet)

For anyone touching the frontend after this:

1. **No `setInterval` that calls a REST endpoint.** Ever. If you think you need one, you're missing a WS message — request it.
2. **No `new WebSocket(...)` outside a `*WsService`.**
3. **No `fetch(...)` outside a store.** Components use `store.refresh()` or `store.someAction()`.
4. **No `window.dispatchEvent` for cross-component comms.** Use a service stream.
5. **Components are `ChangeDetectionStrategy.OnPush` + `async` pipe** wherever possible. If you must call `markForCheck()`, scope it to the smallest component.
6. **Every list bound to `*ngFor` has a `trackBy`** keyed on a stable id.
7. **Every accumulator in a store has a documented cap** (e.g. `FEED_MAX`, `LOG_MAX`).
8. **Server values ≠ client clock.** Anchor any countdown to `Date.now()` at receive time, not to a server timestamp string.

---

## 9. Migration Plan (Incremental — Each Step Ships Independently)

Each step is a small PR that leaves the app working end-to-end.

1. **Introduce `ClockService`.** Replace the `setInterval` in `LiveTradesService`, `Chat`, and `Trades` with a single subscription. No behavioural change.
2. **Rename / refactor `LiveTradesService` → `SignalStore`.** Add `feed$`, dedup-by-id, cap, stale linger consistent with the chart. No new component yet.
3. **Switch `Chat` to subscribe to `SignalStore.feed$`.** Delete `messages[]`, the local `_emittedAtMs / _durationMs` math, and the `pyprophet-signal` window event. Drop the duplicate `TIER_FALLBACK_S` constant. Closes issues #1–#5, #10.
4. **Extract `ModeStore`.** Migrate `ModeControl` and `Trades` to it. Closes #9.
5. **Extract `TradeHistoryStore`.** Move all `fetch` calls out of [trades.ts](frontend/src/app/trades/trades.ts). Remove the `[hidden]` workaround in [app.html](frontend/src/app/app.html) — let the tab unmount cleanly. Closes #6.
6. **Extract `ReconnectingWebSocket` base + `LogsWsService` + `LogStore`.** Slim `Logs` to a renderer. Closes #8.
7. **Extract `BacktestStore`.** Slim `Backtest` to a renderer.
8. **(Backend)** Add a `trade_close` broadcast on `/ws/dashboard`; have `SignalStore` and `TradeHistoryStore` consume it. Closes #11.

---

## 10. File Layout (Target)

```
frontend/src/app/
├─ app.ts / app.html / app.config.ts
├─ chart/    chat/    logs/    trades/    backtest/    mode-control/
└─ core/
   ├─ ws/
   │  ├─ reconnecting-websocket.ts
   │  ├─ dashboard-ws.service.ts
   │  └─ logs-ws.service.ts
   ├─ stores/
   │  ├─ signal.store.ts
   │  ├─ mode.store.ts
   │  ├─ trade-history.store.ts
   │  ├─ backtest.store.ts
   │  └─ log.store.ts
   ├─ time/
   │  └─ clock.service.ts
   └─ http/
      └─ api-client.ts        // thin fetch wrapper with base URL + error normalization
```

`live-trades.service.ts` is removed once `SignalStore` is in place.
