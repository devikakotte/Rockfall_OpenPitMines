"""Demo-data maintenance. Removes OPERATIONAL records (images, detections, weather, predictions, alerts, reports) but keeps zones and DEM terrain."""
import shutil
from pathlib import Path
from sqlalchemy import text
from ..config import Settings

ORDER = ["alerts", "risk_predictions", "detection_results", "uploaded_images", "weather_observations", "reports"]

def counts(db): return {t: db.scalar(text(f"select count(*) from {t}")) for t in ORDER + ["monitoring_zones", "terrain_observations"]}

def reset_demo_data(db, settings: Settings, delete_files: bool = True, keep_reports: bool = False) -> dict:
    before = counts(db)
    for t in ORDER:
        if keep_reports and t == "reports": continue
        db.execute(text(f"delete from {t}"))
    db.commit(); removed = 0
    if delete_files:
        up = Path(settings.storage_dir) / "uploads"
        if up.is_dir():
            for f in up.glob("*"):
                if f.is_file(): f.unlink(); removed += 1
    return dict(before=before, after=counts(db), files_removed=removed)
