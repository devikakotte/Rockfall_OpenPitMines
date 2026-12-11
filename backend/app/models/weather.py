from datetime import datetime
from sqlalchemy import Integer, String, Float, DateTime, ForeignKey, Index, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base
from .zone import utcnow

class WeatherObservation(Base):
    __tablename__ = "weather_observations"
    __table_args__ = (
        UniqueConstraint("zone_id", "observed_at", "data_type", name="uq_weather_zone_time_type"),
        CheckConstraint("data_type in ('historical','current','forecast')", name="ck_weather_data_type"),
        CheckConstraint("relative_humidity_pct is null or (relative_humidity_pct >= 0 and relative_humidity_pct <= 100)", name="ck_weather_rh"),
        Index("ix_weather_zone_time", "zone_id", "observed_at"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_id: Mapped[str] = mapped_column(String(16), ForeignKey("monitoring_zones.zone_id", ondelete="CASCADE"), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)   # UTC
    data_type: Mapped[str] = mapped_column(String(12), nullable=False)                       # historical | current | forecast
    temperature_c: Mapped[float | None] = mapped_column(Float)
    relative_humidity_pct: Mapped[float | None] = mapped_column(Float)
    wind_speed_kmh: Mapped[float | None] = mapped_column(Float)
    precipitation_mm: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="open-meteo")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
