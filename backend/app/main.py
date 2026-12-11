import importlib.util, logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .config import get_settings
from . import database
from .routers import weather, detection, terrain, risk, zones, alerts, reports, dashboard, system

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("rockfall")

@asynccontextmanager
async def lifespan(app):
    try:
        if database.init_db():
            from .services.zones import seed_zones
            s = database._Session()
            try: log.info("database ready; %d new zones seeded", seed_zones(s))
            finally: s.close()
        else: log.warning("DATABASE_URL not set: running without storage (most endpoints return 503)")
    except Exception:
        log.exception("database initialisation failed; continuing without storage")
    yield

app = FastAPI(lifespan=lifespan, title="Rockfall Prediction & Risk Assessment API (Phase 1 prototype)", version="0.3.0",
              description="EXPERIMENTAL prototype. Models are weak/synthetic-labelled; outputs are NOT certified mine-safety warnings. Weather data by Open-Meteo.com (CC BY 4.0).")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origin_list, allow_methods=["GET", "POST", "PATCH"], allow_headers=["*"])

@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception):
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"status": "error", "detail": "internal server error"})

@app.get("/api/health", tags=["health"])
def health():
    s = get_settings(); xdir = Path(s.xgb_dir)
    comps = dict(
        database=dict(configured=database.db_configured()),
        yolo_model=dict(weights_present=Path(s.yolo_weights_path).is_file(), ultralytics_installed=importlib.util.find_spec("ultralytics") is not None),
        risk_model=dict(model_present=(xdir / "models/risk_xgb_EXPERIMENTAL.json").is_file(), experimental=True, labels_are_synthetic=True),
        terrain=dict(rasters_present=all((Path(s.terrain_dir) / f).is_file() for f in ("dem_processed.tif", "slope_deg.tif"))))
    return {"status": "ok", "time_utc": datetime.now(timezone.utc).isoformat(), "version": app.version, "components": comps, "database_configured": database.db_configured()}

for r in (weather.router, detection.router, terrain.router, risk.router, zones.router, alerts.router, reports.router, dashboard.router, system.router): app.include_router(r)
