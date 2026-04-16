# 🖥️ PyProphet Frontend — Angular 19 Dashboard

Real-time trading dashboard built on **Angular 19** with **TradingView lightweight-charts**. Renders live BTC/USDT candlestick data, dynamic indicator overlays, algorithmic signal cards, and backend log streams in a 3-panel resizable layout.

---

## Quick Start

```bash
# Inside the dev container (or with Node.js 20+ installed):
cd frontend
npm install
ng serve
```

Open `http://localhost:4200`. The backend must be running on `http://localhost:8000` for full functionality.

---

## Architecture

### Panel Layout (`angular-split`)

The dashboard uses `angular-split` for drag-to-resize panels:

```
┌────────────────────────────────────────────────────────┐
│  app-chart (60%)           │  app-chat (40%)           │
│  Candlestick + Volume      │  Signal cards + Trade      │
│  + Dynamic MA Overlays     │  Input + Scoring           │
│                            ├────────────────────────────│
│                            │  app-logs (scrollable)     │
│                            │  Dark terminal view        │
└────────────────────────────┴────────────────────────────┘
```

### Components

| Component | Selector | Responsibility |
|---|---|---|
| **Chart** | `app-chart` | TradingView `lightweight-charts` — candles, volume histogram, price lines (Entry/TP/SL), dynamic Moving Average line series |
| **Chat** | `app-chat` | Signal cards rendered on `pyprophet-signal` custom events, trade execution form |
| **Logs** | `app-logs` | Live terminal — accepts `/ws/logs` WebSocket stream, auto-scrolls with smart pause |

---

## Data Sources

| Source | Connection | Purpose |
|---|---|---|
| Binance WebSocket | `wss://stream.binance.com:9443/ws/btcusdt@kline_{interval}` | Zero-latency chart tick painting |
| Backend WebSocket | `ws://localhost:8000/ws/dashboard` | Signal packets + `indicator_update` live MA values |
| Backend WebSocket | `ws://localhost:8000/ws/logs` | Scoring engine log stream |
| Backend REST | `GET /api/config/indicators` | Dynamic indicator checkbox schema (`indicators.json`) |
| Backend REST | `GET /api/klines?symbol=&interval=&limit=` | Historical candles with pre-computed indicator values |

---

## Dynamic Indicators

The chart component **dynamically renders** Moving Average overlays based on `indicators.json`:

1. On load, Chart fetches `GET /api/config/indicators` → receives the JSON schema
2. For each indicator, `chart.addLineSeries()` is called with the configured color/width
3. Checkboxes are auto-generated via Angular `@for` loop — no template changes needed
4. Historical indicator data arrives embedded in `/api/klines` response
5. Live updates arrive as `indicator_update` packets via `/ws/dashboard`

**To add/remove/modify indicators, edit `indicators.json` in the project root. Zero frontend code changes required.**

---

## Key Dependencies

| Package | Version | Purpose |
|---|---|---|
| `lightweight-charts` | ^5.0 | TradingView chart library |
| `angular-split` | ^19.0 | Resizable panel layout |
| `@angular/core` | ^19.2 | Angular framework |

---

## Startup Command

The default `uvicorn backend.main:app --host 0.0.0.0 --port 8000` starts the Python engine. The Angular dev server runs independently via `ng serve` on port 4200.
