"""YOLO detector wrapper. Never returns fake detections: raises ModelUnavailable when weights or ultralytics are missing."""
import importlib.util, io, logging, time
from pathlib import Path
from PIL import Image, ImageDraw
from ..config import get_settings

log = logging.getLogger("rockfall.detector")
class ModelUnavailable(RuntimeError): pass
COLORS = {"crack": "#e53935", "loose_rock": "#fb8c00", "rockfall": "#1e88e5"}

class YoloDetector:
    model_name = "yolov8s (fine-tuned, EXPERIMENTAL)"
    def __init__(self, weights: str | None = None): self.weights = Path(weights or get_settings().yolo_weights_path); self._model = None; self._mod = None
    def _load(self):
        if self._model is not None: return
        if not self.weights.is_file(): raise ModelUnavailable(f"YOLO weights not found at {self.weights}. Place best.pt there (see README).")
        try:
            spec = importlib.util.spec_from_file_location("yolo_predict", Path(get_settings().xgb_dir).parent / "yolo/inference/predict.py")
            mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); self._model = mod.load_model(str(self.weights)); self._mod = mod
        except ModuleNotFoundError as e: raise ModelUnavailable(f"YOLO dependency missing: {e.name}. Install ultralytics (pip install ultralytics).")
        except Exception as e: raise ModelUnavailable(f"YOLO model could not be loaded: {type(e).__name__}: {e}")
    def available(self) -> tuple[bool, str]:
        try: self._load(); return True, "loaded"
        except ModelUnavailable as e: return False, str(e)
    def detect(self, image_path: str, conf: float) -> dict:
        self._load(); t = time.perf_counter()
        try: res, _ = self._mod.detect(self._model, image_path, conf=conf)
        except Exception as e: raise ModelUnavailable(f"YOLO inference failed: {type(e).__name__}: {e}")
        res["inference_ms"] = round((time.perf_counter() - t) * 1000, 1); res["model_name"] = self.model_name; return res

_detector = None
def get_detector():
    global _detector
    if _detector is None: _detector = YoloDetector()
    return _detector

def annotate_jpeg(image_path: Path, detections: list[dict]) -> bytes:
    im = Image.open(image_path).convert("RGB"); d = ImageDraw.Draw(im); lw = max(2, im.width // 300)
    for det in detections:
        x1, y1, x2, y2 = det["bbox_xyxy"]; col = COLORS.get(det["class_name"], "#ffffff"); d.rectangle([x1, y1, x2, y2], outline=col, width=lw)
        label = f"{det['class_name']} {det['confidence']:.2f}"; tw = d.textlength(label); d.rectangle([x1, max(0, y1 - 14), x1 + tw + 6, y1], fill=col); d.text((x1 + 3, max(0, y1 - 13)), label, fill="white")
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=90); return buf.getvalue()
