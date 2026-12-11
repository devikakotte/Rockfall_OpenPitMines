r"""Delete OPERATIONAL demo/test data (images, detections, weather, risk predictions, alerts, reports). Zones and DEM terrain are kept.
    python scripts\reset_demo_data.py            # dry run: shows what would be deleted
    python scripts\reset_demo_data.py --yes      # really delete   (--keep-reports / --keep-files to spare those)"""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import database
from app.config import get_settings
from app.services import maintenance

ap = argparse.ArgumentParser(); ap.add_argument("--yes", action="store_true"); ap.add_argument("--keep-reports", action="store_true"); ap.add_argument("--keep-files", action="store_true"); a = ap.parse_args()
s = get_settings()
if not s.database_url: sys.exit("DATABASE_URL is not set in backend/.env")
database.configure(); db = database._Session()
try:
    c = maintenance.counts(db); print("Current row counts:", c)
    if not a.yes: print("\nDRY RUN - nothing deleted. Re-run with --yes to delete alerts, risk predictions, detections, images, weather" + ("" if a.keep_reports else ", reports") + ("" if a.keep_files else " and uploaded image files") + "."); sys.exit(0)
    r = maintenance.reset_demo_data(db, s, delete_files=not a.keep_files, keep_reports=a.keep_reports); print("After reset:     ", r["after"], f"| image files removed: {r['files_removed']}")
finally: db.close()
