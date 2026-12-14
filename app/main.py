import logging
import secrets
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import APIKeyHeader
from pathlib import Path
from app.core.config import settings
from app.core.database import Base, engine
from app import models  # noqa: F401 - register SQLAlchemy models
from app.api.v1.router import api_router

logging.basicConfig(level=settings.log_level.upper())


api_key_scheme = APIKeyHeader(
    name="X-API-Key",
    scheme_name="API Key",
    auto_error=False
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Convenient for local development. Production schema changes should use Alembic.
    if settings.app_env == "development":
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, version="1.0.0", description="Provider-agnostic asynchronous email and Web Push delivery gateway.",
              debug=settings.debug, lifespan=lifespan)
app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.middleware("http")
async def api_key_authentication(request: Request, call_next):
    # Optional for local development; mandatory in production. This is a
    # service-level key, not a substitute for tenant/user authorization.
    if request.url.path.startswith(settings.api_v1_prefix):
        if settings.app_env == "production" and not settings.api_key:
            return JSONResponse(status_code=503, content={"detail": "API_KEY is not configured"})
        if settings.api_key and not secrets.compare_digest(request.headers.get("X-API-Key", ""), settings.api_key):
            return JSONResponse(status_code=401, content={"detail": "Invalid or missing API key"})
    return await call_next(request)
static_dir = Path(__file__).resolve().parent / "static"
if static_dir.exists(): app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/health/live", tags=["Health"])
def liveness(): return {"status": "ok"}


@app.get("/health/ready", tags=["Health"])
def readiness():
    from sqlalchemy import text
    from app.core.database import SessionLocal
    try:
        with SessionLocal() as db: db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}
    except Exception:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="Database unavailable")
