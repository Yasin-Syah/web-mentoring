from collections.abc import Generator
import os
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

settings = get_settings()

_is_sqlite = settings.DATABASE_URL.startswith("sqlite")
_use_serverless_nullpool = (
    not _is_sqlite
    and (bool(os.environ.get("VERCEL")) or "pooler.supabase.com" in settings.DATABASE_URL)
)

_connect_args: dict[str, Any] = {}
_engine_kwargs: dict[str, Any] = {}

if _is_sqlite:
    _connect_args = {"check_same_thread": False}
    _engine_kwargs["execution_options"] = {"schema_translate_map": {"dw": None}}
elif _use_serverless_nullpool:
    # Tutup koneksi segera setelah selesai agar slot pooler Supabase tidak habis oleh Lambda
    _connect_args = {"prepare_threshold": None}
    _engine_kwargs["poolclass"] = NullPool
else:
    _engine_kwargs["pool_pre_ping"] = True

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=_connect_args,
    **_engine_kwargs,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
