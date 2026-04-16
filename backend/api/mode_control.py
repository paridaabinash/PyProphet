"""
/api/mode — Hot mode switching endpoint.
Changes brain + exchange mode at runtime without server restart.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import logging

from backend.config import (
    get_brain_mode, get_exchange_mode, set_mode,
    VALID_BRAIN_MODES, VALID_EXCHANGE_MODES,
)
from backend.database import AsyncSessionLocal
from backend.models import ModeSession

router = APIRouter()
logger = logging.getLogger("backend.services.scoring")


class ModeRequest(BaseModel):
    brain_mode: str
    exchange_mode: str


@router.get("/mode")
async def get_current_mode():
    """Returns the currently active brain + exchange mode."""
    return {
        "brain_mode": get_brain_mode(),
        "exchange_mode": get_exchange_mode(),
        "valid_brain_modes": list(VALID_BRAIN_MODES),
        "valid_exchange_modes": list(VALID_EXCHANGE_MODES),
    }


@router.patch("/mode")
async def switch_mode(req: ModeRequest):
    """
    Hot-switch brain and exchange mode.
    The brain router picks up the new mode on the next scoring cycle.
    """
    old_brain = get_brain_mode()
    old_exchange = get_exchange_mode()

    success, message = set_mode(req.brain_mode, req.exchange_mode)

    if not success:
        raise HTTPException(status_code=403, detail=message)

    # Log the mode switch to DB for audit trail
    async with AsyncSessionLocal() as session:
        try:
            session.add(ModeSession(
                brain_mode=req.brain_mode,
                exchange_mode=req.exchange_mode,
                switched_from_brain=old_brain,
                switched_from_exchange=old_exchange,
            ))
            await session.commit()
        except Exception:
            await session.rollback()

    logger.info(
        f"MODE SWITCH: {old_brain}/{old_exchange} -> "
        f"{req.brain_mode}/{req.exchange_mode}"
    )

    return {
        "status": "ok",
        "brain_mode": req.brain_mode,
        "exchange_mode": req.exchange_mode,
        "table_namespace": f"{req.brain_mode}_{req.exchange_mode}",
        "message": message,
    }
