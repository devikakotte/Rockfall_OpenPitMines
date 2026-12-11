from fastapi import HTTPException
from ..database import get_db

def require_db():
    """Yield a DB session or answer 503 when no database is configured."""
    gen = get_db(); db = next(gen)
    try:
        if db is None: raise HTTPException(503, detail={"status": "database_unavailable", "detail": "DATABASE_URL is not configured; this endpoint needs PostgreSQL."})
        yield db
    finally:
        gen.close()
