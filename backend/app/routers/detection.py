import logging
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import select, desc
from ..config import get_settings
from ..models import UploadedImage, DetectionResult, MonitoringZone
from ..schemas.api import DetectPredictRequest, DetectionResponse, UploadResponse
from ..services import images
from ..services.detector import ModelUnavailable, annotate_jpeg, get_detector
from ..utils.deps import require_db

log = logging.getLogger("rockfall.detection.api")
router = APIRouter(prefix="/api/detection", tags=["detection"])

def _det_out(d: DetectionResult, img: UploadedImage | None = None) -> DetectionResponse:
    thr = 0.25; at = {c: sum(1 for b in d.detections if b["class_name"] == c and b["confidence"] >= thr) for c in ("crack", "loose_rock", "rockfall")}
    note = (f"Counts above use confidence >= {d.conf_threshold}. Risk analysis only uses detections with confidence >= {thr}; counts at that level are in counts_at_feature_threshold." if d.conf_threshold < thr else None)
    return DetectionResponse(feature_confidence_threshold=thr, counts_at_feature_threshold=at, feature_note=note, detection_id=d.id, image_id=d.image_id, zone_id=d.zone_id, model_name=d.model_name, conf_threshold=d.conf_threshold,
        counts=dict(crack=d.crack_count, loose_rock=d.loose_rock_count, rockfall=d.rockfall_count), avg_confidence=d.avg_confidence, n_detections=len(d.detections), detections=d.detections,
        inference_ms=d.inference_ms, created_at=d.created_at, annotated_url=f"/api/detection/results/{d.id}/annotated", image_size=[img.width, img.height] if img else [])

@router.post("/upload", response_model=UploadResponse, status_code=201)
async def upload(file: UploadFile = File(...), zone_id: Optional[str] = Form(None), db=Depends(require_db)):
    s = get_settings(); zid = zone_id.strip().upper() if zone_id else None
    if zid and db.get(MonitoringZone, zid) is None: raise HTTPException(404, f"unknown zone_id '{zid}'")
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    try: info = images.validate_and_store(data, file.filename, file.content_type, s)
    except images.ImageRejected as e: raise HTTPException(400, str(e))
    row = UploadedImage(zone_id=zid, **info); db.add(row); db.commit(); db.refresh(row)
    return UploadResponse(image_id=row.id, zone_id=zid, width=row.width, height=row.height, size_bytes=row.size_bytes, sha256=row.sha256, uploaded_at=row.uploaded_at, preview_url=f"/api/detection/images/{row.id}")

@router.post("/predict", response_model=DetectionResponse)
def predict(body: DetectPredictRequest, db=Depends(require_db), detector=Depends(get_detector)):
    s = get_settings(); img = db.get(UploadedImage, body.image_id)
    if img is None: raise HTTPException(404, f"image {body.image_id} not found")
    conf = body.conf if body.conf is not None else s.yolo_conf
    try: res = detector.detect(str(images.image_file(s, img.stored_filename)), conf)
    except ModelUnavailable as e:
        log.warning("detection unavailable: %s", e); raise HTTPException(503, detail={"status": "model_unavailable", "detail": str(e), "hint": "No detections are returned or stored when the model is unavailable."})
    dets = [d for d in res["detections"] if d["class_name"] in ("crack", "loose_rock", "rockfall")]
    cnt = {c: sum(d["class_name"] == c for d in dets) for c in ("crack", "loose_rock", "rockfall")}
    avg = round(sum(d["confidence"] for d in dets) / len(dets), 4) if dets else 0.0
    row = DetectionResult(image_id=img.id, zone_id=img.zone_id, model_name=res.get("model_name", "yolov8"), conf_threshold=conf, crack_count=cnt["crack"], loose_rock_count=cnt["loose_rock"],
                          rockfall_count=cnt["rockfall"], avg_confidence=avg, detections=dets, inference_ms=res.get("inference_ms"))
    db.add(row); db.commit(); db.refresh(row); return _det_out(row, img)

@router.get("/history")
def history(zone_id: Optional[str] = None, limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0), db=Depends(require_db)):
    q = select(DetectionResult, UploadedImage).join(UploadedImage, UploadedImage.id == DetectionResult.image_id).order_by(desc(DetectionResult.created_at), desc(DetectionResult.id))
    if zone_id: q = q.where(DetectionResult.zone_id == zone_id.upper())
    rows = db.execute(q.limit(limit).offset(offset)).all()
    return {"count": len(rows), "limit": limit, "offset": offset, "items": [_det_out(d, i).model_dump(mode="json") for d, i in rows]}

@router.get("/images/{image_id}")
def get_image(image_id: int, db=Depends(require_db)):
    img = db.get(UploadedImage, image_id)
    if img is None: raise HTTPException(404, "image not found")
    p = images.image_file(get_settings(), img.stored_filename)
    if not p.is_file(): raise HTTPException(404, "image file missing on disk")
    return FileResponse(p, media_type="image/jpeg")

@router.get("/results/{detection_id}/annotated")
def annotated(detection_id: int, db=Depends(require_db)):
    d = db.get(DetectionResult, detection_id)
    if d is None: raise HTTPException(404, "detection not found")
    img = db.get(UploadedImage, d.image_id); p = images.image_file(get_settings(), img.stored_filename)
    if not p.is_file(): raise HTTPException(404, "image file missing on disk")
    return Response(annotate_jpeg(p, d.detections), media_type="image/jpeg")
