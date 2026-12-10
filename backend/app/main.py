"""FastAPI application entry point for SIFT."""

from contextlib import asynccontextmanager
import threading

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.core.config import get_settings
from app.core.logging import logger
from app.core.version import APPLICATION_VERSION
from app.database.connection import db_session, init_db
from app.security.rate_limit import RateLimitMiddleware
from app.services.yfinance_sync import sync_yfinance_nse


def _seed_default_stocks_if_empty() -> None:
    """Populate default NSE companies in background when starting with an empty DB."""
    try:
        with db_session() as conn:
            count_row = conn.execute("SELECT COUNT(*) AS cnt FROM companies").fetchone()
            if count_row and int(count_row["cnt"]) > 0:
                return
        logger.info("Empty database detected on startup; seeding default NSE companies via yfinance...")
        sync_yfinance_nse(period="3mo", include_indices=True)
    except Exception as exc:
        logger.warning("Background startup seed skipped/failed: %s", type(exc).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    settings = get_settings()
    if settings.enable_dev_yfinance and not settings.strict_dataset_only:
        threading.Thread(
            target=_seed_default_stocks_if_empty,
            name="sift-startup-seed",
            daemon=True,
        ).start()
    logger.info("SIFT backend initialized (env=%s)", settings.env)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SIFT — Autonomous Financial Intelligence & Research Platform",
        version=APPLICATION_VERSION,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(RateLimitMiddleware, max_requests_per_minute=settings.rate_limit_per_minute)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-API-Key"],
    )

    @app.exception_handler(Exception)
    async def safe_global_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s: %s", request.url.path, type(exc).__name__)
        origin = request.headers.get("origin", "")
        headers: dict[str, str] = {}
        if origin in settings.cors_origin_list or "*" in settings.cors_origin_list:
            headers["Access-Control-Allow-Origin"] = origin or "*"
            headers["Access-Control-Allow-Credentials"] = "true"
        safe_msg = str(exc).strip()[:180]
        detail = (
            f"Internal error ({type(exc).__name__}): {safe_msg}"
            if safe_msg
            else f"Internal error ({type(exc).__name__})."
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": detail},
            headers=headers,
        )

    app.include_router(router)
    return app


app = create_app()
