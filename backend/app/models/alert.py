from datetime import datetime
from sqlalchemy import Integer, String, DateTime, ForeignKey, Index, CheckConstraint, Text
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base, JsonType
from .zone import utcnow

DISCLAIMER = ("PROTOTYPE ALERT from an EXPERIMENTAL model trained on synthetic labels. Not a certified mine-safety warning. "
              "Professional geotechnical review is required before any operational decision.")

class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (CheckConstraint("risk_level in ('Low','Moderate','High')", name="ck_alert_level"),
                      CheckConstraint("status in ('open','acknowledged','resolved')", name="ck_alert_status"), Index("ix_alert_zone_status", "zone_id", "status"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_code: Mapped[str] = mapped_column(String(24), nullable=False, unique=True)
    zone_id: Mapped[str] = mapped_column(String(16), ForeignKey("monitoring_zones.zone_id", ondelete="CASCADE"), nullable=False)
    risk_prediction_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("risk_predictions.id", ondelete="SET NULL"))
    risk_level: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(14), nullable=False, default="open")
    evidence: Mapped[dict] = mapped_column(JsonType, nullable=False)
    occurrences: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False, default=DISCLAIMER)
