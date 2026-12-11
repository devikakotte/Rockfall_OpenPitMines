import json, sys, copy
from pathlib import Path
import numpy as np, pandas as pd, pytest
ML = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ML / "training"), str(ML / "inference")]
import risk_rules as R
from predict_risk import RiskModel, ModelUnavailable, FeatureValidationError
from feature_builder import build_features, IncompleteInputs
DATA = ML / "data/synthetic/synthetic_risk_dataset_EXPERIMENTAL.csv"
BASE = dict(crack_count=0, loose_rock_count=1, rockfall_count=1, avg_confidence=0.5, elevation_m=150.0, slope_deg=10.0, rainfall_24h_mm=5.0, temperature_c=30.0, relative_humidity_pct=60.0, wind_speed_kmh=8.0)
CALM = dict(BASE, crack_count=0, loose_rock_count=0, rockfall_count=0, avg_confidence=0.0, slope_deg=1.5, rainfall_24h_mm=0.0, relative_humidity_pct=40.0, wind_speed_kmh=3.0)
EXTREME = dict(BASE, crack_count=3, loose_rock_count=5, rockfall_count=6, avg_confidence=0.8, slope_deg=19.0, rainfall_24h_mm=80.0, relative_humidity_pct=95.0, wind_speed_kmh=30.0)
@pytest.fixture(scope="module")
def rm(): return RiskModel()
def df1(**kw): return pd.DataFrame([BASE | kw])

# ---- rule definition ----
def test_rule_ignores_elevation_and_temperature():
    a = R.score(df1(elevation_m=20, temperature_c=10)); b = R.score(df1(elevation_m=900, temperature_c=45)); assert a == pytest.approx(b)
@pytest.mark.parametrize("f,lo,hi", [("slope_deg", 2, 18), ("rainfall_24h_mm", 0, 60), ("rockfall_count", 1, 6), ("crack_count", 0, 3)])
def test_rule_monotone_in_driver(f, lo, hi): assert R.score(df1(**{f: lo})) <= R.score(df1(**{f: hi}))
def test_rule_no_detections_zero_detection_component(): assert R.components(df1(crack_count=0, loose_rock_count=0, rockfall_count=0, avg_confidence=0.0)).s_detection.iloc[0] == 0
def test_rule_thresholds_and_labels():
    t = R.load_rules()["rule"]["thresholds"]; s = np.array([0.0, t["moderate"] - 1e-6, t["moderate"], t["high"] - 1e-6, t["high"], 1.0]); assert R.label(s).tolist() == [0, 0, 1, 1, 2, 2]
def test_rule_bounds(): assert 0 <= R.score(pd.DataFrame([CALM]))[0] < R.load_rules()["rule"]["thresholds"]["moderate"] and R.score(pd.DataFrame([EXTREME]))[0] > R.load_rules()["rule"]["thresholds"]["high"]

# ---- dataset ----
@pytest.fixture(scope="module")
def d(): return pd.read_csv(DATA)
def test_dataset_flagged_synthetic_and_complete(d):
    F = R.load_rules()["features"]; assert d.is_synthetic.all() and d[F].notna().all().all() and set(d.risk_class) == {"Low", "Moderate", "High"} and d.obs_id.is_unique
def test_dataset_no_terrain_block_leak(d):
    s = {k: set(g.terrain_block_id) for k, g in d.groupby("split")}; assert not (s["train"] & s["val"]) and not (s["train"] & s["test"]) and not (s["val"] & s["test"])
def test_dataset_noise_fraction_documented(d): assert 0.06 < d.label_was_noised.mean() < 0.10 and ((d.label - d.label_clean).abs() <= 1).all()
def test_dataset_counts_integer_nonneg_and_confidence_rule(d):
    c = d[["crack_count", "loose_rock_count", "rockfall_count"]]; assert (c >= 0).all().all() and (d.avg_confidence[c.sum(axis=1) == 0] == 0).all() and (d.avg_confidence[c.sum(axis=1) > 0] >= 0.25).all()
def test_dataset_labels_match_rule_before_noise(d): assert (R.label(R.score(d)) == d.label_clean).all()

# ---- feature builder ----
DET = {"counts": {}, "detections": [dict(class_name="rockfall", confidence=0.6), dict(class_name="rockfall", confidence=0.4), dict(class_name="loose_rock", confidence=0.5)]}
TER = dict(elevation_mean_m=84.2, slope_mean_deg=10.9); WX = dict(complete=True, rainfall_mm=12.0, temperature_c=30.3, relative_humidity_pct=61.0, wind_speed_kmh=5.7, notes=[])
def test_builder_counts_and_mean_confidence():
    f = build_features(DET, TER, WX); assert (f["crack_count"], f["loose_rock_count"], f["rockfall_count"]) == (0, 1, 2) and f["avg_confidence"] == pytest.approx(0.5) and f["slope_deg"] == 10.9 and f["rainfall_24h_mm"] == 12.0
def test_builder_no_detections_confidence_zero():
    assert build_features({"counts": {}, "detections": []}, TER, WX)["avg_confidence"] == 0.0
def test_builder_ignores_other_classes():
    assert build_features({"counts": {}, "detections": [dict(class_name="car", confidence=0.9)]}, TER, WX)["rockfall_count"] == 0
def test_builder_refuses_incomplete_weather_or_terrain():
    with pytest.raises(IncompleteInputs): build_features(DET, TER, dict(WX, complete=False, notes=["rainfall window coverage"]))
    with pytest.raises(IncompleteInputs): build_features(DET, dict(elevation_mean_m=None, slope_mean_deg=3.0), WX)
    with pytest.raises(IncompleteInputs): build_features(None, TER, WX)
def test_builder_output_accepted_by_model(rm): assert rm.predict(build_features(DET, TER, WX))["risk_class"] in ("Low", "Moderate", "High")

# ---- inference ----
def test_predict_shape_probabilities_and_flags(rm):
    r = rm.predict(BASE); assert sum(r["probabilities"].values()) == pytest.approx(1, abs=1e-3) and r["risk_class"] == max(r["probabilities"], key=r["probabilities"].get)
    assert r["labels_are_synthetic"] is True and "EXPERIMENTAL" in r["model_status"] and set(r["features_used"]) == set(rm.features)
def test_predict_extremes(rm): assert rm.predict(CALM)["risk_class"] == "Low" and rm.predict(EXTREME)["risk_class"] == "High"
def test_predict_deterministic(rm): assert rm.predict(BASE) == rm.predict(dict(BASE))
def test_missing_feature_rejected(rm):
    for k in BASE:
        x = dict(BASE); del x[k]
        with pytest.raises(FeatureValidationError, match=k): rm.predict(x)
def test_none_and_nan_rejected(rm):
    with pytest.raises(FeatureValidationError): rm.predict(BASE | {"rainfall_24h_mm": None})
    with pytest.raises(FeatureValidationError): rm.predict(BASE | {"temperature_c": float("nan")})
@pytest.mark.parametrize("k,v", [("relative_humidity_pct", 120), ("slope_deg", -1), ("slope_deg", 95), ("crack_count", -1), ("avg_confidence", 1.5), ("wind_speed_kmh", float("inf")), ("rainfall_24h_mm", -3)])
def test_out_of_range_rejected(rm, k, v):
    with pytest.raises(FeatureValidationError): rm.predict(BASE | {k: v})
def test_non_integer_count_and_strings_rejected(rm):
    with pytest.raises(FeatureValidationError): rm.predict(BASE | {"crack_count": 1.5})
    with pytest.raises(FeatureValidationError): rm.predict(BASE | {"slope_deg": "steep"})
def test_unexpected_feature_rejected(rm):
    with pytest.raises(FeatureValidationError): rm.predict(BASE | {"aspect_deg": 90})
def test_confidence_consistency_rules(rm):
    with pytest.raises(FeatureValidationError): rm.predict(CALM | {"avg_confidence": 0.5})
    with pytest.raises(FeatureValidationError): rm.predict(BASE | {"avg_confidence": 0.0})
def test_ood_flagged_not_hidden(rm):
    r = rm.predict(BASE | {"rainfall_24h_mm": 600.0}); assert any(o["feature"] == "rainfall_24h_mm" for o in r["out_of_training_range"])
def test_model_unavailable_errors(tmp_path):
    with pytest.raises(ModelUnavailable): RiskModel(model_path=tmp_path / "nope.json")
    with pytest.raises(ModelUnavailable): RiskModel(config_path=tmp_path / "nope.json")
def test_save_load_roundtrip(rm, tmp_path):
    p = tmp_path / "m.json"; rm.model.save_model(str(p)); rm2 = RiskModel(model_path=p); assert rm2.predict(BASE)["probabilities"] == rm.predict(BASE)["probabilities"]
def test_feature_config_consistent_with_rules(rm): assert rm.features == R.load_rules()["features"] and rm.cfg["labels_are_synthetic"] is True and rm.cfg["validated_on_real_data"] is False
def test_weather_feature_names_match_stage4(rm):
    sys.path.insert(0, str(ML.parents[1] / "backend")); from app.services.weather import compute_weather_features
    from datetime import datetime, timezone
    obs = [dict(observed_at=datetime(2026, 10, 30, h, tzinfo=timezone.utc), temperature_c=30.0, relative_humidity_pct=60.0, wind_speed_kmh=5.0, precipitation_mm=0.5) for h in range(24)]
    wx = compute_weather_features(obs, datetime(2026, 10, 30, 23, tzinfo=timezone.utc)); assert wx["complete"] and wx["rainfall_mm"] == pytest.approx(12.0)
    assert rm.predict(build_features(DET, TER, wx))["risk_class"]

# ---- feature definition: confidence threshold (regression: a user viewed detections at conf 0.05) ----
def test_builder_ignores_low_confidence_detections():
    dets = {"counts": {}, "detections": [dict(class_name="rockfall", confidence=0.9), dict(class_name="rockfall", confidence=0.10), dict(class_name="loose_rock", confidence=0.05), dict(class_name="rockfall", confidence=0.25)]}
    f = build_features(dets, TER, WX); assert f["rockfall_count"] == 2 and f["loose_rock_count"] == 0 and f["avg_confidence"] == pytest.approx((0.9 + 0.25) / 2)
    assert build_features(dets, TER, WX, min_confidence=0.0)["rockfall_count"] == 3
def test_builder_all_low_confidence_gives_zero_features():
    f = build_features({"counts": {}, "detections": [dict(class_name="rockfall", confidence=0.1)]}, TER, WX); assert f["rockfall_count"] == 0 and f["avg_confidence"] == 0.0
def test_config_declares_feature_threshold(rm): assert rm.cfg["detection_confidence_threshold"] == 0.25

# ---- Stage 8: model artefact + training/inference parity validation ----
import hashlib
REPORTS = ML.parents[1] / "reports"
def test_dataset_file_matches_hash_recorded_at_training(rm):
    assert hashlib.sha256(DATA.read_bytes()).hexdigest() == rm.cfg["training"]["dataset_sha256"]
def test_saved_model_reproduces_reported_test_metrics(rm, d):
    te = d[d.split == "test"]; X = te[rm.features].to_numpy(float); pred = rm.model.predict_proba(X).argmax(1); acc = float((pred == te.label.to_numpy()).mean())
    reported = json.load(open(REPORTS / "xgboost/xgboost_evaluation.json"))["metrics"]["test"]; assert acc == pytest.approx(reported["accuracy"], abs=1e-4) and len(te) == reported["n"]
def test_single_row_inference_equals_batch_scoring(rm, d):
    te = d[d.split == "test"].sample(150, random_state=1); batch = rm.model.predict_proba(te[rm.features].to_numpy(float))
    for (_, row), b in zip(te.iterrows(), batch):
        r = rm.predict({k: (int(row[k]) if k in rm.cfg["integer_features"] else float(row[k])) for k in rm.features})
        assert [r["probabilities"][c] for c in ("Low", "Moderate", "High")] == pytest.approx(list(b), abs=1e-4) and r["risk_level"] == int(b.argmax())
def test_every_training_row_passes_inference_validation(rm, d):
    for _, row in d.sample(400, random_state=2).iterrows(): rm.validate({k: (int(row[k]) if k in rm.cfg["integer_features"] else float(row[k])) for k in rm.features})
def test_builder_path_equals_manual_path(rm):
    dets = {"counts": {}, "detections": [dict(class_name="rockfall", confidence=0.6), dict(class_name="rockfall", confidence=0.4), dict(class_name="loose_rock", confidence=0.5), dict(class_name="rockfall", confidence=0.1)]}
    f = build_features(dets, dict(elevation_mean_m=84.245, slope_mean_deg=10.929), dict(complete=True, rainfall_mm=0.4, temperature_c=29.2, relative_humidity_pct=75, wind_speed_kmh=1.5, notes=[]))
    manual = dict(crack_count=0, loose_rock_count=1, rockfall_count=2, avg_confidence=0.5, elevation_m=84.245, slope_deg=10.929, rainfall_24h_mm=0.4, temperature_c=29.2, relative_humidity_pct=75, wind_speed_kmh=1.5)
    assert f == manual and rm.predict(f)["probabilities"] == rm.predict(manual)["probabilities"]
def test_zone_terrain_features_equal_stage3_outputs():
    import csv; rows = list(csv.DictReader(open(ML.parents[1] / "terrain/outputs/zone_terrain_features.csv"))); gj = json.load(open(ML.parents[1] / "terrain/outputs/zones_illustrative.geojson"))
    assert len(rows) == 10 and {r["zone_id"] for r in rows} == {f["properties"]["zone_id"] for f in gj["features"]}
    for f in gj["features"]:
        r = next(x for x in rows if x["zone_id"] == f["properties"]["zone_id"]); assert float(r["slope_mean_deg"]) == pytest.approx(f["properties"]["slope_mean_deg"], abs=1e-6) and float(r["elevation_mean_m"]) == pytest.approx(f["properties"]["elevation_mean_m"], abs=1e-6)
def test_yolo_metrics_artifact_matches_user_supplied_training_log():
    m = json.load(open(REPORTS / "yolo/yolo_eval_metrics.json")); assert m["test"]["mAP50"] == pytest.approx(0.1622929998360533) and set(m["test"]["per_class"]) == {"crack", "loose_rock", "rockfall"} and m["test"]["per_class"]["crack"]["P"] == 0.0
