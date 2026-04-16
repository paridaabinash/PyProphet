from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import List
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_text(json.dumps(message))
            except Exception as e:
                logger.error(f"Error sending message to websocket: {e}")

manager = ConnectionManager()

@router.get("/test_ws")
async def test_websocket_broadcast():
    """Endpoint to manually trigger a fake signal broadcast for frontend testing."""
    test_payload = {
        "id": 999,
        "pair": "BTCUSDT",
        "direction": "LONG",
        "score": 95,
        "entry": 64000.00,
        "tp": 65000.00,
        "sl": 63500.00,
        "signal_tier": "STRONG",
        "ob_imbalance": 0.45,
        "tick_momentum": 12.5,
    }
    await manager.broadcast(test_payload)
    return {"status": "broadcast_sent"}

@router.websocket("/ws/dashboard")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # We don't expect the client to send us data in this MVP, we just broadcast to them.
            # But we must await receive() to keep the connection open and detect disconnects.
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
