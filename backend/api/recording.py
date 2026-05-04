"""
Recording control endpoints.

Lets a user toggle the raw event recorder on/off at runtime without restarting
the server, and exposes a stats endpoint for the UI status pill.

GET    /api/recording/status     — { enabled, queued, dropped, flushed }
POST   /api/recording/enable     — turn capture on
POST   /api/recording/disable    — turn capture off
"""
from __future__ import annotations

from fastapi import APIRouter

from backend.services.recorder import recorder

router = APIRouter()


@router.get("/recording/status")
async def get_status() -> dict:
    return recorder.stats()


@router.post("/recording/enable")
async def enable_recording() -> dict:
    recorder.enable()
    return recorder.stats()


@router.post("/recording/disable")
async def disable_recording() -> dict:
    recorder.disable()
    return recorder.stats()
