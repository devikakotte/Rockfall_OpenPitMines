r"""Validate database contents and cross-module consistency (read-only).
    cd backend ; python scripts\validate_database.py          # uses DATABASE_URL from backend/.env
Exit code 0 = no failures (warnings allowed), 1 = at least one failed check."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import database
from app.config import get_settings
from app.services import dbcheck

s = get_settings()
if not s.database_url: sys.exit("DATABASE_URL is not set in backend/.env")
database.configure(); db = database._Session()
try: res = dbcheck.run_checks(db, s)
finally: db.close()
for r in res: print(f"[{r['status'].upper():4}] {r['name']:<42} {r['detail']}")
sm = dbcheck.summarise(res); print(f"\n{sm['passed']} passed, {sm['warnings']} warnings, {sm['failed']} failed"); sys.exit(1 if sm["failed"] else 0)
