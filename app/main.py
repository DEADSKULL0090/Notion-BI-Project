"""
Monday.com Business Intelligence Agent — FastAPI Application

Production-grade API serving:
- Conversational BI query endpoint
- Leadership report generation
- Health checks
- Static frontend serving
"""

import logging
import os
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import get_settings, validate_settings
from .data_processor import DataProcessor
from .models import (
    Deal,
    HealthCheck,
    LeadershipReport,
    QueryRequest,
    QueryResponse,
    WorkOrder,
)
from .monday_client import MondayClient, MondayAPIError
from .query_engine import QueryEngine
from .report_generator import ReportGenerator

# ─── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ─── Globals ──────────────────────────────────────────────────────────────────
monday_client: Optional[MondayClient] = None
query_engine: Optional[QueryEngine] = None
report_generator: Optional[ReportGenerator] = None
data_processor = DataProcessor()

# In-memory conversation store (production would use Redis/DB)
conversations: dict[str, list[dict]] = {}


# ─── Application Lifecycle ───────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown."""
    global monday_client, query_engine, report_generator

    settings = get_settings()

    # Validate settings
    errors = validate_settings(settings)
    if errors:
        logger.warning(f"Configuration warnings: {', '.join(errors)}")
        logger.warning("Some features may not work without proper configuration.")

    # Initialize clients
    monday_client = MondayClient(settings)
    query_engine = QueryEngine(settings)
    report_generator = ReportGenerator(settings)

    # Test Monday.com connection
    if settings.MONDAY_API_KEY:
        connected = await monday_client.test_connection()
        if connected:
            logger.info("✓ Monday.com connection established")
            # Pre-warm cache
            try:
                summary = await monday_client.get_data_summary()
                logger.info(
                    f"✓ Data loaded: {summary.get('deals_count', 0)} deals, "
                    f"{summary.get('work_orders_count', 0)} work orders"
                )
            except Exception as e:
                logger.warning(f"Cache pre-warm failed: {e}")
        else:
            logger.warning("✗ Monday.com connection failed — check API key")
    else:
        logger.warning("No MONDAY_API_KEY set — monday.com integration disabled")

    logger.info(f"🚀 {settings.APP_NAME} v{settings.APP_VERSION} started")

    yield

    # Cleanup
    if monday_client:
        await monday_client.close()
    logger.info("Application shutdown complete")


# ─── FastAPI App ─────────────────────────────────────────────────────────────
app = FastAPI(
    title="Monday.com BI Agent",
    description="AI-powered business intelligence agent for Monday.com boards",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files and templates
BASE_DIR = Path(__file__).resolve().parent.parent
static_dir = BASE_DIR / "static"
template_dir = BASE_DIR / "templates"

if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
if template_dir.exists():
    templates = Jinja2Templates(directory=str(template_dir))


# ─── Helper Functions ────────────────────────────────────────────────────────
async def _get_processed_data() -> tuple[list[Deal], list[WorkOrder]]:
    """Fetch and process data from Monday.com boards."""
    if not monday_client:
        raise HTTPException(500, "Monday.com client not initialized")

    try:
        raw_deals = await monday_client.get_deals_data()
        raw_work_orders = await monday_client.get_work_orders_data()
    except MondayAPIError as e:
        logger.error(f"Monday.com API error: {e}")
        raise HTTPException(502, f"Failed to fetch data from Monday.com: {str(e)}")

    deals = data_processor.process_deals(raw_deals)
    work_orders = data_processor.process_work_orders(raw_work_orders)

    return deals, work_orders


# ─── Routes ──────────────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Serve the main chat interface."""
    if template_dir.exists():
        return templates.TemplateResponse("index.html", {"request": request})
    return HTMLResponse("<h1>Monday.com BI Agent</h1><p>Frontend not found.</p>")


@app.get("/health", response_model=HealthCheck)
async def health_check():
    """Health check endpoint."""
    settings = get_settings()
    monday_ok = False
    deals_count = 0
    wo_count = 0
    last_refresh = None

    if monday_client and settings.MONDAY_API_KEY:
        try:
            monday_ok = await monday_client.test_connection()
            summary = await monday_client.get_data_summary()
            deals_count = summary.get("deals_count", 0)
            wo_count = summary.get("work_orders_count", 0)
            last_refresh = summary.get("last_refresh")
        except Exception:
            pass

    return HealthCheck(
        status="healthy" if monday_ok else "degraded",
        version=settings.APP_VERSION,
        monday_connected=monday_ok,
        llm_connected=bool(settings.GROQ_API_KEY),
        deals_count=deals_count,
        work_orders_count=wo_count,
        last_data_refresh=last_refresh,
    )


@app.post("/api/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    """
    Process a business intelligence query.
    Accepts natural language questions and returns AI-powered insights.
    """
    if not query_engine:
        raise HTTPException(500, "Query engine not initialized")

    logger.info(f"Query received: {request.query[:100]}...")

    # Get or create conversation
    conv_id = request.conversation_id or str(uuid.uuid4())
    history = conversations.get(conv_id, [])

    try:
        deals, work_orders = await _get_processed_data()

        response = await query_engine.process_query(
            query=request.query,
            deals=deals,
            work_orders=work_orders,
            conversation_history=history,
        )

        # Update conversation history
        history.append({"role": "user", "content": request.query})
        history.append({"role": "assistant", "content": response.answer})
        conversations[conv_id] = history[-10:]  # Keep last 5 exchanges

        # Add conversation_id to response
        response_dict = response.model_dump()
        response_dict["conversation_id"] = conv_id

        return JSONResponse(content=response_dict)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Query processing failed: {e}", exc_info=True)
        raise HTTPException(500, f"Query processing failed: {str(e)}")


@app.post("/api/report")
async def generate_report(period: Optional[str] = None):
    """
    Generate a leadership update report.
    Returns a structured report with executive summary, metrics, and insights.
    """
    if not report_generator:
        raise HTTPException(500, "Report generator not initialized")

    logger.info(f"Report generation requested for period: {period or 'current'}")

    try:
        deals, work_orders = await _get_processed_data()

        report = await report_generator.generate_report(
            deals=deals,
            work_orders=work_orders,
            period=period,
        )

        return JSONResponse(content=report.model_dump())

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Report generation failed: {e}", exc_info=True)
        raise HTTPException(500, f"Report generation failed: {str(e)}")


@app.post("/api/refresh")
async def refresh_data():
    """Force refresh the data cache."""
    if monday_client:
        await monday_client.refresh_cache()
        return {"status": "ok", "message": "Cache invalidated. Data will refresh on next request."}
    raise HTTPException(500, "Monday.com client not initialized")


@app.get("/api/data-quality")
async def data_quality():
    """Get a data quality assessment."""
    try:
        deals, work_orders = await _get_processed_data()

        deal_analytics = data_processor.compute_deal_analytics(deals)
        wo_analytics = data_processor.compute_work_order_analytics(work_orders)

        return {
            "deals": {
                "total": len(deals),
                "missing_value": sum(1 for d in deals if d.deal_value is None),
                "missing_sector": sum(1 for d in deals if not d.sector),
                "missing_date": sum(
                    1
                    for d in deals
                    if not d.tentative_close_date and not d.close_date_actual
                ),
                "status_distribution": {
                    status: sum(1 for d in deals if d.deal_status == status)
                    for status in ["Open", "Won", "Lost", "On Hold", "Unknown"]
                },
            },
            "work_orders": {
                "total": len(work_orders),
                "missing_amount": sum(
                    1 for w in work_orders if w.amount_excl_gst is None
                ),
                "missing_status": sum(
                    1 for w in work_orders if w.execution_status == "Unknown"
                ),
                "status_distribution": {
                    status: sum(
                        1 for w in work_orders if w.execution_status == status
                    )
                    for status in [
                        "Completed",
                        "Ongoing",
                        "Not Started",
                        "Paused",
                        "Partially Completed",
                        "Unknown",
                    ]
                },
            },
        }

    except Exception as e:
        raise HTTPException(500, f"Data quality check failed: {str(e)}")
