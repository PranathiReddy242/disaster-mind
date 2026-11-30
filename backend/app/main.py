import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import auth, facilities, incidents, intelligence, resources, system
from app.core.config import get_settings
from app.core.database import SessionLocal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("disaster_mind")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting Disaster Mind API")
    yield
    logger.info("Shutting down Disaster Mind API")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="AI-Powered Disaster Response and Resource Allocation Decision-Support System",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.info("%s %s -> %s (%sms)", request.method, request.url.path, response.status_code, elapsed_ms)
        return response

    prefix = settings.API_V1_PREFIX
    app.include_router(auth.router, prefix=prefix)
    app.include_router(incidents.router, prefix=prefix)
    app.include_router(facilities.router, prefix=prefix)
    app.include_router(resources.router, prefix=prefix)
    app.include_router(intelligence.router, prefix=prefix)
    app.include_router(system.router, prefix=prefix)

    @app.get("/health")
    def health():
        return {"status": "ok", "service": settings.APP_NAME}

    @app.get("/ready")
    def readiness():
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            return {"status": "ready", "database": "connected"}
        finally:
            db.close()

    return app


app = create_app()
