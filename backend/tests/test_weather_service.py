import httpx, pytest
from datetime import datetime, timezone
from conftest import *
from app.services.weather import *

# ---------- validation ----------
@pytest.mark.parametrize("lat,lon", [(91, 0), (-91, 0), (0, 181), (0, -181), (None, 5), ("abc", 5)])
def test_invalid_coordinates(lat, lon):
    with pytest.raises(WeatherValidationError): validate_coordinates(lat, lon)

def test_valid_coordinates_cast(): assert validate_coordinates("18.7", "79.5") == (18.7, 79.5)

@pytest.mark.parametrize("s,e", [("2026-10-01", "2026-09-01"), ("2026/10/01", "2026-10-02"), ("2026-13-01", "2026-13-02"), ("1939-12-31", "1940-01-02"),
                                 ("2026-10-01", "2026-11-15"), ("2025-01-01", "2026-10-01")])
def test_invalid_historical_dates(s, e):
    svc, rec = make_service(ok_json(hourly_payload()))
    with pytest.raises(WeatherValidationError): svc.historical(18.7, 79.5, s, e)
    assert rec.requests == []        # invalid input never reaches the network

def test_forecast_days_validation():
    svc, _ = make_service(ok_json(hourly_payload()))
    for d in (0, 17, "3", None):
        with pytest.raises(WeatherValidationError): svc.forecast(18.7, 79.5, d)

# ---------- parsing / requests ----------
def test_current_parse_and_request_params():
    svc, rec = make_service(ok_json(current_payload())); obs, c, cached = svc.current(18.7, 79.5)
    o = obs[0]; assert o["data_type"] == "current" and o["temperature_c"] == 30.1 and o["wind_speed_kmh"] == 7.2 and o["observed_at"].tzinfo is not None
    q = dict(rec.requests[0].url.params); assert rec.requests[0].url.host == "api.open-meteo.com"
    assert q["timezone"] == "UTC" and q["wind_speed_unit"] == "kmh" and q["precipitation_unit"] == "mm"
    assert set(q["current"].split(",")) == {"temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m"} and not cached

def test_forecast_parse_and_labels():
    svc, rec = make_service(ok_json(hourly_payload(n=48))); obs, c, _ = svc.forecast(18.7, 79.5, 2)
    assert len(obs) == 48 and all(o["data_type"] == "forecast" for o in obs) and c["missing"] == 0
    assert rec.requests[0].url.params["forecast_days"] == "2"

def test_historical_uses_archive_endpoint():
    svc, rec = make_service(ok_json(hourly_payload())); obs, _, _ = svc.historical(18.7, 79.5, "2026-10-01", "2026-10-02")
    assert rec.requests[0].url.host == "archive-api.open-meteo.com" and obs[0]["data_type"] == "historical"
    q = rec.requests[0].url.params; assert q["start_date"] == "2026-10-01" and q["end_date"] == "2026-10-02"

def test_missing_values_stay_none():
    svc, _ = make_service(ok_json(hourly_payload(nulls={3, 4}))); obs, c, _ = svc.forecast(18.7, 79.5)
    assert obs[3]["temperature_c"] is None and obs[3]["precipitation_mm"] is None and c["missing"] == 8

def test_out_of_range_discarded_not_clamped():
    p = hourly_payload(); p["hourly"]["relative_humidity_2m"][2] = 180; p["hourly"]["temperature_2m"][5] = -999
    svc, _ = make_service(ok_json(p)); obs, c, _ = svc.forecast(18.7, 79.5)
    assert obs[2]["relative_humidity_pct"] is None and obs[5]["temperature_c"] is None and c["discarded"] == 2

def test_missing_variable_column_is_null():
    p = hourly_payload(); del p["hourly"]["wind_speed_10m"]
    svc, _ = make_service(ok_json(p)); obs, c, _ = svc.forecast(18.7, 79.5); assert all(o["wind_speed_kmh"] is None for o in obs)

@pytest.mark.parametrize("payload", [{}, {"hourly": {}}, {"hourly": {"time": ["2026-10-30T00:00"], "temperature_2m": [1, 2]}}])
def test_malformed_hourly_raises_unavailable(payload):
    svc, _ = make_service(ok_json(payload))
    with pytest.raises(WeatherUnavailable): svc.forecast(18.7, 79.5)

def test_malformed_current_raises():
    svc, _ = make_service(ok_json({"hourly": {}}))
    with pytest.raises(WeatherUnavailable): svc.current(18.7, 79.5)

# ---------- caching ----------
def test_cache_hit_avoids_second_request():
    svc, rec = make_service(ok_json(current_payload())); svc.current(18.7, 79.5); _, _, cached = svc.current(18.7, 79.5)
    assert cached and len(rec.requests) == 1

def test_different_location_not_cached():
    svc, rec = make_service(ok_json(current_payload())); svc.current(18.7, 79.5); svc.current(18.8, 79.5); assert len(rec.requests) == 2

def test_cache_ttl_expiry():
    svc, rec = make_service(ok_json(current_payload()), weather_cache_ttl_current_s=0); svc.current(18.7, 79.5); svc.current(18.7, 79.5); assert len(rec.requests) == 2

# ---------- failures ----------
def test_retry_then_success():
    calls = {"n": 0}
    def r(req):
        calls["n"] += 1; return httpx.Response(503) if calls["n"] == 1 else httpx.Response(200, json=current_payload())
    svc, rec = make_service(r); obs, _, _ = svc.current(18.7, 79.5); assert len(rec.requests) == 2 and obs

def test_persistent_server_error_unavailable():
    svc, rec = make_service(lambda req: httpx.Response(500))
    with pytest.raises(WeatherUnavailable, match="HTTP 500"): svc.current(18.7, 79.5)
    assert len(rec.requests) == 3 and svc.last_error      # 1 try + 2 retries

def test_timeout_unavailable():
    def r(req): raise httpx.ConnectTimeout("t")
    svc, _ = make_service(r)
    with pytest.raises(WeatherUnavailable, match="network error"): svc.current(18.7, 79.5)

def test_connection_error_unavailable():
    def r(req): raise httpx.ConnectError("no route")
    svc, _ = make_service(r)
    with pytest.raises(WeatherUnavailable): svc.forecast(18.7, 79.5)

def test_429_no_retry():
    svc, rec = make_service(lambda req: httpx.Response(429))
    with pytest.raises(WeatherUnavailable, match="429"): svc.current(18.7, 79.5)
    assert len(rec.requests) == 1

def test_api_error_json_surfaces_reason():
    svc, _ = make_service(lambda req: httpx.Response(400, json={"error": True, "reason": "Latitude must be in range"}))
    with pytest.raises(WeatherUnavailable, match="Latitude must be in range"): svc.current(18.7, 79.5)

def test_non_json_body():
    svc, _ = make_service(lambda req: httpx.Response(200, content=b"<html>oops</html>"))
    with pytest.raises(WeatherUnavailable, match="JSON"): svc.current(18.7, 79.5)

def test_local_daily_budget():
    svc, rec = make_service(ok_json(current_payload()), weather_daily_call_budget=1); svc.current(18.7, 79.5)
    with pytest.raises(WeatherUnavailable, match="budget"): svc.current(18.9, 79.5)
    assert len(rec.requests) == 1

# ---------- status ----------
def test_status_transitions():
    ok = {"v": True}
    def r(req): return httpx.Response(200, json=current_payload()) if ok["v"] else httpx.Response(500)
    svc, _ = make_service(r, weather_cache_ttl_current_s=0)
    assert svc.status()["service_status"] == "unknown"
    svc.current(18.7, 79.5); assert svc.status()["service_status"] == "ok"
    ok["v"] = False
    with pytest.raises(WeatherUnavailable): svc.current(18.7, 79.5)
    assert svc.status()["service_status"] == "unavailable"
    ok["v"] = True; svc.current(18.7, 79.5); assert svc.status()["service_status"] == "degraded"   # recovered, failure within the last hour

def test_status_probe_failure_reported():
    svc, _ = make_service(lambda req: httpx.Response(500)); st = svc.status(probe=True, probe_point=(18.7, 79.5))
    assert st["probe_performed"] and st["service_status"] == "unavailable"

# ---------- feature definitions ----------
def _obs(n=30, precip=0.5, nulls=()):
    p = hourly_payload(start="2026-10-29T00:00", n=n, precip=precip, nulls=nulls)
    from app.services.weather import parse_hourly; return parse_hourly(p, "historical")[0]

def test_features_rainfall_sum_24h_and_point_values():
    at = datetime(2026, 10, 30, 3, 40, tzinfo=timezone.utc); f = compute_weather_features(_obs(), at)
    assert f["rainfall_mm"] == pytest.approx(24 * 0.5) and f["complete"]
    assert f["temperature_c"] == pytest.approx(20 + 27 * 0.5) and f["feature_time_utc"].hour == 3

def test_features_insufficient_rain_coverage_gives_none():
    f = compute_weather_features(_obs(nulls=set(range(0, 12))), datetime(2026, 10, 30, 3, tzinfo=timezone.utc))
    assert f["rainfall_mm"] is None and not f["complete"] and any("coverage" in n for n in f["notes"])

def test_features_no_observation_at_hour():
    f = compute_weather_features(_obs(n=10), datetime(2026, 10, 30, 3, tzinfo=timezone.utc)); assert f["temperature_c"] is None and not f["complete"]

def test_features_not_mixing_timestamps():
    f = compute_weather_features(_obs(), datetime(2026, 10, 30, 3, tzinfo=timezone.utc)); assert f["feature_time_utc"] == datetime(2026, 10, 30, 3, tzinfo=timezone.utc)
