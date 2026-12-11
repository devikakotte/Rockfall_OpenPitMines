from typing import Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, desc, func
from ..models import Alert
from ..schemas.api import AlertStatusUpdate
from ..services import alerts as S
from ..utils.deps import require_db
from ..utils.timeutil import as_utc

router = APIRouter(prefix="/api/alerts", tags=["alerts"])
def _iso(d): return as_utc(d).isoformat() if d else None
def _out(a: Alert): return dict(alert_id=a.id, alert_code=a.alert_code, zone_id=a.zone_id, risk_level=a.risk_level, status=a.status, occurrences=a.occurrences, created_at=_iso(a.created_at), last_seen_at=_iso(a.last_seen_at),
                                acknowledged_at=_iso(a.acknowledged_at), resolved_at=_iso(a.resolved_at), note=a.note, risk_prediction_id=a.risk_prediction_id, evidence=a.evidence, disclaimer=a.disclaimer)

@router.get("")
def list_alerts(status: Optional[Literal["open", "acknowledged", "resolved"]] = None, zone_id: Optional[str] = None, risk_level: Optional[Literal["Low", "Moderate", "High"]] = None,
                limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), db=Depends(require_db)):
    q = select(Alert)
    if status: q = q.where(Alert.status == status)
    if zone_id: q = q.where(Alert.zone_id == zone_id.upper())
    if risk_level: q = q.where(Alert.risk_level == risk_level)
    total = db.scalar(select(func.count()).select_from(q.subquery())); rows = db.execute(q.order_by(desc(Alert.created_at), desc(Alert.id)).limit(limit).offset(offset)).scalars().all()
    return {"total": total, "count": len(rows), "items": [_out(a) for a in rows]}

def _find(db, alert_id: str) -> Alert:
    a = db.get(Alert, int(alert_id)) if alert_id.isdigit() else db.execute(select(Alert).where(Alert.alert_code == alert_id.upper())).scalar_one_or_none()
    if a is None: raise HTTPException(404, f"alert '{alert_id}' not found")
    return a

@router.get("/{alert_id}")
def get_alert(alert_id: str, db=Depends(require_db)): return _out(_find(db, alert_id))

@router.patch("/{alert_id}")
def update_alert(alert_id: str, body: AlertStatusUpdate, db=Depends(require_db)):
    a = _find(db, alert_id)
    try: return _out(S.update_status(db, a, body.status, body.note))
    except ValueError as e: raise HTTPException(409, str(e))
