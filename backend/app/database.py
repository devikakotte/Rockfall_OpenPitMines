"""SQLAlchemy setup. DATABASE_URL comes from the environment; nothing is hardcoded."""
import logging
from sqlalchemy import create_engine, JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import get_settings

log = logging.getLogger("rockfall.db")

class Base(DeclarativeBase):
    pass

JsonType = JSON().with_variant(JSONB(), "postgresql")   # JSONB on PostgreSQL, JSON elsewhere

_engine = None
_Session = None
_configured = False

def configure(url: str | None = None):
    """(Re)configure the engine. Returns the engine or None when no URL is set."""
    global _engine, _Session, _configured
    _configured = True
    url = url if url is not None else get_settings().database_url
    if url and "CHANGE_ME" in url: log.error("DATABASE_URL still contains the placeholder password CHANGE_ME - edit backend/.env")
    if not url:
        _engine = _Session = None
        return None
    kwargs = {"pool_pre_ping": True} if not url.startswith("sqlite") else {"connect_args": {"check_same_thread": False}}
    if url.endswith(":memory:") or url == "sqlite://":
        from sqlalchemy.pool import StaticPool
        kwargs["poolclass"] = StaticPool
    _engine = create_engine(url, **kwargs)
    _Session = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    return _engine

def init_db():
    """Create tables if they do not exist (schema initialisation; migrations arrive in Stage 6)."""
    from . import models  # noqa: F401  (register models)
    if _engine is None: configure()
    if _engine is None: return False
    Base.metadata.create_all(_engine)
    return True

def db_configured() -> bool:
    return _Session is not None

def get_db():
    """FastAPI dependency: yields a Session or None when no database is configured."""
    if not _configured: configure()
    if _Session is None:
        yield None; return
    s = _Session()
    try: yield s
    finally: s.close()
