"""Terrain service: serves the Stage 3 DEM products (processed DEM, slope, aspect rasters, reports, maps)."""
import json
from pathlib import Path
import numpy as np, rasterio
from ..config import get_settings

class TerrainUnavailable(RuntimeError): pass
class OutsideWindow(ValueError): pass
MAPS = {"elevation": "elevation_map.png", "slope": "slope_map.png", "slope_histogram": "slope_histogram.png"}

def _p(name): return Path(get_settings().terrain_dir) / name
def dem_info() -> dict:
    p = _p("dem_report.json")
    if not p.is_file(): raise TerrainUnavailable(f"DEM report not found: {p}. Run terrain/process_dem.py")
    r = json.loads(p.read_text()); r["available_maps"] = [k for k, f in MAPS.items() if _p(f).is_file()]; r["limitations"] = [
        "Copernicus GLO-30 is a surface model (DSM): canopy, buildings and spoil heaps are included.", "30 m pixels do not resolve individual mine benches; slopes are smoothed (under-estimated).",
        "Zones are illustrative; mine boundaries were not provided."]; return r
def map_path(name: str) -> Path:
    if name not in MAPS or not _p(MAPS[name]).is_file(): raise TerrainUnavailable(f"map '{name}' not available")
    return _p(MAPS[name])
def sample(lat: float, lon: float) -> dict:
    out = {}
    for key, f in (("elevation_m", "dem_processed.tif"), ("slope_deg", "slope_deg.tif"), ("aspect_deg", "aspect_deg.tif")):
        p = _p(f)
        if not p.is_file(): raise TerrainUnavailable(f"{f} not found. Run terrain/process_dem.py")
        with rasterio.open(p) as s:
            b = s.bounds
            if not (b.left <= lon <= b.right and b.bottom <= lat <= b.top): raise OutsideWindow(f"({lat}, {lon}) is outside the processed analysis window lon {b.left:.2f}-{b.right:.2f}, lat {b.bottom:.2f}-{b.top:.2f}")
            v = float(next(s.sample([(lon, lat)]))[0]); out[key] = None if v <= -9000 or not np.isfinite(v) else round(v, 3)
    if out["aspect_deg"] == -1.0: out["aspect_deg"] = None; out["aspect_note"] = "flat cell (no aspect)"
    out["note"] = "30 m DSM-derived values (Horn slope); smoothed, not bench-scale."; return out
