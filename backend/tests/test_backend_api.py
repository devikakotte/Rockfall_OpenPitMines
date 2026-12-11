import json, httpx, pytest
from datetime import timedelta
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError
from conftest import *
from app import database
from app.models import *
from app.services import detector as D, risk as R
from app.utils.timeutil import utcnow

EXTREME = dict(crack_count=3, loose_rock_count=5, rockfall_count=6, avg_confidence=0.8, elevation_m=84.0, slope_deg=19.0, rainfall_24h_mm=80.0, temperature_c=30.0, relative_humidity_pct=95.0, wind_speed_kmh=30.0)
CALM = dict(crack_count=0, loose_rock_count=0, rockfall_count=0, avg_confidence=0.0, elevation_m=84.0, slope_deg=1.5, rainfall_24h_mm=0.0, temperature_c=30.0, relative_humidity_pct=40.0, wind_speed_kmh=3.0)
def upload(c, zone="Z05", data=None, name="a.jpg", ctype="image/jpeg"):
    return c.post("/api/detection/upload", files={"file": (name, data if data is not None else jpeg_bytes(), ctype)}, data={"zone_id": zone} if zone else {})
def analyse(c, zone="Z05"):
    img = upload(c, zone).json()["image_id"]; return c.post("/api/detection/predict", json={"image_id": img}).json()
def count(model):
    s = database._Session()
    try: return s.scalar(select(func.count()).select_from(model))
    finally: s.close()

# ---------------- health / zones / terrain ----------------
def test_health(api):
    j = api.get("/api/health").json(); assert j["status"] == "ok" and j["database_configured"] and j["components"]["risk_model"]["experimental"] and "yolo_model" in j["components"] and j["components"]["terrain"]["rasters_present"]

def test_zones_list_and_detail(api):
    j = api.get("/api/zones").json(); assert j["count"] == 10 and all(z["is_illustrative"] and z["risk_class"] == "Not assessed" and z["location_note"] and z["geometry"]["type"] == "Polygon" for z in j["items"])
    d = api.get("/api/zones/z05").json(); assert d["zone_id"] == "Z05" and d["geometry"]["type"] == "Polygon" and d["terrain"]["slope_mean_deg"] > 0 and d["latest_weather"] is None and d["latest_detection"] is None
    assert api.get("/api/zones/Z99").status_code == 404

def test_terrain_endpoints(api):
    i = api.get("/api/terrain/info").json(); assert i["validation"]["crs"] == "EPSG:4326" and "30 m" in " ".join(i["limitations"]) and "elevation" in i["available_maps"]
    z = api.get("/api/terrain/zones").json(); assert z["count"] == 10 and all(x["slope_mean_deg"] is not None for x in z["items"])
    s = api.get("/api/terrain/slope", params={"zone_id": "Z05"}).json(); assert s["coordinates_are_illustrative"] and -20 < s["elevation_m"] < 700 and 0 <= s["slope_deg"] < 90
    assert api.get("/api/terrain/slope", params={"lat": 18.75, "lon": 79.47}).status_code == 200
    assert api.get("/api/terrain/slope", params={"lat": 10.0, "lon": 79.47}).status_code == 422 and api.get("/api/terrain/slope").status_code == 422 and api.get("/api/terrain/slope", params={"zone_id": "Z99"}).status_code == 404
    r = api.get("/api/terrain/maps/slope"); assert r.status_code == 200 and r.headers["content-type"] == "image/png" and api.get("/api/terrain/maps/nope").status_code == 404

# ---------------- detection ----------------
def test_upload_valid_jpeg_and_png(api):
    r = upload(api); j = r.json(); assert r.status_code == 201 and j["width"] == 320 and j["zone_id"] == "Z05" and api.get(j["preview_url"]).headers["content-type"] == "image/jpeg"
    assert upload(api, data=jpeg_bytes(fmt="PNG"), name="b.png", ctype="image/png").status_code == 201 and count(UploadedImage) == 2

@pytest.mark.parametrize("data,name,ctype", [(b"", "a.jpg", "image/jpeg"), (b"hello world not an image", "a.jpg", "image/jpeg"), (b"<?php echo 1;", "evil.php.jpg", "image/jpeg"), (b"\xff\xd8\xff" + b"garbage" * 50, "c.jpg", "image/jpeg")])
def test_upload_rejects_bad_files(api, data, name, ctype):
    assert upload(api, data=data, name=name, ctype=ctype).status_code == 400 and count(UploadedImage) == 0

def test_upload_rejects_wrong_type_size_and_tiny(api):
    assert upload(api, ctype="application/pdf").status_code == 400 and upload(api, data=jpeg_bytes(16, 16)).status_code == 400
    big = jpeg_bytes(2000, 2000); assert len(big) > 0; import app.config as C
    huge = b"\xff\xd8\xff" + b"0" * (3 * 1024 * 1024); assert upload(api, data=huge).status_code == 400

def test_upload_unknown_zone_and_filename_never_used_on_disk(api, tmp_path):
    assert upload(api, zone="Z99").status_code == 404
    j = upload(api, name="../../etc/passwd.jpg").json(); s = database._Session(); row = s.get(UploadedImage, j["image_id"]); s.close()
    assert row.original_filename == "passwd.jpg" and ".." not in row.stored_filename and (tmp_path / "storage/uploads" / row.stored_filename).is_file()

def test_detection_predict_counts_storage_and_history(api):
    d = analyse(api); assert d["counts"] == dict(crack=0, loose_rock=1, rockfall=2) and d["avg_confidence"] == pytest.approx(0.5) and d["n_detections"] == 3 and d["model_name"].startswith("STUB") and "Experimental" in d["notice"]
    h = api.get("/api/detection/history").json(); assert h["count"] == 1 and h["items"][0]["detection_id"] == d["detection_id"] and api.get("/api/detection/history", params={"zone_id": "Z01"}).json()["count"] == 0
    r = api.get(d["annotated_url"]); assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content[:3] == b"\xff\xd8\xff"

def test_detection_conf_threshold_and_validation(api):
    img = upload(api).json()["image_id"]; d = api.post("/api/detection/predict", json={"image_id": img, "conf": 0.55}).json(); assert d["n_detections"] == 1 and d["counts"]["rockfall"] == 1
    assert api.post("/api/detection/predict", json={"image_id": img, "conf": 0.99}).status_code == 422 and api.post("/api/detection/predict", json={"image_id": 0}).status_code == 422 and api.post("/api/detection/predict", json={"image_id": 999}).status_code == 404

def test_detection_no_detections_gives_zero_confidence(api):
    api.app_.dependency_overrides[D.get_detector] = lambda: StubDetector(dets=[]); d = analyse(api); assert d["avg_confidence"] == 0.0 and d["counts"] == dict(crack=0, loose_rock=0, rockfall=0)

def test_detection_model_unavailable_returns_503_and_stores_nothing(api):
    api.app_.dependency_overrides[D.get_detector] = lambda: UnavailableDetector(); img = upload(api).json()["image_id"]
    r = api.post("/api/detection/predict", json={"image_id": img}); assert r.status_code == 503 and r.json()["detail"]["status"] == "model_unavailable" and count(DetectionResult) == 0

def test_real_detector_reports_unavailable_without_weights(tmp_path):
    det = D.YoloDetector(weights=str(tmp_path / "missing.pt")); ok, msg = det.available(); assert not ok and "not found" in msg
    with pytest.raises(D.ModelUnavailable): det.detect("x.jpg", 0.25)

# ---------------- risk ----------------
def test_risk_manual_high_creates_alert_then_dedups(api):
    r = api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", "features": EXTREME}); j = r.json()
    assert r.status_code == 200 and j["risk_class"] == "High" and j["input_source"] == "manual" and j["labels_are_synthetic"] and "EXPERIMENTAL" in j["model_status"] and j["alert"]["status"] == "open" and j["alert_deduplicated"] is False
    j2 = api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", "features": EXTREME}).json(); assert j2["alert_deduplicated"] is True and j2["alert"]["occurrences"] == 2 and count(Alert) == 1 and count(RiskPrediction) == 2
    a = api.get(f"/api/alerts/{j['alert']['alert_id']}").json(); assert a["evidence"]["features"]["slope_deg"] == 19.0 and "Not a certified" in a["disclaimer"] and a["evidence"]["input_note"]

def test_risk_low_creates_no_alert(api):
    j = api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", "features": CALM}).json(); assert j["risk_class"] == "Low" and j["alert"] is None and count(Alert) == 0

def test_risk_manual_validation_errors(api):
    p = lambda **kw: api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", **kw})
    bad = {k: v for k, v in EXTREME.items() if k != "rainfall_24h_mm"}; r = p(features=bad); assert r.status_code == 422 and "missing: rainfall_24h_mm" in r.json()["detail"]["problems"]
    assert p(features=EXTREME | {"relative_humidity_pct": 150}).status_code == 422 and p().status_code == 422 and count(RiskPrediction) == 0
    assert api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "pipeline", "features": EXTREME}).status_code == 422 and api.post("/api/risk/predict", json={"zone_id": "Z99", "mode": "manual", "features": EXTREME}).status_code == 404

def test_risk_pipeline_end_to_end(api):
    d = analyse(api); r = api.post("/api/risk/predict", json={"zone_id": "Z05"}); j = r.json(); assert r.status_code == 200, j
    f = j["features_used"]; assert j["input_source"] == "pipeline" and j["detection_id"] == d["detection_id"] and f["rockfall_count"] == 2 and f["loose_rock_count"] == 1 and f["avg_confidence"] == pytest.approx(0.5)
    assert f["rainfall_24h_mm"] == pytest.approx(24 * 0.2) and f["slope_deg"] > 5 and j["weather_feature_time"].startswith("2026-10-30T09:00")
    assert count(WeatherObservation) > 0 and count(RiskPrediction) == 1
    z = api.get("/api/zones/Z05").json(); assert z["risk_class"] == j["risk_class"] and z["latest_detection"]["rockfall"] == 2 and z["latest_weather"]["attribution"]

def test_risk_pipeline_requires_detection_never_assumes_zero(api):
    r = api.post("/api/risk/predict", json={"zone_id": "Z05"}); assert r.status_code == 409 and "never assumed" in r.json()["detail"]["detail"] and count(RiskPrediction) == 0

def test_risk_pipeline_rejects_stale_or_foreign_detection(api):
    d = analyse(api); s = database._Session(); row = s.get(DetectionResult, d["detection_id"]); row.created_at = utcnow() - timedelta(days=3); s.commit(); s.close()
    assert api.post("/api/risk/predict", json={"zone_id": "Z05"}).status_code == 409
    d2 = analyse(api, zone="Z01"); r = api.post("/api/risk/predict", json={"zone_id": "Z05", "detection_id": d2["detection_id"]}); assert r.status_code == 409 and "belongs to zone" in r.json()["detail"]["detail"]

def test_risk_pipeline_weather_failure_returns_503_without_prediction(api):
    analyse(api); api.c = api; svc, _ = make_service(lambda r: httpx.Response(500)); api.c.state_.svc = svc
    r = api.post("/api/risk/predict", json={"zone_id": "Z05"}); assert r.status_code == 503 and r.json()["detail"]["status"] == "unavailable" and count(RiskPrediction) == 0

def test_risk_pipeline_incomplete_weather_rejected(api):
    analyse(api); svc, _ = make_service(ok_json(hourly_payload(start="2026-10-30T00:00", n=24, nulls=set(range(0, 6))))); api.state_.svc = svc
    r = api.post("/api/risk/predict", json={"zone_id": "Z05"}); assert r.status_code == 409 and "weather features incomplete" in r.json()["detail"]["detail"] and count(RiskPrediction) == 0

def test_risk_model_unavailable_returns_503(api, monkeypatch):
    from app.routers import risk as RR
    def boom(): raise R.ModelUnavailable("model file missing")
    monkeypatch.setattr(RR, "_model_dep", boom); r = api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", "features": EXTREME}); assert r.status_code == 503 and r.json()["detail"]["status"] == "model_unavailable" and count(RiskPrediction) == 0

def test_risk_history_and_model_card(api):
    api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", "features": CALM}); api.post("/api/risk/predict", json={"zone_id": "Z01", "mode": "manual", "features": EXTREME})
    h = api.get("/api/risk/history").json(); assert h["count"] == 2 and h["items"][0]["zone_id"] == "Z01" and api.get("/api/risk/history", params={"zone_id": "z05"}).json()["count"] == 1
    m = api.get("/api/risk/model").json(); assert m["labels_are_synthetic"] and not m["validated_on_real_data"] and "NOT real-world" in m["evaluation_WARNING"] and len(m["features"]) == 10 and "permutation_macro_f1_drop" in m["feature_importance"]

# ---------------- alerts ----------------
def _alert(api, zone="Z05", feats=EXTREME): return api.post("/api/risk/predict", json={"zone_id": zone, "mode": "manual", "features": feats}).json()["alert"]

def test_alert_lifecycle_and_lookup_by_code(api):
    a = _alert(api); code = a["alert_code"]; assert code.startswith("ALT-") and api.get(f"/api/alerts/{code}").json()["alert_id"] == a["alert_id"]
    r = api.patch(f"/api/alerts/{a['alert_id']}", json={"status": "acknowledged", "note": "checked by supervisor"}).json(); assert r["status"] == "acknowledged" and r["acknowledged_at"] and r["note"]
    assert api.patch(f"/api/alerts/{a['alert_id']}", json={"status": "acknowledged"}).status_code == 409
    r = api.patch(f"/api/alerts/{a['alert_id']}", json={"status": "resolved"}).json(); assert r["status"] == "resolved" and r["resolved_at"]
    assert api.patch(f"/api/alerts/{a['alert_id']}", json={"status": "acknowledged"}).status_code == 409 and api.patch(f"/api/alerts/{a['alert_id']}", json={"status": "bogus"}).status_code == 422

def test_alert_list_filters_and_not_found(api):
    _alert(api, "Z05"); _alert(api, "Z01")
    assert api.get("/api/alerts").json()["total"] == 2 and api.get("/api/alerts", params={"zone_id": "z01"}).json()["total"] == 1 and api.get("/api/alerts", params={"status": "resolved"}).json()["total"] == 0
    assert api.get("/api/alerts", params={"risk_level": "High"}).json()["total"] == 2 and api.get("/api/alerts", params={"status": "nope"}).status_code == 422
    assert api.get("/api/alerts/99999").status_code == 404 and api.get("/api/alerts/ALT-00000000-0001").status_code == 404

def test_new_alert_after_resolved_not_deduplicated(api):
    a = _alert(api); api.patch(f"/api/alerts/{a['alert_id']}", json={"status": "resolved"}); b = _alert(api); assert b["alert_id"] != a["alert_id"] and count(Alert) == 2

def test_alert_codes_unique(api):
    codes = {_alert(api, z)["alert_code"] for z in ("Z01", "Z02", "Z03")}; assert len(codes) == 3

# ---------------- reports ----------------
@pytest.mark.parametrize("rtype", ["detection", "zone_risk", "weather_summary", "alert_history", "model_evaluation"])
def test_report_generation_and_downloads(api, rtype):
    analyse(api); api.post("/api/risk/predict", json={"zone_id": "Z05"}); api.post("/api/risk/predict", json={"zone_id": "Z01", "mode": "manual", "features": EXTREME})
    r = api.post("/api/reports/generate", json={"report_type": rtype}); j = r.json(); assert r.status_code == 201, r.text[:500]; assert j["report_type"] == rtype and any("EXPERIMENTAL" in n for n in j["content"]["notes"])
    assert api.get(f"/api/reports/{j['report_id']}").json()["report_code"] == j["report_code"]
    c = api.get(f"/api/reports/{j['report_id']}/download", params={"format": "csv"}); assert c.status_code == 200 and "text/csv" in c.headers["content-type"] and j["report_code"] in c.headers["content-disposition"]
    assert api.get(f"/api/reports/{j['report_id']}/download", params={"format": "json"}).json()["report_type"] == rtype and api.get(f"/api/reports/{j['report_id']}/download", params={"format": "md"}).text.startswith("# ")

def test_report_contents_are_real_not_invented(api):
    analyse(api); api.post("/api/risk/predict", json={"zone_id": "Z01", "mode": "manual", "features": EXTREME})
    d = api.post("/api/reports/generate", json={"report_type": "detection"}).json()["content"]; assert d["summary"]["n_results"] == 1 and d["summary"]["total_rockfall"] == 2
    z = api.post("/api/reports/generate", json={"report_type": "zone_risk"}).json()["content"]; assert z["summary"]["High"] == 1 and z["summary"]["not assessed"] == 9
    m = api.post("/api/reports/generate", json={"report_type": "model_evaluation"}).json()["content"]; yolo_all = [r for r in m["rows"] if r["model"] == "YOLOv8s" and r["split"] == "test" and r["scope"] == "ALL"][0]
    assert yolo_all["map50"] == pytest.approx(0.1623, abs=1e-3) and any("NOT real-world" in n for n in m["notes"])
    w = api.post("/api/reports/generate", json={"report_type": "weather_summary"}).json()["content"]; assert w["rows"] == [] and any("No stored weather" in n for n in w["notes"])

def test_report_errors_and_listing(api):
    assert api.post("/api/reports/generate", json={"report_type": "bogus"}).status_code == 422 and api.post("/api/reports/generate", json={"report_type": "detection", "zone_id": "Z99"}).status_code == 404
    assert api.post("/api/reports/generate", json={"report_type": "detection", "start": "2026-10-10T00:00:00Z", "end": "2026-10-01T00:00:00Z"}).status_code == 400
    assert api.get("/api/reports/999").status_code == 404 and api.get("/api/reports/999/download").status_code == 404
    api.post("/api/reports/generate", json={"report_type": "alert_history"}); api.post("/api/reports/generate", json={"report_type": "zone_risk"})
    assert api.get("/api/reports").json()["count"] == 2 and api.get("/api/reports", params={"report_type": "zone_risk"}).json()["count"] == 1
    rid = api.get("/api/reports").json()["items"][0]["report_id"]; assert api.get(f"/api/reports/{rid}/download", params={"format": "xml"}).status_code == 422

# ---------------- dashboard ----------------
def test_dashboard_empty_state(api):
    j = api.get("/api/dashboard/summary").json(); assert j["total_zones"] == 10 and j["risk_distribution"]["Not assessed"] == 10 and j["empty"]["no_assessments"] and j["weather_summary"] is None and j["recent_alerts"] == [] and "EXPERIMENTAL" in j["model_notice"]

def test_dashboard_with_data(api):
    analyse(api); api.post("/api/risk/predict", json={"zone_id": "Z05"}); api.post("/api/risk/predict", json={"zone_id": "Z01", "mode": "manual", "features": EXTREME})
    j = api.get("/api/dashboard/summary").json(); assert j["risk_distribution"]["High"] == 1 and j["risk_distribution"]["Not assessed"] == 8 and j["n_open_alerts"] == api.get("/api/alerts", params={"status": "open"}).json()["total"] >= 1 and len(j["latest_detections"]) == 1
    assert j["weather_summary"]["attribution"] == "Weather data by Open-Meteo.com" and j["risk_trend"] and j["recent_activity"] and not j["empty"]["no_detections"]

# ---------------- weather endpoints still store (FK to seeded zones) ----------------
def test_weather_endpoint_stores_for_zone_and_feeds_dashboard(api):
    api.state_.svc, _ = make_service(ok_json(current_payload())); r = api.get("/api/weather/current", params={"zone_id": "Z05"}).json(); assert r["stored"]
    assert api.get("/api/zones/Z05").json()["latest_weather"]["temperature_c"] == 30.1 and api.get("/api/dashboard/summary").json()["weather_summary"]["zones_with_data"] == 1

# ---------------- database integrity ----------------
def test_db_constraints_reject_bad_rows(api):
    s = database._Session()
    for bad in (Alert(alert_code="X1", zone_id="Z01", risk_level="Extreme", status="open", evidence={}), Alert(alert_code="X2", zone_id="Z01", risk_level="High", status="weird", evidence={}),
                RiskPrediction(zone_id="Z01", input_source="magic", features={}, risk_level=1, risk_class="Moderate", probabilities={}, top_factors=[], out_of_range=[], model_file="m", model_status="s"),
                RiskPrediction(zone_id="Z01", input_source="manual", features={}, risk_level=7, risk_class="Moderate", probabilities={}, top_factors=[], out_of_range=[], model_file="m", model_status="s")):
        s.add(bad)
        with pytest.raises(IntegrityError): s.commit()
        s.rollback()
    s.close()

def test_db_unique_weather_and_alert_code(api):
    from datetime import datetime, timezone
    s = database._Session(); t = datetime(2026, 10, 30, 9, tzinfo=timezone.utc)
    s.add(WeatherObservation(zone_id="Z01", latitude=1, longitude=1, observed_at=t, data_type="current")); s.commit()
    s.add(WeatherObservation(zone_id="Z01", latitude=1, longitude=1, observed_at=t, data_type="current"))
    with pytest.raises(IntegrityError): s.commit()
    s.rollback(); s.close()

@pytest.mark.skipif(TEST_DB.startswith("sqlite"), reason="foreign keys are enforced by PostgreSQL (SQLite needs a pragma)")
def test_postgres_foreign_keys_and_cascade(api):
    _alert(api); s = database._Session()
    s.add(DetectionResult(image_id=999999, zone_id="Z01", model_name="m", conf_threshold=.25, detections=[]))
    with pytest.raises(IntegrityError): s.commit()
    s.rollback(); s.execute(text("delete from monitoring_zones where zone_id='Z05'")); s.commit(); assert s.scalar(select(func.count()).select_from(Alert)) == 0; s.close()

@pytest.mark.skipif(TEST_DB.startswith("sqlite"), reason="PostgreSQL only")
def test_postgres_uses_jsonb_and_timestamptz(api):
    s = database._Session(); r = s.execute(text("select data_type from information_schema.columns where table_name='risk_predictions' and column_name in ('features','created_at') order by column_name")).scalars().all(); s.close()
    assert r == ["timestamp with time zone", "jsonb"]

def test_no_database_endpoints_return_503(api):
    database.configure(""); r = api.get("/api/zones"); assert r.status_code == 503 and r.json()["detail"]["status"] == "database_unavailable"
    assert api.get("/api/health").json()["database_configured"] is False and api.get("/api/terrain/info").status_code == 200

# ---------------- configuration robustness (regression for the Windows setup failure) ----------------
def test_relative_paths_resolve_against_backend_not_cwd(monkeypatch, tmp_path):
    from app.config import Settings, BACKEND_DIR
    monkeypatch.chdir(tmp_path); s = Settings(zones_geojson_path="../terrain/outputs/zones_illustrative.geojson", storage_dir="./storage")
    assert s.zones_geojson_path == str((BACKEND_DIR / "../terrain/outputs/zones_illustrative.geojson").resolve()) and s.storage_dir == str((BACKEND_DIR / "storage").resolve())
def test_zones_load_with_relative_env_path_from_any_cwd(monkeypatch, tmp_path):
    from app.config import get_settings; from app.services import zones as Z
    monkeypatch.setenv("ZONES_GEOJSON_PATH", "../terrain/outputs/zones_illustrative.geojson"); monkeypatch.chdir(tmp_path); get_settings.cache_clear(); Z.clear_cache()
    try: assert len(Z.all_zones()) == 10
    finally: monkeypatch.delenv("ZONES_GEOJSON_PATH"); get_settings.cache_clear(); Z.clear_cache()
def test_explicit_no_database_is_not_reconfigured_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:CHANGE_ME@localhost:1/x"); from app.config import get_settings; get_settings.cache_clear()
    database.configure(""); gen = database.get_db(); assert next(gen) is None; get_settings.cache_clear()

# ---------------- regression: low detection threshold must not leak into risk features ----------------
LOWCONF = [dict(class_id=2, class_name="rockfall", confidence=c, bbox_xyxy=[1, 1, 50, 50]) for c in (0.8, 0.6, 0.12, 0.09, 0.07)] + [dict(class_id=1, class_name="loose_rock", confidence=0.06, bbox_xyxy=[1, 1, 20, 20])]
def test_risk_pipeline_ignores_detections_below_feature_threshold(api):
    api.app_.dependency_overrides[D.get_detector] = lambda: StubDetector(dets=LOWCONF); img = upload(api).json()["image_id"]
    d = api.post("/api/detection/predict", json={"image_id": img, "conf": 0.05}).json()
    assert d["counts"]["rockfall"] == 5 and d["counts_at_feature_threshold"] == dict(crack=0, loose_rock=0, rockfall=2) and "Risk analysis only uses" in d["feature_note"]
    j = api.post("/api/risk/predict", json={"zone_id": "Z05"}).json(); assert j["features_used"]["rockfall_count"] == 2 and j["features_used"]["loose_rock_count"] == 0 and j["features_used"]["avg_confidence"] == pytest.approx(0.7)
    assert api.post("/api/detection/predict", json={"image_id": img}).json()["feature_note"] is None
