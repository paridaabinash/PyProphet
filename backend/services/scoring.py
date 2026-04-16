import pandas as pd
import pandas_ta as ta
import requests
import logging

# This logger MUST be the scoring logger that broadcasts to /ws/logs → Angular terminal
scoring_logger = logging.getLogger("backend.services.scoring")

KMEANS_NODES_MOCK = [60000, 61500, 63000, 64500, 66000, 68000]

def get_1h_200_ema(symbol="BTCUSDT"):
    """Fetches 250 1H candles to calculate the HTF EMA and prevent NaN boundary issues."""
    url = "https://api.binance.com/api/v3/klines"
    params = {"symbol": symbol, "interval": "1h", "limit": 250}
    response = requests.get(url, params=params)
    if response.status_code == 200:
        data = response.json()
        df = pd.DataFrame(data, columns=['t','o','h','l','c','v','_','_','_','_','_','_'])
        df['c'] = df['c'].astype(float)
        ema_200 = ta.ema(df['c'], length=200)
        
        if ema_200 is not None and not pd.isna(ema_200.iloc[-1]):
            return float(ema_200.iloc[-1])
        
    return None

def evaluate_layer_1(df: pd.DataFrame, current_price: float) -> str | None:
    """
    The Gatekeepers — runs two hard filters and logs a detailed breakdown.
    Returns: 'LONG', 'SHORT', or None (if chopping or error)
    """
    scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    scoring_logger.info("🔒 LAYER 1: GATEKEEPERS")
    scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # ── Gatekeeper 1: ADX Chop Filter ──
    adx_df = ta.adx(high=df['high'], low=df['low'], close=df['close'], length=14)
    if adx_df is None or adx_df.empty or pd.isna(adx_df['ADX_14'].iloc[-1]):
        scoring_logger.info("  1. Chop Filter    — ❌ FAILED | Got: ADX = N/A | Need: ADX ≥ 20")
        scoring_logger.info("  [RESULT] Layer 1 KILLED — No valid ADX data")
        return None
        
    current_adx = float(adx_df['ADX_14'].iloc[-1])
    
    if current_adx < 20:
        scoring_logger.info(f"  1. Chop Filter    — ❌ FAILED | Got: ADX = {current_adx:.2f} | Need: ADX ≥ 20 (market is chopping)")
        scoring_logger.info("  [RESULT] Layer 1 KILLED — Market is sideways, engine sleeping")
        return None
    else:
        scoring_logger.info(f"  1. Chop Filter    — ✅ PASSED | Got: ADX = {current_adx:.2f} | Need: ADX ≥ 20")

    # ── Gatekeeper 2: Macro Regime (1H 200 EMA) ──
    htf_ema = get_1h_200_ema()
    if not htf_ema:
        scoring_logger.info("  2. Macro Regime   — ❌ FAILED | Got: 1H EMA = N/A | Need: Valid 1H 200 EMA value")
        scoring_logger.info("  [RESULT] Layer 1 KILLED — Could not compute HTF EMA")
        return None
    
    if current_price > htf_ema:
        direction = "LONG"
        scoring_logger.info(f"  2. Macro Regime   — ✅ PASSED | Got: Price ${current_price:,.2f} > EMA ${htf_ema:,.2f} | Regime: LONG")
    else:
        direction = "SHORT"
        scoring_logger.info(f"  2. Macro Regime   — ✅ PASSED | Got: Price ${current_price:,.2f} < EMA ${htf_ema:,.2f} | Regime: SHORT")

    scoring_logger.info(f"  [RESULT] Layer 1 PASSED ✅ — Direction locked: {direction}")
    return direction

def evaluate_layer_2(df: pd.DataFrame, current_price: float, trend_direction: str) -> int:
    """
    The Core Scoring Engine (100 Points Total).
    Logs each sub-layer with ✅/❌, actual values, and required thresholds.
    """
    scoring_logger.info("")
    scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    scoring_logger.info(f"📊 LAYER 2: SCORING ENGINE ({trend_direction} setup)")
    scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    
    score = 0
    
    # ── 1. Trend Alignment (25 Points) ──
    ema_200 = ta.ema(df['close'], length=200)
    trend_pts = 0
    if ema_200 is not None and not pd.isna(ema_200.iloc[-1]):
        ema_val = float(ema_200.iloc[-1])
        if trend_direction == "LONG" and current_price > ema_val:
            trend_pts = 25
        elif trend_direction == "SHORT" and current_price < ema_val:
            trend_pts = 25
        
        icon = "✅" if trend_pts > 0 else "❌"
        position = "above" if current_price > ema_val else "below"
        need = f"Price {'above' if trend_direction == 'LONG' else 'below'} 1m EMA"
        scoring_logger.info(f"  1. Trend Alignment      — {icon} {trend_pts:>2}/25 pts | Got: Price ${current_price:,.2f} {position} EMA ${ema_val:,.2f} | Need: {need}")
    else:
        scoring_logger.info(f"  1. Trend Alignment      — ❌  0/25 pts | Got: EMA = N/A | Need: Valid 200 EMA")
    score += trend_pts
    
    # ── 2. Support/Resistance via K-Means (20 Points) ──
    sr_pts = 0
    closest_node = min(KMEANS_NODES_MOCK, key=lambda n: abs(current_price - n))
    distance_pct = abs(current_price - closest_node) / closest_node * 100
    for node in KMEANS_NODES_MOCK:
        if abs(current_price - node) / node <= 0.003:
            sr_pts = 20
            break
    
    icon = "✅" if sr_pts > 0 else "❌"
    scoring_logger.info(f"  2. Support/Resistance   — {icon} {sr_pts:>2}/20 pts | Got: Nearest node ${closest_node:,} ({distance_pct:.2f}% away) | Need: Within 0.3% of K-Means node")
    score += sr_pts
    
    # ── 3. Momentum & Reversal — RSI (20 Points) ──
    rsi = ta.rsi(df['close'], length=14)
    momentum_pts = 0
    if rsi is not None and not pd.isna(rsi.iloc[-1]):
        current_rsi = float(rsi.iloc[-1])
        if trend_direction == "LONG" and current_rsi < 35:
            momentum_pts = 20
        elif trend_direction == "SHORT" and current_rsi > 65:
            momentum_pts = 20
        
        icon = "✅" if momentum_pts > 0 else "❌"
        need = f"RSI {'< 35 (oversold)' if trend_direction == 'LONG' else '> 65 (overbought)'}"
        scoring_logger.info(f"  3. Momentum & Reversal  — {icon} {momentum_pts:>2}/20 pts | Got: RSI = {current_rsi:.2f} | Need: {need}")
    else:
        scoring_logger.info(f"  3. Momentum & Reversal  — ❌  0/20 pts | Got: RSI = N/A | Need: Valid RSI(14)")
    score += momentum_pts
        
    # ── 4. Market Sentiment — VADER (15 Points) ──
    mocked_sentiment_score = 0.65 
    sentiment_pts = 0
    if trend_direction == "LONG" and mocked_sentiment_score > 0.5:
        sentiment_pts = 15
    elif trend_direction == "SHORT" and mocked_sentiment_score < -0.5:
        sentiment_pts = 15
    
    icon = "✅" if sentiment_pts > 0 else "❌"
    need = f"Sentiment {'> 0.5 (bullish)' if trend_direction == 'LONG' else '< -0.5 (bearish)'}"
    scoring_logger.info(f"  4. Market Sentiment     — {icon} {sentiment_pts:>2}/15 pts | Got: VADER = {mocked_sentiment_score:+.2f} [MOCKED] | Need: {need}")
    score += sentiment_pts
        
    # ── 5. Chart & Candlestick Patterns (10 Points) ──
    mocked_pattern_found = True
    pattern_pts = 10 if mocked_pattern_found else 0
    
    icon = "✅" if pattern_pts > 0 else "❌"
    pattern_name = "Bull Flag [MOCKED]" if trend_direction == "LONG" else "Bear Flag [MOCKED]"
    scoring_logger.info(f"  5. Chart Patterns       — {icon} {pattern_pts:>2}/10 pts | Got: {pattern_name if mocked_pattern_found else 'No pattern'} | Need: Valid pattern match")
    score += pattern_pts
        
    # ── 6. Psychological Round Numbers (10 Points) ──
    remainder = current_price % 1000
    nearest_round = round(current_price / 1000) * 1000
    round_distance_pct = abs(current_price - nearest_round) / current_price * 100
    round_pts = 0
    if remainder <= (current_price * 0.005) or remainder >= 1000 - (current_price * 0.005):
        round_pts = 10
    
    icon = "✅" if round_pts > 0 else "❌"
    scoring_logger.info(f"  6. Round Numbers        — {icon} {round_pts:>2}/10 pts | Got: Nearest ${nearest_round:,} ({round_distance_pct:.2f}% away) | Need: Within 0.5% of $1000 round")
    score += round_pts

    # ── Final Summary ──
    scoring_logger.info("  ──────────────────────────────────────────")
    threshold_icon = "✅" if score >= 70 else "❌"
    scoring_logger.info(f"  TOTAL SCORE: {score}/100 pts | Threshold: ≥ 70 pts {threshold_icon}")
    scoring_logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    return score

def generate_dynamic_targets(df: pd.DataFrame, entry_price: float, direction: str):
    atr = ta.atr(df['high'], df['low'], df['close'], length=14).iloc[-1]
    
    if direction == "LONG":
        tp = entry_price + (3.0 * atr)
        sl = entry_price - (1.5 * atr)
    else:  # SHORT
        tp = entry_price - (3.0 * atr)
        sl = entry_price + (1.5 * atr)
    
    scoring_logger.info(f"  🎯 Targets | ATR: {atr:.2f} | TP: ${tp:,.2f} | SL: ${sl:,.2f}")
        
    return tp, sl
