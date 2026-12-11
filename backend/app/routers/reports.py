from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select, desc, func
from ..config import get_settings
from ..models import Report, MonitoringZone
from ..schemas.api import ReportGenerateRequest
from ..services import reports as S
from ..utils.deps import require_db
from ..utils.timeutil import as_utc

router = APIRouter(prefix="/api/reports", tags=["reports"])
def _meta(r: Report): return dict(report_id=r.id, report_code=r.report_code, report_type=r.report_type, title=r.title, created_at=as_utc(r.created_at).isoformat(), parameters=r.parameters, n_rows=len(r.content["rows"]))

@router.get("")
def list_reports(report_type: Optional[str] = None, limit: int = Query(50, ge=1, le=200), db=Depends(require_db)):
    q = select(Report).order_by(desc(Report.created_at), desc(Report.id))
    if report_type: q = q.where(Report.report_type == report_type)
    rows = db.execute(q.limit(limit)).scalars().all(); return {"count": len(rows), "items": [_meta(r) for r in rows]}

@router.post("/generate", status_code=201)
def generate(body: ReportGenerateRequest, db=Depends(require_db)):
    zid = body.zone_id.strip().upper() if body.zone_id else None
    if zid and db.get(MonitoringZone, zid) is None: raise HTTPException(404, f"zone '{zid}' not found")
    if body.start and body.end and body.start > body.end: raise HTTPException(400, "start must be before end")
    try: r = S.generate(db, get_settings(), body.report_type, dict(zone_id=zid, start=body.start, end=body.end))
    except S.ReportError as e: raise HTTPException(400, str(e))
    return dict(**_meta(r), content=r.content)

def _get(db, report_id: int) -> Report:
    r = db.get(Report, report_id)
    if r is None: raise HTTPException(404, f"report {report_id} not found")
    return r

@router.get("/{report_id}")
def get_report(report_id: int, db=Depends(require_db)):
    r = _get(db, report_id); return dict(**_meta(r), content=r.content)

@router.get("/{report_id}/download")
def download(report_id: int, format: str = Query("csv", pattern="^(csv|json|md)$"), db=Depends(require_db)):
    body, mime, name = S.render(_get(db, report_id), format)
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})
