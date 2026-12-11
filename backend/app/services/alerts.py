"""Risk-based alert generation (prototype rules; NOT certified mine-safety warnings)."""
from datetime import timedelta
from sqlalchemy import select, func, desc
from ..models import Alert, RiskPrediction
from ..models.alert import DISCLAIMER
from ..utils.timeutil import as_utc, utcnow

LEVELS = {"Low": 0, "Moderate": 1, "High": 2}
RULE_TEXT = "Alert is raised when the experimental model's predicted class >= ALERT_MIN_LEVEL (default Moderate). An open/acknowledged alert for the same zone and level within ALERT_DEDUP_HOURS is updated instead of duplicated."

def _evidence(pred: RiskPrediction, extra: dict):
    return dict(risk_prediction_id=pred.id, input_source=pred.input_source, features=pred.features, probabilities=pred.probabilities, top_contributing_factors=pred.top_factors,
                out_of_training_range=pred.out_of_range, model_file=pred.model_file, model_status=pred.model_status, weather_feature_time=pred.weather_feature_time.isoformat() if pred.weather_feature_time else None,
                detection_id=pred.detection_id, rule=RULE_TEXT, **extra)

def maybe_create_alert(db, settings, pred: RiskPrediction, extra: dict | None = None):
    """Returns (alert|None, deduplicated: bool)."""
    if pred.risk_level < LEVELS[settings.alert_min_level]: return None, False
    now = utcnow(); cutoff = now - timedelta(hours=settings.alert_dedup_hours); ev = _evidence(pred, extra or {})
    existing = db.execute(select(Alert).where(Alert.zone_id == pred.zone_id, Alert.risk_level == pred.risk_class, Alert.status.in_(("open", "acknowledged")))
                          .order_by(desc(Alert.last_seen_at))).scalars().first()
    if existing is not None and as_utc(existing.last_seen_at) >= cutoff:
        existing.occurrences += 1; existing.last_seen_at = now; existing.risk_prediction_id = pred.id; existing.evidence = ev; db.commit(); db.refresh(existing); return existing, True
    n = db.scalar(select(func.count()).select_from(Alert).where(func.date(Alert.created_at) == now.date().isoformat())) or 0
    code = f"ALT-{now:%Y%m%d}-{n + 1:04d}"
    while db.scalar(select(func.count()).select_from(Alert).where(Alert.alert_code == code)): n += 1; code = f"ALT-{now:%Y%m%d}-{n + 1:04d}"
    a = Alert(alert_code=code, zone_id=pred.zone_id, risk_prediction_id=pred.id, risk_level=pred.risk_class, status="open", evidence=ev, occurrences=1, created_at=now, last_seen_at=now, disclaimer=DISCLAIMER)
    db.add(a); db.commit(); db.refresh(a); return a, False

TRANSITIONS = {"open": {"acknowledged", "resolved"}, "acknowledged": {"resolved"}, "resolved": set()}
def update_status(db, alert: Alert, new_status: str, note: str | None):
    if new_status == alert.status: raise ValueError(f"alert is already {new_status}")
    if new_status not in TRANSITIONS[alert.status]: raise ValueError(f"cannot change status from {alert.status} to {new_status}")
    alert.status = new_status; now = utcnow()
    if new_status == "acknowledged": alert.acknowledged_at = now
    if new_status == "resolved":
        alert.resolved_at = now; alert.acknowledged_at = alert.acknowledged_at or now
    if note: alert.note = note[:2000]
    db.commit(); db.refresh(alert); return alert
