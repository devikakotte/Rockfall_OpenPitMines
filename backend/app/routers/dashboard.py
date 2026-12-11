from fastapi import APIRouter, Depends
from ..services import dashboard as D
from ..utils.deps import require_db

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
@router.get("/summary")
def summary(db=Depends(require_db)): return D.summary(db)
