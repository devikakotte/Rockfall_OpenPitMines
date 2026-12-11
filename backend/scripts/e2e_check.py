r"""LIVE end-to-end check of the whole system on your PC (backend must be running; frontend optional).
    cd backend
    python scripts\e2e_check.py --image C:\path\to\rock_photo.jpg --zone Z05
Uses the REAL YOLO model, REAL Open-Meteo weather and your PostgreSQL. Creates test records, then resolves the alerts it raised
(use --keep-alerts to leave them open). Writes reports/e2e_check.json. Exit code 0 only if every step passes."""
import argparse, io, json, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx

ap = argparse.ArgumentParser(); ap.add_argument("--base", default="http://127.0.0.1:8000"); ap.add_argument("--frontend", default="http://127.0.0.1:5173"); ap.add_argument("--zone", default="Z05")
ap.add_argument("--image"); ap.add_argument("--keep-alerts", action="store_true"); a = ap.parse_args()
c = httpx.Client(base_url=a.base, timeout=180); steps = []; ctx = {"alerts": []}
EXTREME = dict(crack_count=3, loose_rock_count=5, rockfall_count=6, avg_confidence=0.8, elevation_m=84.0, slope_deg=19.0, rainfall_24h_mm=80.0, temperature_c=30.0, relative_humidity_pct=95.0, wind_speed_kmh=30.0)

def step(name):
    def deco(fn):
        t = time.time()
        try: detail = fn(); status = "PASS"
        except SkipStep as e: detail, status = str(e), "SKIP"
        except Exception as e: detail, status = f"{type(e).__name__}: {e}", "FAIL"
        steps.append(dict(step=name, status=status, detail=detail, seconds=round(time.time() - t, 2))); print(f"[{status:4}] {name:<48} {detail}"); return fn
    return deco
class SkipStep(Exception): pass
def ok(r, *codes):
    if r.status_code not in (codes or (200, 201)): raise AssertionError(f"HTTP {r.status_code}: {r.text[:300]}")
    return r.json()

@step("1  backend health + components")
def _():
    h = ok(c.get("/api/health")); comp = h["components"]; assert comp["database"]["configured"], "database not configured"; assert comp["yolo_model"]["weights_present"], "best.pt missing"; assert comp["yolo_model"]["ultralytics_installed"], "ultralytics not installed"; assert comp["risk_model"]["model_present"]
    return f"v{h['version']}, DB + YOLO + risk model + terrain present"
@step("2  zones (10, illustrative, polygons)")
def _():
    z = ok(c.get("/api/zones")); assert z["count"] == 10, f"{z['count']} zones"; assert all(x["is_illustrative"] and x["geometry"]["type"] == "Polygon" for x in z["items"]); ctx["zone"] = next(x for x in z["items"] if x["zone_id"] == a.zone.upper()); return f"zone {a.zone} elevation {ctx['zone']['elevation_mean_m']:.1f} m, slope {ctx['zone']['slope_mean_deg']:.1f} deg"
@step("3  terrain (DEM info + slope at zone)")
def _():
    i = ok(c.get("/api/terrain/info")); s = ok(c.get(f"/api/terrain/slope", params={"zone_id": a.zone})); assert i["validation"]["crs"] == "EPSG:4326"; return f"CRS {i['validation']['crs']}, point slope {s['slope_deg']} deg, elevation {s['elevation_m']} m"
@step("4  live weather (Open-Meteo) for the zone")
def _():
    w = ok(c.get("/api/weather/current", params={"zone_id": a.zone})); o = w["observations"][0]; assert w["attribution"] and w["stored"], "not stored"; ctx["wx"] = o; return f"{o['temperature_c']} C, {o['relative_humidity_pct']}% RH, {o['wind_speed_kmh']} km/h, {o['precipitation_mm']} mm at {o['observed_at']}"
@step("5  image upload")
def _():
    if a.image: data, name = Path(a.image).read_bytes(), Path(a.image).name; note = ""
    else:
        from PIL import Image; im = Image.new("RGB", (320, 240)); px = im.load()
        for x in range(320):
            for y in range(240): px[x, y] = (x % 256, y % 256, 128)
        b = io.BytesIO(); im.save(b, "JPEG"); data, name, note = b.getvalue(), "synthetic.jpg", " (synthetic gradient: pass --image for a meaningful test)"
    r = ok(c.post("/api/detection/upload", files={"file": (name, data, "image/jpeg")}, data={"zone_id": a.zone})); ctx["image"] = r; return f"image #{r['image_id']} {r['width']}x{r['height']}{note}"
@step("6  YOLO detection (real model, default threshold)")
def _():
    d = ok(c.post("/api/detection/predict", json={"image_id": ctx["image"]["image_id"]})); ctx["det"] = d; assert d["conf_threshold"] == 0.25; assert all(b["confidence"] >= 0.25 for b in d["detections"])
    assert sum(d["counts"].values()) == d["n_detections"]; r = c.get(d["annotated_url"]); assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    return f"detection #{d['detection_id']}: {d['counts']} in {d['inference_ms']} ms"
@step("7  risk assessment (pipeline: detection + DEM + live weather)")
def _():
    r = ok(c.post("/api/risk/predict", json={"zone_id": a.zone, "mode": "pipeline", "detection_id": ctx["det"]["detection_id"]})); f = r["features_used"]; d = ctx["det"]; ctx["risk"] = r
    assert (f["crack_count"], f["loose_rock_count"], f["rockfall_count"]) == (d["counts"]["crack"], d["counts"]["loose_rock"], d["counts"]["rockfall"]), "detection features differ from detection result"
    assert abs(f["elevation_m"] - ctx["zone"]["elevation_mean_m"]) < 0.01 and abs(f["slope_deg"] - ctx["zone"]["slope_mean_deg"]) < 0.01, "terrain features differ from zone terrain"
    wt = datetime.fromisoformat(r["weather_feature_time"]); assert abs((datetime.now(timezone.utc) - wt).total_seconds()) < 4 * 3600, "weather hour is not recent"; assert "EXPERIMENTAL" in r["model_status"] and r["labels_are_synthetic"]
    if r["alert"]: ctx["alerts"].append(r["alert"]["alert_id"])
    warn = f"; OUT OF TRAINING RANGE: {[o['feature'] for o in r['out_of_training_range']]}" if r["out_of_training_range"] else ""
    return f"{r['risk_class']} (P={r['probabilities']}) alert={r['alert']['alert_code'] if r['alert'] else 'none'}{warn}"
@step("8  what-if risk -> High -> alert (manual input)")
def _():
    r = ok(c.post("/api/risk/predict", json={"zone_id": a.zone, "mode": "manual", "features": EXTREME})); assert r["risk_class"] == "High" and r["alert"] and r["input_source"] == "manual"; ctx["alerts"].append(r["alert"]["alert_id"]); return f"High, alert {r['alert']['alert_code']} (deduplicated={r['alert_deduplicated']})"
@step("9  alert detail + evidence + lifecycle")
def _():
    aid = ctx["alerts"][-1]; al = ok(c.get(f"/api/alerts/{aid}")); assert al["evidence"]["features"] and "Not a certified" in al["disclaimer"]
    if a.keep_alerts: return f"alert {al['alert_code']} left open (--keep-alerts)"
    for sid in sorted(set(ctx["alerts"])):
        x = ok(c.patch(f"/api/alerts/{sid}", json={"status": "acknowledged", "note": "e2e_check"})); assert x["status"] == "acknowledged"; x = ok(c.patch(f"/api/alerts/{sid}", json={"status": "resolved", "note": "e2e_check test alert"})); assert x["status"] == "resolved"
    return f"{len(set(ctx['alerts']))} test alert(s) acknowledged and resolved"
@step("10 dashboard reflects the data")
def _():
    d = ok(c.get("/api/dashboard/summary")); assert sum(d["risk_distribution"].values()) == d["total_zones"] == 10; assert any(x["id"] == ctx["det"]["detection_id"] for x in d["latest_detections"]); z = ok(c.get(f"/api/zones/{a.zone}")); assert z["latest_detection"]["detection_id"] == ctx["det"]["detection_id"]; return f"distribution {d['risk_distribution']}, zone shows detection #{z['latest_detection']['detection_id']}"
@step("11 reports (generate + CSV/JSON/MD download)")
def _():
    n = 0
    for t in ("detection", "zone_risk", "alert_history", "model_evaluation"):
        r = ok(c.post("/api/reports/generate", json={"report_type": t})); assert "EXPERIMENTAL" in r["content"]["notes"][0]
        for f in ("csv", "json", "md"): d = c.get(f"/api/reports/{r['report_id']}/download", params={"format": f}); assert d.status_code == 200 and r["report_code"] in d.headers["content-disposition"]; n += 1
    return f"4 reports, {n} downloads OK"
@step("12 database consistency (/api/system/consistency)")
def _():
    r = ok(c.get("/api/system/consistency")); bad = [x for x in r["checks"] if x["status"] == "fail"]; assert not bad, "; ".join(f"{x['name']}: {x['detail']}" for x in bad); w = [x["name"] for x in r["checks"] if x["status"] == "warn"]; return f"{r['passed']} passed, {r['warnings']} warnings{(' (' + ', '.join(w) + ')') if w else ''}, 0 failed"
@step("13 frontend reachable + CORS from the Vite origin")
def _():
    try: f = httpx.get(a.frontend, timeout=5)
    except Exception: raise SkipStep(f"frontend not running at {a.frontend} (start it with npm run dev)")
    assert "RockGuard" in f.text, "unexpected page"; o = httpx.options(a.base + "/api/zones", headers={"Origin": a.frontend, "Access-Control-Request-Method": "GET"}); assert o.headers.get("access-control-allow-origin") == a.frontend, f"CORS does not allow {a.frontend}"; return "page served, CORS OK"

bad = [s for s in steps if s["status"] == "FAIL"]; print(f"\n{sum(s['status'] == 'PASS' for s in steps)} passed, {len(bad)} failed, {sum(s['status'] == 'SKIP' for s in steps)} skipped")
out = Path(__file__).resolve().parents[2] / "reports" / "e2e_check.json"; out.parent.mkdir(exist_ok=True); out.write_text(json.dumps(dict(run_at_utc=datetime.now(timezone.utc).isoformat(), base=a.base, zone=a.zone, image=a.image, steps=steps), indent=2)); print("wrote", out); sys.exit(1 if bad else 0)
