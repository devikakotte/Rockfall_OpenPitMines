from datetime import datetime
from sqlalchemy import Integer, String, Float, DateTime, ForeignKey, Index, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from ..database import Base, JsonType
from .zone import utcnow

class UploadedImage(Base):
    __tablename__ = "uploaded_images"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_id: Mapped[str | None] = mapped_column(String(16), ForeignKey("monitoring_zones.zone_id", ondelete="SET NULL"), index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)   # random name; the client filename is never used on disk
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

class DetectionResult(Base):
    __tablename__ = "detection_results"
    __table_args__ = (CheckConstraint("crack_count >= 0 and loose_rock_count >= 0 and rockfall_count >= 0", name="ck_det_counts"),
                      Index("ix_det_zone_time", "zone_id", "created_at"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    image_id: Mapped[int] = mapped_column(Integer, ForeignKey("uploaded_images.id", ondelete="CASCADE"), nullable=False, index=True)
    zone_id: Mapped[str | None] = mapped_column(String(16), ForeignKey("monitoring_zones.zone_id", ondelete="SET NULL"))
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    conf_threshold: Mapped[float] = mapped_column(Float, nullable=False)
    crack_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    loose_rock_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rockfall_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)     # 0.0 = no detections
    detections: Mapped[list] = mapped_column(JsonType, nullable=False)
    inference_ms: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
