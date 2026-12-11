# Stage 8 - Integration report
## Data flow (one zone, one analysis)
```
image (JPEG/PNG) -> /api/detection/upload -> uploaded_images (+ file on disk, sanitised)
   -> YOLOv8 -> detection_results (all boxes >= chosen threshold; counts; mean confidence)
zone polygon -> DEM terrain (Stage 3) -> terrain_observations (mean elevation, mean slope)          \
Open-Meteo (same zone centroid, same UTC hour) -> weather_observations (24 h rainfall, T, RH, wind)  >  /api/risk/predict (pipeline)
   feature definitions (ml/xgboost/configs/feature_config.json):                                     /     -> risk_predictions (10 features, probabilities, factors, model status)
   detections with confidence >= 0.25 only; terrain = zone means; weather = that zone and hour                    -> alerts (Moderate/High; de-duplicated; evidence + disclaimer)
dashboard / zones / reports / map / alerts pages read these tables through the API
```
Rules enforced across modules: no detection (or one older than 24 h, or from another zone) => no pipeline prediction; weather or model unavailable => explicit error, nothing stored; detections below confidence 0.25 never enter the features even when viewed at a lower threshold; manual what-if predictions are labelled `manual` and carry no pipeline links; every prediction/alert/report is labelled experimental.

## Consistency validation (`GET /api/system/consistency`, `scripts/validate_database.py`, dashboard "Data consistency check")
15 read-only checks: tables exist; row counts; zone polygons/centroids; zone count; terrain rows agree with zone rows; 9 foreign-key relationships scanned for orphans (SQLite does not enforce FKs); image files exist and hashes valid; stray files on disk; detections (counts and mean confidence match the stored boxes, boxes above threshold, valid and inside the image, same zone as the image); weather values in range and no future "current/historical" rows; risk predictions (10 valid features, probabilities sum to 1, class = most probable, experimental flag, and for pipeline predictions the features are RE-DERIVED from the stored detection at conf >= 0.25 and the zone's DEM terrain); weather features equal the stored observation for that zone and hour; alerts (code format, status/timestamp consistency, link to prediction, evidence, disclaimer); no duplicate active alerts per zone and level; reports (content + experimental banner).
The validator is itself tested by corrupting data (missing file, wrong counts, bad probabilities, tampered features, terrain mismatch, out-of-range values, status/timestamp mismatch, out-of-bounds boxes, missing terrain, orphans) and requiring it to report FAIL.

## Model output validation
XGBoost: the dataset on disk matches the SHA-256 recorded at training; the saved model reproduces the reported test accuracy (0.8478) exactly; single-row inference equals batch scoring for 150 rows; 400 training rows all pass inference validation; the feature-builder path equals the manual path. YOLO: metrics file equals the training log supplied by the user; stored detections are re-checked by the validator (counts, thresholds, boxes).

## Test results (run in the build sandbox, 1 Nov 2026)
| Suite | Result |
|---|---|
| Backend, SQLite | 128 passed, 2 skipped (PostgreSQL-only tests) |
| Backend, real PostgreSQL 16 | 129 passed, 1 skipped (SQLite-only orphan test) |
| XGBoost / ML | 48 passed |
| DEM / terrain | 18 passed |
| Frontend unit + page tests (jsdom, mocked API) | 70 passed (also stable across 3 timezones) |
| Frontend integration (real api.js vs live backend + PostgreSQL) | 11 passed; consistency 15/15 after the run |
| Live scripts vs live backend (stub detector, mocked weather) | e2e_check 11 passed, 1 expected fail (ultralytics not installed in sandbox), 1 skipped (frontend not running); validate_database 15/15; reset_demo_data dry-run + --yes verified |

## Issues found by integration work
1. PostgreSQL enforced a foreign-key order that SQLite hid (zone seeding) - fixed (Stage 6).
2. Setup failures on Windows: relative paths and a test reconnecting to the real `.env` database - fixed (Stage 6 hotfix).
3. Low-threshold detections leaked into risk features - fixed (Stage 6 hotfix 2); the validator now re-checks this on stored data.
4. Test stub returned boxes outside small images; the consistency validator flagged it - stub fixed (real YOLO clips boxes to the image).

## Verified only on the user's machine (not in the sandbox)
Real YOLO inference through the API and a risk assessment with live weather were run by the user in Stage 6. `scripts/e2e_check.py` (all steps with real YOLO + Open-Meteo + PostgreSQL) must be run by the user: results are saved to `reports/e2e_check.json`.

## PowerShell
```powershell
cd C:\Users\devik\Downloads\rockfall-system\backend ; .\.venv\Scripts\Activate.ps1
python scripts\e2e_check.py --image C:\path\to\rock_photo.jpg --zone Z05     # backend running; add --keep-alerts to leave test alerts open
python scripts\validate_database.py                                           # read-only database + consistency validation
python scripts\reset_demo_data.py                                             # dry run; add --yes to delete demo/test data (zones + terrain kept)
```
