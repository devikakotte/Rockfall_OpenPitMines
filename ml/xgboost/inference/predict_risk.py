"""Risk inference for the EXPERIMENTAL XGBoost model. Strict validation, no imputation, no fake output.
Raises ModelUnavailable if model files are missing and FeatureValidationError for missing/invalid inputs."""
import json, math
from pathlib import Path
import numpy as np

ML = Path(__file__).resolve().parents[1]
MODEL_STATUS = "EXPERIMENTAL: trained on SYNTHETIC rule-derived labels; not validated; not a certified mine-safety warning. Professional geotechnical review required."

class ModelUnavailable(RuntimeError): pass
class FeatureValidationError(ValueError):
    def __init__(self, problems): self.problems = problems; super().__init__("; ".join(problems))

class RiskModel:
    def __init__(self, model_path=None, config_path=None):
        cp = Path(config_path or ML / "configs/feature_config.json")
        if not cp.is_file(): raise ModelUnavailable(f"feature config not found: {cp}")
        self.cfg = json.loads(cp.read_text()); mp = Path(model_path or ML / "models" / self.cfg["model_file"])
        if not mp.is_file(): raise ModelUnavailable(f"XGBoost model not found: {mp}. Run ml/xgboost/training/train_risk_model.py")
        import xgboost as xgb
        self._xgb = xgb; self.model = xgb.XGBClassifier(); self.model.load_model(str(mp))
        self.features = self.cfg["features"]; self.classes = {int(k): v for k, v in self.cfg["classes"].items()}

    def validate(self, feats: dict) -> dict:
        c = self.cfg; probs = []; clean = {}
        for f in self.features:
            v = feats.get(f)
            if v is None or (isinstance(v, float) and math.isnan(v)): probs.append(f"missing: {f}"); continue
            if isinstance(v, bool) or not isinstance(v, (int, float, np.integer, np.floating)): probs.append(f"{f} must be numeric"); continue
            v = float(v); lo, hi = c["hard_valid_ranges"][f]
            if not math.isfinite(v) or not (lo <= v <= hi): probs.append(f"{f}={v} outside valid range [{lo}, {hi}]"); continue
            if f in c["integer_features"] and v != int(v): probs.append(f"{f} must be a whole number"); continue
            clean[f] = v
        extra = sorted(set(feats) - set(self.features))
        if extra: probs.append(f"unexpected features: {extra}")
        if not probs:
            tot = sum(clean[k] for k in c["integer_features"])
            if tot == 0 and clean["avg_confidence"] != 0: probs.append("avg_confidence must be 0 when there are no detections")
            if tot > 0 and clean["avg_confidence"] == 0: probs.append("avg_confidence must be > 0 when detections exist")
        if probs: raise FeatureValidationError(probs)
        return clean

    def predict(self, feats: dict) -> dict:
        x = self.validate(feats); X = np.array([[x[f] for f in self.features]], dtype=float)
        p = self.model.predict_proba(X)[0]; k = int(p.argmax())
        contrib = self.model.get_booster().predict(self._xgb.DMatrix(X, feature_names=self.features), pred_contribs=True)[0][k][:-1]
        order = np.argsort(-contrib)
        top = [dict(feature=self.features[i], value=x[self.features[i]], contribution_log_odds=round(float(contrib[i]), 4)) for i in order[:3] if contrib[i] > 0]
        ood = [dict(feature=f, value=x[f], training_min=t["min"], training_max=t["max"]) for f in self.features for t in [self.cfg["training_ranges"][f]] if not (t["min"] <= x[f] <= t["max"])]
        return dict(risk_level=k, risk_class=self.classes[k], probabilities={self.classes[i]: round(float(p[i]), 4) for i in range(len(p))}, features_used=x,
                    top_contributing_factors=top, out_of_training_range=ood, model_status=MODEL_STATUS, labels_are_synthetic=True,
                    model_file=self.cfg["model_file"], dataset_sha256=self.cfg["training"]["dataset_sha256"][:12],
                    explanation=("Prediction reflects the experimental model's learned synthetic rule. Factors pushing toward this class: " + (", ".join(f"{t['feature']}={t['value']:g}" for t in top) or "none dominant") + "."))
