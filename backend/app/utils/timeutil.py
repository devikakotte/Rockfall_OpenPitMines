from datetime import datetime, timezone
def as_utc(dt):
    """SQLite returns naive datetimes; treat them as UTC. PostgreSQL returns aware ones."""
    if dt is None: return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
def utcnow(): return datetime.now(timezone.utc)
