from datetime import datetime
from sqlalchemy import Integer, String, DateTime, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base, JsonType
from .zone import utcnow

REPORT_TYPES = ("detection", "zone_risk", "weather_summary", "alert_history", "model_evaluation")

class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (CheckConstraint("report_type in ('detection','zone_risk','weather_summary','alert_history','model_evaluation')", name="ck_report_type"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_code: Mapped[str] = mapped_column(String(24), nullable=False, unique=True)
    report_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    parameters: Mapped[dict] = mapped_column(JsonType, nullable=False)
    content: Mapped[dict] = mapped_column(JsonType, nullable=False)     # {columns, rows, summary, notes}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
