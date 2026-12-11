from functools import lru_cache
from pathlib import Path
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
PATH_FIELDS = ("zones_geojson_path", "storage_dir", "yolo_weights_path", "xgb_dir", "terrain_dir", "reports_dir")

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = ""                      # empty -> storage disabled
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"
    weather_timeout_seconds: float = 10.0
    weather_max_retries: int = 2
    weather_cache_ttl_current_s: int = 600
    weather_cache_ttl_forecast_s: int = 1800
    weather_cache_ttl_historical_s: int = 86400
    weather_daily_call_budget: int = 5000       # stay well below Open-Meteo free limit (10,000/day)
    zones_geojson_path: str = str(REPO_ROOT / "terrain/outputs/zones_illustrative.geojson")
    storage_dir: str = str(REPO_ROOT / "backend/storage")
    max_upload_mb: int = 10
    max_image_pixels: int = 50_000_000
    yolo_weights_path: str = str(REPO_ROOT / "ml/yolo/weights/best.pt")
    yolo_conf: float = 0.25
    xgb_dir: str = str(REPO_ROOT / "ml/xgboost")
    terrain_dir: str = str(REPO_ROOT / "terrain/outputs")
    reports_dir: str = str(REPO_ROOT / "reports")
    alert_min_level: str = "Moderate"        # Low | Moderate | High : lowest predicted class that raises an alert
    alert_dedup_hours: int = 6
    detection_max_age_hours: int = 24
    # APPROXIMATE Ramagundam-area point, used only for the optional status probe when no zone is available
    default_probe_lat: float = 18.75
    default_probe_lon: float = 79.47

    @model_validator(mode="after")
    def _resolve_paths(self):
        for f in PATH_FIELDS:
            p = Path(getattr(self, f))
            if not p.is_absolute(): setattr(self, f, str((BACKEND_DIR / p).resolve()))   # relative paths are relative to backend/
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

@lru_cache
def get_settings() -> Settings:
    return Settings()
