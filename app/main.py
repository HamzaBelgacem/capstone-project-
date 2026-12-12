from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api import analyse, auth, history, portfolio
from app.core.config import get_settings
from app.schemas import HealthResponse

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("testini")

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="2.0.0",
    description=(
        "Production-grade capstone prototype: real market data pipeline, baseline forecasting, "
        "advanced risk scoring, portfolio optimization, deterministic recommendations, and LLM explanations."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")

app.include_router(analyse.router)
app.include_router(portfolio.router)
app.include_router(history.router)
app.include_router(auth.router)


@app.on_event("startup")
def on_startup() -> None:
    if settings.enable_persistence:
        try:
            from app.database.session import init_db
            init_db()
            log.info("Database initialized: %s", settings.database_url)
        except ModuleNotFoundError as exc:
            log.warning("Persistence disabled because a database dependency is missing: %s", exc)
        except Exception as exc:
            log.warning("Persistence initialization failed: %s", exc)


@app.get("/", response_class=HTMLResponse)
async def serve_frontend() -> HTMLResponse:
    index_path = static_dir / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>Frontend not found.</h1>", status_code=404)
    return HTMLResponse(index_path.read_text(encoding="utf-8"))


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service=settings.app_name, version="2.0.0")
