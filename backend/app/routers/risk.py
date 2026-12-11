import json, logging
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, desc
from ..config import get_settings
from ..models import MonitoringZone, RiskPrediction
from ..schemas.api import RiskPredictRequest, RiskPredictionOut
from ..services import alerts as alert_service, risk as R
from ..services.weather import WeatherService, WeatherUnavailable, get_weather_service
from ..utils.deps import require_db
from ..utils.timeutil import as_utc

log = logging.getLogger("rockfall.risk.api")
router = APIRouter(prefix="/api/risk", tags=["risk"])
def _model_dep(): return R.get_risk_model()

def _out(row: RiskPrediction, res: dict | None = None, alert=None, dedup=None) -> RiskPredictionOut:
    return RiskPredictionOut(prediction_id=row.id, zone_id=row.zone_id, input_source=row.input_source, risk_level=row.risk_level, risk_class=row.risk_class, probabilities=row.probabilities, features_used=row.features,
        top_contributing_factors=row.top_factors, out_of_training_range=row.out_of_range, explanation=(res or {}).get("explanation", ""), model_status=row.model_status, created_at=row.created_at,
        weather_feature_time=row.weather_feature_time, detection_id=row.detection_id, alert=alert, alert_deduplicated=dedup)

@router.post("/predict", response_model=RiskPredictionOut)
def predict(body: RiskPredictRequest, db=Depends(require_db), wsvc: WeatherService = Depends(get_weather_service)):
    s = get_settings(); zone = db.get(MonitoringZone, body.zone_id)
    if zone is None: raise HTTPException(404, f"zone '{body.zone_id}' not found")
    try: model = _model_dep()
    except R.ModelUnavailable as e: raise HTTPException(503, detail={"status": "model_unavailable", "detail": str(e), "hint": "No risk class is returned when the model is unavailable."})
    from predict_risk import FeatureValidationError
    det = wx_time = None; extra = {}; thr = float(model.cfg.get("detection_confidence_threshold", 0.25))
    if body.mode == "manual":
        if not body.features: raise HTTPException(422, "manual mode requires 'features' (all 10)")
        feats = body.features; extra = {"input_note": "features were supplied manually by the caller (what-if analysis); not measured data"}
    else:
        if body.features: raise HTTPException(422, "'features' is only allowed in manual mode")
        try: feats, det, wx, obs = R.assemble_pipeline_inputs(db, s, wsvc, zone, body.detection_id, min_conf=thr)
        except R.InsufficientInputs as e: raise HTTPException(409, detail={"status": "insufficient_inputs", "detail": str(e)})
        except WeatherUnavailable as e: raise HTTPException(503, detail={"status": "unavailable", "detail": f"weather unavailable: {e}", "retry_hint": "No risk is predicted without real weather inputs."})
        wx_time = wx["feature_time_utc"]; extra = {"weather_notes": wx["notes"], "detection_created_at": as_utc(det.created_at).isoformat(), "feature_confidence_threshold": thr,
                 "low_confidence_detections_ignored": sum(1 for d in det.detections if d["confidence"] < thr)}
        try:
            from ..services.weather_store import store_observations
            store_observations(db, dict(zone_id=zone.zone_id, name=zone.name, lat=zone.centroid_lat, lon=zone.centroid_lon, properties={}, geometry=zone.geometry_geojson, illustrative=zone.is_illustrative), zone.centroid_lat, zone.centroid_lon, obs)
        except Exception: db.rollback(); log.exception("could not store weather observations used for the prediction")
    try: res = model.predict(feats)
    except FeatureValidationError as e: raise HTTPException(422, detail={"status": "invalid_features", "problems": e.problems})
    row = R.store_prediction(db, zone.zone_id, res, body.mode, det.id if det else None, wx_time)
    alert, dedup = (None, None)
    if body.generate_alert:
        a, dedup = alert_service.maybe_create_alert(db, s, row, extra)
        alert = dict(alert_id=a.id, alert_code=a.alert_code, risk_level=a.risk_level, status=a.status, occurrences=a.occurrences) if a else None
    return _out(row, res, alert, dedup)

@router.get("/history")
def history(zone_id: Optional[str] = None, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), db=Depends(require_db)):
    q = select(RiskPrediction).order_by(desc(RiskPrediction.created_at), desc(RiskPrediction.id))
    if zone_id: q = q.where(RiskPrediction.zone_id == zone_id.upper())
    rows = db.execute(q.limit(limit).offset(offset)).scalars().all()
    return {"count": len(rows), "items": [_out(r).model_dump(mode="json") for r in rows]}

@router.get("/model")
def model_info():
    """Model card for the Risk Analysis page: feature definitions, importance, evaluation (all flagged experimental)."""
    s = get_settings(); cfgp = Path(s.xgb_dir) / "configs/feature_config.json"; ev = Path(s.reports_dir) / "xgboost/xgboost_evaluation.json"
    if not cfgp.is_file(): raise HTTPException(503, detail={"status": "model_unavailable", "detail": f"missing {cfgp}"})
    c = json.loads(cfgp.read_text()); out = dict(status=c["status"], labels_are_synthetic=c["labels_are_synthetic"], validated_on_real_data=c["validated_on_real_data"], features=c["features"], feature_definitions=c["feature_definitions"],
                classes=c["classes"], missing_value_policy=c["missing_value_policy"], disclaimer=c["disclaimer"], training=dict(n_train=c["training"]["n_train"], dataset=c["training"]["dataset"]))
    if ev.is_file():
        e = json.loads(ev.read_text()); out["evaluation_WARNING"] = e["WARNING"]; out["test_metrics_vs_synthetic_labels"] = {k: e["metrics"]["test"][k] for k in ("accuracy", "balanced_accuracy", "macro_f1")}
        out["feature_importance"] = e["importance"]; out["test_confusion_matrix"] = e["test_confusion_matrix"]
    return out
