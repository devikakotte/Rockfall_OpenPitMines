import logging
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import WeatherObservation, MonitoringZone

log = logging.getLogger("rockfall.weather.store")

def ensure_zone_row(db: Session, zone: dict):
    if db.get(MonitoringZone, zone["zone_id"]) is None:
        p = zone["properties"]
        db.add(MonitoringZone(zone_id=zone["zone_id"], name=zone["name"], geometry_geojson=zone["geometry"], centroid_lat=zone["lat"], centroid_lon=zone["lon"],
                              elevation_mean_m=p.get("elevation_mean_m"), slope_mean_deg=p.get("slope_mean_deg"), is_illustrative=zone["illustrative"],
                              selection_basis=p.get("selection_basis")))
        db.flush()

def store_observations(db: Session, zone: dict, lat: float, lon: float, observations: list[dict]) -> int:
    """Upsert by (zone_id, observed_at, data_type). Returns number of rows written. Raises on DB error (caller handles)."""
    ensure_zone_row(db, zone); n = 0; now = datetime.now(timezone.utc)
    for o in observations:
        row = db.execute(select(WeatherObservation).where(WeatherObservation.zone_id == zone["zone_id"], WeatherObservation.observed_at == o["observed_at"],
                                                          WeatherObservation.data_type == o["data_type"])).scalar_one_or_none()
        if row is None:
            row = WeatherObservation(zone_id=zone["zone_id"], latitude=lat, longitude=lon, observed_at=o["observed_at"], data_type=o["data_type"]); db.add(row)
        row.temperature_c, row.relative_humidity_pct = o.get("temperature_c"), o.get("relative_humidity_pct")
        row.wind_speed_kmh, row.precipitation_mm, row.retrieved_at = o.get("wind_speed_kmh"), o.get("precipitation_mm"), now
        n += 1
    db.commit(); return n
