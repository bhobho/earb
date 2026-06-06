"""EARB Platform — FastAPI application entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.config import settings
from app.db.session import init_db
from app.llm.ollama import ollama

# Import all tool modules (triggers tool registry population)
import app.tools  # noqa: F401

from app.api.proposals import router as proposals_router
from app.api.analytics import router as analytics_router
from app.api.web      import router as web_router


def _configure_logging() -> None:
    lvl = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(level=lvl)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer(colors=True),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(lvl),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    _configure_logging()
    log = structlog.get_logger()

    # Init DB
    init_db()
    log.info("earb.db_ready", url=settings.database_url)

    # Check Ollama connectivity
    try:
        import httpx
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{settings.ollama_base_url}/api/tags")
            models = [m["name"] for m in resp.json().get("models", [])]
            log.info("earb.ollama_ready", models=models,
                     primary=settings.primary_model)
            if settings.primary_model not in models:
                log.warning(
                    "earb.model_missing",
                    model=settings.primary_model,
                    hint=f"Run: ollama pull {settings.primary_model}",
                )
    except Exception as exc:
        log.warning("earb.ollama_unavailable", error=str(exc),
                    hint="Run: ollama serve")

    log.info("earb.startup",
             env=settings.env,
             stub_integrations=settings.use_stub_integrations,
             budget_usd=settings.default_budget_usd)
    yield

    await ollama.close()
    log.info("earb.shutdown")


app = FastAPI(
    title="EARB — Enterprise Architecture Review Board",
    description=(
        "Multi-agent system for automated architecture proposal review. "
        "Coordinator + Security, Cost, Platform, Compliance specialists."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(proposals_router)
app.include_router(analytics_router)
app.include_router(web_router)


@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/ui/dashboard")


@app.get("/health")
async def health():
    return {
        "status":  "ok",
        "version": "1.0.0",
        "env":     settings.env,
        "model":   settings.primary_model,
        "stubs":   settings.use_stub_integrations,
    }
