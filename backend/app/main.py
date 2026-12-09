"""FastAPI entrypoint for the SentinelOps Control Plane."""

import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from api.v1.agents import router as agents_router
from api.v1.auth import router as auth_router
from api.v1.control_plane import router as control_plane_router
from app.core.config import settings
from app.core.database import init_db
from app.core.security import rate_limiter

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
)
logger = logging.getLogger("sentinelops.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database schema on startup."""
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_and_logging_middleware(request: Request, call_next):
    """Enforce sliding-window rate limits and emit structured JSON access logs."""
    rate_limiter.check(request)
    response = await call_next(request)
    logger.info(
        json.dumps(
            {
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "client": request.client.host if request.client else "unknown",
            }
        )
    )
    return response


app.include_router(auth_router, prefix="/api/v1")
app.include_router(agents_router, prefix="/api/v1")
app.include_router(control_plane_router, prefix="/api/v1")


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Liveness probe for container orchestrators and reverse proxies."""
    return {
        "status": "ok",
        "service": "sentinelops-backend",
        "version": settings.app_version,
    }
