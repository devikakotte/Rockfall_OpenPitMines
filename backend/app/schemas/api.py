from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator

class DetectPredictRequest(BaseModel):
    image_id: int = Field(gt=0)
    conf: Optional[float] = Field(None, ge=0.05, le=0.95, description="confidence threshold (default 0.25, the value the risk model was defined with)")

class DetectionBox(BaseModel):
    class_id: int; class_name: str; confidence: float; bbox_xyxy: list[float]

class UploadResponse(BaseModel):
    image_id: int; zone_id: Optional[str]; width: int; height: int; size_bytes: int; sha256: str; uploaded_at: datetime; preview_url: str

class DetectionResponse(BaseModel):
    detection_id: int; image_id: int; zone_id: Optional[str]; model_name: str; conf_threshold: float
    counts: dict[str, int]; avg_confidence: float; n_detections: int; detections: list[DetectionBox]; inference_ms: Optional[float]
    created_at: datetime; annotated_url: str; image_size: list[int]
    feature_confidence_threshold: float = 0.25
    counts_at_feature_threshold: dict[str, int] = {}
    feature_note: Optional[str] = None
    notice: str = "Experimental YOLO model (test mAP50 about 0.16; crack class not learned). Detections are indicative only."

class RiskPredictRequest(BaseModel):
    zone_id: str
    mode: Literal["pipeline", "manual"] = "pipeline"
    detection_id: Optional[int] = Field(None, gt=0)
    features: Optional[dict[str, float]] = Field(None, description="manual mode only: all 10 model features")
    generate_alert: bool = True
    @field_validator("zone_id")
    @classmethod
    def _z(cls, v): return v.strip().upper()

class RiskPredictionOut(BaseModel):
    prediction_id: int; zone_id: str; input_source: str; risk_level: int; risk_class: str; probabilities: dict[str, float]; features_used: dict[str, float]
    top_contributing_factors: list[dict]; out_of_training_range: list[dict]; explanation: str; model_status: str; labels_are_synthetic: bool = True
    created_at: datetime; weather_feature_time: Optional[datetime] = None; detection_id: Optional[int] = None
    alert: Optional[dict] = None; alert_deduplicated: Optional[bool] = None

class AlertStatusUpdate(BaseModel):
    status: Literal["acknowledged", "resolved"]
    note: Optional[str] = Field(None, max_length=2000)

class ReportGenerateRequest(BaseModel):
    report_type: Literal["detection", "zone_risk", "weather_summary", "alert_history", "model_evaluation"]
    zone_id: Optional[str] = None
    start: Optional[datetime] = None
    end: Optional[datetime] = None
