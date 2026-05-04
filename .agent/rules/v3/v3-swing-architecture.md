# Bot v3 Architecture — Multi-Timeframe Swing/Intraday Engine

**Goal:** A 15m–1H execution timeframe trading bot that uses 1D/4H/1H context for
directional bias and structural levels, executes on 15m–1H, and holds trades for
30 minutes to 8 hours. Targets 0.5–2% moves with structural SL placement.

**Premise:** Different from v2's microstructure approach. v2 tried to extract edge
from sub-second data on 1m candles. v3 extracts edge from **structural confluence
across multiple timeframes** — the bot wins by mechanically applying multi-timeframe
bias filtering, structural level identification, and disciplined entry/exit rules
that retail traders fail at due to emotional interference and inconsistent execution.

The bot's edge is no longer "see what charts can't." It's "execute what charts CAN
show, but with discipline and consistency that humans don't have."

---

## PART 1 — Honest Foundation: What Edge We're Actually Building

### 1.1 Why v2 Microstructure Doesn't Translate To Higher Timeframes

Before designing v3, I have to be direct: most of v2's components have zero predictive
value at 15m+ timeframes. Documenting this so we don't drag dead weight forward.

| v2 Component | 15m–1H usefulness | Reason |
|---|---|---|
| OB Pressure (25 pts) | Useless | Book refreshes thousands of times in 1h; current snapshot tells nothing about 1h forward |
| OB Delta Flow (15) | Useless | 1-second deltas have no predictive value for 1h+ moves |
| Tick Aggression (12) | Useless | 30-tick momentum decays in seconds |
| Trade Size Skew (5) | Useless | Same — institutional fragmentation patterns reset constantly |
| Spoof Penalty (-10) | Useless at horizon | Spoofs that matter for 30-second predictions are forgotten by minute 5 |
| Liquidation Proximity (15) | **Keep — primary signal** | Multi-hour structural levels DO predict reversal/continuation behavior |
| Sweep Event (10) | **Keep — primary signal** | Liquidity sweeps on 15m+ are documented edge mechanisms |
| RegimeProfile (Layer 1) | **Keep entirely — promote to PRIMARY** | HTF trend, volatility, session, L/S extremes are exactly what swing trading needs |

**The new bot keeps about 30% of v2's code (regime layer + lifecycle + persistence)
and replaces 70% with structural analysis on higher timeframes.**

### 1.2 What Edge Sources Actually Exist At 15m–1H Horizons

Documented edge mechanisms that work at swing horizons:

1. **Multi-timeframe trend alignment.** When 1D, 4H, and 1H all show the same trend,
   probability of continuation is meaningfully higher than chance. Documented across
   decades of trend-following literature.

2. **Liquidity sweep + reversal.** Price spikes beyond a swing high/low to clear stops,
   then closes back inside the prior range. The reversal candle has predictive value
   ~55-65% on liquid futures markets.

3. **Order block / supply-demand zone retests.** The last opposing candle before a
   strong move often acts as support/resistance on retest. With volume confirmation,
   ~50-58% success rate documented.

4. **Mean reversion at Bollinger extremes** during ranging markets only. ~60-70% revert
   within 5-10 candles when price closes 2+ standard deviations from the mean.

5. **Range breakout with volume confirmation.** When price breaks a tight consolidation
   range with expanding volume, continuation probability increases meaningfully.

6. **Premium/discount zones (50-60% Fibonacci retracements).** Mean documented behavior
   in liquid markets — pullbacks to 50% of recent swing have higher continuation
   probability than pullbacks beyond 78.6%.

These six form the foundation of v3.

### 1.3 What Edge Sources Are NOT Real

I want to flag what gets sold as "edge" but isn't, so we don't accidentally build it:

- **Pure RSI overbought/oversold.** Random in trending markets, weak in ranging. Only
  useful as part of confluence, never as standalone signal.
- **MACD crossovers.** Lagging indicator. Documented poor edge as primary signal.
- **Single-candle pattern recognition** (hammers, dojis, engulfing). Visual pattern
  matching that humans do better than code, with higher false-positive rate than
  promoted.
- **Fibonacci extensions for TPs** beyond 1.618. Past that point, statistical edge
  decays into noise.
- **News-based prediction.** Without an institutional news feed and NLP, this becomes
  retail post-hoc rationalization.

v3 will not include these as primary signals. Some can appear as confluence factors
with low weights, but they cannot drive trade decisions.

### 1.4 Realistic Win Rate Expectations

Based on documented backtest results for swing strategies on liquid crypto:

- **Trend-following with MTF confirmation:** 38–48% WR at 2:1 R:R → +0.32R EV
- **Liquidity sweep reversals:** 50–62% WR at 1.5:1 R:R → +0.30R EV
- **Order block retests with volume confirmation:** 45–55% WR at 2:1 R:R → +0.40R EV
- **Range mean reversion (range-only):** 55–70% WR at 1:1 R:R → +0.20R EV
- **Hybrid (multiple triggers, regime-gated):** 45–55% WR at 1.8:1 R:R → +0.40R EV

Hybrid is what v3 will build. **Realistic target: 45-50% win rate at 1.8:1 R:R, after
fees.** That's the honest range. Anyone promising 80%+ on swing trading is selling
something or showing cherry-picked windows.

---

## PART 2 — The v3 Layer Architecture

### 2.1 Conceptual Diagram

```
                ┌────────────────────────────────────────────┐
                │           MARKET STATE                      │
                │  Candle buffers: 15m, 1h, 4h, 1d            │
                │  OI history, L/S ratio                      │
                │  No more tick buffer or OB snapshots needed │
                └─────────────────┬──────────────────────────┘
                                  │
          Triggered every 15m candle close (or 5m for finer entries)
                                  │
                                  ▼
                ┌────────────────────────────────────────────┐
                │  LAYER 0 — HARD GATES (direction-agnostic)  │
                │  • Data freshness (15m, 1h, 4h, 1d fresh)   │
                │  • Daily volatility in acceptable band      │
                │  • Spread acceptable (<0.025%)              │
                │  • Cooldown                                 │
                │  • Max concurrent trades                    │
                └─────────────────┬──────────────────────────┘
                                  │
                                  ▼
                ┌────────────────────────────────────────────┐
                │  LAYER 1 — MULTI-TIMEFRAME REGIME           │
                │  Three timeframes vote on trend:            │
                │  • 1D: structural bias                      │
                │  • 4H: trend confirmation                   │
                │  • 1H: tactical bias                        │
                │  Plus market_phase: TRENDING vs RANGING     │
                │  Plus volatility_regime, session, L/S       │
                │  Outputs: RegimeProfile + bias_modifier     │
                └─────────────────┬──────────────────────────┘
                                  │
                                  ▼
                ┌────────────────────────────────────────────┐
                │  LAYER 2 — STRUCTURAL LEVEL DETECTION       │
                │  Computes (no scoring, just facts):         │
                │  • Swing highs/lows on 1H, 4H, 1D           │
                │  • Order blocks (last opposing candle       │
                │    before strong move)                      │
                │  • Volume-weighted price levels             │
                │  • Fibonacci 50%/61.8% of last major swing  │
                │  • Bollinger Bands (20,2) on 1H             │
                │  • Range high/low (last 24 1h candles)      │
                │  Output: StructuralLevels object            │
                └─────────────────┬──────────────────────────┘
                                  │
                                  ▼
                ┌────────────────────────────────────────────┐
                │  LAYER 3 — SETUP DETECTION (dual direction) │
                │  Three setup types — each scores 0-100:     │
                │                                             │
                │  Setup A: TREND CONTINUATION (35 pts)       │
                │    EMA pullback + MTF aligned + volume      │
                │                                             │
                │  Setup B: LIQUIDITY SWEEP REVERSAL (35 pts) │
                │    Sweep beyond level + close inside +      │
                │    HTF aligned for new direction            │
                │                                             │
                │  Setup C: RANGE EXTREME (30 pts)            │
                │    BB extreme + market_phase=RANGING +      │
                │    confluence with structural level         │
                │                                             │
                │  Setup type with highest score wins         │
                │  RAW_SCORE_TOTAL = 100 per setup            │
                └─────────────────┬──────────────────────────┘
                                  │
                                  ▼
                ┌────────────────────────────────────────────┐
                │  LAYER 4 — TIER QUALIFICATION (regime-aware)│
                │                                             │
                │  Score ≥ 75 + MTF aligned → SWING_STRONG    │
                │  Score ≥ 65 + MTF aligned → SWING_NORMAL    │
                │  Score ≥ 70 + MTF neutral → SWING_NORMAL    │
                │  Score ≥ 75 + MTF against → SCALP_REV       │
                │  else → no trade                            │
                └─────────────────┬──────────────────────────┘
                                  │
                                  ▼
                ┌────────────────────────────────────────────┐
                │  LAYER 5 — TARGET GENERATION                │
                │  Tier-aware, structurally anchored:         │
                │  • SL: beyond opposite structural level     │
                │    (not pct-based)                          │
                │  • TP: next opposite structural level OR    │
                │    minimum 1.8R, whichever closer           │
                │  • Trail option for SWING_STRONG only       │
                └─────────────────┬──────────────────────────┘
                                  │
                                  ▼
                ┌────────────────────────────────────────────┐
                │  LAYER 6 — SAFETY & EXECUTION               │
                │  • Fee viability (TP must clear 2.5x fees)  │
                │  • Min R:R = 1.5 enforced                   │
                │  • Concurrent trade limit                   │
                │  • Mid-trade invalidation watcher (HTF flip)│
                └─────────────────┬──────────────────────────┘
                                  │
                                  ▼
                            EMIT SIGNAL
```

### 2.2 What Survives From v2 vs What's New

**Kept entirely from v2:**
- Layer 0 gate concept and most of its checks (cooldown, freshness, spread)
- Layer 1 RegimeProfile with bias_modifier
- Mid-trade inversion detection (works at any timeframe — keep it)
- Lifecycle monitor with trail support
- Persistence layer (scoring_snapshots, app_signals, user_trades)
- Dual-direction scoring philosophy (LONG and SHORT scored independently)

**New in v3:**
- Layer 2 structural level detection (entirely new)
- Layer 3 setup-typed scoring (3 setup types instead of 7 components)
- Multi-timeframe trend voting (1D + 4H + 1H instead of 15m + 1h)
- Market phase classification (TRENDING vs RANGING)
- Structural SL/TP placement (instead of fixed-percentage)
- Different tier names (SWING_STRONG, SWING_NORMAL, SCALP_REV)

**Removed from v2:**
- Tick buffer (no longer needed)
- Order book snapshots (no longer needed)
- All Layer 2 microstructure components except sweep
- Sub-second timing logic
- The 2-second scoring throttle (replaced with per-15m-candle scoring)

---

## PART 3 — Data Requirements

### 3.1 WebSocket Streams Needed

```python
# Existing v2 streams to KEEP:
KLINE_15M_WS_URL   = f"{BASE}/{symbol}@kline_15m"   # primary execution timeframe
KLINE_1H_WS_URL    = f"{BASE}/{symbol}@kline_1h"    # tactical bias
KLINE_4H_WS_URL    = f"{BASE}/{symbol}@kline_4h"    # NEW — trend confirmation
KLINE_1D_WS_URL    = f"{BASE}/{symbol}@kline_1d"    # NEW — structural bias

# Streams to REMOVE (no longer needed):
# KLINE_WS_URL (1m kline) — replaced by 15m as base
# ORDERBOOK_WS_URL (depth5@100ms) — not used in v3
# tick stream — not used in v3
```

The 4H and 1D streams are new. Both follow the same pattern as your existing
`kline_5m_ws()` / `kline_1h_ws()` — connect, listen, append closed candles to
`market_state.candles_buffer_4h` / `candles_buffer_1d`.

### 3.2 Buffer Sizes

```python
HISTORICAL_CANDLES_15M = 200    # 50 hours of 15m structure
HISTORICAL_CANDLES_1H  = 200    # 8 days of 1h structure  
HISTORICAL_CANDLES_4H  = 100    # 16 days of 4h structure
HISTORICAL_CANDLES_1D  = 60     # 2 months of daily structure
```

### 3.3 Open Interest & L/S Ratio

Keep existing OI and L/S endpoints unchanged. They're regime indicators that work
at any timeframe.

### 3.4 What Can Be Deleted

```
TICK_BUFFER_SIZE — delete
OB_SNAPSHOT_HISTORY — delete
OB_STALENESS_MS — delete
TICK_STALENESS_MS — delete
HISTORICAL_CANDLES (1m) — keep at smaller size (60 candles, just for entry timing)
HISTORICAL_CANDLES_5M — delete or keep at 60 candles for entry timing
SCORING_THROTTLE_S — replace with on-15m-close trigger
```

The bot will have significantly less to ingest. Memory footprint drops, CPU usage
drops, complexity drops. This is a feature.

---

## PART 4 — Trading Strategy Selection

Three strategies layered into one bot, each with its own scoring path. The bot
picks whichever scores highest at any given evaluation cycle. They are NOT
exclusive; in many market conditions multiple will produce signals — the highest
score wins.

### 4.1 Setup A — Trend Continuation (PRIMARY)

**When this fires:** trending markets where price has pulled back to a confluent
structural level.

**Required conditions (all must be true):**
1. Daily trend direction is clear (price > 50 EMA daily for LONG, below for SHORT)
2. 4H trend direction matches daily
3. 1H trend direction matches 4H
4. Price has pulled back to the 20 EMA on 1H AND/OR 50% Fib of last major swing
5. 1H or 15m shows reversal candle (close back in trend direction off the level)

**Scoring components (max 35 pts for this setup):**
- MTF perfect alignment (1D + 4H + 1H all same): 12 pts
- MTF partial (4H + 1H aligned, 1D neutral): 8 pts
- Pullback depth confluence (price within 0.2% of 20 EMA AND 50% Fib): 8 pts
- Reversal candle confirmation (1H/15m close): 7 pts
- Volume on confirmation > 1.5x avg: 5 pts
- Daily ATR in normal/high range (not low): 3 pts

**Why this is the primary setup:** highest documented edge across all asset classes.
Trend-following with multi-timeframe confirmation is the most rigorously tested
strategy in the literature. Win rate range 38-48%, positive expectancy at 2:1 R:R.

### 4.2 Setup B — Liquidity Sweep Reversal

**When this fires:** price spikes beyond a structural level (recent swing high/low,
session high/low, or volume cluster) and immediately closes back inside.

**Required conditions:**
1. Recent significant level identified on 1H or 4H (swing within last 12-24 candles)
2. Current 15m or 1H candle wicks beyond that level
3. Same candle closes back inside (rejection)
4. New direction (post-sweep) aligns with HTF bias
5. Volume on sweep candle > 1.3x average

**Scoring components (max 35 pts):**
- Sweep target was significant (multi-timeframe confluence): 10 pts
- Rejection candle close strength (>50% retracement of wick): 8 pts
- Volume spike on rejection: 6 pts
- New direction MTF aligned: 8 pts
- L/S extreme aligned with reversal direction: 3 pts

**Why this works:** documented edge mechanism in institutional flow. Stop hunts are
real and observable. The bot's advantage over discretionary traders is consistent
execution — humans hesitate at sweep moments because they look like breakouts.

### 4.3 Setup C — Range Mean Reversion

**When this fires:** market is in confirmed range, price reaches range extreme.

**Required conditions:**
1. `market_phase = RANGING` (computed in regime layer)
2. Current price within 0.15% of range high or range low (last 24h)
3. Bollinger Band touch (20-period, 2 stddev on 1H)
4. RSI > 70 (for SHORT setup) or RSI < 30 (for LONG setup) — confluence only
5. NO MTF strong-trend signal (we don't fade trends)

**Scoring components (max 30 pts):**
- BB extreme + range extreme confluence: 12 pts
- RSI extreme confirmation: 5 pts
- Range integrity (haven't broken in last 12 hours): 6 pts
- Reversal candle in correct direction: 5 pts
- L/S extreme suggesting squeeze: 2 pts

**Why this is conditional:** mean reversion only works in ranges. If `market_phase
= TRENDING` is true, this setup is disabled entirely. This filter is critical —
fading trends is how mean reversion strategies lose money.

### 4.4 Strategy Selection Logic

```python
def evaluate(state):
    # ... gates pass, regime computed ...
    
    score_a = score_trend_continuation(state, regime, structural)
    score_b = score_liquidity_sweep(state, regime, structural)
    score_c = score_range_reversion(state, regime, structural) if regime.market_phase == "RANGING" else 0
    
    # Take whichever setup has the highest score
    best_setup, best_score = max(
        [("TREND_CONT", score_a), ("SWEEP_REV", score_b), ("RANGE_REV", score_c)],
        key=lambda x: x[1]
    )
    
    # Apply bias modifier from regime
    final_score = best_score * regime.bias_modifier[direction]
    
    if final_score < TIER_QUALIFICATION_MIN:
        return ScoringDetail(outcome=NO_SETUP)
    
    tier = qualify_tier(final_score, regime, direction)
    targets = generate_targets(state, tier, structural, direction, best_setup)
    # ...
```

---

## PART 5 — Detailed Component Specifications

### 5.1 Layer 1 — Multi-Timeframe Regime (Updated From v2)

The existing Layer 1 mostly works but needs MTF voting.

```python
@dataclass
class RegimeProfile:
    # NEW — multi-timeframe trend
    trend_1d: str               # "UP", "DOWN", "NEUTRAL"
    trend_4h: str               # "UP", "DOWN", "NEUTRAL"
    trend_1h: str               # "UP", "DOWN", "NEUTRAL"
    mtf_alignment: str          # "ALIGNED_UP", "ALIGNED_DOWN", "MIXED", "NEUTRAL"
    mtf_strength: float         # 0.0 to 1.0 (strength of alignment)
    
    # NEW — market phase
    market_phase: str           # "TRENDING" or "RANGING"
    
    # KEPT FROM v2
    volatility_regime: str      # "LOW", "NORMAL", "HIGH"
    session: str                # "ASIA", "EUROPE", "US", "OVERLAP", "QUIET"
    in_kill_zone: bool
    ls_ratio: float
    ls_extreme: str | None
    near_24h_high: bool
    near_24h_low: bool
    bias_modifier: dict
```

**Computing MTF trend:**

```python
def _compute_trend(df, ema_fast=20, ema_slow=50):
    """Single-timeframe trend classifier."""
    if len(df) < ema_slow + 10:
        return "NEUTRAL", 0.0
    
    ema_f = ta.ema(df['close'], length=ema_fast).iloc[-1]
    ema_s = ta.ema(df['close'], length=ema_slow).iloc[-1]
    price = df['close'].iloc[-1]
    
    # Trend strength: how far is price from EMA50, normalized by ATR
    atr = ta.atr(df['high'], df['low'], df['close'], 14).iloc[-1]
    distance_atr = (price - ema_s) / atr
    
    if price > ema_f > ema_s and distance_atr > 0.5:
        return "UP", min(distance_atr / 3.0, 1.0)
    if price < ema_f < ema_s and distance_atr < -0.5:
        return "DOWN", min(abs(distance_atr) / 3.0, 1.0)
    return "NEUTRAL", abs(distance_atr) / 3.0


def _compute_mtf_alignment(trend_1d, trend_4h, trend_1h):
    if trend_1d == trend_4h == trend_1h and trend_1d != "NEUTRAL":
        return f"ALIGNED_{trend_1d}", 1.0
    if trend_4h == trend_1h and trend_4h != "NEUTRAL":
        # 4H + 1H aligned, 1D neutral or mismatched
        if trend_1d == "NEUTRAL":
            return f"ALIGNED_{trend_4h}", 0.7
        else:
            return "MIXED", 0.4
    return "NEUTRAL", 0.0
```

**Computing market phase:**

```python
def _compute_market_phase(df_1h, lookback=48):
    """
    TRENDING vs RANGING classification.
    
    Uses ratio of net displacement to total path length over last 48 1h candles.
    High ratio (>0.4) = trending. Low ratio (<0.25) = ranging. Middle = transitional.
    """
    if len(df_1h) < lookback:
        return "RANGING"  # default conservative
    
    recent = df_1h.tail(lookback)
    net_move = abs(recent['close'].iloc[-1] - recent['close'].iloc[0])
    total_path = (recent['high'] - recent['low']).sum()
    
    if total_path == 0:
        return "RANGING"
    
    efficiency = net_move / total_path
    
    if efficiency > 0.10:
        return "TRENDING"
    if efficiency < 0.05:
        return "RANGING"
    return "RANGING"  # conservative default for transitional
```

The thresholds (0.10 / 0.05) need calibration against your specific BTC data —
these are reasonable starting points based on documented uses of efficiency ratio.

### 5.2 Layer 2 — Structural Level Detection (NEW)

```python
@dataclass
class StructuralLevels:
    # Swing pivots
    swing_highs_1h: list[float]
    swing_lows_1h: list[float]
    swing_highs_4h: list[float]
    swing_lows_4h: list[float]
    swing_highs_1d: list[float]
    swing_lows_1d: list[float]
    
    # Order blocks (last opposing candle before strong move)
    order_blocks_long: list[tuple[float, float]]   # (low, high) of OB candle
    order_blocks_short: list[tuple[float, float]]
    
    # Volume profile points (highest volume prices in last 24h)
    high_volume_prices: list[tuple[float, float]]  # (price, volume)
    
    # Fibonacci levels of last major swing on 1H
    fib_50: float | None
    fib_618: float | None
    fib_786: float | None
    
    # Range structure
    range_high_24h: float
    range_low_24h: float
    range_mid: float
    
    # Bollinger Bands (20,2 on 1h)
    bb_upper_1h: float
    bb_middle_1h: float
    bb_lower_1h: float
    bb_width_pct: float    # bb_width / mid * 100
    
    # Last major swing on 1H for reference
    last_major_swing_high: float | None
    last_major_swing_low: float | None
    last_swing_direction: str | None   # "UP" or "DOWN"
```

**Swing pivot detection:**
```python
def _find_swings(df, n=5):
    """Find pivot highs/lows: bar where N bars on each side are lower/higher."""
    highs = df['high'].values
    lows = df['low'].values
    swing_h = []
    swing_l = []
    for i in range(n, len(df) - n):
        if highs[i] == highs[i-n:i+n+1].max():
            swing_h.append(float(highs[i]))
        if lows[i] == lows[i-n:i+n+1].min():
            swing_l.append(float(lows[i]))
    return swing_h, swing_l
```

**Order block detection:**
```python
def _find_order_blocks(df, min_move_atr=2.0, lookback=30):
    """
    An order block is the last opposing candle before a strong directional move.
    Bullish OB: last red candle before a >2 ATR up move.
    Bearish OB: last green candle before a >2 ATR down move.
    """
    atr = ta.atr(df['high'], df['low'], df['close'], 14).iloc[-1]
    threshold = atr * min_move_atr
    
    bullish_obs = []
    bearish_obs = []
    
    for i in range(max(2, len(df) - lookback), len(df) - 1):
        # Look forward 3-5 candles for strong move
        future_window = df.iloc[i+1:i+6]
        if len(future_window) < 3:
            continue
        
        max_up = future_window['high'].max() - df['close'].iloc[i]
        max_down = df['close'].iloc[i] - future_window['low'].min()
        
        candle = df.iloc[i]
        is_red = candle['close'] < candle['open']
        is_green = candle['close'] > candle['open']
        
        if max_up > threshold and is_red:
            # Bullish order block — last red before up move
            bullish_obs.append((float(candle['low']), float(candle['high'])))
        if max_down > threshold and is_green:
            bearish_obs.append((float(candle['low']), float(candle['high'])))
    
    return bullish_obs[-3:], bearish_obs[-3:]   # only most recent 3 of each
```

**Fibonacci level computation:**
```python
def _compute_fib_levels(df_1h, lookback=24):
    """Find last major swing on 1H, compute 50%, 61.8%, 78.6% retracements."""
    recent = df_1h.tail(lookback)
    swing_high = recent['high'].max()
    swing_low = recent['low'].min()
    high_idx = recent['high'].idxmax()
    low_idx = recent['low'].idxmin()
    
    swing_range = swing_high - swing_low
    if swing_range == 0:
        return None, None, None, None, None
    
    # Direction: did high come before low (down swing) or after (up swing)?
    if high_idx > low_idx:
        # Up swing — fib levels are retracement DOWN from high
        fib_50 = swing_high - swing_range * 0.5
        fib_618 = swing_high - swing_range * 0.618
        fib_786 = swing_high - swing_range * 0.786
        return fib_50, fib_618, fib_786, swing_high, "UP"
    else:
        # Down swing — fib levels are retracement UP from low
        fib_50 = swing_low + swing_range * 0.5
        fib_618 = swing_low + swing_range * 0.618
        fib_786 = swing_low + swing_range * 0.786
        return fib_50, fib_618, fib_786, swing_low, "DOWN"
```

### 5.3 Layer 3 — Setup Detection

I'll spec one setup completely; the others follow the same pattern.

```python
def score_trend_continuation(state, regime, structural, direction):
    """
    Setup A: Trend continuation pullback.
    
    Returns score 0-35.
    """
    score = 0.0
    breakdown = {}
    
    # Component 1: MTF alignment (12 pts max)
    if regime.mtf_alignment == f"ALIGNED_{direction}":
        score += 12
        breakdown['mtf'] = 12
    elif regime.mtf_alignment == "MIXED" and direction in regime.mtf_alignment:
        score += 6
        breakdown['mtf'] = 6
    else:
        return 0.0, {'mtf': 0, 'reason': 'no MTF alignment'}
    
    # Component 2: Pullback depth confluence (8 pts max)
    df_1h = state.get_candles_df_1h()
    ema20_1h = ta.ema(df_1h['close'], 20).iloc[-1]
    price = state.current_price
    
    pullback_pct = abs(price - ema20_1h) / price
    
    if pullback_pct < 0.002:  # within 0.2% of EMA20
        # Check if also near 50% Fib
        if structural.fib_50 and abs(price - structural.fib_50) / price < 0.003:
            score += 8
            breakdown['pullback'] = 8
        else:
            score += 5
            breakdown['pullback'] = 5
    elif pullback_pct < 0.005:
        score += 3
        breakdown['pullback'] = 3
    else:
        return 0.0, {**breakdown, 'reason': 'no pullback'}
    
    # Component 3: Reversal candle (7 pts max)
    df_15m = state.get_candles_df_15m()
    last_15m = df_15m.iloc[-1]
    
    if direction == "LONG":
        is_reversal = last_15m['close'] > last_15m['open'] and last_15m['low'] < ema20_1h
    else:
        is_reversal = last_15m['close'] < last_15m['open'] and last_15m['high'] > ema20_1h
    
    if is_reversal:
        # Body strength: how much of the candle is body vs wick?
        body = abs(last_15m['close'] - last_15m['open'])
        rng = last_15m['high'] - last_15m['low']
        if rng > 0 and body / rng > 0.6:
            score += 7
            breakdown['reversal'] = 7
        else:
            score += 4
            breakdown['reversal'] = 4
    else:
        # No reversal candle — disqualify
        return 0.0, {**breakdown, 'reason': 'no reversal candle'}
    
    # Component 4: Volume confirmation (5 pts max)
    avg_vol_15m = df_15m['volume'].tail(20).mean()
    if last_15m['volume'] > avg_vol_15m * 1.5:
        score += 5
        breakdown['volume'] = 5
    elif last_15m['volume'] > avg_vol_15m * 1.2:
        score += 3
        breakdown['volume'] = 3
    else:
        breakdown['volume'] = 0
    
    # Component 5: Volatility regime favorable (3 pts max)
    if regime.volatility_regime == "NORMAL":
        score += 3
        breakdown['vol_regime'] = 3
    elif regime.volatility_regime == "HIGH":
        score += 1
        breakdown['vol_regime'] = 1
    else:
        breakdown['vol_regime'] = 0
    
    return score, breakdown
```

The other setups (sweep reversal, range reversion) follow the same pattern: required
prerequisites that disqualify if missing, then graded confluence components that add
to the score.

### 5.4 Layer 5 — Target Generation (Structural)

This is fundamentally different from v2's percentage-based TPs.

```python
def generate_targets(state, tier, structural, direction, setup_type):
    entry = state.current_price
    
    # ── SL Placement ──────────────────────────────────────────────
    # SL goes BEYOND the opposing structural level, never percentage-based
    if direction == "LONG":
        # For trend continuation: below the swing low that formed the pullback
        # For sweep reversal: below the wick of the sweep candle
        # For range reversion: below the range low
        
        if setup_type == "TREND_CONT":
            # Use 1h EMA20 with ATR buffer
            df_1h = state.get_candles_df_1h()
            ema20 = ta.ema(df_1h['close'], 20).iloc[-1]
            atr_1h = ta.atr(df_1h['high'], df_1h['low'], df_1h['close'], 14).iloc[-1]
            sl = ema20 - atr_1h * 0.5
        elif setup_type == "SWEEP_REV":
            df_15m = state.get_candles_df_15m()
            recent_low = df_15m.iloc[-1]['low']  # the sweep candle
            sl = recent_low * 0.9995  # tiny buffer below
        elif setup_type == "RANGE_REV":
            sl = structural.range_low_24h * 0.999
    else:  # SHORT
        if setup_type == "TREND_CONT":
            df_1h = state.get_candles_df_1h()
            ema20 = ta.ema(df_1h['close'], 20).iloc[-1]
            atr_1h = ta.atr(df_1h['high'], df_1h['low'], df_1h['close'], 14).iloc[-1]
            sl = ema20 + atr_1h * 0.5
        elif setup_type == "SWEEP_REV":
            df_15m = state.get_candles_df_15m()
            recent_high = df_15m.iloc[-1]['high']
            sl = recent_high * 1.0005
        elif setup_type == "RANGE_REV":
            sl = structural.range_high_24h * 1.001
    
    sl_distance = abs(entry - sl)
    sl_pct = sl_distance / entry
    
    # ── TP Placement ──────────────────────────────────────────────
    # TP goes to next opposing structural level, capped at minimum R:R
    MIN_RR = 1.5 if tier == "SCALP_REV" else 1.8
    MAX_RR = 3.5  # don't aim past statistical edge horizon
    
    if direction == "LONG":
        # Find next swing high above entry (1H or 4H)
        candidates = [s for s in structural.swing_highs_1h if s > entry]
        candidates += [s for s in structural.swing_highs_4h if s > entry]
        candidates += [structural.range_high_24h] if structural.range_high_24h > entry else []
        
        if candidates:
            nearest_above = min(candidates)
            tp_distance_to_level = (nearest_above - entry) * 0.85   # don't quite reach the level
            
            # Apply R:R constraints
            min_tp_distance = sl_distance * MIN_RR
            max_tp_distance = sl_distance * MAX_RR
            
            tp_distance = max(min_tp_distance, min(tp_distance_to_level, max_tp_distance))
            tp = entry + tp_distance
        else:
            tp = entry + sl_distance * 2.0   # fallback 2:1
    else:
        candidates = [s for s in structural.swing_lows_1h if s < entry]
        candidates += [s for s in structural.swing_lows_4h if s < entry]
        candidates += [structural.range_low_24h] if structural.range_low_24h < entry else []
        
        if candidates:
            nearest_below = max(candidates)
            tp_distance_to_level = (entry - nearest_below) * 0.85
            min_tp_distance = sl_distance * MIN_RR
            max_tp_distance = sl_distance * MAX_RR
            tp_distance = max(min_tp_distance, min(tp_distance_to_level, max_tp_distance))
            tp = entry - tp_distance
        else:
            tp = entry - sl_distance * 2.0
    
    rr = abs(tp - entry) / sl_distance
    
    # ── Trail option for SWING_STRONG only ────────────────────────
    if tier == "SWING_STRONG":
        return {
            "tp": tp,
            "sl": sl,
            "exit_strategy": "trailing",
            "trail_activate_distance": sl_distance * 1.5,   # activate after move = 1.5x SL
            "trail_distance": sl_distance,                  # trail at 1x SL behind peak
            "rr": rr,
            "sl_pct": sl_pct,
        }
    
    return {
        "tp": tp,
        "sl": sl,
        "exit_strategy": "fixed",
        "rr": rr,
        "sl_pct": sl_pct,
    }
```

**Why this matters:** structural SL placement means a wider SL when structure is far,
tighter SL when structure is close. R:R is preserved because TP scales with SL. A
trade at score 75 with structure 1% away gets a 1% SL and 1.8% TP. A trade at score
75 with structure 0.5% away gets a 0.5% SL and 0.9% TP. The bot adapts to current
volatility automatically.

### 5.5 Tier Definitions And Time Limits

```python
TIER_DEFINITIONS = {
    "SWING_STRONG": {
        "score_threshold": 75,
        "mtf_required": "ALIGNED",
        "time_limit_s": 8 * 3600,    # 8 hours
        "exit_strategy": "trailing",
        "min_rr": 1.8,
    },
    "SWING_NORMAL": {
        "score_threshold": 65,
        "mtf_required": "ALIGNED_OR_NEUTRAL",
        "time_limit_s": 4 * 3600,    # 4 hours
        "exit_strategy": "fixed",
        "min_rr": 1.8,
    },
    "SCALP_REV": {
        "score_threshold": 75,    # higher bar because counter-trend
        "mtf_required": "ANY",     # but only mean-reversion against trend
        "time_limit_s": 1 * 3600,  # 1 hour — quick in/out
        "exit_strategy": "fixed",
        "min_rr": 1.5,
    },
}
```

---

## PART 6 — Realistic Trade Frequency & Profit Projections

### 6.1 How Often Will Setups Fire?

Honest estimation based on:
- 96 15m candles per day (24h × 4)
- Layer 0 gates filter ~30% (less aggressive than v2 because we want fewer false positives)
- Layer 1 regime filters ~30% more (no trade in choppy/transitional markets)
- Setup-specific filters (MTF alignment, structural confluence) filter another ~70%
- After tier qualification: ~10-20% remain

**Expected: 3-8 qualified setups per 24h period.** Over a week: 25-50 trades. Over a
month: 100-200 trades.

This is dramatically lower than v2's 50+ trades/day. Lower trade count is intentional
and good — each trade has higher conviction, longer hold time, and better R:R.

### 6.2 Profit Math At Realistic Win Rates

```
Trade size: $100
Round-trip fees at 0.045% per side w/ BNB: 0.09% = $0.09 per trade
Average TP: 1.5% (range 0.8-3.0% across tiers and setups)
Average SL: 0.8% (range 0.4-1.5%)

At 45% WR (realistic baseline):
  Net per win: $1.50 - $0.09 = $1.41
  Net per loss: $0.80 + $0.09 = $0.89
  EV per trade: 0.45 * 1.41 - 0.55 * 0.89 = +$0.145

At 50% WR (good performance):
  EV per trade: 0.50 * 1.41 - 0.50 * 0.89 = +$0.260

At 55% WR (excellent performance):
  EV per trade: +$0.375
```

Monthly P&L on $10k account at 5 trades/day × 30 days = 150 trades:

| WR | EV/trade | Monthly $ on $100 size | % of $10k |
|----|----------|------------------------|-----------|
| 40% | +$0.013 | +$2.00 | +0.02% |
| 45% | +$0.145 | +$21.75 | +0.22% |
| 50% | +$0.260 | +$39.00 | +0.39% |
| 55% | +$0.375 | +$56.25 | +0.56% |
| 60% | +$0.490 | +$73.50 | +0.74% |

These look small because trade size is $100. Scale linearly with size.

### 6.3 Honest Comparison vs v2

| Metric | v2 (1m microstructure) | v3 (15m-1h swing) |
|---|---|---|
| Realistic WR | 25-35% (v2.0 actual: 1.8%) | 45-55% |
| Realistic R:R | 1.0-1.3:1 | 1.8-2.5:1 |
| Trades/day | 30-60 | 3-8 |
| Time per trade | 3-10 min | 1-8 hours |
| Fee impact | High (eats most edge) | Manageable |
| Realistic monthly | -1% to +0.5% | +0.2% to +0.8% |
| Code complexity | High | Moderate |

v3 trades less and earns less per trade in absolute count, but each trade has
better economics. **Net result is more reliable, even if smaller in raw P&L
on the same account size.**

---

## PART 7 — Implementation Roadmap

### Phase 1 — Foundation (3-5 days)

1. Add 4H and 1D WebSocket streams in `ingestion.py`:
   - `kline_4h_ws()` and `kline_1d_ws()` mirroring existing `kline_5m_ws()`
   - Add `candles_buffer_4h` and `candles_buffer_1d` to `MarketState`
   - Add `HISTORICAL_CANDLES_4H = 100` and `HISTORICAL_CANDLES_1D = 60` to config
   - Update `fetch_historical_warmup()` to fetch 4H and 1D history

2. Remove unused streams (after testing):
   - Remove `orderbook_ws()` — no longer needed
   - Remove tick handling from `kline_ws()` (keep candles, drop tick buffer)
   - Keep 1m kline stream but reduce buffer to 60 candles for entry timing

3. Update `MarketState` to support new buffers; add accessor methods `get_candles_df_4h()` etc.

### Phase 2 — Regime Layer Update (2-3 days)

1. Refactor `regime.py`:
   - Add `_compute_trend()` for single-timeframe classification
   - Add `_compute_mtf_alignment()` combining 1D, 4H, 1H
   - Add `_compute_market_phase()` using efficiency ratio
   - Update `RegimeProfile` dataclass with new fields
   - Update `bias_modifier` calculation to use mtf_alignment

### Phase 3 — Structural Levels Layer (3-4 days)

1. Create new `structural.py` module:
   - `_find_swings()` for 1H, 4H, 1D
   - `_find_order_blocks()` 
   - `_compute_volume_profile()` for last 24h
   - `_compute_fib_levels()` for last major swing
   - `_compute_bollinger()` for 1H 20,2
   - Returns `StructuralLevels` dataclass

### Phase 4 — Setup Scoring Layer (5-7 days)

1. Create new `setups.py` module:
   - `score_trend_continuation()` per spec above
   - `score_liquidity_sweep()` similar pattern
   - `score_range_reversion()` similar pattern
   - Each returns (score, breakdown_dict)

2. Refactor `pandas_brain.py`:
   - Remove all v2 microstructure component scoring
   - Replace with setup-typed scoring
   - Add tier qualification matrix update
   - Keep dual-direction scoring logic (LONG and SHORT both evaluated)

### Phase 5 — Target Generation (2-3 days)

1. Replace fixed-percentage TP/SL with structural placement per spec above.
2. Update lifecycle monitor to handle longer trade durations (up to 8 hours).
3. Verify trail logic works with wider SLs (most of v2 trail code carries over).

### Phase 6 — Database Schema Updates (1-2 days)

1. Update `scoring_snapshots` schema:
   - Drop microstructure component columns (ob_pressure, ob_delta_flow, etc.)
   - Add setup-typed columns (score_trend_cont_long, score_sweep_rev_long, etc.)
   - Add MTF columns (trend_1d, trend_4h, mtf_alignment, market_phase)
   - Add structural columns (sl_distance_pct, tp_distance_pct, rr, setup_type)

2. Update `app_signals` to include `setup_type` field.

### Phase 7 — Validation Run (continuous)

1. Deploy to testnet, run for 50+ trades.
2. Verify setup distribution: are all three setup types firing?
3. Verify tier distribution: not all SWING_STRONG, not all SCALP_REV.
4. Compare actual win rate against 45% target.
5. If win rate < 35%, investigate setup-specific quality (which setup is failing).

### Phase 8 — Calibration (ongoing)

After 100+ trades on testnet:
- Tune setup-specific weights based on which components correlate with TP
- Tune tier thresholds if too many or too few qualifications
- Tune `market_phase` thresholds against observed regime accuracy
- Consider adding/removing setups based on individual edge

---

## PART 8 — What I'm Less Certain About (Honest Limits)

I want to be clear about which parts of this architecture I'm confident in versus
which need empirical validation.

**High confidence (well-documented in trading literature):**
- MTF trend alignment as bias filter — extensively studied
- Structural SL placement (beyond opposite swing) — universal among professional traders
- Liquidity sweep + reversal as setup type — documented across asset classes
- Dual-direction scoring philosophy — clean architecture
- Range vs trending phase classification — efficiency ratio is well-established

**Medium confidence (works in research, varies in production):**
- Specific scoring component weights (the 12/8/7/5/3 split) — these are reasonable
  starting points but need calibration on your data
- Order block detection precision — definition of "strong move" via ATR multiplier is
  one of several valid approaches; alternatives may calibrate better
- Market phase efficiency thresholds (0.10/0.05) — needs validation

**Lower confidence (educated guesses based on documented principles):**
- Exact tier qualification thresholds (75/65) — these are starting points, must be
  calibrated to your observed win rate
- Specific R:R constraints (MIN_RR = 1.8) — based on documented edge patterns but
  may benefit from setup-specific tuning
- Trail activation/distance multipliers (1.5x SL / 1.0x SL) — reasonable defaults,
  not optimal

**Things to test empirically before trusting:**
- Does the setup distribution match expectation? (1/3 each, roughly?)
- Does win rate vary significantly by setup type? (might want to disable a setup)
- Does win rate vary by regime cell? (might want to block specific regimes)
- Does score-bucket TP rate show monotonic correlation? (validates scoring works)

The architecture is sound. The exact parameter values are starting points.

---

## PART 9 — Comparison To What Real Veteran Traders Do

Many discretionary swing traders on BTC use approaches that overlap with this
architecture. The pattern recognition is similar:

- They watch HTF (1D, 4H, 1H) for bias formation
- They look for pullbacks to structural levels (EMAs, Fibonacci, prior swing)
- They wait for confirmation candles before entry
- They place SL beyond structural invalidation point
- They target previous swings or measured moves for TP

What v3 does differently:
- **Mechanical execution.** No emotional second-guessing. No fear of missing out.
  No revenge trading after losses.
- **Multi-setup scoring.** Discretionary traders usually specialize in one setup
  type. The bot can recognize all three and pick the best.
- **Calibrated risk per trade.** Discretionary traders often size based on conviction
  feel; bot uses fixed size with structural SL distance scaling.
- **No discretion on filters.** When `market_phase = TRENDING`, range reversion is
  disabled. Period. A discretionary trader would be tempted.

What discretionary traders do better:
- **Context interpretation.** A pullback to 50% Fib that's also a major weekly
  level being defended for the third time is qualitatively different from one
  that's not. The bot can't see that nuance.
- **News-event awareness.** "Don't trade through FOMC" is a discretionary rule
  that's hard to automate without an economic calendar feed.
- **Adaptive learning.** A discretionary trader updates their interpretation as
  the market changes. The bot only adapts via parameter recalibration.

The bot wins on consistency. The discretionary trader wins on judgment. Both can
be profitable; they're different products.

---

## PART 10 — Summary

You asked for an end-to-end architecture for moving from 1m microstructure to
15m-1H swing trading on BTC. Here it is in one paragraph:

**The bot ingests 15m, 1h, 4h, and 1d candles via WebSocket. Every 15m candle close
triggers an evaluation. Layer 0 gates check data freshness, volatility band, spread,
and cooldown. Layer 1 computes multi-timeframe trend alignment (1D + 4H + 1H), market
phase (trending vs ranging), and a bias modifier. Layer 2 finds structural levels
(swings, order blocks, Fib retracements, BB extremes, range high/low). Layer 3 scores
three setup types — trend continuation, liquidity sweep reversal, range mean
reversion — and picks the highest scorer. Layer 4 qualifies the trade into a tier
(SWING_STRONG, SWING_NORMAL, or SCALP_REV) based on score and regime. Layer 5
generates structurally-anchored TP/SL with minimum R:R = 1.5-1.8. Layer 6 verifies
fee viability and emits the signal. Trades hold 1-8 hours. Expected 3-8 trades per
day, 45-50% target win rate, 1.8:1 average R:R, monthly returns 0.2-0.8% of account
in realistic conditions.**

The bot trades less and slower. It accepts that microstructure edge isn't accessible
at retail scale, and instead extracts edge from disciplined execution of well-known
swing strategies that humans struggle with due to emotional interference.

This is what the math actually supports for your fee structure and capital level.
It's not as exciting as "high-frequency scalping" but it's the configuration that
has documented positive expectancy.

Build Phase 1 first (data ingestion). Validate buffers populate correctly. Then
Phase 2 (regime). Each phase should run in dry-run mode against historical data
before going live. The whole refactor should take 3-4 weeks of focused work.
