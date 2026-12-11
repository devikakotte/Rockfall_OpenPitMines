"""Quick diagnostic for a new machine:  python scripts\\check_setup.py   (run from backend/ with the venv active)."""
import importlib.util, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import get_settings
s = get_settings(); ok = True
def line(good, label, detail=""):
    global ok; ok &= bool(good); print(("[OK]   " if good else "[FAIL] ") + label + (f"  -> {detail}" if detail else ""))
line(sys.version_info >= (3, 10), "Python >= 3.10", sys.version.split()[0])
for name, path in (("zones geojson", s.zones_geojson_path), ("DEM report", Path(s.terrain_dir) / "dem_report.json"), ("slope raster", Path(s.terrain_dir) / "slope_deg.tif"), ("DEM raster", Path(s.terrain_dir) / "dem_processed.tif"),
                   ("YOLO weights best.pt", s.yolo_weights_path), ("XGBoost model", Path(s.xgb_dir) / "models/risk_xgb_EXPERIMENTAL.json"), ("YOLO metrics", Path(s.reports_dir) / "yolo/yolo_eval_metrics.json")):
    line(Path(path).is_file(), name, str(path))
line(importlib.util.find_spec("ultralytics") is not None, "ultralytics installed (needed for real YOLO detection)")
url = s.database_url
if not url: line(False, "DATABASE_URL set in backend/.env")
elif "CHANGE_ME" in url: line(False, "DATABASE_URL password", "still the placeholder CHANGE_ME - edit backend/.env")
else:
    try:
        from sqlalchemy import create_engine, text
        with create_engine(url).connect() as c: line(True, "PostgreSQL connection", c.execute(text("select version()")).scalar().split(",")[0])
    except Exception as e: line(False, "PostgreSQL connection", str(e).splitlines()[0][:160])
print("\nAll checks passed." if ok else "\nFix the [FAIL] lines above, then re-run.")
