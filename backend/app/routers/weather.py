import logging
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from ..config import get_settings
from ..database import get_db
from ..schemas.weather import WeatherResponse, WeatherStatus, Location, Quality, Observation
from ..services import zones as zone_service
from ..services.weather import WeatherService, WeatherUnavailable, WeatherValidationError, get_weather_service
from ..services.weather_store import store_observations

log = logging.getLogger("rockfall.weather.api")
router = APIRouter(prefix="/api/weather", tags=["weather"])

def _resolve(zone_id: Optional[str], lat: Optional[float], lon: Optional[float]):
    if zone_id:
        z = zone_service.get_zone(zone_id)
        if z is None: raise HTTPException(404, f"unknown zone_id '{zone_id}'")
        return z["lat"], z["lon"], z
    if lat is None or lon is None: raise HTTPException(422, "provide zone_id, or both lat and lon")
    return lat, lon, None

def _respond(data_type, lat, lon, zone, obs, counters, cached, db: Optional[Session], store: bool):
    stored, note = False, None
    if store and zone is not None:
        if db is None: note = "database not configured; observations not stored"
        else:
            try: n = store_observations(db, zone, lat, lon, obs); stored, note = True, f"{n} rows upserted"
            except Exception as e:   # storage must not break the weather response
                db.rollback(); log.exception("storing weather failed"); note = f"storage failed: {type(e).__name__}"
    elif store and zone is None: note = "not stored: observations are stored only for monitoring zones (use zone_id)"
    notes = []
    if counters["missing"]: notes.append("Missing values were left empty (null); nothing was estimated.")
    return WeatherResponse(data_type=data_type, retrieved_at_utc=datetime.now(timezone.utc), cached=cached,
        location=Location(latitude=lat, longitude=lon, zone_id=zone["zone_id"] if zone else None, zone_name=zone["name"] if zone else None,
                          coordinates_are_illustrative=zone["illustrative"] if zone else None),
        observations=[Observation(**o) for o in obs],
        quality=Quality(n_observations=len(obs), n_missing_values=counters["missing"], n_out_of_range_discarded=counters["discarded"], notes=notes),
        stored=stored, storage_note=note)

def _run(fn, *a):
    try: return fn(*a)
    except WeatherValidationError as e: raise HTTPException(400, str(e))
    except WeatherUnavailable as e:
        raise HTTPException(503, detail={"status": "unavailable", "detail": str(e), "retry_hint": "Open-Meteo could not be reached or returned an error. No weather values are shown or stored."})

@router.get("/current", response_model=WeatherResponse)
def current(zone_id: Optional[str] = None, lat: Optional[float] = Query(None, ge=-90, le=90), lon: Optional[float] = Query(None, ge=-180, le=180),
            store: bool = True, svc: WeatherService = Depends(get_weather_service), db=Depends(get_db)):
    la, lo, z = _resolve(zone_id, lat, lon); obs, c, cached = _run(svc.current, la, lo)
    return _respond("current", la, lo, z, obs, c, cached, db, store)

@router.get("/forecast", response_model=WeatherResponse)
def forecast(zone_id: Optional[str] = None, lat: Optional[float] = Query(None, ge=-90, le=90), lon: Optional[float] = Query(None, ge=-180, le=180),
             days: int = Query(3, ge=1, le=16), store: bool = True, svc: WeatherService = Depends(get_weather_service), db=Depends(get_db)):
    la, lo, z = _resolve(zone_id, lat, lon); obs, c, cached = _run(svc.forecast, la, lo, days)
    return _respond("forecast", la, lo, z, obs, c, cached, db, store)

@router.get("/historical", response_model=WeatherResponse)
def historical(start_date: str, end_date: str, zone_id: Optional[str] = None, lat: Optional[float] = Query(None, ge=-90, le=90),
               lon: Optional[float] = Query(None, ge=-180, le=180), store: bool = True, svc: WeatherService = Depends(get_weather_service), db=Depends(get_db)):
    la, lo, z = _resolve(zone_id, lat, lon); obs, c, cached = _run(svc.historical, la, lo, start_date, end_date)
    return _respond("historical", la, lo, z, obs, c, cached, db, store)

@router.get("/status", response_model=WeatherStatus)
def status(probe: bool = False, svc: WeatherService = Depends(get_weather_service)):
    from ..database import db_configured
    s = get_settings(); zs = zone_service.all_zones()
    pt = (next(iter(zs.values()))["lat"], next(iter(zs.values()))["lon"]) if zs else (s.default_probe_lat, s.default_probe_lon)
    return WeatherStatus(**svc.status(probe=probe, probe_point=pt), database_configured=db_configured())
