"""Builds the 10-feature vector from pipeline outputs, using the exact definitions in configs/feature_config.json.
Inputs must refer to the SAME zone and the SAME observation time. Never imputes: raises if anything required is missing."""
import math
CLASSES = ("crack", "loose_rock", "rockfall")
DEFAULT_MIN_CONF = 0.25     # feature definition: only detections with confidence >= 0.25 count (see configs/feature_config.json)

class IncompleteInputs(ValueError): pass

def build_features(detection: dict, terrain: dict, weather: dict, min_confidence: float = DEFAULT_MIN_CONF) -> dict:
    """detection: output of ml/yolo/inference/predict.py::detect()[0]  (needs 'counts' and 'detections')
       terrain  : zone terrain features (elevation_mean_m, slope_mean_deg)  from terrain/outputs/zone_terrain_features.csv
       weather  : output of backend.app.services.weather.compute_weather_features (complete == True required)"""
    problems = []
    if not detection or "counts" not in detection: problems.append("detection result missing")
    if not weather or not weather.get("complete"): problems.append("weather features incomplete: " + "; ".join((weather or {}).get("notes", ["no weather"])))
    for k in ("elevation_mean_m", "slope_mean_deg"):
        v = (terrain or {}).get(k)
        if v is None or (isinstance(v, float) and math.isnan(v)): problems.append(f"terrain {k} missing")
    if problems: raise IncompleteInputs("; ".join(problems))
    dets = [d for d in detection.get("detections", []) if d["class_name"] in CLASSES and d["confidence"] >= min_confidence]   # low-confidence boxes never enter the features
    counts = {c: int(sum(d["class_name"] == c for d in dets)) for c in CLASSES}
    avg = round(sum(d["confidence"] for d in dets) / len(dets), 4) if dets else 0.0
    return dict(crack_count=counts["crack"], loose_rock_count=counts["loose_rock"], rockfall_count=counts["rockfall"], avg_confidence=avg,
                elevation_m=float(terrain["elevation_mean_m"]), slope_deg=float(terrain["slope_mean_deg"]), rainfall_24h_mm=float(weather["rainfall_mm"]),
                temperature_c=float(weather["temperature_c"]), relative_humidity_pct=float(weather["relative_humidity_pct"]), wind_speed_kmh=float(weather["wind_speed_kmh"]))
