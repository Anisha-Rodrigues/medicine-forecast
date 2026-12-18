from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import Base, SessionLocal, engine, ensure_schema_columns
from .ml_bridge import get_ml_bundle
from .routers import auth, dashboard, forecasts, inventory, medicines, purchases, sales
from .seed import seed_database
from .services.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns()
    # Load ML model once at startup
    get_ml_bundle()
    if settings.AUTO_SEED_ON_STARTUP:
        db = SessionLocal()
        try:
            seed_database(db, force=False)
        finally:
            db.close()
    if settings.ENABLE_SCHEDULER:
        start_scheduler()
    try:
        yield
    finally:
        if settings.ENABLE_SCHEDULER:
            stop_scheduler()


app = FastAPI(
    title="Medelex Pharmacy Forecasting & Inventory API",
    version="0.2.0",
    description="FastAPI backend for pharmacy stock, FEFO sales, expiry alerts, demand forecasting, and reorder recommendations.",
    lifespan=lifespan,
)

if "*" in settings.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=".*",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

API_ROUTERS = [
    auth.router,
    medicines.router,
    purchases.router,
    sales.router,
    inventory.router,
    forecasts.router,
    dashboard.router,
]

for r in API_ROUTERS:
    app.include_router(r)

# Also mount under /api so single-origin production builds (VITE_API_URL=/api) work without a separate proxy
api_prefix = APIRouter(prefix="/api", include_in_schema=False)
for r in API_ROUTERS:
    api_prefix.include_router(r)
app.include_router(api_prefix)


@app.get("/health", tags=["health"])
@app.get("/api/health", include_in_schema=False)
def health():
    bundle = get_ml_bundle()
    return {"status": "ok", "model_version": bundle.get("version")}


# Serve built React frontend when deployed as a single web service (e.g. Docker / Render)
_dist_dir = Path(settings.FRONTEND_DIST_DIR)
if _dist_dir.is_dir() and (_dist_dir / "index.html").is_file():
    _assets_dir = _dist_dir / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="frontend-assets")

    @app.middleware("http")
    async def spa_html_fallback(request: Request, call_next):
        path = request.url.path
        accept = request.headers.get("accept", "")
        is_browser_nav = (
            request.method == "GET"
            and "text/html" in accept
            and not path.startswith(("/api", "/docs", "/redoc", "/openapi.json", "/health", "/assets"))
        )
        if is_browser_nav:
            candidate = (_dist_dir / path.lstrip("/")).resolve()
            if path != "/" and candidate.is_file() and str(candidate).startswith(str(_dist_dir.resolve())):
                return FileResponse(str(candidate))
            return FileResponse(str(_dist_dir / "index.html"))
        return await call_next(request)
