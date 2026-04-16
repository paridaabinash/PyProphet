import logging
import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import List

router = APIRouter()

class LogConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        # print(f"[DEBUG - HOP 3] broadcast() called. Active connections to /ws/logs: {len(self.active_connections)}")
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
                #print(f"[DEBUG - HOP 4] Successfully sent message to a WebSocket client: {message[:30]}...")
            except Exception as e:
                #print(f"[DEBUG - ERROR] Failed to send WebSocket message: {e}")
                self.disconnect(connection)

log_manager = LogConnectionManager()

class WebSocketLogHandler(logging.Handler):
    def __init__(self, loop: asyncio.AbstractEventLoop):
        super().__init__()
        self.loop = loop

    def emit(self, record):
        try:
            msg = self.format(record)
            #print(f"[DEBUG - HOP 1] emit() captured logging record: {msg[:30]}...")
            if self.loop.is_running():
                # Schedule the broadcast into the event loop from any thread
                #print("[DEBUG - HOP 2] Scheduling log_manager.broadcast inside event loop...")
                asyncio.run_coroutine_threadsafe(log_manager.broadcast(msg), self.loop)
            else:
                pass
                #print("[DEBUG - ERROR] The asyncio event loop is not running!")
        except Exception as e:
            #print(f"[DEBUG - ERROR] emit() crashed: {e}")
            self.handleError(record)

@router.websocket("/ws/logs")
async def websocket_logs_endpoint(websocket: WebSocket):
    print(f"[DEBUG] New client attempting to connect to /ws/logs...")
    await log_manager.connect(websocket)
    print(f"[DEBUG] Client connected to /ws/logs successfully. Total connections: {len(log_manager.active_connections)}")
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        print("[DEBUG] Client disconnected from /ws/logs.")
        log_manager.disconnect(websocket)
