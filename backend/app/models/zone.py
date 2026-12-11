from datetime import datetime, timezone
from sqlalchemy import String, Float, Boolean, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base, JsonType

def utcnow(): return datetime.now(timezone.utc)

class MonitoringZone(Base):
    __tablename__ = "monitoring_zones"
    zone_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    geometry_geojson: Mapped[dict] = mapped_column(JsonType, nullable=False)
    centroid_lat: Mapped[float] = mapped_column(Float, nullable=False)
    centroid_lon: Mapped[float] = mapped_column(Float, nullable=False)
    elevation_mean_m: Mapped[float | None] = mapped_column(Float)
    slope_mean_deg: Mapped[float | None] = mapped_column(Float)
    is_illustrative: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    selection_basis: Mapped[str | None] = mapped_column(String(64))
    notes: Mapped[str | None] = mapped_column(Text)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
