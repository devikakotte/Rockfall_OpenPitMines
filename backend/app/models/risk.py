from datetime import datetime
from sqlalchemy import Integer, String, DateTime, ForeignKey, Index, CheckConstraint, Text
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base, JsonType
from .zone import utcnow

class RiskPrediction(Base):
    __tablename__ = "risk_predictions"
    __table_args__ = (CheckConstraint("risk_level in (0,1,2)", name="ck_risk_level"), CheckConstraint("input_source in ('pipeline','manual')", name="ck_risk_source"),
                      Index("ix_risk_zone_time", "zone_id", "created_at"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_id: Mapped[str] = mapped_column(String(16), ForeignKey("monitoring_zones.zone_id", ondelete="CASCADE"), nullable=False)
    detection_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("detection_results.id", ondelete="SET NULL"))
    input_source: Mapped[str] = mapped_column(String(12), nullable=False)             # pipeline = detection+DEM+Open-Meteo ; manual = caller-supplied features
    weather_feature_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    features: Mapped[dict] = mapped_column(JsonType, nullable=False)
    risk_level: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_class: Mapped[str] = mapped_column(String(10), nullable=False)
    probabilities: Mapped[dict] = mapped_column(JsonType, nullable=False)
    top_factors: Mapped[list] = mapped_column(JsonType, nullable=False)
    out_of_range: Mapped[list] = mapped_column(JsonType, nullable=False)
    model_file: Mapped[str] = mapped_column(String(128), nullable=False)
    model_status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
