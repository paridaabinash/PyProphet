import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from .database import engine, Base
from . import models
from .api import analytics
from .services.ingestion import binance_ws_ingestion
from .services.lifecycle import monitor_active_trades
from .services.recorder import recorder

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Setup global Python logger to echo across WebSocket
    loop = asyncio.get_running_loop()
    from .api.logger_ws import WebSocketLogHandler
    ws_handler = WebSocketLogHandler(loop)
    ws_handler.setFormatter(logging.Formatter('[{asctime}] {levelname}: {message}', style='{', datefmt='%H:%M:%S'))
    # Configure strict scoring logger to broadcast to UI AND the Terminal
    import sys
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(logging.Formatter('[{asctime}] {levelname}: {message}', style='{', datefmt='%H:%M:%S'))
    
    scoring_logger = logging.getLogger("backend.services.scoring")
    scoring_logger.setLevel(logging.INFO)
    scoring_logger.addHandler(ws_handler)
    scoring_logger.addHandler(stream_handler)
    
    # Send a startup heartbeat to the UI instantly
    scoring_logger.info("🟢 PyProphet Scoring Engine Daemon Online...")
    
    logger = logging.getLogger(__name__)
    
    # Initialize database tables — creates any missing tables (idempotent).
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Idempotent column-add migration for replay tagging on legacy DBs that
    # were bootstrapped from create_script.sql before sections 5–7 existed.
    # ADD COLUMN IF NOT EXISTS is a no-op when the column is already present,
    # so this is safe to run on every startup.
    from sqlalchemy import text
    async with engine.begin() as conn:
        for table in ("app_signals", "user_trades", "scoring_snapshots"):
            await conn.execute(text(
                f"ALTER TABLE {table} "
                f"ADD COLUMN IF NOT EXISTS replay_run_id INTEGER "
                f"REFERENCES replay_runs(id) ON DELETE CASCADE"
            ))
            await conn.execute(text(
                f"CREATE INDEX IF NOT EXISTS ix_{table}_replay_run_id "
                f"ON {table} (replay_run_id)"
            ))
    
    # Start the background ingestion and lifecycle loops
    async def safe_task_runner(coro, name):
        try:
            await coro
        except Exception as e:
            scoring_logger.error(f"BACKGROUND TASK {name} CRASHED: {e}")
            import traceback
            scoring_logger.error(traceback.format_exc())

    # Start the raw event recorder before ingestion so the first WS messages are captured.
    await recorder.start()

    ingestion_task = asyncio.create_task(safe_task_runner(binance_ws_ingestion(), "Ingestion"))
    lifecycle_task = asyncio.create_task(safe_task_runner(monitor_active_trades(), "Lifecycle"))

    logger.info("PyProphet Started: Database initialized and background loops running.")
    yield
    # Cleanup on shutdown — stop recorder last so any tail events from
    # ingestion/lifecycle on their way out get a chance to flush.
    ingestion_task.cancel()
    lifecycle_task.cancel()
    await recorder.stop()

app = FastAPI(title="PyProphet Backend", description="Real-Time Trading & Backtesting Engine", lifespan=lifespan)

# CORS — allow Angular dev server
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request
from fastapi.responses import JSONResponse

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=False,
)

# Global exception handler — ensures CORS headers are present even on 500s.
# Without this, an unhandled exception crashes before middleware can inject headers,
# causing "No Access-Control-Allow-Origin" in the browser instead of a real error.
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    import traceback
    import logging
    logging.getLogger(__name__).error(
        f"Unhandled exception on {request.url}: {exc}\n{traceback.format_exc()}"
    )
    return JSONResponse(
        status_code=500,
        content={"status": "error", "message": str(exc)},
        headers={"Access-Control-Allow-Origin": "http://localhost:4200"},
    )

# Mount static files for the Dashboard
app.mount("/dashboard", StaticFiles(directory="backend/static", html=True), name="static")

# Include Routers
from fastapi.responses import HTMLResponse
app.include_router(analytics.router, prefix="/api", tags=["Analytics"])

from .api.mode_control import router as mode_router
app.include_router(mode_router, prefix="/api", tags=["Mode Control"])

from .api.backtest_v2 import router as backtest_v2_router
app.include_router(backtest_v2_router, prefix="/api/backtest", tags=["Backtest v2"])

from .api.recording import router as recording_router
app.include_router(recording_router, prefix="/api", tags=["Recording"])

from .api.ws import router as ws_router
from .api.logger_ws import router as logger_router
app.include_router(ws_router, tags=["WebSockets"])
app.include_router(logger_router, tags=["Logs"])

@app.get("/")
async def root():
    with open("backend/templates/index.html", "r") as f:
        html_content = f.read()
    return HTMLResponse(content=html_content, status_code=200)
