import ssl
from collections.abc import Generator
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


def prepare_engine_args(raw_url: str) -> tuple[str, dict]:
    """Normalize PostgreSQL URLs across pg8000 (pure Python) and psycopg drivers."""
    parsed = urlparse(raw_url)
    query = dict(parse_qsl(parsed.query))
    sslmode = query.pop("sslmode", None)
    query.pop("channel_binding", None)

    scheme = parsed.scheme
    connect_args: dict = {}

    if scheme in ("postgres", "postgresql"):
        try:
            import psycopg  # noqa: F401
            scheme = "postgresql+psycopg"
        except Exception:
            scheme = "postgresql+pg8000"

    if scheme.endswith("pg8000"):
        if sslmode and sslmode != "disable":
            ssl_ctx = ssl.create_default_context()
            connect_args["ssl_context"] = ssl_ctx
    elif sslmode:
        query["sslmode"] = sslmode

    clean_url = urlunparse(parsed._replace(scheme=scheme, query=urlencode(query)))
    return clean_url, connect_args


settings = get_settings()
_db_url, _connect_args = prepare_engine_args(settings.DATABASE_URL)

engine = create_engine(
    _db_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    pool_recycle=300,
    pool_size=5,
    max_overflow=10,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    bind=engine,
    class_=Session,
)


class Base(DeclarativeBase):
    pass


def set_rls_context(db: Session, user_id: str | None = None, role: str | None = None) -> None:
    """Bind current authenticated user and role to PostgreSQL transaction-local settings for RLS."""
    uid = user_id or ""
    urole = role or "anonymous"
    db.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": uid})
    db.execute(text("SELECT set_config('app.current_user_role', :role, true)"), {"role": urole})


def commit_with_rls(db: Session, user_id: str | None = None, role: str | None = None) -> None:
    """Commit current transaction and immediately re-bind RLS settings for post-commit reads."""
    db.commit()
    set_rls_context(db, user_id, role)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        set_rls_context(db, None, "anonymous")
        yield db
    finally:
        db.close()
