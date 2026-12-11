from fastapi import APIRouter, Depends
from ..config import get_settings
from ..services import dbcheck
from ..utils.deps import require_db

router = APIRouter(prefix="/api/system", tags=["system"])

@router.get("/consistency")
def consistency(db=Depends(require_db)):
    """Read-only database + cross-module consistency validation (same checks as scripts/validate_database.py)."""
    res = dbcheck.run_checks(db, get_settings()); s = dbcheck.summarise(res)
    return {"overall": "fail" if s["failed"] else ("warn" if s["warnings"] else "pass"), **s, "checks": res}
