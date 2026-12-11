# Weather integration (Open-Meteo) - Stage 4

## What it does
FastAPI backend service that calls the **official public Open-Meteo endpoints** (no API key):
- Forecast API `https://api.open-meteo.com/v1/forecast` -> `current` and hourly forecast
- Historical API `https://archive-api.open-meteo.com/v1/archive` -> hourly history (ERA5 reanalysis)
Variables: precipitation (mm), temperature_2m (degC), relative_humidity_2m (%), wind_speed_10m (km/h). Timestamps requested in **UTC**.
React never calls Open-Meteo; it calls these backend endpoints.

## Terms (from open-meteo.com/en/terms, checked 30 Oct 2026)
Free API: non-commercial use only; < 10,000 calls/day, 5,000/hour, 600/minute; data CC BY 4.0; show "Weather data by Open-Meteo.com" with a link next to displayed data (the API responses carry `attribution` and `attribution_url`; the frontend must display them). Commercial use needs a subscription. The service keeps its own call budget (default 5,000/day) and caches responses.

## Endpoints
| Endpoint | Params | Notes |
|---|---|---|
| GET /api/weather/current | `zone_id` **or** `lat`+`lon`; `store` (default true) | data_type = current |
| GET /api/weather/forecast | + `days` 1-16 (default 3) | data_type = forecast |
| GET /api/weather/historical | + `start_date`,`end_date` (YYYY-MM-DD, <= today, <= 366 days, >= 1940-01-01) | data_type = historical |
| GET /api/weather/status | `probe` (default false) | last success/error, calls today, cache size; probe=true makes one live call |
Errors: 400 invalid dates/range, 422 invalid/missing coordinates, 404 unknown zone, **503 + `{"status":"unavailable"}` if Open-Meteo fails** (timeouts, 5xx after 2 retries, 429, bad JSON). No weather values are shown or stored in that case.
Missing values are returned as `null` and counted in `quality`; out-of-range values (e.g. humidity > 100) are discarded to `null`. Nothing is interpolated or invented.
Caching (in-memory TTL): current 10 min, forecast 30 min, historical 24 h. Observations are upserted into `weather_observations` when `zone_id` is given and `DATABASE_URL` is set (unique on zone, time, data_type). A storage failure never breaks the weather response (`stored:false` + note).

## Feature definitions shared with XGBoost (`compute_weather_features`)
temperature / humidity / wind = hourly value at the requested hour (UTC, floored); rainfall = **sum of hourly precipitation over the 24 h ending at that hour**, only if >= 80 % of those hours have values, else null. Observations for one zone's coordinates only; no mixing of times or locations.

## Windows PowerShell
```powershell
cd rockfall-system\backend
py -3.12 -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env          # optional: set DATABASE_URL later (PostgreSQL)
python -m pytest tests -q            # offline tests (mocked Open-Meteo)
python scripts\verify_weather_live.py Z05   # LIVE check against the real API (needs internet)
uvicorn app.main:app --reload --port 8000
# then open http://127.0.0.1:8000/docs   or:
Invoke-RestMethod "http://127.0.0.1:8000/api/weather/current?zone_id=Z05"
Invoke-RestMethod "http://127.0.0.1:8000/api/weather/status?probe=true"
```
Zone coordinates come from `terrain/outputs/zones_illustrative.geojson` (illustrative zone centroids, NOT surveyed mine locations). Open-Meteo returns gridded model data (reanalysis/forecast), not on-site gauge measurements.

## Verification status
See the Stage 4 completion report: offline tests pass; live API calls and PostgreSQL are NOT verified in the build sandbox.
