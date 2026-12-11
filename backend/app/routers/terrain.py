from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from ..models import MonitoringZone, TerrainObservation
from ..services import terrain as T, zones as zone_service
from ..utils.deps import require_db

router = APIRouter(prefix="/api/terrain", tags=["terrain"])
def _unavail(e): return HTTPException(503, detail={"status": "terrain_unavailable", "detail": str(e)})

@router.get("/info")
def info():
    try: return T.dem_info()
    except T.TerrainUnavailable as e: raise _unavail(e)

@router.get("/zones")
def zones(db=Depends(require_db)):
    rows = db.execute(select(MonitoringZone, TerrainObservation).join(TerrainObservation, TerrainObservation.zone_id == MonitoringZone.zone_id).where(TerrainObservation.source == zone_service.TERRAIN_SOURCE).order_by(MonitoringZone.zone_id)).all()
    return {"count": len(rows), "illustrative_zones": True, "source": zone_service.TERRAIN_SOURCE, "items": [dict(zone_id=z.zone_id, zone_name=z.name, centroid_lat=z.centroid_lat, centroid_lon=z.centroid_lon, is_illustrative=z.is_illustrative,
        elevation_mean_m=t.elevation_mean_m, elevation_min_m=t.elevation_min_m, elevation_max_m=t.elevation_max_m, relief_m=t.relief_m, slope_mean_deg=t.slope_mean_deg, slope_p90_deg=t.slope_p90_deg,
        slope_max_deg=t.slope_max_deg, aspect_circular_mean_deg=t.aspect_circular_mean_deg, n_pixels=t.n_pixels) for z, t in rows]}

@router.get("/slope")
def slope(zone_id: Optional[str] = None, lat: Optional[float] = Query(None, ge=-90, le=90), lon: Optional[float] = Query(None, ge=-180, le=180)):
    z = None
    if zone_id:
        z = zone_service.get_zone(zone_id)
        if z is None: raise HTTPException(404, f"unknown zone_id '{zone_id}'")
        lat, lon = z["lat"], z["lon"]
    elif lat is None or lon is None: raise HTTPException(422, "provide zone_id, or both lat and lon")
    try: v = T.sample(lat, lon)
    except T.OutsideWindow as e: raise HTTPException(422, str(e))
    except T.TerrainUnavailable as e: raise _unavail(e)
    return dict(latitude=lat, longitude=lon, zone_id=z["zone_id"] if z else None, coordinates_are_illustrative=z["illustrative"] if z else None, **v)

@router.get("/maps/{name}")
def map_image(name: str):
    try: return FileResponse(T.map_path(name), media_type="image/png")
    except T.TerrainUnavailable as e: raise HTTPException(404, str(e))
