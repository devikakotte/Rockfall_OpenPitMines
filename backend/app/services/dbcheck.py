"""Database + cross-module consistency validation (Stage 8). Read-only. Works on PostgreSQL and SQLite.
Every check returns {name, status: pass|warn|fail, detail, count}. 'fail' = data is inconsistent; 'warn' = suspicious but legal."""
import json, math, re
from datetime import timedelta
from pathlib import Path
from sqlalchemy import select, text, func
from ..config import Settings
from ..models import (MonitoringZone, UploadedImage, DetectionResult, WeatherObservation, TerrainObservation, RiskPrediction, Alert, Report)
from ..utils.timeutil import as_utc, utcnow

TABLES = ["monitoring_zones", "uploaded_images", "detection_results", "weather_observations", "terrain_observations", "risk_predictions", "alerts", "reports"]
CLASSES = ("crack", "loose_rock", "rockfall")
FKS = [("uploaded_images", "zone_id", "monitoring_zones", "zone_id"), ("detection_results", "image_id", "uploaded_images", "id"), ("detection_results", "zone_id", "monitoring_zones", "zone_id"),
       ("weather_observations", "zone_id", "monitoring_zones", "zone_id"), ("terrain_observations", "zone_id", "monitoring_zones", "zone_id"), ("risk_predictions", "zone_id", "monitoring_zones", "zone_id"),
       ("risk_predictions", "detection_id", "detection_results", "id"), ("alerts", "zone_id", "monitoring_zones", "zone_id"), ("alerts", "risk_prediction_id", "risk_predictions", "id")]

def _r(name, problems, detail_ok="ok", warn=False, count=None):
    status = "pass" if not problems else ("warn" if warn else "fail")
    return dict(name=name, status=status, detail=detail_ok if not problems else "; ".join(problems[:6]) + (f" (+{len(problems) - 6} more)" if len(problems) > 6 else ""), count=len(problems) if problems else count)

def _close(a, b, tol=1e-3): return a is not None and b is not None and abs(float(a) - float(b)) <= tol

def run_checks(db, settings: Settings) -> list[dict]:
    out = []; cfg_p = Path(settings.xgb_dir) / "configs/feature_config.json"; cfg = json.loads(cfg_p.read_text()) if cfg_p.is_file() else None
    # 1 tables
    from sqlalchemy import inspect
    have = set(inspect(db.get_bind()).get_table_names()); missing = [t for t in TABLES if t not in have]; out.append(_r("tables_exist", [f"missing table {t}" for t in missing], f"all {len(TABLES)} tables present"))
    if missing: return out
    counts = {t: db.scalar(text(f"select count(*) from {t}")) for t in TABLES}; out.append(dict(name="row_counts", status="pass", detail=", ".join(f"{k}={v}" for k, v in counts.items()), count=sum(counts.values())))
    # 2 zones + terrain
    zones = db.execute(select(MonitoringZone)).scalars().all(); p = []
    for z in zones:
        g = z.geometry_geojson or {}; ring = (g.get("coordinates") or [[]])[0]
        if g.get("type") != "Polygon" or len(ring) < 4 or ring[0] != ring[-1]: p.append(f"{z.zone_id}: invalid polygon"); continue
        lons, lats = [c[0] for c in ring], [c[1] for c in ring]
        if not (min(lons) <= z.centroid_lon <= max(lons) and min(lats) <= z.centroid_lat <= max(lats)): p.append(f"{z.zone_id}: centroid outside polygon")
        if not z.is_illustrative: p.append(f"{z.zone_id}: not flagged illustrative (only valid if real boundaries were loaded)")
    out.append(_r("zones_valid", p, f"{len(zones)} zones, valid polygons, centroids inside", warn=False)); out.append(_r("zone_count", [] if len(zones) == 10 else [f"{len(zones)} zones (expected 10)"], "10 zones", warn=True))
    ter = {t.zone_id: t for t in db.execute(select(TerrainObservation)).scalars()}; p = [f"{z.zone_id}: no terrain row" for z in zones if z.zone_id not in ter]
    p += [f"{t.zone_id}: slope {t.slope_mean_deg} outside 0-90" for t in ter.values() if t.slope_mean_deg is None or not 0 <= t.slope_mean_deg <= 90]; p += [f"{t.zone_id}: elevation {t.elevation_mean_m} implausible" for t in ter.values() if t.elevation_mean_m is None or not -100 <= t.elevation_mean_m <= 2000]
    p += [f"{z.zone_id}: zone row slope/elevation differs from terrain_observations" for z in zones if z.zone_id in ter and not (_close(z.slope_mean_deg, ter[z.zone_id].slope_mean_deg, 1e-6) and _close(z.elevation_mean_m, ter[z.zone_id].elevation_mean_m, 1e-6))]
    out.append(_r("terrain_valid", p, "every zone has DEM terrain; zone and terrain rows agree"))
    # 3 foreign keys (explicit orphan scan: SQLite does not enforce FKs)
    p = []
    for ct, cc, pt, pc in FKS:
        n = db.scalar(text(f"select count(*) from {ct} c left join {pt} p on p.{pc} = c.{cc} where c.{cc} is not null and p.{pc} is null"))
        if n: p.append(f"{n} row(s) in {ct}.{cc} reference a missing {pt}")
    out.append(_r("foreign_keys_no_orphans", p, f"{len(FKS)} relationships checked"))
    # 4 uploaded images
    imgs = db.execute(select(UploadedImage)).scalars().all(); up = Path(settings.storage_dir) / "uploads"; p = []
    for i in imgs:
        f = up / i.stored_filename
        if not f.is_file(): p.append(f"image #{i.id}: file missing on disk ({i.stored_filename})")
        elif f.stat().st_size == 0: p.append(f"image #{i.id}: empty file")
        if not re.fullmatch(r"[0-9a-f]{64}", i.sha256 or ""): p.append(f"image #{i.id}: bad sha256")
        if i.width < 32 or i.height < 32: p.append(f"image #{i.id}: implausible size")
    out.append(_r("uploaded_images_files", p, f"{len(imgs)} image rows have files on disk"))
    known = {i.stored_filename for i in imgs}; orphans = [f.name for f in up.glob("*") if f.is_file() and f.name not in known] if up.is_dir() else []
    out.append(_r("storage_orphan_files", [f"{len(orphans)} file(s) on disk have no database row"] if orphans else [], "no stray files", warn=True))
    # 5 detections
    dets = db.execute(select(DetectionResult)).scalars().all(); imgz = {i.id: i for i in imgs}; p = []
    for d in dets:
        boxes = d.detections or []; cnt = {c: sum(b.get("class_name") == c for b in boxes) for c in CLASSES}
        if (cnt["crack"], cnt["loose_rock"], cnt["rockfall"]) != (d.crack_count, d.loose_rock_count, d.rockfall_count): p.append(f"detection #{d.id}: stored counts differ from its boxes")
        avg = sum(b["confidence"] for b in boxes) / len(boxes) if boxes else 0.0
        if not _close(avg, d.avg_confidence, 2e-3): p.append(f"detection #{d.id}: avg_confidence {d.avg_confidence} != mean of boxes {avg:.4f}")
        if any(b["confidence"] < d.conf_threshold - 1e-6 or b.get("class_name") not in CLASSES for b in boxes): p.append(f"detection #{d.id}: box below threshold or unknown class")
        if any(not (b["bbox_xyxy"][2] > b["bbox_xyxy"][0] and b["bbox_xyxy"][3] > b["bbox_xyxy"][1]) for b in boxes): p.append(f"detection #{d.id}: degenerate box")
        im = imgz.get(d.image_id)
        if im is not None and im.zone_id != d.zone_id: p.append(f"detection #{d.id}: zone differs from its image's zone")
        if im is not None and any(b["bbox_xyxy"][2] > im.width + 2 or b["bbox_xyxy"][3] > im.height + 2 for b in boxes): p.append(f"detection #{d.id}: box outside image bounds")
    out.append(_r("detections_consistent", p, f"{len(dets)} detections: counts, mean confidence, thresholds, boxes, zone"))
    # 6 weather
    p = []; now = utcnow()
    for w in db.execute(select(WeatherObservation)).scalars():
        if w.relative_humidity_pct is not None and not 0 <= w.relative_humidity_pct <= 100: p.append(f"weather #{w.id}: humidity")
        if w.temperature_c is not None and not -90 <= w.temperature_c <= 60: p.append(f"weather #{w.id}: temperature")
        if w.wind_speed_kmh is not None and not 0 <= w.wind_speed_kmh <= 400: p.append(f"weather #{w.id}: wind")
        if w.precipitation_mm is not None and not 0 <= w.precipitation_mm <= 500: p.append(f"weather #{w.id}: precipitation")
        if w.data_type != "forecast" and as_utc(w.observed_at) > now + timedelta(hours=2): p.append(f"weather #{w.id}: {w.data_type} observation lies in the future")
    out.append(_r("weather_valid", p, f"{counts['weather_observations']} observations in range; no future 'current/historical' rows"))
    # 7 risk predictions (+ feature definitions vs stored sources)
    preds = db.execute(select(RiskPrediction)).scalars().all(); p = []; detm = {d.id: d for d in dets}; names = cfg["features"] if cfg else []; hard = cfg["hard_valid_ranges"] if cfg else {}; thr = (cfg or {}).get("detection_confidence_threshold", 0.25)
    for r in preds:
        f = r.features or {}
        miss = [k for k in names if k not in f]
        if miss: p.append(f"prediction #{r.id}: missing features {miss}"); continue
        bad = [k for k in names if not isinstance(f[k], (int, float)) or not math.isfinite(f[k]) or not hard[k][0] <= f[k] <= hard[k][1]]
        if bad: p.append(f"prediction #{r.id}: invalid feature values {bad}")
        pr = r.probabilities or {}
        if abs(sum(pr.values()) - 1) > 0.01: p.append(f"prediction #{r.id}: probabilities sum {sum(pr.values()):.3f}")
        if pr and max(pr, key=pr.get) != r.risk_class: p.append(f"prediction #{r.id}: class is not the most probable")
        if {"Low": 0, "Moderate": 1, "High": 2}.get(r.risk_class) != r.risk_level: p.append(f"prediction #{r.id}: level/class mismatch")
        if "EXPERIMENTAL" not in (r.model_status or ""): p.append(f"prediction #{r.id}: not labelled experimental")
        if r.input_source == "pipeline":
            d = detm.get(r.detection_id)
            if d is None or r.weather_feature_time is None: p.append(f"prediction #{r.id}: pipeline prediction lacks detection/weather time"); continue
            ok_boxes = [b for b in d.detections if b["class_name"] in CLASSES and b["confidence"] >= thr]; cnt = {c: sum(b["class_name"] == c for b in ok_boxes) for c in CLASSES}
            avg = sum(b["confidence"] for b in ok_boxes) / len(ok_boxes) if ok_boxes else 0.0
            if (f["crack_count"], f["loose_rock_count"], f["rockfall_count"]) != (cnt["crack"], cnt["loose_rock"], cnt["rockfall"]) or not _close(f["avg_confidence"], avg, 2e-3): p.append(f"prediction #{r.id}: detection features differ from the stored detection at conf>={thr}")
            t = ter.get(r.zone_id)
            if t is not None and not (_close(f["elevation_m"], t.elevation_mean_m, 1e-3) and _close(f["slope_deg"], t.slope_mean_deg, 1e-3)): p.append(f"prediction #{r.id}: terrain features differ from the zone's DEM terrain")
            if d.zone_id != r.zone_id: p.append(f"prediction #{r.id}: detection belongs to another zone")
        elif r.detection_id is not None or r.weather_feature_time is not None: p.append(f"prediction #{r.id}: manual prediction carries pipeline links")
    out.append(_r("risk_predictions_consistent", p, f"{len(preds)} predictions: 10 valid features, probabilities, class, experimental flag; pipeline features re-derived from stored detection + DEM terrain"))
    # 8 weather behind pipeline predictions (same zone, same hour)
    p = []
    for r in preds:
        if r.input_source == "pipeline" and r.weather_feature_time is not None:
            hr = as_utc(r.weather_feature_time).replace(minute=0, second=0, microsecond=0)
            row = db.execute(select(WeatherObservation).where(WeatherObservation.zone_id == r.zone_id, WeatherObservation.observed_at == hr)).scalars().first()
            if row is None: p.append(f"prediction #{r.id}: no stored weather row for {r.zone_id} at {hr:%Y-%m-%d %H:%M} UTC")
            elif not (_close(row.temperature_c, r.features["temperature_c"], 0.05) and _close(row.relative_humidity_pct, r.features["relative_humidity_pct"], 0.5) and _close(row.wind_speed_kmh, r.features["wind_speed_kmh"], 0.05)):
                p.append(f"prediction #{r.id}: weather features differ from the stored observation at that hour")
    out.append(_r("pipeline_weather_matches_zone_and_hour", p, "weather features equal the stored observation for the same zone and hour", warn=True))
    # 9 alerts
    al = db.execute(select(Alert)).scalars().all(); pm = {r.id: r for r in preds}; p = []; codes = set()
    for a in al:
        if not re.fullmatch(r"ALT-\d{8}-\d{4,}", a.alert_code) or a.alert_code in codes: p.append(f"alert {a.alert_code}: bad or duplicate code")
        codes.add(a.alert_code)
        if a.occurrences < 1: p.append(f"alert {a.alert_code}: occurrences < 1")
        if (a.status in ("acknowledged", "resolved")) != (a.acknowledged_at is not None): p.append(f"alert {a.alert_code}: acknowledged_at inconsistent with status {a.status}")
        if (a.status == "resolved") != (a.resolved_at is not None): p.append(f"alert {a.alert_code}: resolved_at inconsistent with status {a.status}")
        if a.risk_prediction_id in pm:
            pr = pm[a.risk_prediction_id]
            if pr.risk_class != a.risk_level or pr.zone_id != a.zone_id: p.append(f"alert {a.alert_code}: level/zone differs from its linked prediction")
        if not (a.disclaimer or "").strip() or "features" not in (a.evidence or {}): p.append(f"alert {a.alert_code}: missing disclaimer or evidence")
        if as_utc(a.last_seen_at) < as_utc(a.created_at): p.append(f"alert {a.alert_code}: last_seen before created")
    out.append(_r("alerts_consistent", p, f"{len(al)} alerts: codes, status timestamps, link to prediction, evidence, disclaimer"))
    act = {}
    for a in al:
        if a.status != "resolved": act.setdefault((a.zone_id, a.risk_level), []).append(a.alert_code)
    out.append(_r("alerts_no_duplicate_active", [f"{k}: {v}" for k, v in act.items() if len(v) > 1], "at most one active alert per zone and level", warn=True))
    # 10 reports
    p = []; rc = set()
    for r in db.execute(select(Report)).scalars():
        c = r.content or {}
        if not all(k in c for k in ("columns", "rows", "notes", "summary")): p.append(f"report {r.report_code}: incomplete content")
        elif not c["notes"] or "EXPERIMENTAL" not in c["notes"][0]: p.append(f"report {r.report_code}: missing experimental banner")
        if r.report_code in rc: p.append(f"report {r.report_code}: duplicate code")
        rc.add(r.report_code)
    out.append(_r("reports_valid", p, f"{counts['reports']} reports have content and the experimental banner"))
    return out

def summarise(results): return dict(passed=sum(r["status"] == "pass" for r in results), warnings=sum(r["status"] == "warn" for r in results), failed=sum(r["status"] == "fail" for r in results))
