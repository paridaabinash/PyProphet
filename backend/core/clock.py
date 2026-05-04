"""
Virtual clock — the keystone for record-and-replay determinism.

In live mode (`_active = LIVE_CLOCK`), every call returns wall-clock — identical
behavior to direct time.time() / datetime.utcnow() calls.

In replay mode (`_active = ReplayClock(...)`), every call returns the recorded
event timestamp the driver is currently positioned at. Code that reads "now"
through this module sees the same answer it saw when the event was first ingested
live, so wall-clock-sensitive scoring (regime sessions, staleness gates, signal
cooldowns) produces identical output across live and replay.

Usage:
    from backend.core import clock
    now_s = clock.get().time()
    now_dt = clock.get().utcnow()
    now_tz = clock.get().now_utc()
"""
from __future__ import annotations

import time as _time
from datetime import datetime, timezone


class Clock:
    """Live clock — delegates to the stdlib. Default in production."""

    def time(self) -> float:
        return _time.time()

    def utcnow(self) -> datetime:
        return datetime.utcnow()

    def now_utc(self) -> datetime:
        return datetime.now(timezone.utc)


class ReplayClock(Clock):
    """
    Virtual clock pinned to a recorded event timestamp.

    The replay driver calls `set(event.captured_at_ms)` before each event/tick;
    every wall-clock call from inside the brain/lifecycle then returns that
    pinned moment instead of today's wall-clock.
    """

    def __init__(self, initial_ms: int = 0) -> None:
        self._virtual_ms: int = initial_ms

    def set(self, virtual_ms: int) -> None:
        """Advance the virtual clock to a specific epoch-ms moment."""
        self._virtual_ms = virtual_ms

    def time(self) -> float:
        return self._virtual_ms / 1000.0

    def utcnow(self) -> datetime:
        return datetime.utcfromtimestamp(self._virtual_ms / 1000.0)

    def now_utc(self) -> datetime:
        return datetime.fromtimestamp(self._virtual_ms / 1000.0, tz=timezone.utc)


_LIVE_CLOCK = Clock()
_active: Clock = _LIVE_CLOCK


def get() -> Clock:
    """Return the currently active clock (live or replay)."""
    return _active


def use_replay(replay_clock: ReplayClock) -> None:
    """Activate a ReplayClock for the duration of a replay job."""
    global _active
    _active = replay_clock


def reset_to_live() -> None:
    """Restore the live clock — call when a replay job finishes or fails."""
    global _active
    _active = _LIVE_CLOCK


def is_replay() -> bool:
    """True iff a replay clock is currently active."""
    return _active is not _LIVE_CLOCK
