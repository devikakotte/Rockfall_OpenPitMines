"""Shared, transparent rule-based scoring used ONLY to create experimental synthetic labels (and in tests)."""
from pathlib import Path
import numpy as np, pandas as pd, yaml

CFG_PATH = Path(__file__).resolve().parents[1] / "configs" / "risk_rules.yaml"
def load_rules(path=CFG_PATH): return yaml.safe_load(open(path))
def _ramp(x, lo, hi): return np.clip((np.asarray(x, float) - lo) / (hi - lo), 0.0, 1.0)

def components(df: pd.DataFrame, cfg=None) -> pd.DataFrame:
    r = (cfg or load_rules())["rule"]; d = r["detection"]
    raw = sum(d["weights"][k] * np.minimum(df[k].to_numpy(float), d["caps"][k]) for k in d["weights"])
    mx = sum(d["weights"][k] * d["caps"][k] for k in d["weights"])
    cs = d["confidence_scaling"]; has = (df[list(d["weights"])].sum(axis=1) > 0).to_numpy()
    s_det = np.where(has, (raw / mx) * (cs["base"] + cs["slope"] * df["avg_confidence"].to_numpy(float)), 0.0)
    return pd.DataFrame({"s_detection": s_det, "s_slope": _ramp(df["slope_deg"], r["slope"]["start_deg"], r["slope"]["full_deg"]),
                         "s_rain": _ramp(df["rainfall_24h_mm"], r["rain"]["start_mm"], r["rain"]["full_mm"]),
                         "s_humidity": _ramp(df["relative_humidity_pct"], r["humidity"]["start_pct"], r["humidity"]["full_pct"]),
                         "s_wind": _ramp(df["wind_speed_kmh"], r["wind"]["start_kmh"], r["wind"]["full_kmh"])}, index=df.index)

def score(df, cfg=None) -> np.ndarray:
    cfg = cfg or load_rules(); r = cfg["rule"]; c = components(df, cfg); w = r["weights"]
    return (w["detection"] * c.s_detection + w["slope"] * c.s_slope + w["rain"] * c.s_rain + w["humidity"] * c.s_humidity + w["wind"] * c.s_wind
            + r["rain_slope_interaction"] * c.s_rain * c.s_slope).to_numpy()

def label(score_arr, cfg=None) -> np.ndarray:
    t = (cfg or load_rules())["rule"]["thresholds"]
    return np.where(score_arr >= t["high"], 2, np.where(score_arr >= t["moderate"], 1, 0)).astype(int)
