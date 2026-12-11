"""LIVE Open-Meteo check - run this on a machine with internet (e.g. your Windows PC).
    cd backend ; python scripts/verify_weather_live.py [ZONE_ID]
Calls the real public API (no key) for one zone: current, 3-day forecast, last 7 completed days of history, then the
feature computation. Writes reports/weather_live_check.json. Exit code 0 only if every call succeeded."""
import json, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import zones
from app.services.weather import WeatherService, WeatherUnavailable, compute_weather_features

zone_id = (sys.argv[1] if len(sys.argv) > 1 else "Z05").upper(); z = zones.get_zone(zone_id)
if not z: sys.exit(f"zone {zone_id} not found in {sorted(zones.all_zones())}")
svc = WeatherService(); today = datetime.now(timezone.utc).date(); report = {"zone": zone_id, "lat": z["lat"], "lon": z["lon"], "run_at_utc": datetime.now(timezone.utc).isoformat(), "checks": {}}
def check(name, fn):
    try:
        obs, c, cached = fn(); report["checks"][name] = {"ok": True, "n": len(obs), "missing": c["missing"], "first": str(obs[0]["observed_at"]), "last": str(obs[-1]["observed_at"]), "sample": {k: (str(v) if k == "observed_at" else v) for k, v in obs[len(obs) // 2].items()}}; print(f"[OK]   {name}: {len(obs)} rows, {c['missing']} missing values")
        return obs
    except WeatherUnavailable as e:
        report["checks"][name] = {"ok": False, "error": str(e)}; print(f"[FAIL] {name}: {e}"); return None
check("current", lambda: svc.current(z["lat"], z["lon"]))
check("forecast_3d", lambda: svc.forecast(z["lat"], z["lon"], 3))
check("historical_7d", lambda: svc.historical(z["lat"], z["lon"], str(today - timedelta(days=14)), str(today - timedelta(days=7))))
recent = check("recent_hours_2d", lambda: svc.recent_hours(z["lat"], z["lon"], 2))
if recent:
    f = compute_weather_features(recent, datetime.now(timezone.utc) - timedelta(hours=1)); f["feature_time_utc"] = str(f["feature_time_utc"]); report["features_example"] = f; print("features:", f)
report["status"] = {k: str(v) for k, v in svc.status().items()}
out = Path(__file__).resolve().parents[2] / "reports" / "weather_live_check.json"; out.parent.mkdir(exist_ok=True); out.write_text(json.dumps(report, indent=2)); print("wrote", out)
sys.exit(0 if all(c["ok"] for c in report["checks"].values()) else 1)
