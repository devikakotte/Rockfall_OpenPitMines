"""Risk prediction orchestration (EXPERIMENTAL model). Pipeline mode joins ONE detection result, the zone's DEM terrain and Open-Meteo
weather for the same zone coordinates; nothing is assumed or imputed (no detection result => no prediction)."""
import sys, logging
from datetime import datetime, timedelta
from pathlib import Path
from sqlalchemy import select, desc
from ..config import Settings
from ..models import DetectionResult, TerrainObservation, RiskPrediction, MonitoringZone
from ..utils.timeutil import as_utc, utcnow
from .weather import WeatherService, WeatherUnavailable, compute_weather_features
from .zones import TERRAIN_SOURCE

log = logging.getLogger("rockfall.risk")
class ModelUnavailable(RuntimeError): pass
class InsufficientInputs(ValueError): pass

_model = None
def _inference_path(settings): p = str(Path(settings.xgb_dir) / "inference"); (p in sys.path) or sys.path.insert(0, p)
def get_risk_model(settings: Settings | None = None):
    global _model
    if _model is None:
        from ..config import get_settings; settings = settings or get_settings(); _inference_path(settings)
        try:
            from predict_risk import RiskModel, ModelUnavailable as MU
            _model = RiskModel()
        except Exception as e: raise ModelUnavailable(f"XGBoost risk model unavailable: {e}")
    return _model
def reset_model_cache():
    global _model; _model = None

def _detection_dict(row: DetectionResult): return {"counts": {"crack": row.crack_count, "loose_rock": row.loose_rock_count, "rockfall": row.rockfall_count}, "detections": row.detections}

def assemble_pipeline_inputs(db, settings, wsvc: WeatherService, zone: MonitoringZone, detection_id=None, min_conf: float = 0.25):
    _inference_path(settings); from feature_builder import build_features, IncompleteInputs
    if detection_id is not None:
        det = db.get(DetectionResult, detection_id)
        if det is None: raise InsufficientInputs(f"detection {detection_id} not found")
        if det.zone_id != zone.zone_id: raise InsufficientInputs(f"detection {detection_id} belongs to zone {det.zone_id}, not {zone.zone_id}")
    else:
        det = db.execute(select(DetectionResult).where(DetectionResult.zone_id == zone.zone_id).order_by(desc(DetectionResult.created_at), desc(DetectionResult.id)).limit(1)).scalar_one_or_none()
        if det is None: raise InsufficientInputs(f"no image analysis exists for zone {zone.zone_id}: upload an image for this zone and run detection first (absence of detections is never assumed to mean zero)")
    age = utcnow() - as_utc(det.created_at)
    if age > timedelta(hours=settings.detection_max_age_hours): raise InsufficientInputs(f"latest detection for {zone.zone_id} is {age.total_seconds()/3600:.1f} h old (> {settings.detection_max_age_hours} h); analyse a fresh image to keep timestamps consistent")
    ter = db.execute(select(TerrainObservation).where(TerrainObservation.zone_id == zone.zone_id, TerrainObservation.source == TERRAIN_SOURCE)).scalar_one_or_none()
    if ter is None: raise InsufficientInputs(f"no DEM terrain features for {zone.zone_id}")
    obs, _, _ = wsvc.recent_hours(zone.centroid_lat, zone.centroid_lon, 2)       # may raise WeatherUnavailable (propagated)
    at = wsvc.clock(); wx = compute_weather_features(obs, at)
    try: feats = build_features(_detection_dict(det), dict(elevation_mean_m=ter.elevation_mean_m, slope_mean_deg=ter.slope_mean_deg), wx, min_confidence=min_conf)
    except IncompleteInputs as e: raise InsufficientInputs(str(e))
    return feats, det, wx, obs

def store_prediction(db, zone_id, result, source, detection_id=None, weather_time=None) -> RiskPrediction:
    row = RiskPrediction(zone_id=zone_id, detection_id=detection_id, input_source=source, weather_feature_time=weather_time, features=result["features_used"], risk_level=result["risk_level"],
                         risk_class=result["risk_class"], probabilities=result["probabilities"], top_factors=result["top_contributing_factors"], out_of_range=result["out_of_training_range"],
                         model_file=result["model_file"], model_status=result["model_status"])
    db.add(row); db.commit(); db.refresh(row); return row
