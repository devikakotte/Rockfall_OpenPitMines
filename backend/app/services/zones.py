"""Zone lookup from a GeoJSON file (illustrative zones from Stage 3). Replaceable by real boundaries or DB rows later."""
import json, logging
from functools import lru_cache
from pathlib import Path
from ..config import get_settings

log = logging.getLogger("rockfall.zones")

@lru_cache
def _load(path: str) -> dict:
    p = Path(path)
    if not p.is_file():
        log.error("zones file NOT FOUND: %s (resolved from ZONES_GEOJSON_PATH). Copy terrain/outputs from the Stage 3 package.", p.resolve()); return {}
    gj = json.loads(p.read_text())
    out = {}
    for f in gj.get("features", []):
        pr = f["properties"]
        out[pr["zone_id"]] = dict(zone_id=pr["zone_id"], name=pr.get("zone_name", pr["zone_id"]), lat=pr["centroid_lat"], lon=pr["centroid_lon"],
                                  illustrative=bool(pr.get("illustrative", True)), properties=pr, geometry=f["geometry"])
    return out

def all_zones() -> dict: return _load(get_settings().zones_geojson_path)
def get_zone(zone_id: str): return all_zones().get(zone_id.upper())
def clear_cache(): _load.cache_clear()

# ---------------- DB seeding ----------------
from datetime import datetime, timezone

def seed_zones(db) -> int:
    """Idempotently load the zone geometries + DEM terrain features into monitoring_zones / terrain_observations."""
    from ..models import MonitoringZone, TerrainObservation
    n = 0
    for z in all_zones().values():
        p = z["properties"]; row = db.get(MonitoringZone, z["zone_id"])
        if row is None:
            row = MonitoringZone(zone_id=z["zone_id"], name=z["name"], geometry_geojson=z["geometry"], centroid_lat=z["lat"], centroid_lon=z["lon"]); db.add(row); n += 1
        row.elevation_mean_m, row.slope_mean_deg = p.get("elevation_mean_m"), p.get("slope_mean_deg")
        row.is_illustrative, row.selection_basis = z["illustrative"], p.get("selection_basis")
        row.notes = "ILLUSTRATIVE demonstration zone derived from DEM depression candidates; NOT a surveyed mine boundary."
        db.flush()    # parent row must exist before the child terrain row (PostgreSQL enforces the foreign key)
        t = db.query(TerrainObservation).filter_by(zone_id=z["zone_id"], source=TERRAIN_SOURCE).one_or_none()
        if t is None: t = TerrainObservation(zone_id=z["zone_id"], source=TERRAIN_SOURCE); db.add(t)
        t.elevation_mean_m, t.elevation_min_m, t.elevation_max_m, t.relief_m = (p.get(k) for k in ("elevation_mean_m", "elevation_min_m", "elevation_max_m", "relief_m"))
        t.slope_mean_deg, t.slope_p90_deg, t.slope_max_deg = (p.get(k) for k in ("slope_mean_deg", "slope_p90_deg", "slope_max_deg"))
        t.aspect_circular_mean_deg, t.n_pixels = p.get("aspect_circular_mean_deg"), p.get("n_pixels")
    db.commit(); return n

TERRAIN_SOURCE = "Copernicus GLO-30 DSM; Horn slope (30 m)"
