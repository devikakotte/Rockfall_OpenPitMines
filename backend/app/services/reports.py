"""Report generation (stored as JSON in `reports`, rendered to CSV / JSON / Markdown on download)."""
import csv, io, json
from datetime import datetime, timedelta
from pathlib import Path
from sqlalchemy import select, func, desc
from ..config import Settings
from ..models import Report, DetectionResult, RiskPrediction, Alert, WeatherObservation, MonitoringZone
from ..models.alert import DISCLAIMER
from ..utils.timeutil import as_utc, utcnow

class ReportError(ValueError): pass
BANNER = "EXPERIMENTAL PROTOTYPE - " + DISCLAIMER

def _range(p):
    end = p.get("end") or utcnow(); start = p.get("start") or (end - timedelta(days=30)); return as_utc(start), as_utc(end)
def _iso(d): return as_utc(d).isoformat() if d else None

def build_content(db, settings: Settings, rtype: str, p: dict) -> dict:
    start, end = _range(p); zone = p.get("zone_id"); notes = [BANNER]
    if rtype == "detection":
        q = select(DetectionResult).where(DetectionResult.created_at >= start, DetectionResult.created_at <= end).order_by(desc(DetectionResult.created_at))
        if zone: q = q.where(DetectionResult.zone_id == zone)
        rows = [dict(detection_id=r.id, image_id=r.image_id, zone_id=r.zone_id, created_at=_iso(r.created_at), crack=r.crack_count, loose_rock=r.loose_rock_count, rockfall=r.rockfall_count,
                     avg_confidence=r.avg_confidence, conf_threshold=r.conf_threshold, model=r.model_name) for r in db.execute(q).scalars()]
        notes.append("YOLO detector is experimental (test mAP50 about 0.16; crack class not learned)."); summ = dict(n_results=len(rows), total_rockfall=sum(r["rockfall"] for r in rows), total_loose_rock=sum(r["loose_rock"] for r in rows), total_crack=sum(r["crack"] for r in rows))
    elif rtype == "zone_risk":
        latest = {}
        for r in db.execute(select(RiskPrediction).order_by(RiskPrediction.created_at, RiskPrediction.id)).scalars(): latest[r.zone_id] = r
        rows = []
        for z in db.execute(select(MonitoringZone).order_by(MonitoringZone.zone_id)).scalars():
            r = latest.get(z.zone_id)
            rows.append(dict(zone_id=z.zone_id, zone_name=z.name, illustrative=z.is_illustrative, elevation_m=z.elevation_mean_m, slope_deg=z.slope_mean_deg, risk_class=r.risk_class if r else "not assessed",
                             p_high=(r.probabilities or {}).get("High") if r else None, assessed_at=_iso(r.created_at) if r else None, input_source=r.input_source if r else None))
        summ = {c: sum(1 for x in rows if x["risk_class"] == c) for c in ("Low", "Moderate", "High", "not assessed")}; notes.append("Risk classes come from an experimental model trained on SYNTHETIC rule-derived labels.")
    elif rtype == "weather_summary":
        q = select(WeatherObservation.zone_id, func.count(), func.min(WeatherObservation.temperature_c), func.max(WeatherObservation.temperature_c), func.avg(WeatherObservation.relative_humidity_pct),
                   func.max(WeatherObservation.wind_speed_kmh), func.sum(WeatherObservation.precipitation_mm), func.min(WeatherObservation.observed_at), func.max(WeatherObservation.observed_at)
                   ).where(WeatherObservation.observed_at >= start, WeatherObservation.observed_at <= end).group_by(WeatherObservation.zone_id).order_by(WeatherObservation.zone_id)
        if zone: q = q.where(WeatherObservation.zone_id == zone)
        rows = [dict(zone_id=a, n_observations=b, temp_min_c=c, temp_max_c=d, humidity_mean_pct=round(e, 1) if e is not None else None, wind_max_kmh=f, rain_total_mm=round(g, 2) if g is not None else None, first=_iso(h), last=_iso(i)) for a, b, c, d, e, f, g, h, i in db.execute(q).all()]
        summ = dict(n_zones=len(rows)); notes += ["Only observations previously retrieved from Open-Meteo and stored are summarised.", "Weather data by Open-Meteo.com (CC BY 4.0)."]
        if not rows: notes.append("No stored weather observations in this period.")
    elif rtype == "alert_history":
        q = select(Alert).where(Alert.created_at >= start, Alert.created_at <= end).order_by(desc(Alert.created_at))
        if zone: q = q.where(Alert.zone_id == zone)
        rows = [dict(alert_code=a.alert_code, zone_id=a.zone_id, risk_level=a.risk_level, status=a.status, occurrences=a.occurrences, created_at=_iso(a.created_at), last_seen_at=_iso(a.last_seen_at), resolved_at=_iso(a.resolved_at), note=a.note) for a in db.execute(q).scalars()]
        summ = dict(n_alerts=len(rows), open=sum(r["status"] == "open" for r in rows), high=sum(r["risk_level"] == "High" for r in rows))
    elif rtype == "model_evaluation":
        rows, summ = [], {}; rep = Path(settings.reports_dir)
        y = rep / "yolo/yolo_eval_metrics.json"; x = rep / "xgboost/xgboost_evaluation.json"
        if y.is_file():
            for sp, m in json.loads(y.read_text()).items():
                for cls, v in m["per_class"].items(): rows.append(dict(model="YOLOv8s", split=sp, scope=cls, precision=round(v["P"], 4), recall=round(v["R"], 4), map50=round(v["mAP50"], 4), map50_95=round(v["mAP50_95"], 4)))
                rows.append(dict(model="YOLOv8s", split=sp, scope="ALL", precision=round(m["precision"], 4), recall=round(m["recall"], 4), map50=round(m["mAP50"], 4), map50_95=round(m["mAP50_95"], 4)))
            summ["yolo"] = "from the Colab training run supplied by the user (yolo_eval_metrics.json)"
        else: notes.append("YOLO metrics file not found")
        if x.is_file():
            xm = json.loads(x.read_text())["metrics"]["test"]; rows.append(dict(model="XGBoost (EXPERIMENTAL, synthetic labels)", split="test", scope="agreement with synthetic rule", precision=None, recall=None, map50=None, map50_95=None,
                         accuracy=round(xm["accuracy"], 4), macro_f1=round(xm["macro_f1"], 4)))
            notes.append("XGBoost scores measure agreement with a synthetic labelling rule, NOT real-world accuracy.")
        else: notes.append("XGBoost evaluation file not found")
    else: raise ReportError(f"unknown report type '{rtype}'")
    cols = list(dict.fromkeys(k for r in rows for k in r)); return dict(columns=cols, rows=rows, summary=summ, notes=notes, period=dict(start=start.isoformat(), end=end.isoformat()), zone_id=zone)

TITLES = {"detection": "Detection report", "zone_risk": "Zone-wise risk report", "weather_summary": "Weather summary", "alert_history": "Alert history", "model_evaluation": "Model evaluation report"}
def generate(db, settings, rtype: str, params: dict) -> Report:
    content = build_content(db, settings, rtype, params); now = utcnow()
    n = db.scalar(select(func.count()).select_from(Report)) or 0; code = f"RPT-{now:%Y%m%d}-{n + 1:04d}"
    while db.scalar(select(func.count()).select_from(Report).where(Report.report_code == code)): n += 1; code = f"RPT-{now:%Y%m%d}-{n + 1:04d}"
    pr = {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in params.items() if v is not None}
    r = Report(report_code=code, report_type=rtype, title=TITLES[rtype], parameters=pr, content=content, created_at=now); db.add(r); db.commit(); db.refresh(r); return r

def render(r: Report, fmt: str):
    c = r.content
    if fmt == "json": return json.dumps(dict(report_code=r.report_code, title=r.title, report_type=r.report_type, created_at=_iso(r.created_at), parameters=r.parameters, **c), indent=2).encode(), "application/json", f"{r.report_code}.json"
    if fmt == "csv":
        buf = io.StringIO(); buf.write("# " + " | ".join(c["notes"]).replace("\n", " ") + "\n"); w = csv.DictWriter(buf, fieldnames=c["columns"]); w.writeheader(); [w.writerow(x) for x in c["rows"]]
        return buf.getvalue().encode("utf-8-sig"), "text/csv", f"{r.report_code}.csv"
    if fmt == "md":
        L = [f"# {r.title}", f"*{r.report_code} - generated {_iso(r.created_at)}*", ""] + [f"> {n}" for n in c["notes"]] + [""]
        if c["summary"]: L += ["## Summary"] + [f"- **{k}**: {v}" for k, v in c["summary"].items()] + [""]
        if c["rows"]: L += ["| " + " | ".join(c["columns"]) + " |", "|" + "---|" * len(c["columns"])] + ["| " + " | ".join("" if x.get(k) is None else str(x.get(k)) for k in c["columns"]) + " |" for x in c["rows"]]
        else: L.append("_No records for this report._")
        return "\n".join(L).encode(), "text/markdown", f"{r.report_code}.md"
    raise ReportError("format must be csv, json or md")
