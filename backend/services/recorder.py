"""
Raw event recorder — captures live ingestion inputs into raw_market_events.

Always-on by default while the FastAPI app is up and live ingestion is running.
Hooks fire from ingestion at the kline/depth/OI/L-S touchpoints; the recorder
buffers events in memory and flushes to Postgres in batches every ~2s (or
sooner if the buffer fills).

Replay reads the persisted rows back and drives the brain over them — see
backend/services/replay.py (Slice 2).
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import insert, delete

from backend.config import (
    RAW_EVENT_RECORDING_ENABLED,
    RAW_EVENT_FLUSH_INTERVAL_S,
    RAW_EVENT_FLUSH_BATCH_SIZE,
    RAW_EVENT_QUEUE_MAX,
    RAW_EVENT_RETENTION_DAYS,
)
from backend.database import AsyncSessionLocal
from backend.models import RawMarketEvent

logger = logging.getLogger(__name__)


# ─── Event type enum ─────────────────────────────────────────────────────
# Stable integer codes — must match the comments in scripts/create_script.sql
# section 5 and the consumer in backend/services/replay.py.
class EventType:
    KLINE_1M = 0
    KLINE_5M = 1
    KLINE_15M = 2
    KLINE_1H = 3
    DEPTH5 = 4
    OI = 5
    LS_RATIO = 6


class RawEventRecorder:
    """
    In-memory buffered recorder. Single instance lives in backend.main module
    and is started/stopped with the FastAPI lifespan.
    """

    def __init__(self) -> None:
        self._queue: asyncio.Queue[tuple[int, int, dict[str, Any]]] = asyncio.Queue(
            maxsize=RAW_EVENT_QUEUE_MAX
        )
        self._enabled: bool = RAW_EVENT_RECORDING_ENABLED
        self._flusher_task: asyncio.Task | None = None
        self._stop_event: asyncio.Event = asyncio.Event()
        self._dropped_count: int = 0
        self._flushed_count: int = 0

    # ─── Public API ─────────────────────────────────────────────────────
    @property
    def enabled(self) -> bool:
        return self._enabled

    def enable(self) -> None:
        if not self._enabled:
            logger.info("[Recorder] Enabled by runtime toggle")
            self._enabled = True

    def disable(self) -> None:
        if self._enabled:
            logger.info("[Recorder] Disabled by runtime toggle")
            self._enabled = False

    def stats(self) -> dict[str, int | bool]:
        return {
            "enabled": self._enabled,
            "queued": self._queue.qsize(),
            "dropped": self._dropped_count,
            "flushed": self._flushed_count,
        }

    def record(self, event_type: int, captured_at_ms: int, payload: dict[str, Any]) -> None:
        """
        Hot-path entry from ingestion. Non-blocking — drops on overflow with a
        single warning to avoid log floods. Synchronous (no await) so WS
        consumers can call it without context switching.
        """
        if not self._enabled:
            return
        try:
            self._queue.put_nowait((event_type, captured_at_ms, payload))
        except asyncio.QueueFull:
            self._dropped_count += 1
            if self._dropped_count == 1 or self._dropped_count % 1000 == 0:
                logger.warning(
                    f"[Recorder] Queue full — dropped {self._dropped_count} events"
                )

    # ─── Lifecycle (called from main.py lifespan) ───────────────────────
    async def start(self) -> None:
        if self._flusher_task is not None:
            return
        self._stop_event.clear()
        self._flusher_task = asyncio.create_task(self._flush_loop())
        logger.info(
            f"[Recorder] Started (enabled={self._enabled}, "
            f"flush_every={RAW_EVENT_FLUSH_INTERVAL_S}s, "
            f"batch_size={RAW_EVENT_FLUSH_BATCH_SIZE})"
        )

    async def stop(self) -> None:
        if self._flusher_task is None:
            return
        self._stop_event.set()
        try:
            await asyncio.wait_for(self._flusher_task, timeout=5.0)
        except asyncio.TimeoutError:
            self._flusher_task.cancel()
        self._flusher_task = None
        # Final drain — make sure no buffered events are lost on graceful shutdown.
        await self._flush_once(force=True)
        logger.info(
            f"[Recorder] Stopped — total flushed={self._flushed_count}, dropped={self._dropped_count}"
        )

    # ─── Internal ───────────────────────────────────────────────────────
    async def _flush_loop(self) -> None:
        """Drain the queue every RAW_EVENT_FLUSH_INTERVAL_S or sooner if it's full."""
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=RAW_EVENT_FLUSH_INTERVAL_S,
                )
            except asyncio.TimeoutError:
                pass  # normal periodic tick
            try:
                await self._flush_once()
            except Exception:
                logger.exception("[Recorder] Flush failed — events remain queued for retry")

    async def _flush_once(self, force: bool = False) -> None:
        """Drain up to RAW_EVENT_FLUSH_BATCH_SIZE events into one INSERT."""
        if self._queue.empty():
            return
        rows: list[dict[str, Any]] = []
        max_drain = self._queue.qsize() if force else RAW_EVENT_FLUSH_BATCH_SIZE
        for _ in range(max_drain):
            try:
                event_type, captured_at_ms, payload = self._queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            rows.append({
                "captured_at_ms": captured_at_ms,
                "event_type": event_type,
                "payload": payload,
            })
        if not rows:
            return
        async with AsyncSessionLocal() as session:
            await session.execute(insert(RawMarketEvent), rows)
            await session.commit()
        self._flushed_count += len(rows)


# ─── Module-level singleton ──────────────────────────────────────────────
recorder = RawEventRecorder()


# ─── Retention cleanup ───────────────────────────────────────────────────
async def cleanup_expired_events() -> int:
    """Delete raw_market_events rows older than RAW_EVENT_RETENTION_DAYS."""
    if RAW_EVENT_RETENTION_DAYS <= 0:
        return 0
    import time as _time
    cutoff_ms = int((_time.time() - RAW_EVENT_RETENTION_DAYS * 86400) * 1000)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            delete(RawMarketEvent).where(RawMarketEvent.captured_at_ms < cutoff_ms)
        )
        await session.commit()
    deleted = result.rowcount or 0
    if deleted > 0:
        logger.info(f"[Recorder] Pruned {deleted} expired raw_market_events rows (>{RAW_EVENT_RETENTION_DAYS}d old)")
    return deleted
