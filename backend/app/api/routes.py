"""REST API endpoints for SIFT Financial Intelligence & Research Platform."""

import json
import sqlite3
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse

from app.agents.orchestrator import execute_research_workflow
from app.core.config import ROOT_DIR, get_settings
from app.core.logging import logger
from app.core.version import APPLICATION_VERSION
from app.database.connection import db_session
from app.forecasting.engine import get_brier_evaluation, resolve_forecast_outcome
from app.forecasting.model import (
    forecast_instrument,
    get_model_forecast_evaluation,
    list_model_forecasts,
    resolve_model_forecast_outcome,
)
from app.ingestion.service import ingest_file, load_fixture_directory
from app.portfolio.engine import (
    RiskConstraintError,
    execute_paper_trade,
    get_portfolio_summary,
    reset_or_configure_account,
)
from app.providers.base import ProviderError
from app.providers.news import GDELTNewsProvider
from app.schemas.api import (
    BackgroundWorkerHealthResponse,
    ExchangeCalendarImportRequest,
    ForecastOutcomeRequest,
    HealthResponse,
    InstrumentMappingRequest,
    InstrumentVerificationRequest,
    ModelForecastOutcomeRequest,
    NewsSyncRequest,
    PortfolioInitRequest,
    PortfolioTradeRequest,
    ProviderHealthResponse,
    ProviderStatusResponse,
    ResearchRunRequest,
    ShockFeedRequest,
    YFinanceSyncRequest,
)
from app.security.admin_write import require_admin_write_access
from app.security.audit import record_audit_event
from app.security.guardrails import build_guardrail_metadata
from app.security.validation import safe_resolve_within, validate_upload_file
from app.services.market_data import (
    get_instrument_market_data,
    list_indian_instruments,
    market_overview,
    provider_health_defaults,
    register_market_instrument,
    sync_market_instrument,
)
from app.services.news_ingestion import list_company_news, sync_company_news
from app.services.provider_status import list_provider_health
from app.services.research_jobs import (
    create_research_job,
    execute_research_job,
    get_research_job,
)
from app.services.shock_lab import rerun_analysis_after_shock, submit_shock_feed_item
from app.services.yfinance_sync import sync_yfinance_nse

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthResponse)
def health_check():
    settings = get_settings()
    defaults = provider_health_defaults() + [GDELTNewsProvider().health()]
    gemini_status = (
        "not_selected"
        if settings.llm_provider.strip().lower() != "gemini"
        else "configured_not_verified"
        if settings.is_llm_configured
        else "credentials_required"
    )
    try:
        with db_session() as conn:
            conn.execute("SELECT 1").fetchone()
            comp_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM companies").fetchone()["cnt"]
            fix_cnt = conn.execute(
                "SELECT COUNT(*) AS cnt FROM companies WHERE is_fixture = 1"
            ).fetchone()["cnt"]
            providers = list_provider_health(conn, defaults)
    except sqlite3.Error as exc:
        logger.warning("Health check database query failed: %s", type(exc).__name__)
        failed_payload = HealthResponse(
            status="degraded",
            environment=settings.env,
            backend_status="running",
            database_connected=False,
            database_status="unavailable",
            llm=ProviderStatusResponse(**settings.public_provider_status()),
            gemini_status=gemini_status,
            market_providers=[
                asdict(item)
                for item in defaults
                if "market" in item.provider_kind
            ],
            news_providers=[
                asdict(item)
                for item in defaults
                if "news" in item.provider_kind
            ],
            background_worker=BackgroundWorkerHealthResponse(
                status="available",
                mode="fastapi_background_tasks",
                durable=False,
                message="Research jobs run inside the API process and do not survive process loss.",
            ),
            application_version=APPLICATION_VERSION,
            dataset_loaded=False,
            fixture_count=0,
        )
        return JSONResponse(status_code=503, content=failed_payload.model_dump(mode="json"))

    return HealthResponse(
        status="ok",
        environment=settings.env,
        backend_status="running",
        database_connected=True,
        database_status="connected",
        llm=ProviderStatusResponse(**settings.public_provider_status()),
        gemini_status=gemini_status,
        market_providers=[
            ProviderHealthResponse(**item)
            for item in providers
            if "market" in item["provider_kind"]
        ],
        news_providers=[
            ProviderHealthResponse(**item)
            for item in providers
            if "news" in item["provider_kind"]
        ],
        background_worker=BackgroundWorkerHealthResponse(
            status="available",
            mode="fastapi_background_tasks",
            durable=False,
            message="Research jobs run inside the API process and do not survive process loss.",
        ),
        application_version=APPLICATION_VERSION,
        dataset_loaded=comp_cnt > 0,
        fixture_count=fix_cnt,
    )


@router.get("/health/live")
def health_liveness():
    return {
        "status": "ok",
        "backend_status": "running",
        "application_version": APPLICATION_VERSION,
    }


@router.get("/health/ready")
def health_readiness():
    try:
        with db_session() as conn:
            conn.execute("SELECT 1").fetchone()
    except sqlite3.Error as exc:
        logger.warning("Readiness database query failed: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "database_status": "unavailable",
                "application_version": APPLICATION_VERSION,
            },
        )
    return {
        "status": "ready",
        "database_status": "connected",
        "optional_external_providers_required": False,
        "application_version": APPLICATION_VERSION,
    }


@router.get("/market/overview")
def get_india_market_overview():
    return market_overview()


@router.get("/market/indices")
def get_india_market_indices():
    return {"indices": market_overview()["indices"], "currency": "INR", "timezone": "Asia/Kolkata"}


@router.get("/stocks/search")
def search_indian_stocks(
    search: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=100),
):
    return {"instruments": list_indian_instruments(search, limit=limit)}


@router.post(
    "/market/instruments",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_write_access)],
)
def add_indian_market_instrument(req: InstrumentMappingRequest):
    try:
        return register_market_instrument(
            company_code=req.company_code,
            exchange=req.exchange,
            symbol=req.symbol,
            company_name=req.company_name,
            sector=req.sector,
            isin=req.isin,
            alpha_vantage_symbol=req.alpha_vantage_symbol,
            mapping_source=str(req.mapping_source),
            aliases=req.aliases,
            is_primary=req.is_primary,
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The exchange symbol or company mapping already conflicts with an existing record.",
        ) from exc


@router.get("/market/instruments/{instrument_id}")
def get_indian_market_instrument(instrument_id: str):
    try:
        return get_instrument_market_data(instrument_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/market/instruments/{instrument_id}/verify",
    dependencies=[Depends(require_admin_write_access)],
)
def verify_indian_market_instrument(
    instrument_id: str,
    req: InstrumentVerificationRequest,
):
    with db_session() as conn:
        instrument = conn.execute(
            """
            SELECT instrument_id, exchange, symbol, company_name
            FROM market_instruments WHERE instrument_id = ?
            """,
            (instrument_id,),
        ).fetchone()
        if instrument is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instrument not found.")
        conn.execute(
            """
            UPDATE market_instruments
            SET mapping_verified = 1, mapping_source = ?, updated_at = datetime('now')
            WHERE instrument_id = ?
            """,
            (str(req.verification_source), instrument_id),
        )
        record_audit_event(
            conn,
            event_type="instrument_mapping_operator_verified",
            resource_type="market_instrument",
            resource_id=instrument_id,
            details={
                "exchange": instrument["exchange"],
                "symbol": instrument["symbol"],
                "verification_source": str(req.verification_source),
                "verification_note": req.verification_note,
                "verified_by_application": False,
            },
        )
    return {
        "instrument_id": instrument_id,
        "mapping_verified": True,
        "message": "An operator attested to this mapping; SIFT did not independently verify the source.",
    }


@router.post(
    "/market/calendars/import",
    dependencies=[Depends(require_admin_write_access)],
)
def import_exchange_calendar(req: ExchangeCalendarImportRequest):
    verified_at = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    with db_session() as conn:
        conn.execute(
            "DELETE FROM exchange_holidays WHERE exchange = ? AND calendar_year = ?",
            (req.exchange, req.calendar_year),
        )
        conn.execute(
            """
            INSERT INTO exchange_calendar_imports (
                exchange, calendar_year, source_url, verified_at,
                verification_note, holiday_count
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(exchange, calendar_year) DO UPDATE SET
                source_url = excluded.source_url,
                verified_at = excluded.verified_at,
                verification_note = excluded.verification_note,
                holiday_count = excluded.holiday_count
            """,
            (
                req.exchange,
                req.calendar_year,
                str(req.source_url),
                verified_at,
                req.verification_note,
                len(req.holidays),
            ),
        )
        conn.executemany(
            """
            INSERT INTO exchange_holidays (
                exchange, holiday_date, holiday_name, source_url, verified_at, calendar_year
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    req.exchange,
                    holiday.holiday_date.isoformat(),
                    holiday.holiday_name,
                    str(req.source_url),
                    verified_at,
                    req.calendar_year,
                )
                for holiday in req.holidays
            ],
        )
        record_audit_event(
            conn,
            event_type="exchange_calendar_operator_verified",
            resource_type="exchange_calendar",
            resource_id=f"{req.exchange}:{req.calendar_year}",
            details={
                "source_url": str(req.source_url),
                "holiday_count": len(req.holidays),
                "verification_note": req.verification_note,
                "verified_by_application": False,
            },
        )
    return {
        "exchange": req.exchange,
        "calendar_year": req.calendar_year,
        "holiday_count": len(req.holidays),
        "calendar_verified": True,
        "verified_at": verified_at,
        "message": "An operator attested to the full annual exchange calendar; SIFT did not independently verify it.",
    }


@router.post(
    "/market/instruments/{instrument_id}/sync",
    dependencies=[Depends(require_admin_write_access)],
)
async def sync_indian_market_instrument(instrument_id: str):
    if get_settings().strict_dataset_only:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="External market data sync is disabled in strict dataset-only mode.",
        )
    try:
        return await sync_market_instrument(instrument_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProviderError as exc:
        response_status = (
            status.HTTP_429_TOO_MANY_REQUESTS
            if exc.code == "local_quota_limit"
            else status.HTTP_409_CONFLICT
            if exc.code == "symbol_mapping_required"
            else status.HTTP_503_SERVICE_UNAVAILABLE
            if exc.code == "credentials_required"
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(status_code=response_status, detail=str(exc)) from exc


@router.get("/news")
def get_financial_news(
    company_id: str | None = Query(default=None, max_length=64),
    include_stale: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=100),
):
    return {
        "articles": list_company_news(
            company_id,
            include_stale=include_stale,
            limit=limit,
        )
    }


@router.post("/news/sync", dependencies=[Depends(require_admin_write_access)])
async def sync_financial_news(req: NewsSyncRequest):
    if get_settings().strict_dataset_only:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="External news sync is disabled in strict dataset-only mode.",
        )
    try:
        return await sync_company_news(req.company_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProviderError as exc:
        response_status = (
            status.HTTP_429_TOO_MANY_REQUESTS
            if exc.code == "local_quota_limit"
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(status_code=response_status, detail=str(exc)) from exc


@router.post("/market/yfinance/sync", dependencies=[Depends(require_admin_write_access)])
def sync_indian_yfinance(req: YFinanceSyncRequest | None = None):
    if get_settings().strict_dataset_only:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="External market data sync is disabled in strict dataset-only mode.",
        )
    payload = req or YFinanceSyncRequest()
    try:
        result = sync_yfinance_nse(
            tickers=payload.tickers,
            period=payload.period,
            include_indices=payload.include_indices,
        )
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if not result["companies_synced"] and result["errors"]:
        first_err = result["errors"][0].get("error", "Yahoo Finance sync failed.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not sync NSE stocks via yfinance: {first_err}",
        )
    return result


@router.get("/providers/health")
def get_data_provider_health():
    defaults = provider_health_defaults() + [GDELTNewsProvider().health()]
    with db_session() as conn:
        return {"providers": list_provider_health(conn, defaults)}


@router.get("/agents/status")
def get_agent_status():
    settings = get_settings()
    agent_roles = {
        "quant": "Quantitative price and benchmark analyst",
        "fundamental": "Financial filings and earnings analyst",
        "sentiment": "News and narrative analyst",
        "integrity": "Credibility and prompt-injection sentinel",
        "judge": "Qualitative research synthesis",
    }
    with db_session() as conn:
        latest_runs = conn.execute(
            """
            SELECT r.agent_name, r.status, r.ai_executed, r.error_message, r.created_at
            FROM agent_runs r
            JOIN (
                SELECT agent_name, MAX(created_at) AS latest_created
                FROM agent_runs GROUP BY agent_name
            ) latest
              ON latest.agent_name = r.agent_name AND latest.latest_created = r.created_at
            """
        ).fetchall()
    recent = {row["agent_name"]: dict(row) for row in latest_runs}
    return {
        "provider": settings.public_provider_status(),
        "agents": [
            {
                "agent_name": name,
                "role": role,
                "mode": "gemini" if settings.is_llm_configured else "deterministic",
                "status": recent[name]["status"]
                if name in recent
                else "not_tested"
                if settings.is_llm_configured
                else "ready",
                "ai_executed": bool(recent[name]["ai_executed"]) if name in recent else False,
                "has_error": bool(recent[name]["error_message"]) if name in recent else False,
                "last_run_at": recent[name]["created_at"] if name in recent else None,
            }
            for name, role in agent_roles.items()
        ],
    }


@router.get("/model-forecasts")
def get_model_forecasts(instrument_id: str | None = Query(default=None, max_length=64)):
    return {"forecasts": list_model_forecasts(instrument_id)}


@router.get("/model-forecasts/evaluation")
def get_model_forecast_metrics():
    return get_model_forecast_evaluation()


@router.post(
    "/model-forecasts/{model_forecast_id}/resolve",
    dependencies=[Depends(require_admin_write_access)],
)
def resolve_model_forecast(
    model_forecast_id: str,
    req: ModelForecastOutcomeRequest,
):
    try:
        return resolve_model_forecast_outcome(
            model_forecast_id,
            req.actual_class,
            req.actual_return,
            req.resolved_at,
        )
    except ValueError as exc:
        response_status = (
            status.HTTP_404_NOT_FOUND
            if str(exc) == "Model forecast not found."
            else status.HTTP_409_CONFLICT
        )
        raise HTTPException(status_code=response_status, detail=str(exc)) from exc


@router.post(
    "/market/instruments/{instrument_id}/forecasts/run",
    dependencies=[Depends(require_admin_write_access)],
)
def run_instrument_forecasts(instrument_id: str):
    try:
        return {
            "instrument_id": instrument_id,
            "forecasts": [
                forecast_instrument(instrument_id, horizon)
                for horizon in (1, 5, 20)
            ],
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/dashboard")
def get_dashboard_overview():
    settings = get_settings()
    with db_session() as conn:
        total_companies = conn.execute("SELECT COUNT(*) AS cnt FROM companies").fetchone()["cnt"]
        completed_research = conn.execute(
            "SELECT COUNT(*) AS cnt FROM research_sessions WHERE status = 'completed'"
        ).fetchone()["cnt"]
        active_forecasts = conn.execute(
            "SELECT COUNT(*) AS cnt FROM forecasts WHERE is_active = 1"
        ).fetchone()["cnt"]
        avg_conf_row = conn.execute(
            "SELECT AVG(confidence) AS avg_c FROM forecasts WHERE is_active = 1"
        ).fetchone()
        avg_confidence = round(float(avg_conf_row["avg_c"]), 4) if avg_conf_row["avg_c"] is not None else None

        portfolio = get_portfolio_summary(conn)

        recent_threats = [
            dict(r)
            for r in conn.execute(
                "SELECT threat_id, company_id, threat_type, severity, title, explanation, created_at FROM threat_alerts ORDER BY created_at DESC LIMIT 5"
            ).fetchall()
        ]
        recent_reports = [
            dict(r)
            for r in conn.execute(
                """
                SELECT r.research_id, r.company_id, r.status, r.ai_executed, r.summary, r.completed_at,
                       f.prob_outperform, f.prob_neutral, f.prob_underperform, f.confidence
                FROM research_sessions r
                LEFT JOIN forecasts f ON f.research_id = r.research_id
                WHERE r.status = 'completed'
                ORDER BY r.completed_at DESC LIMIT 5
                """
            ).fetchall()
        ]
        recent_signals = [
            dict(r)
            for r in conn.execute(
                "SELECT feed_id, company_id, headline, source_identifier, category, trust_status, timestamp, is_fixture FROM feed_items ORDER BY created_at DESC LIMIT 6"
            ).fetchall()
        ]

    return {
        "total_companies": total_companies,
        "completed_analyses": completed_research,
        "active_forecasts": active_forecasts,
        "average_forecast_confidence": avg_confidence,
        "portfolio_value": portfolio["total_value"],
        "portfolio_drawdown_pct": portfolio["current_drawdown_pct"],
        "llm_status": settings.public_provider_status(),
        "recent_threats": recent_threats,
        "latest_reports": recent_reports,
        "recent_signals": recent_signals,
    }


@router.post("/dataset/upload", dependencies=[Depends(require_admin_write_access)])
async def upload_dataset_file(
    file: Annotated[UploadFile, File()],
    company_code: Annotated[str | None, Form()] = None,
):
    settings = get_settings()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    raw_bytes = await file.read(max_bytes + 1)
    safe_name = validate_upload_file(file, raw_bytes, settings.max_upload_mb)

    upload_dir = ROOT_DIR / "data" / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = safe_resolve_within(upload_dir, safe_name)
    if dest.exists():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A dataset with this filename already exists; choose a different filename.",
        )

    try:
        with db_session() as conn:
            counts = ingest_file(
                conn,
                raw_bytes,
                safe_name,
                company_code=company_code.strip() if company_code else None,
                is_fixture=False,
                data_source="user_upload",
            )
            dest.write_bytes(raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except sqlite3.Error as exc:
        logger.error("Dataset upload database write failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not persist uploaded dataset.",
        ) from exc
    except OSError as exc:
        logger.error("Dataset upload file write failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not persist uploaded dataset.",
        ) from exc

    return {"filename": safe_name, "ingested": counts, "is_fixture": False}


@router.post(
    "/dataset/load-fixtures",
    dependencies=[Depends(require_admin_write_access)],
)
def load_synthetic_fixtures():
    fixtures_dir = ROOT_DIR / "data" / "fixtures"
    if not fixtures_dir.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fixtures directory not found.")
    with db_session() as conn:
        counts = load_fixture_directory(conn, fixtures_dir)
    return {"status": "loaded", "is_fixture": True, "ingested": counts}


@router.get("/companies")
def list_companies(search: str | None = Query(default=None, max_length=64)):
    with db_session() as conn:
        if search:
            q = f"%{search.strip()}%"
            rows = conn.execute(
                """
                SELECT c.*,
                       (SELECT COUNT(*) FROM market_records m WHERE m.company_id = c.company_id) AS price_count,
                       (SELECT COUNT(*) FROM source_documents d WHERE d.company_id = c.company_id) AS doc_count,
                       (SELECT MAX(completed_at) FROM research_sessions r WHERE r.company_id = c.company_id AND r.status = 'completed') AS last_researched_at
                FROM companies c
                WHERE c.code LIKE ?
                   OR c.sector LIKE ?
                   OR c.description LIKE ?
                   OR EXISTS (
                       SELECT 1 FROM market_instruments i
                       WHERE i.company_id = c.company_id
                         AND i.company_name LIKE ?
                   )
                   OR EXISTS (
                       SELECT 1 FROM company_aliases a
                       WHERE a.company_id = c.company_id AND a.alias LIKE ?
                   )
                ORDER BY c.code ASC
                """,
                (q, q, q, q, q),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT c.*,
                       (SELECT COUNT(*) FROM market_records m WHERE m.company_id = c.company_id) AS price_count,
                       (SELECT COUNT(*) FROM source_documents d WHERE d.company_id = c.company_id) AS doc_count,
                       (SELECT MAX(completed_at) FROM research_sessions r WHERE r.company_id = c.company_id AND r.status = 'completed') AS last_researched_at
                FROM companies c
                ORDER BY c.code ASC
                """
            ).fetchall()
    return {"companies": [dict(r) for r in rows]}


@router.get("/companies/{company_id}")
def get_company_detail(company_id: str):
    normalized_id = company_id.strip().upper().removesuffix(".NS").removesuffix(".BO")
    with db_session() as conn:
        comp = conn.execute("SELECT * FROM companies WHERE company_id = ?", (normalized_id,)).fetchone()

    if not comp:
        settings = get_settings()
        if (
            settings.enable_dev_yfinance
            and not settings.strict_dataset_only
            and normalized_id.isascii()
            and normalized_id.replace("-", "").replace("&", "").isalnum()
        ):
            try:
                sync_yfinance_nse([f"{normalized_id}.NS"], period="3mo", include_indices=False)
            except Exception as exc:
                logger.warning("On-demand yfinance lookup failed for %s: %s", normalized_id, type(exc).__name__)

    with db_session() as conn:
        comp = conn.execute("SELECT * FROM companies WHERE company_id = ?", (normalized_id,)).fetchone()
        if not comp:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")

        company_id = normalized_id

        prices = [
            dict(r)
            for r in conn.execute(
                "SELECT trade_date, open_price, high_price, low_price, close_price, volume, benchmark_close FROM market_records WHERE company_id = ? ORDER BY trade_date ASC",
                (company_id,),
            ).fetchall()
        ]
        market_instruments = [
            dict(r)
            for r in conn.execute(
                """
                SELECT i.instrument_id, i.exchange, i.symbol, i.company_name, i.currency,
                       i.mapping_source, i.mapping_verified, i.is_primary,
                       b.trade_date AS latest_trade_date, b.close_price AS latest_close,
                       b.provider_name, b.source_timestamp, b.retrieved_at, b.feed_type
                FROM market_instruments i
                LEFT JOIN market_bars b ON b.bar_id = (
                    SELECT b2.bar_id FROM market_bars b2
                    WHERE b2.instrument_id = i.instrument_id AND b2.is_fixture = 0
                    ORDER BY b2.trade_date DESC, b2.retrieved_at DESC LIMIT 1
                )
                WHERE i.company_id = ?
                ORDER BY i.is_primary DESC, i.exchange, i.symbol
                """,
                (company_id,),
            ).fetchall()
        ]
        docs = [
            dict(r)
            for r in conn.execute(
                "SELECT document_id, title, doc_type, source_name, published_at, is_fixture FROM source_documents WHERE company_id = ? ORDER BY created_at DESC",
                (company_id,),
            ).fetchall()
        ]
        sessions = [
            dict(r)
            for r in conn.execute(
                "SELECT research_id, status, ai_executed, summary, created_at, completed_at FROM research_sessions WHERE company_id = ? ORDER BY created_at DESC LIMIT 10",
                (company_id,),
            ).fetchall()
        ]
        forecasts = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM forecasts WHERE company_id = ? ORDER BY version DESC LIMIT 10",
                (company_id,),
            ).fetchall()
        ]
    return {
        "company": dict(comp),
        "market_instruments": market_instruments,
        "market_records": prices,
        "documents": docs,
        "research_sessions": sessions,
        "forecasts": forecasts,
    }


@router.post("/research/run", dependencies=[Depends(require_admin_write_access)])
async def run_research(req: ResearchRunRequest):
    with db_session() as conn:
        try:
            result = await execute_research_workflow(
                conn,
                company_id=req.company_id,
                horizon_days=req.horizon_days,
                force_rerun=req.force_rerun,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return result


@router.post(
    "/research/jobs",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_admin_write_access)],
)
def enqueue_research(req: ResearchRunRequest, background_tasks: BackgroundTasks):
    try:
        job = create_research_job(req.company_id, req.horizon_days, req.force_rerun)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    background_tasks.add_task(execute_research_job, job["job_id"])
    return job


@router.get("/research/jobs/{job_id}")
def get_research_job_status(job_id: str):
    job = get_research_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research job not found.")
    return job


@router.get("/research")
def list_research_sessions(company_id: str | None = Query(default=None)):
    with db_session() as conn:
        if company_id:
            rows = conn.execute(
                """
                SELECT * FROM research_sessions
                WHERE company_id = ? AND status = 'completed'
                ORDER BY created_at DESC LIMIT 30
                """,
                (company_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM research_sessions
                WHERE status = 'completed'
                ORDER BY created_at DESC LIMIT 30
                """
            ).fetchall()
    return {"sessions": [dict(r) for r in rows]}


@router.get("/research/{research_id}")
def get_research_detail(research_id: str):
    with db_session() as conn:
        session = conn.execute(
            "SELECT * FROM research_sessions WHERE research_id = ?", (research_id,)
        ).fetchone()
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research session not found.")
        forecast = conn.execute(
            "SELECT * FROM forecasts WHERE research_id = ?", (research_id,)
        ).fetchone()
    s_dict = dict(session)
    s_dict["diff_summary"] = json.loads(s_dict.pop("diff_summary_json", "{}") or "{}")
    return {
        "session": s_dict,
        "forecast": dict(forecast) if forecast else None,
        "guardrails": build_guardrail_metadata(get_settings().strict_dataset_only),
    }


@router.get("/research/{research_id}/agents")
def get_research_agents(research_id: str):
    with db_session() as conn:
        session = conn.execute(
            "SELECT * FROM research_sessions WHERE research_id = ?", (research_id,)
        ).fetchone()
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research session not found.")

        rows = conn.execute(
            """
            SELECT r.run_id, r.agent_name, r.agent_role, r.status, r.confidence, r.duration_ms, r.ai_executed, r.error_message,
                   f.stance, f.summary, f.arguments_json, f.risks_json, f.metrics_json, f.rebuttals_json
            FROM agent_runs r
            JOIN agent_findings f ON f.run_id = r.run_id
            WHERE r.research_id = ?
            ORDER BY r.created_at ASC
            """,
            (research_id,),
        ).fetchall()

    agents = []
    for r in rows:
        item = dict(r)
        item["arguments"] = json.loads(item.pop("arguments_json", "[]"))
        item["risks"] = json.loads(item.pop("risks_json", "[]"))
        item["metrics"] = json.loads(item.pop("metrics_json", "{}"))
        item["rebuttals"] = json.loads(item.pop("rebuttals_json", "[]"))
        agents.append(item)
    return {"research_id": research_id, "agents": agents}


@router.get("/research/{research_id}/claims")
def get_research_claims(research_id: str):
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT c.*, ct.citation_id, ct.document_id, ct.passage_id, ct.document_name, ct.exact_passage, ct.page_number, ct.resolved
            FROM claims c
            LEFT JOIN citations ct ON ct.claim_id = c.claim_id
            WHERE c.research_id = ?
            ORDER BY c.created_at ASC
            """,
            (research_id,),
        ).fetchall()
    return {"research_id": research_id, "claims": [dict(r) for r in rows]}


@router.get("/evidence")
def list_evidence(
    company_id: str | None = Query(default=None),
    verification_status: str | None = Query(default=None),
):
    with db_session() as conn:
        query = """
            SELECT c.claim_id, c.research_id, c.company_id, c.agent_name, c.claim_text,
                   c.verification_status, c.verification_explanation, c.confidence, c.created_at,
                   ct.citation_id, ct.document_id, ct.passage_id, ct.document_name,
                   ct.exact_passage, ct.page_number, ct.resolved
            FROM claims c
            LEFT JOIN citations ct ON ct.claim_id = c.claim_id
            WHERE 1=1
        """
        params = []
        if company_id:
            query += " AND c.company_id = ?"
            params.append(company_id)
        if verification_status:
            query += " AND c.verification_status = ?"
            params.append(verification_status)
        query += " ORDER BY c.created_at DESC LIMIT 100"
        rows = conn.execute(query, params).fetchall()
    return {"evidence": [dict(r) for r in rows]}


@router.get("/threats")
def list_threats(
    company_id: str | None = Query(default=None),
    severity: str | None = Query(default=None),
):
    with db_session() as conn:
        query = "SELECT * FROM threat_alerts WHERE 1=1"
        params = []
        if company_id:
            query += " AND company_id = ?"
            params.append(company_id)
        if severity:
            query += " AND severity = ?"
            params.append(severity)
        query += " ORDER BY created_at DESC LIMIT 100"
        rows = conn.execute(query, params).fetchall()
    return {"threats": [dict(r) for r in rows]}


@router.get("/forecasts")
def list_forecasts(company_id: str | None = Query(default=None)):
    with db_session() as conn:
        query = """
            SELECT f.*, o.outcome_id, o.actual_class, o.actual_relative_return, o.brier_score, o.resolved_date
            FROM forecasts f
            LEFT JOIN forecast_outcomes o ON o.forecast_id = f.forecast_id
            WHERE 1=1
        """
        params = []
        if company_id:
            query += " AND f.company_id = ?"
            params.append(company_id)
        query += " ORDER BY f.created_at DESC LIMIT 100"
        rows = conn.execute(query, params).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        d["supporting_evidence"] = json.loads(d.pop("supporting_evidence_json", "[]"))
        items.append(d)
    return {
        "forecasts": items,
        "guardrails": build_guardrail_metadata(get_settings().strict_dataset_only),
    }


@router.post("/forecasts/resolve", dependencies=[Depends(require_admin_write_access)])
def resolve_forecast(req: ForecastOutcomeRequest):
    with db_session() as conn:
        try:
            res = resolve_forecast_outcome(
                conn,
                forecast_id=req.forecast_id,
                actual_class=req.actual_class,
                actual_relative_return=req.actual_relative_return,
                resolved_date=req.resolved_date,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return res


@router.get("/evaluation/brier")
def brier_evaluation():
    with db_session() as conn:
        return get_brier_evaluation(conn)


@router.get("/portfolio")
def get_portfolio():
    with db_session() as conn:
        return get_portfolio_summary(conn)


@router.post(
    "/portfolio/configure",
    dependencies=[Depends(require_admin_write_access)],
)
def configure_portfolio(req: PortfolioInitRequest):
    with db_session() as conn:
        try:
            return reset_or_configure_account(
                conn,
                name=req.name,
                initial_capital=req.initial_capital,
                max_position_weight=req.max_position_weight,
                max_sector_weight=req.max_sector_weight,
                max_drawdown_pct=req.max_drawdown_pct,
            )
        except RiskConstraintError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc


@router.post(
    "/portfolio/positions",
    dependencies=[Depends(require_admin_write_access)],
)
def trade_portfolio_position(req: PortfolioTradeRequest):
    with db_session() as conn:
        try:
            return execute_paper_trade(
                conn,
                company_id=req.company_id,
                action=req.action,
                quantity=req.quantity,
                price_override=req.price_override,
            )
        except RiskConstraintError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/portfolio/risk")
def get_portfolio_risk():
    with db_session() as conn:
        summary = get_portfolio_summary(conn)
    return {
        "total_value": summary["total_value"],
        "cash_weight": summary["cash_weight"],
        "current_drawdown_pct": summary["current_drawdown_pct"],
        "max_drawdown_pct": summary["max_drawdown_pct"],
        "volatility_annualized": summary["volatility_annualized"],
        "sharpe_ratio": summary["sharpe_ratio"],
        "limits": summary["limits"],
        "sector_exposure": summary["sector_exposure"],
        "warnings": summary["warnings"],
        "stress_scenarios": summary["stress_scenarios"],
    }


@router.get("/shocks/feed")
def list_shock_feed(company_id: str | None = Query(default=None)):
    with db_session() as conn:
        if company_id:
            rows = conn.execute(
                "SELECT * FROM feed_items WHERE company_id = ? OR company_id IS NULL ORDER BY created_at DESC LIMIT 50",
                (company_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM feed_items ORDER BY created_at DESC LIMIT 50").fetchall()
    return {"feed_items": [dict(r) for r in rows]}


@router.post("/shocks/feed", dependencies=[Depends(require_admin_write_access)])
def submit_shock_feed(req: ShockFeedRequest):
    with db_session() as conn:
        try:
            return submit_shock_feed_item(conn, req)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/shocks/{feed_id}/rerun",
    dependencies=[Depends(require_admin_write_access)],
)
async def rerun_shock_feed(feed_id: str):
    with db_session() as conn:
        try:
            return await rerun_analysis_after_shock(conn, feed_id)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
