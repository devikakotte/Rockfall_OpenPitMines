# Backend API (Stage 6) - FastAPI + PostgreSQL
Interactive docs: http://127.0.0.1:8000/docs . **Experimental prototype: not a certified mine-safety system.**

| Method & path | Purpose |
|---|---|
| GET /api/health | component status (database, YOLO weights/ultralytics, risk model, terrain rasters) |
| GET /api/dashboard/summary | zones, risk distribution, latest detections, alerts, stored-weather summary, activity, 14-day risk trend, empty-state flags |
| POST /api/detection/upload | multipart `file` (+ optional `zone_id`); JPEG/PNG only, signature + decode check, size limit, re-encoded, random filename |
| POST /api/detection/predict | `{image_id, conf?}` -> YOLO detections, counts, avg confidence, stored. **503 model_unavailable if weights/ultralytics are missing (no fake output)** |
| GET /api/detection/history, /images/{id}, /results/{id}/annotated | history, original image, image with boxes |
| GET /api/terrain/info, /zones, /slope?zone_id= or lat&lon, /maps/{elevation,slope,slope_histogram} | Stage 3 DEM products |
| GET /api/weather/current, /forecast, /historical, /status | Open-Meteo (Stage 4) |
| POST /api/risk/predict | `mode: pipeline` (latest detection of the zone + DEM + live Open-Meteo, 24 h freshness) or `manual` (caller supplies all 10 features, what-if). 409 if inputs are missing/stale, 503 if weather/model unavailable, 422 if features invalid |
| GET /api/risk/history, /api/risk/model | prediction history; model card (definitions, importance, metrics - flagged synthetic) |
| GET /api/zones, /api/zones/{zone_id} | 10 illustrative zones with latest terrain/weather/detection/risk |
| GET /api/alerts, /api/alerts/{id or code}; PATCH /api/alerts/{id} | list/filter; detail with evidence; acknowledge/resolve (open -> acknowledged -> resolved) |
| GET /api/reports; POST /api/reports/generate; GET /api/reports/{id}, /{id}/download?format=csv\|json\|md | detection, zone_risk, weather_summary, alert_history, model_evaluation reports |

## Rules enforced
- Never fabricates: no detection result => no pipeline risk prediction (absence is not "zero detections"); missing weather => 503; model files missing => 503.
- Alerts: raised when predicted class >= `ALERT_MIN_LEVEL` (Moderate); same zone+level open/acknowledged within `ALERT_DEDUP_HOURS` updates the existing alert. Each alert stores features, probabilities, top factors, model status and a prototype disclaimer.
- Image upload: JPEG/PNG magic bytes, Pillow decode, 32 px minimum, size and pixel limits, EXIF stripped, client filename never used on disk.

## Database
`database/schema.sql` (8 tables, 11 indexes, FK/CHECK/UNIQUE constraints, JSONB + timestamptz on PostgreSQL). Tables are also created at API start-up (`init_db`) and the 10 zones + DEM terrain rows are seeded idempotently. No Alembic migrations yet (schema initialisation only).

## Windows PowerShell
```powershell
# 1. PostgreSQL: install from https://www.postgresql.org/download/windows/ (remember the postgres password), then:
psql -U postgres -c "CREATE USER rockfall_user WITH PASSWORD 'choose-a-password';"
psql -U postgres -c "CREATE DATABASE rockfall_db OWNER rockfall_user;"
# 2. backend
cd rockfall-system\backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install ultralytics            # large (PyTorch); needed only for real YOLO detection
Copy-Item .env.example .env        # then edit DATABASE_URL=postgresql+psycopg2://rockfall_user:choose-a-password@localhost:5432/rockfall_db
python -m pytest tests -q          # SQLite tests; expect 102 passed, 2 skipped
python scripts\run_tests_postgres.py   # same tests on embedded PostgreSQL (needs pgserver) - expect 104 passed
uvicorn app.main:app --reload --port 8000
```
Place `best.pt` at `ml\yolo\weights\best.pt` (included in the update zip). Verify real YOLO inference on your PC: upload an image in /docs (POST /api/detection/upload then /predict).

## Added in Stage 8
| GET /api/system/consistency | read-only database + cross-module validation (15 checks); also `scripts/validate_database.py` |
Scripts: `scripts/e2e_check.py` (live end-to-end check), `scripts/validate_database.py`, `scripts/reset_demo_data.py` (dry run by default). See documentation/integration_report.md.
