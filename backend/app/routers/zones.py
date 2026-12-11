from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, desc
from ..models import MonitoringZone, TerrainObservation, WeatherObservation, DetectionResult, RiskPrediction, Alert
from ..services import dashboard as D
from ..utils.deps import require_db
from ..utils.timeutil import as_utc

router = APIRouter(prefix="/api/zones", tags=["zones"])
def _iso(d): return as_utc(d).isoformat() if d else None

def _overview(db, z: MonitoringZone, detail=False):
    ter = db.execute(select(TerrainObservation).where(TerrainObservation.zone_id == z.zone_id)).scalars().first()
    wx = db.execute(select(WeatherObservation).where(WeatherObservation.zone_id == z.zone_id, WeatherObservation.data_type == "current").order_by(desc(WeatherObservation.observed_at)).limit(1)).scalar_one_or_none()
    det = db.execute(select(DetectionResult).where(DetectionResult.zone_id == z.zone_id).order_by(desc(DetectionResult.created_at), desc(DetectionResult.id)).limit(1)).scalar_one_or_none()
    rk = db.execute(select(RiskPrediction).where(RiskPrediction.zone_id == z.zone_id).order_by(desc(RiskPrediction.created_at), desc(RiskPrediction.id)).limit(1)).scalar_one_or_none()
    stamps = [x for x in (_iso(z.last_updated), _iso(wx.observed_at) if wx else None, _iso(det.created_at) if det else None, _iso(rk.created_at) if rk else None) if x]
    out = dict(zone_id=z.zone_id, name=z.name, geometry=z.geometry_geojson, centroid_lat=z.centroid_lat, centroid_lon=z.centroid_lon, is_illustrative=z.is_illustrative, location_note="ILLUSTRATIVE location - not a surveyed mine boundary" if z.is_illustrative else None,
               elevation_mean_m=z.elevation_mean_m, slope_mean_deg=z.slope_mean_deg,
               latest_weather=dict(observed_at=_iso(wx.observed_at), data_type=wx.data_type, temperature_c=wx.temperature_c, relative_humidity_pct=wx.relative_humidity_pct, wind_speed_kmh=wx.wind_speed_kmh, precipitation_mm=wx.precipitation_mm, attribution="Weather data by Open-Meteo.com") if wx else None,
               latest_detection=dict(detection_id=det.id, created_at=_iso(det.created_at), crack=det.crack_count, loose_rock=det.loose_rock_count, rockfall=det.rockfall_count, avg_confidence=det.avg_confidence) if det else None,
               risk_class=rk.risk_class if rk else "Not assessed", latest_risk=dict(prediction_id=rk.id, risk_class=rk.risk_class, probabilities=rk.probabilities, created_at=_iso(rk.created_at), input_source=rk.input_source, model_status=rk.model_status) if rk else None,
               last_updated=max(stamps) if stamps else None)
    if detail:
        out["terrain"] = {c.name: getattr(ter, c.name) for c in TerrainObservation.__table__.columns if c.name not in ("id", "zone_id")} if ter else None
        out["terrain"] and out["terrain"].update(computed_at=_iso(ter.computed_at))
        al = db.execute(select(Alert).where(Alert.zone_id == z.zone_id).order_by(desc(Alert.created_at)).limit(5)).scalars().all()
        out["recent_alerts"] = [dict(alert_code=a.alert_code, risk_level=a.risk_level, status=a.status, created_at=_iso(a.created_at)) for a in al]; out["notes"] = z.notes
    return out

@router.get("")
def list_zones(db=Depends(require_db)):
    zs = db.execute(select(MonitoringZone).order_by(MonitoringZone.zone_id)).scalars().all(); return {"count": len(zs), "items": [_overview(db, z) for z in zs]}

@router.get("/{zone_id}")
def get_zone(zone_id: str, db=Depends(require_db)):
    z = db.get(MonitoringZone, zone_id.upper())
    if z is None: raise HTTPException(404, f"zone '{zone_id}' not found")
    return _overview(db, z, detail=True)
