import os

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.api.v1 import admin, analytics, auth, jobs, master, mentor, mutabaah, templates
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed_data import init_dev_sqlite_db
from app.models.orm import AiJob, MentoringSession, YaumiyahSubmission


def _recover_stale_jobs() -> None:
    """Mark any queued/processing jobs interrupted by a server restart as failed."""
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        stale_jobs = db.scalars(
            select(AiJob).where(AiJob.status.in_(["queued", "processing"]))
        ).all()
        if not stale_jobs:
            return
        for job in stale_jobs:
            job.status = "failed"
            job.error_message = "Pemrosesan terputus karena server di-restart. Silakan kirim ulang."
            job.finished_at = now
            if job.job_type == "nlp_report":
                sess = db.scalar(select(MentoringSession).where(MentoringSession.id == job.reference_id))
                if sess and sess.report_status in {"queued", "processing"}:
                    sess.report_status = "failed"
            elif job.job_type == "cv_omr":
                sub = db.scalar(select(YaumiyahSubmission).where(YaumiyahSubmission.id == job.reference_id))
                if sub and sub.status in {"queued", "processing"}:
                    sub.status = "failed"
        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.storage_path  # ensure storage directories exist
    try:
        if settings.DATABASE_URL.startswith("sqlite"):
            init_dev_sqlite_db()
        if not os.environ.get("VERCEL"):
            _recover_stale_jobs()
    except Exception as exc:
        print(f"[startup] database initialization warning: {exc}")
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
        allow_origin_regex=r"^https://web-mentoring[a-z0-9-]*\.vercel\.app$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        print(f"[error] unhandled exception on {request.method} {request.url.path}: {exc}")
        return JSONResponse(
            status_code=500,
            content={"detail": "Terjadi kendala sementara pada server sekolah. Silakan coba lagi."},
        )

    settings.storage_path  # ensure storage directories exist
    app.mount("/storage", StaticFiles(directory=str(settings.storage_path)), name="storage")

    @app.get("/health", tags=["Health"])
    def health_check() -> dict:
        return {"status": "ok", "service": "ai-engine"}

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(master.router, prefix="/api/v1")
    app.include_router(templates.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(mentor.router, prefix="/api/v1")
    app.include_router(mutabaah.router, prefix="/api/v1")
    app.include_router(jobs.router, prefix="/api/v1")
    app.include_router(analytics.router, prefix="/api/v1")
    return app


app = create_app()
