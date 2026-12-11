"""Stage 8: complete workflows across every module + database/cross-module consistency validation."""
import json, pytest
from datetime import timedelta
from pathlib import Path
from sqlalchemy import select, func, text
from conftest import *
from test_backend_api import EXTREME, CALM, LOWCONF, upload, analyse, count
from app import database
from app.config import get_settings
from app.models import *
from app.services import dbcheck, detector as D, maintenance
from app.utils.timeutil import utcnow

def checks(): 
    s = database._Session()
    try: return {r["name"]: r for r in dbcheck.run_checks(s, get_settings())}
    finally: s.close()
def fails(res): return {k: v["detail"] for k, v in res.items() if v["status"] == "fail"}

def full_workflow(api, zone="Z05"):
    """upload -> detect -> weather -> risk (pipeline) -> what-if -> alert lifecycle -> reports; returns the key ids."""
    api.app_.dependency_overrides[D.get_detector] = lambda: StubDetector(dets=LOWCONF)
    img = upload(api, zone).json(); det = api.post("/api/detection/predict", json={"image_id": img["image_id"], "conf": 0.05}).json()
    wx = api.get("/api/weather/current", params={"zone_id": zone}); risk = api.post("/api/risk/predict", json={"zone_id": zone, "detection_id": det["detection_id"]})
    return img, det, wx, risk

def test_workflow_every_module_connected_and_consistent(api):
    api.state_.svc, _ = make_service(ok_json(hourly_payload(start="2026-10-28T00:00", n=72, precip=0.2)))
    img, det, wx, risk = full_workflow(api); assert wx.status_code == 503 or wx.status_code == 200   # current endpoint uses the hourly mock (no 'current' block) -> clean 503, not a crash
    r = risk.json(); assert risk.status_code == 200, r
    # same zone, same detection, same hour everywhere
    assert r["zone_id"] == det["zone_id"] == img["zone_id"] == "Z05" and r["detection_id"] == det["detection_id"] and r["input_source"] == "pipeline"
    assert r["features_used"]["rockfall_count"] == det["counts_at_feature_threshold"]["rockfall"] == 2 and det["counts"]["rockfall"] == 5     # 0.05 view vs 0.25 features
    z = api.get("/api/zones/Z05").json(); assert z["terrain"]["slope_mean_deg"] == pytest.approx(r["features_used"]["slope_deg"]) and z["terrain"]["elevation_mean_m"] == pytest.approx(r["features_used"]["elevation_m"])
    assert z["latest_risk"]["prediction_id"] == r["prediction_id"] and z["latest_detection"]["detection_id"] == det["detection_id"] and z["latest_weather"]["attribution"]
    m = api.post("/api/risk/predict", json={"zone_id": "Z01", "mode": "manual", "features": EXTREME}).json(); assert m["risk_class"] == "High" and m["alert"]
    d = api.get("/api/dashboard/summary").json(); assert sum(d["risk_distribution"].values()) == 10 and d["risk_distribution"]["High"] >= 1 and d["latest_detections"][0]["id"] == det["detection_id"]
    rep = api.post("/api/reports/generate", json={"report_type": "zone_risk"}).json()["content"]; assert rep["summary"]["High"] == d["risk_distribution"]["High"] and rep["summary"]["not assessed"] == d["risk_distribution"]["Not assessed"]
    al = api.get("/api/alerts").json(); assert al["total"] == d["n_open_alerts"] + sum(1 for a in al["items"] if a["status"] != "open")
    aid = m["alert"]["alert_id"]; api.patch(f"/api/alerts/{aid}", json={"status": "acknowledged"}); api.patch(f"/api/alerts/{aid}", json={"status": "resolved", "note": "done"})
    assert api.get("/api/dashboard/summary").json()["n_open_alerts"] == d["n_open_alerts"] - 1
    res = checks(); assert not fails(res), fails(res); assert res["pipeline_weather_matches_zone_and_hour"]["status"] == "pass"

def test_consistency_endpoint(api):
    full_workflow(api); j = api.get("/api/system/consistency").json(); assert j["overall"] in ("pass", "warn") and j["failed"] == 0 and j["passed"] >= 10
    assert {c["name"] for c in j["checks"]} >= {"tables_exist", "foreign_keys_no_orphans", "detections_consistent", "risk_predictions_consistent", "alerts_consistent", "uploaded_images_files"}

def test_empty_database_is_consistent(api):
    res = checks(); assert not fails(res), fails(res); assert res["zone_count"]["status"] == "pass" and res["terrain_valid"]["status"] == "pass"

# ---- the validator must actually catch problems (it is only useful if it can fail) ----
def _mutate(fn):
    s = database._Session(); fn(s); s.commit(); s.close()

def test_validator_detects_missing_image_file(api, tmp_path):
    j = upload(api).json(); (tmp_path / "storage/uploads").joinpath(*[p.name for p in (tmp_path / "storage/uploads").glob("*")][:1]).unlink(); assert "file missing" in checks()["uploaded_images_files"]["detail"]
def test_validator_detects_stray_file(api, tmp_path):
    upload(api); (tmp_path / "storage/uploads/stray.jpg").write_bytes(b"x"); assert checks()["storage_orphan_files"]["status"] == "warn"
def test_validator_detects_detection_count_mismatch(api):
    d = analyse(api); _mutate(lambda s: setattr(s.get(DetectionResult, d["detection_id"]), "rockfall_count", 99)); assert "stored counts differ" in checks()["detections_consistent"]["detail"]
def test_validator_detects_boxes_outside_image(api):
    d = analyse(api)
    def tamper(s): r = s.get(DetectionResult, d["detection_id"]); r.detections = [dict(r.detections[0], bbox_xyxy=[10, 10, 5000, 100])] + r.detections[1:]
    _mutate(tamper); assert "box outside image bounds" in checks()["detections_consistent"]["detail"]
def test_stub_boxes_scale_to_small_images(api):
    img = upload(api, data=jpeg_bytes(96, 72)).json()["image_id"]; d = api.post("/api/detection/predict", json={"image_id": img}).json()
    assert all(b["bbox_xyxy"][2] <= 96.01 and b["bbox_xyxy"][3] <= 72.01 for b in d["detections"]) and not fails(checks())
def test_validator_detects_bad_probabilities_and_class(api):
    p = api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", "features": EXTREME}).json()["prediction_id"]
    _mutate(lambda s: setattr(s.get(RiskPrediction, p), "probabilities", {"Low": 0.5, "Moderate": 0.4, "High": 0.4})); r = checks()["risk_predictions_consistent"]; assert r["status"] == "fail" and "probabilities sum" in r["detail"]
def test_validator_detects_features_not_matching_stored_detection(api):
    analyse(api); pid = api.post("/api/risk/predict", json={"zone_id": "Z05"}).json()["prediction_id"]; assert not fails(checks())
    def tamper(s): r = s.get(RiskPrediction, pid); r.features = {**r.features, "rockfall_count": 40}
    _mutate(tamper); r = checks()["risk_predictions_consistent"]; assert r["status"] == "fail" and "differ from the stored detection" in r["detail"]
def test_validator_detects_terrain_feature_mismatch(api):
    analyse(api); pid = api.post("/api/risk/predict", json={"zone_id": "Z05"}).json()["prediction_id"]
    def tamper(s): r = s.get(RiskPrediction, pid); r.features = {**r.features, "slope_deg": 3.0}
    _mutate(tamper); assert "terrain features differ" in checks()["risk_predictions_consistent"]["detail"]
def test_validator_detects_out_of_range_feature(api):
    p = api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", "features": EXTREME}).json()["prediction_id"]
    def tamper(s): r = s.get(RiskPrediction, p); r.features = {**r.features, "relative_humidity_pct": 250}
    _mutate(tamper); assert "invalid feature values" in checks()["risk_predictions_consistent"]["detail"]
def test_validator_detects_alert_status_timestamp_mismatch(api):
    a = api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", "features": EXTREME}).json()["alert"]["alert_id"]
    _mutate(lambda s: setattr(s.get(Alert, a), "status", "resolved")); r = checks()["alerts_consistent"]; assert r["status"] == "fail" and "inconsistent with status" in r["detail"]
def test_validator_detects_alert_prediction_mismatch(api):
    p = api.post("/api/risk/predict", json={"zone_id": "Z05", "mode": "manual", "features": EXTREME}).json(); _mutate(lambda s: setattr(s.get(Alert, p["alert"]["alert_id"]), "risk_level", "Moderate")); assert "differs from its linked prediction" in checks()["alerts_consistent"]["detail"]
def test_validator_detects_missing_terrain_and_bad_zone(api):
    _mutate(lambda s: s.query(TerrainObservation).filter_by(zone_id="Z03").delete()); assert "no terrain row" in checks()["terrain_valid"]["detail"]
def test_validator_flags_wrong_zone_count(api):
    _mutate(lambda s: (s.query(TerrainObservation).filter_by(zone_id="Z10").delete(), s.query(MonitoringZone).filter_by(zone_id="Z10").delete())); assert checks()["zone_count"]["status"] == "warn"
def test_validator_detects_report_without_banner(api):
    r = api.post("/api/reports/generate", json={"report_type": "alert_history"}).json()
    def tamper(s): x = s.get(Report, r["report_id"]); x.content = {**x.content, "notes": ["no banner"]}
    _mutate(tamper); assert checks()["reports_valid"]["status"] == "fail"
@pytest.mark.skipif(not TEST_DB.startswith("sqlite"), reason="SQLite does not enforce foreign keys, so an orphan can be created; PostgreSQL refuses it (tested separately)")
def test_validator_detects_orphans_on_sqlite(api):
    _mutate(lambda s: s.execute(text("insert into detection_results (image_id, zone_id, model_name, conf_threshold, crack_count, loose_rock_count, rockfall_count, avg_confidence, detections, created_at) values (999, 'Z01', 'm', .25, 0, 0, 0, 0, '[]', '2026-10-31 00:00:00')"))); assert "reference a missing" in checks()["foreign_keys_no_orphans"]["detail"]

# ---- demo reset ----
def test_reset_keeps_zones_and_terrain_and_removes_files(api, tmp_path):
    full_workflow(api); api.post("/api/risk/predict", json={"zone_id": "Z01", "mode": "manual", "features": EXTREME}); api.post("/api/reports/generate", json={"report_type": "zone_risk"})
    s = database._Session(); before = maintenance.counts(s); assert before["alerts"] and before["detection_results"] and before["reports"] and list((tmp_path / "storage/uploads").glob("*"))
    r = maintenance.reset_demo_data(s, get_settings()); s.close(); a = r["after"]
    assert all(a[t] == 0 for t in maintenance.ORDER) and a["monitoring_zones"] == 10 and a["terrain_observations"] == 10 and r["files_removed"] >= 1 and not list((tmp_path / "storage/uploads").glob("*"))
    assert not fails(checks()) and api.get("/api/dashboard/summary").json()["empty"]["no_assessments"] is True
def test_reset_can_keep_reports_and_files(api, tmp_path):
    upload(api); api.post("/api/reports/generate", json={"report_type": "zone_risk"}); s = database._Session(); r = maintenance.reset_demo_data(s, get_settings(), delete_files=False, keep_reports=True); s.close()
    assert r["after"]["reports"] == 1 and r["after"]["uploaded_images"] == 0 and r["files_removed"] == 0 and len(list((tmp_path / "storage/uploads").glob("*"))) == 1

# ---- failure injection across module boundaries ----
def test_failures_never_leave_partial_or_fake_data(api):
    api.app_.dependency_overrides[D.get_detector] = lambda: UnavailableDetector(); img = upload(api).json()["image_id"]
    assert api.post("/api/detection/predict", json={"image_id": img}).status_code == 503 and count(DetectionResult) == 0
    assert api.post("/api/risk/predict", json={"zone_id": "Z05"}).status_code == 409 and count(RiskPrediction) == 0 and count(Alert) == 0     # no detection -> no assumed zero
    api.app_.dependency_overrides[D.get_detector] = lambda: StubDetector(); api.post("/api/detection/predict", json={"image_id": img})
    svc, _ = make_service(lambda r: httpx.Response(500)); api.state_.svc = svc
    assert api.post("/api/risk/predict", json={"zone_id": "Z05"}).status_code == 503 and count(RiskPrediction) == 0 and count(Alert) == 0
    assert not fails(checks())

def test_concurrent_style_repeated_calls_stay_consistent(api):
    analyse(api)
    for _ in range(3): api.post("/api/risk/predict", json={"zone_id": "Z05"}); api.post("/api/risk/predict", json={"zone_id": "Z02", "mode": "manual", "features": EXTREME})
    assert count(Alert) <= 2 and not fails(checks())      # alerts deduplicated, data still consistent
