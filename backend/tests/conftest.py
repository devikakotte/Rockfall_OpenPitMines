"""Shared test helpers. ALL weather numbers here are SYNTHETIC test fixtures, not real observations."""
import os, sys
os.environ["DATABASE_URL"] = ""      # tests never touch a developer's real database configured in .env
os.environ.pop("ZONES_GEOJSON_PATH", None)
from datetime import datetime, timezone, timedelta
from pathlib import Path
import httpx, pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import Settings
from app.services.weather import WeatherService

NOW = datetime(2026, 10, 30, 9, 30, tzinfo=timezone.utc)

def hourly_payload(start="2026-10-29T00:00", n=24, precip=0.2, nulls=()):
    t0 = datetime.fromisoformat(start)
    times = [(t0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(n)]
    def col(f): return [None if i in nulls else f(i) for i in range(n)]
    return {"latitude": 18.75, "longitude": 79.5, "hourly": {"time": times, "temperature_2m": col(lambda i: 20 + i * 0.5), "relative_humidity_2m": col(lambda i: 50 + i % 40),
            "precipitation": col(lambda i: precip), "wind_speed_10m": col(lambda i: 5.0 + i * 0.1)}}

def current_payload():
    return {"current": {"time": "2026-10-30T09:00", "interval": 900, "temperature_2m": 30.1, "relative_humidity_2m": 55, "precipitation": 0.0, "wind_speed_10m": 7.2}}

class Recorder:
    def __init__(self, responder): self.responder, self.requests = responder, []
    def __call__(self, request: httpx.Request):
        self.requests.append(request); return self.responder(request)

def make_service(responder, **over):
    rec = Recorder(responder)
    s = Settings(database_url="", **over)
    svc = WeatherService(settings=s, client=httpx.Client(transport=httpx.MockTransport(rec)), clock=lambda: NOW, sleep=lambda x: None)
    return svc, rec

def ok_json(payload): return lambda req: httpx.Response(200, json=payload)

# ======================= Stage 6 fixtures =======================
import io, os
from PIL import Image

def jpeg_bytes(w=320, h=240, fmt="JPEG"):
    im = Image.new("RGB", (w, h)); px = im.load()
    for x in range(w):
        for y in range(h): px[x, y] = (x % 256, y % 256, (x + y) % 256)
    b = io.BytesIO(); im.save(b, fmt); return b.getvalue()

class StubDetector:
    """TEST STUB ONLY - stands in for YOLO (PyTorch cannot be installed in the build sandbox). Never used by the app."""
    model_name = "STUB detector (tests only)"
    def __init__(self, dets=None): self.dets = dets if dets is not None else [
        dict(class_id=2, class_name="rockfall", confidence=0.60, bbox_xyxy=[10, 10, 120, 100]), dict(class_id=2, class_name="rockfall", confidence=0.40, bbox_xyxy=[150, 80, 250, 200]),
        dict(class_id=1, class_name="loose_rock", confidence=0.50, bbox_xyxy=[30, 120, 90, 180])]
    def detect(self, path, conf):
        assert os.path.isfile(path)
        with Image.open(path) as im: w, h = im.size
        sx, sy = w / 320, h / 240       # fixture boxes are defined for 320x240; scale them so they always lie inside the actual image (as real YOLO output does)
        dets = [dict(d, bbox_xyxy=[d["bbox_xyxy"][0] * sx, d["bbox_xyxy"][1] * sy, d["bbox_xyxy"][2] * sx, d["bbox_xyxy"][3] * sy]) for d in self.dets if d["confidence"] >= conf]
        return dict(detections=dets, counts={}, avg_confidence=None, image_size=[w, h], inference_ms=1.0, model_name=self.model_name)

class UnavailableDetector:
    def detect(self, path, conf):
        from app.services.detector import ModelUnavailable; raise ModelUnavailable("YOLO weights not found (test)")

TEST_DB = os.environ.get("TEST_DATABASE_URL", "sqlite://")

@pytest.fixture
def api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import database
    from app.config import get_settings
    from app.main import app
    from app.services import weather as W, zones as Z, detector as D, risk as R
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage")); monkeypatch.setenv("MAX_UPLOAD_MB", "2"); get_settings.cache_clear(); Z.clear_cache()
    database.configure(TEST_DB); database.Base.metadata.drop_all(database._engine); database.init_db()
    s = database._Session(); Z.seed_zones(s); s.close()
    svc, rec = make_service(ok_json(hourly_payload(start="2026-10-28T00:00", n=72, precip=0.2)))
    state = type("S", (), {})(); state.svc, state.rec = svc, rec
    app.dependency_overrides[W.get_weather_service] = lambda: state.svc; app.dependency_overrides[D.get_detector] = lambda: StubDetector()
    R.reset_model_cache(); c = TestClient(app); c.state_ = state; c.app_ = app
    yield c
    app.dependency_overrides.clear()
    if database._engine is None: database.configure(TEST_DB)      # a test may have disabled the DB; restore it to clean up
    database.Base.metadata.drop_all(database._engine); database.configure(""); get_settings.cache_clear(); R.reset_model_cache()
