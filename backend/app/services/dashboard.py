from collections import Counter, defaultdict
from datetime import timedelta
from sqlalchemy import select, func, desc
from ..models import MonitoringZone, DetectionResult, RiskPrediction, Alert, WeatherObservation, UploadedImage
from ..utils.timeutil import as_utc, utcnow

def latest_risk_by_zone(db) -> dict:
    out = {}
    for r in db.execute(select(RiskPrediction).order_by(RiskPrediction.created_at, RiskPrediction.id)).scalars(): out[r.zone_id] = r
    return out

def summary(db) -> dict:
    zones = db.execute(select(MonitoringZone).order_by(MonitoringZone.zone_id)).scalars().all(); risks = latest_risk_by_zone(db)
    dist = Counter({"Low": 0, "Moderate": 0, "High": 0, "Not assessed": 0})
    for z in zones: dist[risks[z.zone_id].risk_class if z.zone_id in risks else "Not assessed"] += 1
    dets = db.execute(select(DetectionResult).order_by(desc(DetectionResult.created_at), desc(DetectionResult.id)).limit(5)).scalars().all()
    alerts = db.execute(select(Alert).order_by(desc(Alert.created_at)).limit(5)).scalars().all()
    wx = {}
    for w in db.execute(select(WeatherObservation).where(WeatherObservation.data_type == "current").order_by(WeatherObservation.observed_at)).scalars(): wx[w.zone_id] = w
    wsum = None
    if wx:
        ws = list(wx.values()); avg = lambda k: (round(sum(getattr(w, k) for w in ws if getattr(w, k) is not None) / max(1, sum(getattr(w, k) is not None for w in ws)), 2) if any(getattr(w, k) is not None for w in ws) else None)
        wsum = dict(zones_with_data=len(ws), mean_temperature_c=avg("temperature_c"), mean_humidity_pct=avg("relative_humidity_pct"), mean_wind_kmh=avg("wind_speed_kmh"), max_precipitation_mm=max((w.precipitation_mm for w in ws if w.precipitation_mm is not None), default=None),
                    latest_observation=as_utc(max(w.observed_at for w in ws)).isoformat(), data_type="current (stored Open-Meteo observations)", attribution="Weather data by Open-Meteo.com")
    since = utcnow() - timedelta(days=14); trend = defaultdict(lambda: Counter())
    for r in db.execute(select(RiskPrediction).where(RiskPrediction.created_at >= since).order_by(RiskPrediction.created_at)).scalars(): trend[as_utc(r.created_at).date().isoformat()][r.risk_class] += 1
    activity = []
    for i in db.execute(select(UploadedImage).order_by(desc(UploadedImage.uploaded_at)).limit(5)).scalars(): activity.append(dict(time=as_utc(i.uploaded_at).isoformat(), type="image_upload", detail=f"image #{i.id} ({i.zone_id or 'no zone'})"))
    for d in dets: activity.append(dict(time=as_utc(d.created_at).isoformat(), type="detection", detail=f"detection #{d.id}: rockfall {d.rockfall_count}, loose_rock {d.loose_rock_count}, crack {d.crack_count}"))
    for r in list(risks.values())[-5:]: activity.append(dict(time=as_utc(r.created_at).isoformat(), type="risk_prediction", detail=f"{r.zone_id}: {r.risk_class} ({r.input_source})"))
    activity.sort(key=lambda a: a["time"], reverse=True)
    return dict(total_zones=len(zones), zones_are_illustrative=all(z.is_illustrative for z in zones) if zones else None, risk_distribution=dict(dist), n_open_alerts=db.scalar(select(func.count()).select_from(Alert).where(Alert.status == "open")) or 0,
                latest_detections=[dict(id=d.id, zone_id=d.zone_id, created_at=as_utc(d.created_at).isoformat(), crack=d.crack_count, loose_rock=d.loose_rock_count, rockfall=d.rockfall_count, avg_confidence=d.avg_confidence) for d in dets],
                recent_alerts=[dict(alert_code=a.alert_code, zone_id=a.zone_id, risk_level=a.risk_level, status=a.status, created_at=as_utc(a.created_at).isoformat()) for a in alerts], weather_summary=wsum,
                recent_activity=activity[:10], risk_trend=[dict(date=d, **dict(c)) for d, c in sorted(trend.items())],
                model_notice="Risk classes come from an EXPERIMENTAL model trained on synthetic labels; not a certified safety system.", empty=dict(no_assessments=not risks, no_detections=not dets, no_alerts=not alerts, no_weather=wsum is None))
