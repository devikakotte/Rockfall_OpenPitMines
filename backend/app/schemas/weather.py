from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field

DataType = Literal["historical", "current", "forecast"]
ATTRIBUTION = "Weather data by Open-Meteo.com"
ATTRIBUTION_URL = "https://open-meteo.com/"
LICENSE = "CC BY 4.0 (Open-Meteo free API: non-commercial use)"

class Observation(BaseModel):
    observed_at: datetime = Field(description="UTC timestamp")
    data_type: DataType
    temperature_c: Optional[float] = None
    relative_humidity_pct: Optional[float] = None
    wind_speed_kmh: Optional[float] = None
    precipitation_mm: Optional[float] = None

class Location(BaseModel):
    latitude: float
    longitude: float
    zone_id: Optional[str] = None
    zone_name: Optional[str] = None
    coordinates_are_illustrative: Optional[bool] = None

class Quality(BaseModel):
    n_observations: int
    n_missing_values: int = Field(description="count of null variable values (never filled in)")
    n_out_of_range_discarded: int = 0
    notes: list[str] = []

class WeatherResponse(BaseModel):
    status: Literal["ok"] = "ok"
    source: str = "Open-Meteo"
    attribution: str = ATTRIBUTION
    attribution_url: str = ATTRIBUTION_URL
    license: str = LICENSE
    data_type: DataType
    location: Location
    timezone: str = "UTC"
    units: dict[str, str] = {"temperature_c": "°C", "relative_humidity_pct": "%", "wind_speed_kmh": "km/h", "precipitation_mm": "mm"}
    retrieved_at_utc: datetime
    cached: bool
    observations: list[Observation]
    quality: Quality
    stored: bool = False
    storage_note: Optional[str] = None

class WeatherUnavailable(BaseModel):
    status: Literal["unavailable"] = "unavailable"
    detail: str
    retry_hint: str = "Open-Meteo could not be reached or returned an error. No weather values are shown or stored."

class WeatherStatus(BaseModel):
    service_status: Literal["ok", "degraded", "unavailable", "unknown"]
    last_success_utc: Optional[datetime]
    last_error_utc: Optional[datetime]
    last_error: Optional[str]
    calls_today_utc: int
    daily_budget: int
    cache_entries: int
    probe_performed: bool
    database_configured: bool
    attribution: str = ATTRIBUTION
    attribution_url: str = ATTRIBUTION_URL
    free_tier_limits: str = "Open-Meteo free API: non-commercial only; <10,000 calls/day, 5,000/hour, 600/minute"
