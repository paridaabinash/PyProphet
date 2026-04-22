import asyncio
import json
import time
import hashlib
import websockets
import pandas as pd
import pandas_ta as ta
import requests
import logging
from collections import deque
from datetime import datetime

from sqlalchemy import select, func
from backend.config import (
    SYMBOL, KLINE_INTERVAL, HISTORICAL_CANDLES, HISTORICAL_CANDLES_5M,
    KLINE_WS_URL, KLINE_5M_WS_URL, ORDERBOOK_WS_URL, BINANCE_REST_URL,
    SCORING_THROTTLE_S, HTF_EMA_CACHE_TTL_S, HTF_EMA_LENGTH, HTF_EMA_CANDLES,
    get_brain_mode, get_exchange_mode,
    TRADE_AMOUNT_USDT, MAX_CONCURRENT_TRADES,
    OI_CACHE_TTL_S, BINANCE_FUTURES_OI_URL, BINANCE_FUTURES_LS_URL,
)
from backend.brain.market_state import MarketState
from backend.brain.scoring_detail import ScoringDetail
from backend.database import AsyncSessionLocal
from backend.models import AppSignal, UserTrade, ScoringSnapshot
from backend.api.ws import manager

logger = logging.getLogger(__name__)
scoring_logger = logging.getLogger("backend.services.scoring")

# ─── Shared Market State (populated by WS streams, consumed by brain) ─────
market_state = MarketState()


# ─── Historical Warm-up ──────────────────────────────────────────────────────

def fetch_klines(symbol: str, interval: str, limit: int, max_retries: int = 5) -> list:
    """Fetches klines from Binance REST API with retry logic. Returns raw kline rows."""
    for attempt in range(1, max_retries + 1):
        try:
            params = {"symbol": symbol, "interval": interval, "limit": limit}
            response = requests.get(BINANCE_REST_URL, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            wait_time = 2 ** attempt
            logger.error(f"[fetch_klines] Attempt {attempt}/{max_retries} failed ({interval}): {e}")
            if attempt < max_retries:
                import time as _time
                _time.sleep(wait_time)
    logger.critical(f"[fetch_klines] All {max_retries} attempts failed for {symbol} {interval}.")
    return []


def fetch_historical_warmup(max_retries: int = 5):
    """Fetches 1m and 5m candles concurrently to populate both deques on startup."""
    # ── 1m candles (300 bars) ─────────────────────────────────────────────────
    logger.info(f"[Warmup] Fetching {HISTORICAL_CANDLES} × 1m candles for {SYMBOL}...")
    rows_1m = fetch_klines(SYMBOL, KLINE_INTERVAL, HISTORICAL_CANDLES, max_retries)
    for k in rows_1m:
        market_state.candles_buffer.append({
            "timestamp": pd.to_datetime(k[0], unit='ms'),
            "open":  float(k[1]),
            "high":  float(k[2]),
            "low":   float(k[3]),
            "close": float(k[4]),
            "volume": float(k[5]),
        })
    logger.info(f"[Warmup] 1m loaded: {len(market_state.candles_buffer)} candles.")

    # ── 5m candles (100 bars ≈ 8.3 hours of HTF structure) ───────────────────
    logger.info(f"[Warmup] Fetching {HISTORICAL_CANDLES_5M} × 5m candles for {SYMBOL}...")
    rows_5m = fetch_klines(SYMBOL, "5m", HISTORICAL_CANDLES_5M, max_retries)
    for k in rows_5m:
        market_state.candles_buffer_5m.append({
            "timestamp": pd.to_datetime(k[0], unit='ms'),
            "open":  float(k[1]),
            "high":  float(k[2]),
            "low":   float(k[3]),
            "close": float(k[4]),
            "volume": float(k[5]),
        })
    logger.info(f"[Warmup] 5m loaded: {len(market_state.candles_buffer_5m)} candles.")


# ─── 1H EMA Cache Loop ───────────────────────────────────────────────────────

async def htf_ema_cache_loop():
    """Background task: refreshes the 1H 200 EMA every 5 minutes instead of per-tick."""
    while True:
        try:
            resp = await asyncio.to_thread(
                requests.get,
                BINANCE_REST_URL,
                params={"symbol": SYMBOL, "interval": "1h", "limit": HTF_EMA_CANDLES},
                timeout=15
            )
            if resp.status_code == 200:
                data = resp.json()
                df = pd.DataFrame(data, columns=['t','o','h','l','c','v','_','_','_','_','_','_'])
                df['c'] = df['c'].astype(float)
                ema = ta.ema(df['c'], length=HTF_EMA_LENGTH)
                if ema is not None and not pd.isna(ema.iloc[-1]):
                    market_state.htf_ema_cached = float(ema.iloc[-1])
                    logger.info(f"[EMA Cache] 1H 200 EMA refreshed: {market_state.htf_ema_cached:.2f}")
        except Exception as e:
            logger.error(f"[EMA Cache] Failed to refresh: {e}")

        await asyncio.sleep(HTF_EMA_CACHE_TTL_S)


# ─── Kline WebSocket Stream ──────────────────────────────────────────────────

async def kline_ws():
    """Listens to the 1m kline stream. Populates tick buffer on every message,
    appends closed candles to the candle buffer, and broadcasts indicator updates."""
    while True:
        try:
            async with websockets.connect(KLINE_WS_URL) as ws:
                logger.info(f"[Kline WS] Connected: {KLINE_WS_URL}")
                while True:
                    msg = await ws.recv()
                    data = json.loads(msg)
                    kline = data['k']

                    price = float(kline['c'])
                    market_state.current_price = price

                    # Feed tick buffer on EVERY message (not just candle close)
                    market_state.tick_buffer.append({
                        "price": price,
                        "timestamp": time.time(),
                        "volume": float(kline['v'])
                    })

                    # Update partial candle (the currently forming candle)
                    market_state.partial_candle = {
                        "open": float(kline['o']),
                        "high": float(kline['h']),
                        "low": float(kline['l']),
                        "close": price,
                        "volume": float(kline['v']),
                        "timestamp_ms": int(kline['t'])
                    }

                    # On candle close: append to candle buffer + broadcast indicators
                    if kline['x']:
                        new_candle = {
                            "timestamp": pd.to_datetime(kline['t'], unit='ms'),
                            "open": float(kline['o']),
                            "high": float(kline['h']),
                            "low": float(kline['l']),
                            "close": price,
                            "volume": float(kline['v'])
                        }
                        market_state.candles_buffer.append(new_candle)

                        scoring_logger.info(
                            f"[CANDLE CLOSED] {new_candle['timestamp']} | "
                            f"Close: {new_candle['close']}"
                        )

                        # Generate and broadcast dynamic indicators
                        await _broadcast_indicators(kline['t'])

        except Exception as e:
            logger.error(f"[Kline WS] Error: {e}. Reconnecting in 5s...")
            await asyncio.sleep(5)


async def _broadcast_indicators(candle_open_time_ms: int):
    """Reads indicators.json and broadcasts computed values to the dashboard."""
    try:
        df = market_state.get_candles_df()
        if df.empty:
            return

        with open("indicators.json", "r") as f:
            indicators = json.load(f)

        for ind in indicators:
            if "type" in ind and "length" in ind and "id" in ind:
                if ind["type"] == "sma":
                    df[ind["id"]] = ta.sma(df['close'], length=ind["length"])
                elif ind["type"] == "ema":
                    df[ind["id"]] = ta.ema(df['close'], length=ind["length"])

        latest_row = df.iloc[-1]
        payload: dict = {
            "type": "indicator_update",
            "time": int(candle_open_time_ms / 1000)
        }

        for ind in indicators:
            if ind["id"] in latest_row and pd.notna(latest_row[ind["id"]]):
                payload[ind["id"]] = float(latest_row[ind["id"]])

        if len(payload) > 2:
            await manager.broadcast(payload)

    except Exception as e:
        logger.error(f"[Indicators] Failed to generate: {e}")


# ─── 5m Kline WebSocket Stream ───────────────────────────────────────────────

async def kline_5m_ws():
    """Listens to the 5m kline stream. Appends closed 5m candles to candles_buffer_5m.
    These are the HTF structural anchors consumed by _score_liquidation (swing pivot
    detection) — higher timeframe means fewer false pivots than 1m alone."""
    while True:
        try:
            async with websockets.connect(KLINE_5M_WS_URL) as ws:
                logger.info(f"[5m Kline WS] Connected: {KLINE_5M_WS_URL}")
                while True:
                    msg = await ws.recv()
                    data = json.loads(msg)
                    kline = data['k']

                    # Only append on candle close — partial 5m bars are not useful here
                    if kline['x']:
                        new_candle = {
                            "timestamp": pd.to_datetime(kline['t'], unit='ms'),
                            "open":  float(kline['o']),
                            "high":  float(kline['h']),
                            "low":   float(kline['l']),
                            "close": float(kline['c']),
                            "volume": float(kline['v']),
                        }
                        market_state.candles_buffer_5m.append(new_candle)
                        logger.debug(
                            f"[5m Candle] {new_candle['timestamp']} | "
                            f"Close: {new_candle['close']}"
                        )

        except Exception as e:
            logger.error(f"[5m Kline WS] Error: {e}. Reconnecting in 5s...")
            await asyncio.sleep(5)


# ─── Order Book WebSocket Stream ─────────────────────────────────────────────

async def orderbook_ws():
    """Listens to the depth5@100ms stream. Stores parsed snapshots for scoring."""
    while True:
        try:
            async with websockets.connect(ORDERBOOK_WS_URL) as ws:
                logger.info(f"[OB WS] Connected: {ORDERBOOK_WS_URL}")
                while True:
                    msg = await ws.recv()
                    data = json.loads(msg)

                    snapshot = {
                        "bids": [(float(p), float(q)) for p, q in data.get("bids", [])],
                        "asks": [(float(p), float(q)) for p, q in data.get("asks", [])],
                        "timestamp": time.time()
                    }
                    market_state.orderbook_snapshots.append(snapshot)

        except Exception as e:
            logger.error(f"[OB WS] Error: {e}. Reconnecting in 5s...")
            await asyncio.sleep(5)


# ─── Open Interest Cache Loop ────────────────────────────────────────────────

async def oi_cache_loop():
    """Background task: refreshes open interest + long/short ratio every 30s."""
    while True:
        try:
            # Fetch open interest
            oi_resp = await asyncio.to_thread(
                requests.get,
                BINANCE_FUTURES_OI_URL,
                params={"symbol": SYMBOL},
                timeout=10
            )
            if oi_resp.status_code == 200:
                oi_data = oi_resp.json()
                oi_value = float(oi_data.get("openInterest", 0))
                market_state.open_interest = oi_value
                market_state.oi_history.append(oi_value)

            # Fetch long/short ratio
            ls_resp = await asyncio.to_thread(
                requests.get,
                BINANCE_FUTURES_LS_URL,
                params={"symbol": SYMBOL, "period": "5m", "limit": 1},
                timeout=10
            )
            if ls_resp.status_code == 200:
                ls_data = ls_resp.json()
                if ls_data:
                    market_state.long_short_ratio = float(ls_data[0].get("longShortRatio", 1.0))

            logger.info(
                f"[OI Cache] OI: {market_state.open_interest:.2f} | "
                f"L/S Ratio: {market_state.long_short_ratio:.3f} | "
                f"History: {len(market_state.oi_history)} readings"
            )
        except Exception as e:
            logger.error(f"[OI Cache] Failed to refresh: {e}")

        await asyncio.sleep(OI_CACHE_TTL_S)


# ─── Scoring Loop (Throttled) ────────────────────────────────────────────────

def _ob_hash(snapshots: deque) -> str:
    """Quick hash of latest order book to detect meaningful changes."""
    if not snapshots:
        return ""
    latest = snapshots[-1]
    raw = str(latest["bids"][:3]) + str(latest["asks"][:3])
    return hashlib.md5(raw.encode()).hexdigest()


async def scoring_loop():
    """Runs the brain scoring engine at a throttled interval with change detection."""
    last_score_time = 0.0
    last_ob_hash = ""
    last_tick_count = 0

    # Import here to avoid circular import at module level
    from backend.brain.router import evaluate as brain_evaluate

    while True:
        await asyncio.sleep(0.5)  # Base polling interval

        now = time.time()
        if now - last_score_time < SCORING_THROTTLE_S:
            continue

        # Only score if input data has changed
        current_ob_hash = _ob_hash(market_state.orderbook_snapshots)
        current_tick_count = len(market_state.tick_buffer)

        if current_ob_hash == last_ob_hash and current_tick_count == last_tick_count:
            continue

        if not market_state.candles_buffer or market_state.current_price == 0:
            continue

        last_score_time = now
        last_ob_hash = current_ob_hash
        last_tick_count = current_tick_count

        try:
            detail = await brain_evaluate(market_state)
            # Fire-and-forget snapshot persistence — never blocks scoring
            asyncio.create_task(_persist_snapshot(detail))

            # Broadcast layer data for chart overlays (every scoring cycle)
            await _broadcast_layer_update(detail)

            if detail.brain_result:
                await _emit_signal(detail.brain_result)
        except Exception as e:
            logger.error(f"[Scoring Loop] Error: {e}")


# ─── Layer Update Broadcasting ───────────────────────────────────────────────

async def _broadcast_layer_update(detail: ScoringDetail):
    """Broadcast liquidation zones and trend channel geometry for chart overlays."""
    try:
        payload: dict = {
            "type": "layer_update",
            "price": detail.current_price,
            "timestamp": time.time(),
        }

        # Structural liquidity levels — buy_side = swing highs, sell_side = swing lows.
        # Send nearest 5 of each so the chart can draw horizontal lines at each level.
        if detail.liq_zones and isinstance(detail.liq_zones, dict):
            price = detail.current_price
            buy_side  = detail.liq_zones.get("buy_side",  [])
            sell_side = detail.liq_zones.get("sell_side", [])

            nearest_buys = sorted(buy_side,  key=lambda p: abs(p - price))[:5]
            nearest_sells = sorted(sell_side, key=lambda p: abs(p - price))[:5]

            payload["liq_zones"] = {
                "buy_side":      [round(p, 2) for p in nearest_buys],
                "sell_side":     [round(p, 2) for p in nearest_sells],
                "nearest_below": detail.liq_zones.get("nearest_below"),
                "nearest_above": detail.liq_zones.get("nearest_above"),
            }

        # HTF Trend Channel
        if detail.htf_channel:
            payload["htf_channel"] = detail.htf_channel

        await manager.broadcast(payload)
    except Exception as e:
        logger.error(f"[Layer Broadcast] Failed: {e}")


# ─── Snapshot Persistence ────────────────────────────────────────────────────

async def _persist_snapshot(detail: ScoringDetail):
    """Persist a scoring evaluation snapshot. Called for every evaluation cycle."""
    try:
        async with AsyncSessionLocal() as session:
            from backend.enums import ScoringOutcome, Direction
            snap = ScoringSnapshot(
                pair=SYMBOL,
                current_price=detail.current_price,
                outcome=ScoringOutcome.to_int(detail.outcome),
                direction=Direction.get_int(detail.direction),
                gate_micro_trend_hh=detail.gate_micro_trend_hh,
                gate_micro_trend_hl=detail.gate_micro_trend_hl,
                gate_micro_trend_ll=detail.gate_micro_trend_ll,
                gate_micro_trend_lh=detail.gate_micro_trend_lh,
                gate_volatility_ratio=detail.gate_volatility_ratio,
                gate_spread_pct=detail.gate_spread_pct,
                score_ob_imbalance=detail.score_ob_imbalance,
                score_tick_momentum=detail.score_tick_momentum,
                score_micro_sr=detail.score_micro_sr,
                score_candle_body=detail.score_candle_body,
                score_body_accel=detail.score_body_accel,
                score_wick_rejection=detail.score_wick_rejection,
                score_volume_confirm=detail.score_volume_confirm,
                score_liquidation=detail.score_liquidation,
                score_htf_channel=detail.score_htf_channel,
                raw_total=detail.raw_total,
                normalized_score=detail.normalized_score,
                ob_imbalance_value=detail.ob_imbalance_value,
                tick_momentum_value=detail.tick_momentum_value,
                # signal_id linked after signal is written; left null for rejections
            )
            session.add(snap)
            await session.commit()
    except Exception as e:
        logger.error(f"[Snapshot] Failed to persist: {e}")


# ─── Signal Emission (DB + Broadcast) ────────────────────────────────────────

async def _emit_signal(result: dict):
    """Saves the brain result to DB, auto-executes a paper trade with USDT sizing,
    and broadcasts to UI. Uses a single transaction (batched commit)."""
    brain_mode = get_brain_mode()
    exchange_mode = get_exchange_mode()

    async with AsyncSessionLocal() as session:
        try:
            # Check concurrent trade limit (per pair, per mode)
            from backend.enums import Direction, SignalTier, BrainMode, ExchangeMode, TradeStatus
            active_count = await session.execute(
                select(func.count(UserTrade.id))
                .join(AppSignal)
                .where(
                    UserTrade.status == TradeStatus.to_int("ACTIVE"),
                    AppSignal.pair == SYMBOL,
                    UserTrade.brain_mode == BrainMode.to_int(brain_mode),
                    UserTrade.exchange_mode == ExchangeMode.to_int(exchange_mode),
                )
            )
            if (active_count.scalar() or 0) >= MAX_CONCURRENT_TRADES:
                scoring_logger.info(
                    f"[SKIP] Max {MAX_CONCURRENT_TRADES} concurrent trades — "
                    f"waiting for active trades to close"
                )
                return

            new_signal = AppSignal(
                pair=SYMBOL,
                direction=Direction.to_int(result["direction"]),
                probability_score=int(result["score"]),
                suggested_entry_price=result["entry"],
                suggested_tp=result["tp"],
                suggested_sl=result["sl"],
                expected_timeframe_mins=result["time_limit_s"] // 60 or 1,
                signal_tier=SignalTier.to_int(result["signal_tier"]),
                ob_imbalance=result["ob_imbalance"],
                tick_momentum=result["tick_momentum"],
                trade_duration_s=result["time_limit_s"],
                brain_mode=BrainMode.to_int(brain_mode),
                exchange_mode=ExchangeMode.to_int(exchange_mode),
            )
            session.add(new_signal)
            await session.flush()

            # Position sizing
            entry_price = result["entry"]
            quantity = TRADE_AMOUNT_USDT / entry_price

            trade = UserTrade(
                signal_id=new_signal.id,
                status=TradeStatus.to_int("ACTIVE"),
                actual_entry_price=entry_price,
                actual_tp=result["tp"],
                actual_sl=result["sl"],
                brain_mode=BrainMode.to_int(brain_mode),
                exchange_mode=ExchangeMode.to_int(exchange_mode),
                amount_usdt=TRADE_AMOUNT_USDT,
                quantity=quantity,
                opened_at=datetime.utcnow(),
            )
            session.add(trade)
            await session.commit()

            scoring_logger.info(
                f">>> [{brain_mode}/{exchange_mode}] {result['signal_tier']} "
                f"{result['score']:.0f}% {result['direction']} | "
                f"ID: {new_signal.id} | Entry: {entry_price:.2f} | "
                f"TP: {result['tp']:.2f} | SL: {result['sl']:.2f} | "
                f"Size: ${TRADE_AMOUNT_USDT:.0f} ({quantity:.6f} BTC)"
            )

            payload = {
                "id": new_signal.id,
                "pair": SYMBOL,
                "direction": result["direction"],
                "score": int(result["score"]),
                "entry": entry_price,
                "tp": result["tp"],
                "sl": result["sl"],
                "signal_tier": result["signal_tier"],
                "ob_imbalance": round(result["ob_imbalance"], 4),
                "tick_momentum": round(result["tick_momentum"], 2),
                "brain_mode": brain_mode,
                "exchange_mode": exchange_mode,
                "amount_usdt": TRADE_AMOUNT_USDT,
                "quantity": round(quantity, 8),
            }
            await manager.broadcast(payload)

        except Exception as e:
            await session.rollback()
            logger.error(f"[Signal Emit] Database error: {e}")


# ─── Main Entry Point ────────────────────────────────────────────────────────

async def binance_ws_ingestion():
    """Starts all data streams and the scoring loop concurrently."""
    fetch_historical_warmup()

    await asyncio.gather(
        kline_ws(),
        kline_5m_ws(),
        orderbook_ws(),
        scoring_loop(),
        oi_cache_loop(),
        # htf_ema_cache_loop(),
    )
