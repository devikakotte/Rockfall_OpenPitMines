import httpx, pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from conftest import *
from app import database
from app.main import app
from app.models import WeatherObservation, MonitoringZone
from app.services import weather as W

def client_with(responder, db=True, **over):
    svc, rec = make_service(responder, **over)
    app.dependency_overrides[W.get_weather_service] = lambda: svc
    if db:
        database.configure("sqlite://"); database.Base.metadata.drop_all(database._engine); database.init_db()
    else: database.configure("")
    app.dependency_overrides.pop(database.get_db, None)
    return TestClient(app), svc, rec

@pytest.fixture(autouse=True)
def _clean():
    yield
    app.dependency_overrides.clear(); database.configure("")

def test_health():
    c, *_ = client_with(ok_json(current_payload()), db=False); r = c.get("/api/health"); assert r.status_code == 200 and r.json()["status"] == "ok"

def test_current_for_zone_shape_attribution_and_storage():
    c, *_ = client_with(ok_json(current_payload())); r = c.get("/api/weather/current", params={"zone_id": "Z05"}); j = r.json()
    assert r.status_code == 200 and j["data_type"] == "current" and j["attribution"] == "Weather data by Open-Meteo.com"
    assert j["location"]["zone_id"] == "Z05" and j["location"]["coordinates_are_illustrative"] is True and j["observations"][0]["temperature_c"] == 30.1
    assert j["stored"] is True and j["units"]["precipitation_mm"] == "mm"
    with database._Session() as s: assert s.scalar(select(func.count()).select_from(WeatherObservation)) == 1

def test_forecast_and_upsert_no_duplicates():
    c, *_ = client_with(ok_json(hourly_payload(n=48)), weather_cache_ttl_forecast_s=0)
    for _ in range(2): assert c.get("/api/weather/forecast", params={"zone_id": "Z01", "days": 2}).json()["stored"]
    with database._Session() as s: assert s.scalar(select(func.count()).select_from(WeatherObservation)) == 48

def test_historical_ok_and_data_type():
    c, *_ = client_with(ok_json(hourly_payload())); j = c.get("/api/weather/historical", params={"zone_id": "Z02", "start_date": "2026-10-01", "end_date": "2026-10-02"}).json()
    assert j["data_type"] == "historical" and j["quality"]["n_observations"] == 24

def test_coordinates_without_zone_not_stored():
    c, *_ = client_with(ok_json(current_payload())); j = c.get("/api/weather/current", params={"lat": 18.7, "lon": 79.5}).json()
    assert j["stored"] is False and "zone" in j["storage_note"]

def test_no_database_still_works():
    c, *_ = client_with(ok_json(current_payload()), db=False); j = c.get("/api/weather/current", params={"zone_id": "Z03"}).json()
    assert j["stored"] is False and "not configured" in j["storage_note"] and j["observations"]

def test_upstream_failure_returns_503_unavailable_and_stores_nothing():
    c, *_ = client_with(lambda r: httpx.Response(500)); r = c.get("/api/weather/current", params={"zone_id": "Z05"})
    assert r.status_code == 503 and r.json()["detail"]["status"] == "unavailable"
    with database._Session() as s: assert s.scalar(select(func.count()).select_from(WeatherObservation)) == 0

def test_timeout_returns_503():
    def r(req): raise httpx.ReadTimeout("slow")
    c, *_ = client_with(r); assert c.get("/api/weather/forecast", params={"zone_id": "Z05"}).status_code == 503

@pytest.mark.parametrize("params,code", [({"lat": 95, "lon": 79}, 422), ({"lat": 18}, 422), ({}, 422), ({"zone_id": "Z99"}, 404)])
def test_input_errors(params, code):
    c, *_ = client_with(ok_json(current_payload())); assert c.get("/api/weather/current", params=params).status_code == code

def test_invalid_dates_400():
    c, _, rec = client_with(ok_json(hourly_payload()))
    r = c.get("/api/weather/historical", params={"zone_id": "Z01", "start_date": "2026-10-10", "end_date": "2026-10-01"}); assert r.status_code == 400 and rec.requests == []
    assert c.get("/api/weather/historical", params={"zone_id": "Z01", "start_date": "bad", "end_date": "2026-10-01"}).status_code == 400
    assert c.get("/api/weather/forecast", params={"zone_id": "Z01", "days": 99}).status_code == 422

def test_missing_values_reported_and_null():
    c, *_ = client_with(ok_json(hourly_payload(nulls={0}))); j = c.get("/api/weather/forecast", params={"zone_id": "Z01"}).json()
    assert j["observations"][0]["temperature_c"] is None and j["quality"]["n_missing_values"] == 4 and j["quality"]["notes"]

def test_storage_failure_does_not_break_response(monkeypatch):
    from app.routers import weather as R
    def boom(*a, **k): raise RuntimeError("db down")
    monkeypatch.setattr(R, "store_observations", boom)
    c, *_ = client_with(ok_json(current_payload())); r = c.get("/api/weather/current", params={"zone_id": "Z05"}); j = r.json()
    assert r.status_code == 200 and j["stored"] is False and "storage failed" in j["storage_note"]

def test_store_false_skips_storage():
    c, *_ = client_with(ok_json(current_payload())); j = c.get("/api/weather/current", params={"zone_id": "Z05", "store": "false"}).json(); assert j["stored"] is False

def test_status_endpoint_without_and_with_probe():
    c, *_ = client_with(ok_json(current_payload())); assert c.get("/api/weather/status").json()["service_status"] == "unknown"
    j = c.get("/api/weather/status", params={"probe": "true"}).json(); assert j["service_status"] == "ok" and j["probe_performed"] and j["attribution"]

def test_status_reports_outage():
    c, *_ = client_with(lambda r: httpx.Response(500)); j = c.get("/api/weather/status", params={"probe": "true"}).json()
    assert j["service_status"] == "unavailable" and j["last_error"]

def test_zone_row_created_for_fk():
    c, *_ = client_with(ok_json(current_payload())); c.get("/api/weather/current", params={"zone_id": "Z07"})
    with database._Session() as s: z = s.get(MonitoringZone, "Z07"); assert z and z.is_illustrative
