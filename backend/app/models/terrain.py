from datetime import datetime
from sqlalchemy import Integer, String, Float, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base
from .zone import utcnow

class TerrainObservation(Base):
    __tablename__ = "terrain_observations"
    __table_args__ = (UniqueConstraint("zone_id", "source", name="uq_terrain_zone_source"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_id: Mapped[str] = mapped_column(String(16), ForeignKey("monitoring_zones.zone_id", ondelete="CASCADE"), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)                    # e.g. 'Copernicus GLO-30 DSM, Horn slope'
    elevation_mean_m: Mapped[float | None] = mapped_column(Float)
    elevation_min_m: Mapped[float | None] = mapped_column(Float)
    elevation_max_m: Mapped[float | None] = mapped_column(Float)
    relief_m: Mapped[float | None] = mapped_column(Float)
    slope_mean_deg: Mapped[float | None] = mapped_column(Float)
    slope_p90_deg: Mapped[float | None] = mapped_column(Float)
    slope_max_deg: Mapped[float | None] = mapped_column(Float)
    aspect_circular_mean_deg: Mapped[float | None] = mapped_column(Float)
    n_pixels: Mapped[int | None] = mapped_column(Integer)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
