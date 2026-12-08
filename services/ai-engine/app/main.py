from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1 import admin, analytics, auth, jobs, mentor, templates
from app.core.config import get_settings
from app.core.seed_data import init_dev_sqlite_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.storage_path  # ensure storage directories exist
    if settings.DATABASE_URL.startswith("sqlite"):
        init_dev_sqlite_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        lifespan=lifespan,
    )

    origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    settings.storage_path  # ensure storage directories exist
    app.mount("/storage", StaticFiles(directory=str(settings.storage_path)), name="storage")

    @app.get("/health", tags=["Health"])
    def health_check() -> dict:
        return {"status": "ok", "service": "ai-engine"}

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(templates.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(mentor.router, prefix="/api/v1")
    app.include_router(jobs.router, prefix="/api/v1")
    app.include_router(analytics.router, prefix="/api/v1")
    return app


app = create_app()
