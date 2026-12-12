from collections.abc import Generator
import os
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

settings = get_settings()

_raw_db_url = settings.DATABASE_URL.strip()
_is_sqlite = _raw_db_url.startswith("sqlite")
_is_vercel = bool(os.environ.get("VERCEL"))
_is_supabase_pooler = "pooler.supabase.com" in _raw_db_url

# Di Vercel serverless, pakai Transaction Pooler (:6543) + NullPool agar tidak menabrak
# batas max clients 15 milik Session Mode (:5432) saat request/background paralel.
if not _is_sqlite and _is_vercel and _is_supabase_pooler:
    _raw_db_url = _raw_db_url.replace(":5432/", ":6543/")

_use_serverless_nullpool = not _is_sqlite and (_is_vercel or _is_supabase_pooler)

_connect_args: dict[str, Any] = {}
_engine_kwargs: dict[str, Any] = {}

if _is_sqlite:
    _connect_args = {"check_same_thread": False}
    _engine_kwargs["execution_options"] = {"schema_translate_map": {"dw": None}}
elif _use_serverless_nullpool:
    _connect_args = {"prepare_threshold": None}
    _engine_kwargs["poolclass"] = NullPool
else:
    _engine_kwargs["pool_pre_ping"] = True

engine = create_engine(
    _raw_db_url,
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
