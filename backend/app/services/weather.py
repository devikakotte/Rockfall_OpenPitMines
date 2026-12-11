"""Open-Meteo integration (official public endpoints, no API key).
 - forecast API  : https://api.open-meteo.com/v1/forecast          (current + hourly forecast)
 - archive API   : https://archive-api.open-meteo.com/v1/archive   (historical, ERA5 reanalysis)
All requests ask for UTC timestamps, mm / degC / % / km/h so values stay consistent between training and inference.
Missing values are kept as None. Nothing is ever fabricated or interpolated. On failure WeatherUnavailable is raised."""
from __future__ import annotations
import logging, re, time
from datetime import date, datetime, timedelta, timezone
from typing import Callable
import httpx
from ..config import Settings, get_settings

log = logging.getLogger("rockfall.weather")
VARS = ["temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m"]
RANGES = {"temperature_c": (-90.0, 60.0), "relative_humidity_pct": (0.0, 100.0), "wind_speed_kmh": (0.0, 400.0), "precipitation_mm": (0.0, 500.0)}
FIELD = {"temperature_2m": "temperature_c", "relative_humidity_2m": "relative_humidity_pct", "wind_speed_10m": "wind_speed_kmh", "precipitation": "precipitation_mm"}
ARCHIVE_START = date(1940, 1, 1)
MAX_HISTORICAL_DAYS = 366

class WeatherValidationError(ValueError): pass
class WeatherUnavailable(RuntimeError): pass

def validate_coordinates(lat, lon):
    if lat is None or lon is None: raise WeatherValidationError("latitude and longitude are required")
    try: lat, lon = float(lat), float(lon)
    except (TypeError, ValueError): raise WeatherValidationError("latitude/longitude must be numbers")
    if not (-90 <= lat <= 90): raise WeatherValidationError(f"latitude {lat} outside [-90, 90]")
    if not (-180 <= lon <= 180): raise WeatherValidationError(f"longitude {lon} outside [-180, 180]")
    return lat, lon

def parse_date(s, name):
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s): raise WeatherValidationError(f"{name} must be YYYY-MM-DD")
    try: return date.fromisoformat(s)
    except ValueError: raise WeatherValidationError(f"{name} is not a valid calendar date")

def _utc(s: str) -> datetime:
    """Open-Meteo returns naive ISO strings in the requested timezone (we request UTC)."""
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)

def _clean(field, v, counters):
    if v is None: counters["missing"] += 1; return None
    try: v = float(v)
    except (TypeError, ValueError): counters["missing"] += 1; return None
    if v != v: counters["missing"] += 1; return None
    lo, hi = RANGES[field]
    if not (lo <= v <= hi): counters["discarded"] += 1; counters["missing"] += 1; return None
    return v

def parse_hourly(payload: dict, data_type: str):
    h = payload.get("hourly")
    if not isinstance(h, dict) or "time" not in h: raise WeatherUnavailable("unexpected response: no hourly block")
    times = h["time"]; n = len(times); c = {"missing": 0, "discarded": 0}; obs = []
    for var in VARS:
        if var in h and len(h[var]) != n: raise WeatherUnavailable(f"unexpected response: '{var}' length {len(h[var])} != time length {n}")
    for i, t in enumerate(times):
        o = {"observed_at": _utc(t), "data_type": data_type}
        for var in VARS:
            o[FIELD[var]] = _clean(FIELD[var], h[var][i] if var in h else None, c)
        obs.append(o)
    return obs, c

def parse_current(payload: dict):
    cur = payload.get("current")
    if not isinstance(cur, dict) or "time" not in cur: raise WeatherUnavailable("unexpected response: no current block")
    c = {"missing": 0, "discarded": 0}
    o = {"observed_at": _utc(cur["time"]), "data_type": "current"}
    for var in VARS: o[FIELD[var]] = _clean(FIELD[var], cur.get(var), c)
    return [o], c

class WeatherService:
    def __init__(self, settings: Settings | None = None, client: httpx.Client | None = None, clock: Callable[[], datetime] | None = None, sleep=time.sleep):
        self.s = settings or get_settings()
        self.client = client or httpx.Client(timeout=self.s.weather_timeout_seconds, headers={"User-Agent": "rockfall-prototype/0.1"})
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._sleep = sleep
        self._cache: dict[str, tuple[float, dict]] = {}
        self.last_success = self.last_error_time = self.last_error = None
        self._last_ok = None   # outcome of the most recent upstream call
        self._day = None; self._calls = 0

    # ---- low level ----
    def _budget(self):
        today = self.clock().date()
        if self._day != today: self._day, self._calls = today, 0
        if self._calls >= self.s.weather_daily_call_budget:
            raise WeatherUnavailable(f"local daily call budget ({self.s.weather_daily_call_budget}) reached; Open-Meteo free tier allows <10,000/day")
        self._calls += 1

    def calls_today(self):
        self._budget_reset(); return self._calls
    def _budget_reset(self):
        today = self.clock().date()
        if self._day != today: self._day, self._calls = today, 0

    def _fail(self, msg):
        self.last_error, self.last_error_time, self._last_ok = msg, self.clock(), False; log.warning("open-meteo failure: %s", msg); raise WeatherUnavailable(msg)

    def _get(self, url: str, params: dict, ttl: int):
        key = url + "?" + "&".join(f"{k}={params[k]}" for k in sorted(params))
        now = time.monotonic(); hit = self._cache.get(key)
        if hit and now - hit[0] < ttl: return hit[1], True
        self._budget(); last = None
        for attempt in range(self.s.weather_max_retries + 1):
            try:
                r = self.client.get(url, params=params)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                last = f"network error ({type(e).__name__})"
            else:
                if r.status_code == 429: self._fail("Open-Meteo rate limit (HTTP 429)")
                if 500 <= r.status_code < 600: last = f"Open-Meteo server error HTTP {r.status_code}"
                else:
                    try: data = r.json()
                    except ValueError: self._fail("response was not valid JSON")
                    if r.status_code >= 400 or (isinstance(data, dict) and data.get("error")):
                        self._fail(f"Open-Meteo rejected the request: {data.get('reason', r.status_code) if isinstance(data, dict) else r.status_code}")
                    self._cache[key] = (now, data); self.last_success = self.clock(); self._last_ok = True; return data, False
            if attempt < self.s.weather_max_retries: self._sleep(0.5 * (2 ** attempt))
        self._fail(last or "unknown error")

    def _base(self, lat, lon):
        return {"latitude": round(lat, 4), "longitude": round(lon, 4), "timezone": "UTC", "temperature_unit": "celsius", "wind_speed_unit": "kmh", "precipitation_unit": "mm"}

    # ---- public API ----
    def current(self, lat, lon):
        lat, lon = validate_coordinates(lat, lon)
        p = self._base(lat, lon) | {"current": ",".join(VARS)}
        data, cached = self._get(self.s.open_meteo_forecast_url, p, self.s.weather_cache_ttl_current_s)
        obs, c = parse_current(data); return obs, c, cached

    def forecast(self, lat, lon, days: int = 3):
        lat, lon = validate_coordinates(lat, lon)
        if not isinstance(days, int) or not (1 <= days <= 16): raise WeatherValidationError("forecast days must be an integer 1-16")
        p = self._base(lat, lon) | {"hourly": ",".join(VARS), "forecast_days": days}
        data, cached = self._get(self.s.open_meteo_forecast_url, p, self.s.weather_cache_ttl_forecast_s)
        obs, c = parse_hourly(data, "forecast"); return obs, c, cached

    def historical(self, lat, lon, start: str, end: str):
        lat, lon = validate_coordinates(lat, lon)
        d0, d1 = parse_date(start, "start_date"), parse_date(end, "end_date"); today = self.clock().date()
        if d0 > d1: raise WeatherValidationError("start_date must be on or before end_date")
        if d0 < ARCHIVE_START: raise WeatherValidationError("start_date before 1940-01-01 (archive start)")
        if d1 > today: raise WeatherValidationError("end_date is in the future; use the forecast endpoint")
        if (d1 - d0).days + 1 > MAX_HISTORICAL_DAYS: raise WeatherValidationError(f"date range exceeds {MAX_HISTORICAL_DAYS} days")
        p = self._base(lat, lon) | {"hourly": ",".join(VARS), "start_date": start, "end_date": end}
        data, cached = self._get(self.s.open_meteo_archive_url, p, self.s.weather_cache_ttl_historical_s)
        obs, c = parse_hourly(data, "historical"); return obs, c, cached

    def recent_hours(self, lat, lon, past_days: int = 2):
        """Hourly values for the past `past_days` days up to now (from the forecast API's analysis/short-range data). Used for feature windows."""
        lat, lon = validate_coordinates(lat, lon)
        p = self._base(lat, lon) | {"hourly": ",".join(VARS), "past_days": past_days, "forecast_days": 1}
        data, cached = self._get(self.s.open_meteo_forecast_url, p, self.s.weather_cache_ttl_current_s)
        obs, c = parse_hourly(data, "current"); now = self.clock()
        obs = [o for o in obs if o["observed_at"] <= now]       # hours after 'now' are forecasts: excluded here
        return obs, c, cached

    def status(self, probe: bool = False, probe_point=None):
        probed = False
        if probe:
            try: self.current(*probe_point); probed = True
            except WeatherUnavailable: probed = True
        self._budget_reset()
        if self._last_ok is None: st = "unknown"
        elif not self._last_ok: st = "unavailable"          # most recent upstream call failed
        elif self.last_error_time and (self.clock() - self.last_error_time).total_seconds() < 3600: st = "degraded"   # recovered, but failed within the last hour
        else: st = "ok"
        return dict(service_status=st, last_success_utc=self.last_success, last_error_utc=self.last_error_time, last_error=self.last_error,
                    calls_today_utc=self._calls, daily_budget=self.s.weather_daily_call_budget, cache_entries=len(self._cache), probe_performed=probed)

def compute_weather_features(observations: list[dict], at: datetime, rain_window_h: int = 24, min_rain_coverage: float = 0.8) -> dict:
    """Feature definitions used by the XGBoost model (kept here so training and inference share them):
      temperature / humidity / wind = value of the hourly observation at `at` (floored to the hour, must exist, else None)
      rainfall = SUM of hourly precipitation (mm) over the `rain_window_h` hours ending at `at` (inclusive);
                 None unless >= min_rain_coverage of those hours have non-null values.
    Returns values plus 'complete' and reasons. Never imputes."""
    at = at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    by_t = {o["observed_at"]: o for o in observations}
    now_o = by_t.get(at); notes = []
    out = {"temperature_c": None, "relative_humidity_pct": None, "wind_speed_kmh": None, "rainfall_mm": None}
    if now_o is None: notes.append("no observation at requested hour")
    else:
        for k in ("temperature_c", "relative_humidity_pct", "wind_speed_kmh"):
            out[k] = now_o.get(k)
            if out[k] is None: notes.append(f"{k} missing")
    hrs = [at - timedelta(hours=i) for i in range(rain_window_h)]
    vals = [by_t[t]["precipitation_mm"] for t in hrs if t in by_t and by_t[t].get("precipitation_mm") is not None]
    if len(vals) >= min_rain_coverage * rain_window_h: out["rainfall_mm"] = round(sum(vals), 3)
    else: notes.append(f"rainfall window coverage {len(vals)}/{rain_window_h} below {min_rain_coverage:.0%}")
    out["complete"] = all(out[k] is not None for k in ("temperature_c", "relative_humidity_pct", "wind_speed_kmh", "rainfall_mm"))
    out["notes"] = notes; out["feature_time_utc"] = at; return out

_service: WeatherService | None = None
def get_weather_service() -> WeatherService:
    global _service
    if _service is None: _service = WeatherService()
    return _service
