"""FastAPI application factory and lifecycle."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from src.api.routers import admin, auth, export, market, position, trade
from src.api.ws.hub import websocket_hub
from src.api.ws.routes import router as websocket_router
from src.config import load_from_db, validate_runtime_config, web_config
from src.dao import MarketStateDao, get_connection
from src.services import MarketEngine, process_market_close


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_runtime_config()
    load_from_db()
    websocket_hub.bind_loop(asyncio.get_running_loop())
    engine = MarketEngine(event_callback=websocket_hub.publish_from_thread)
    engine.on_close(process_market_close)
    app.state.market_engine = engine
    try:
        engine.start_scheduler()
        yield
    finally:
        await asyncio.to_thread(engine.stop)


app = FastAPI(
    title="StockMarket API",
    version="1.0.0",
    description="股票交易模拟系统 v1.0 REST API",
    lifespan=lifespan,
)

logger = logging.getLogger(__name__)

app.add_middleware(
    CORSMiddleware,
    allow_origins=web_config.cors_origins,
    allow_credentials=web_config.cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    code = 1 if exc.status_code == 401 else 2 if exc.status_code == 403 else 4
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": code, "message": str(exc.detail), "data": None},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=jsonable_encoder(
            {"code": 3, "message": "请求参数错误", "data": exc.errors()}
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "未处理的 API 异常",
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={"code": 5, "message": "服务器内部错误", "data": None},
    )


@app.get("/health", tags=["系统"])
def health() -> dict:
    engine = getattr(app.state, "market_engine", None)
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "service": "StockMarket",
            "market_leader": bool(engine and engine.is_leader),
            "market_thread_alive": bool(engine and engine.scheduler_alive),
            "market_scheduler_error": engine.scheduler_error if engine else None,
        },
    }


@app.get("/ready", tags=["系统"])
def readiness():
    """Report whether a live market leader is available for safe trading."""
    engine = getattr(app.state, "market_engine", None)
    try:
        conn = get_connection()
        try:
            leader_owner, ready_owner = (
                MarketStateDao(conn).market_authority_owners()
            )
        finally:
            conn.close()
    except Exception:
        leader_owner = None
        ready_owner = None
    ready = leader_owner is not None and ready_owner == leader_owner
    payload = {
        "code": 0 if ready else 5,
        "message": "ready" if ready else "market scheduler unavailable",
        "data": {
            "service": "StockMarket",
            "market_leader_available": leader_owner is not None,
            "market_ready_available": ready_owner is not None,
            "market_leader": bool(engine and engine.is_leader),
            "market_thread_alive": bool(engine and engine.scheduler_alive),
            "market_scheduler_error": engine.scheduler_error if engine else None,
        },
    }
    return JSONResponse(status_code=200 if ready else 503, content=payload)


for api_router in (
    auth.router,
    market.router,
    trade.router,
    position.router,
    admin.router,
    export.router,
):
    app.include_router(api_router, prefix="/api")

app.include_router(websocket_router)
