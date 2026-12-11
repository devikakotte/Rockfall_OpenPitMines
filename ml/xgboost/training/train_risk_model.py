"""Train the EXPERIMENTAL XGBoost risk classifier on the SYNTHETIC dataset and write model + evaluation artefacts.
Run from ml/xgboost/training:  python train_risk_model.py
All scores produced here measure agreement with the synthetic labelling rule, NOT real-world predictive accuracy."""
import hashlib, json, platform
from pathlib import Path
import numpy as np, pandas as pd, xgboost as xgb, sklearn, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, f1_score, log_loss, classification_report, confusion_matrix, cohen_kappa_score)
from sklearn.inspection import permutation_importance
from sklearn.utils.class_weight import compute_sample_weight
import risk_rules as R

ML = Path(__file__).resolve().parents[1]; ROOT = ML.parents[1]; cfg = R.load_rules(); F = cfg["features"]; CL = [cfg["classes"][i] for i in range(3)]
DATA = ML / "data/synthetic/synthetic_risk_dataset_EXPERIMENTAL.csv"; REP = ROOT / "reports/xgboost"; REP.mkdir(parents=True, exist_ok=True)
df = pd.read_csv(DATA); assert df.is_synthetic.all(), "refusing to train: dataset contains rows not flagged synthetic"
tr, va, te = (df[df.split == s] for s in ("train", "val", "test"))
assert not (set(tr.terrain_block_id) & set(te.terrain_block_id)) and not (set(tr.terrain_block_id) & set(va.terrain_block_id)) and not (set(va.terrain_block_id) & set(te.terrain_block_id))
PARAMS = dict(objective="multi:softprob", n_estimators=600, max_depth=4, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8, min_child_weight=3,
              reg_lambda=1.0, tree_method="hist", early_stopping_rounds=40, eval_metric="mlogloss", random_state=42, n_jobs=1)
m = xgb.XGBClassifier(**PARAMS)
m.fit(tr[F], tr.label, sample_weight=compute_sample_weight("balanced", tr.label), eval_set=[(va[F], va.label)], sample_weight_eval_set=[compute_sample_weight("balanced", va.label)], verbose=False)
print("best iteration:", m.best_iteration, "of", PARAMS["n_estimators"])

def evaluate(d, name):
    p = m.predict_proba(d[F]); y = d.label.to_numpy(); yp = p.argmax(1); yc = d.label_clean.to_numpy()
    return dict(split=name, n=int(len(d)), accuracy=accuracy_score(y, yp), balanced_accuracy=balanced_accuracy_score(y, yp), macro_f1=f1_score(y, yp, average="macro"),
                cohen_kappa=cohen_kappa_score(y, yp), log_loss=log_loss(y, p, labels=[0, 1, 2]), agreement_with_clean_rule_accuracy=accuracy_score(yc, yp),
                majority_class_baseline_accuracy=float((y == pd.Series(y).mode()[0]).mean()),
                max_attainable_accuracy_given_label_noise=float(1 - d.label_was_noised.mean()))
res = {n: evaluate(d, n) for n, d in (("train", tr), ("val", va), ("test", te))}
yt, pt = te.label.to_numpy(), m.predict(te[F]); cm = confusion_matrix(yt, pt, labels=[0, 1, 2])
rep = classification_report(yt, pt, target_names=CL, digits=3, output_dict=True); rep_txt = classification_report(yt, pt, target_names=CL, digits=3)
# importance: built-in gain, mean |TreeSHAP| (predicted class), permutation (macro-F1 drop on TEST)
gain = dict(zip(F, m.feature_importances_.astype(float)))
contrib = m.get_booster().predict(xgb.DMatrix(te[F]), pred_contribs=True)         # (n, classes, features+1)
shap = np.abs(contrib[np.arange(len(te)), pt, :-1]).mean(0); shap_d = dict(zip(F, shap.astype(float)))
pi = permutation_importance(m, te[F], yt, scoring="f1_macro", n_repeats=10, random_state=42, n_jobs=1); perm = {f: dict(mean=float(a), std=float(b)) for f, a, b in zip(F, pi.importances_mean, pi.importances_std)}
# behaviour sweeps on a fixed baseline (non-monotone steps counted; not enforced)
base = dict(crack_count=0, loose_rock_count=1, rockfall_count=1, avg_confidence=0.5, elevation_m=150.0, slope_deg=10.0, rainfall_24h_mm=5.0, temperature_c=30.0, relative_humidity_pct=60.0, wind_speed_kmh=8.0)
def sweep(feat, vals):
    X = pd.DataFrame([base | {feat: v} for v in vals])[F]; ph = m.predict_proba(X)[:, 2]; ex = m.predict_proba(X) @ np.array([0, 1, 2])
    return dict(values=[float(v) for v in vals], p_high=[float(x) for x in ph], expected_class=[float(x) for x in ex], non_decreasing_expected_class=bool(np.all(np.diff(ex) >= -0.02)))
sweeps = {"rainfall_24h_mm": sweep("rainfall_24h_mm", np.linspace(0, 100, 11)), "slope_deg": sweep("slope_deg", np.linspace(0, 25, 11)), "crack_count": sweep("crack_count", range(0, 6)),
          "rockfall_count": sweep("rockfall_count", range(0, 9)), "elevation_m": sweep("elevation_m", np.linspace(20, 300, 8)), "temperature_c": sweep("temperature_c", np.linspace(15, 45, 7))}
# ---- artefacts ----
m.save_model(ML / "models/risk_xgb_EXPERIMENTAL.json")
tr_stats = {f: dict(min=float(tr[f].min()), max=float(tr[f].max()), mean=float(tr[f].mean()), p01=float(tr[f].quantile(.01)), p99=float(tr[f].quantile(.99))) for f in F}
HARD = dict(crack_count=[0, 1000], loose_rock_count=[0, 1000], rockfall_count=[0, 1000], avg_confidence=[0, 1], elevation_m=[-100, 9000], slope_deg=[0, 90], rainfall_24h_mm=[0, 1000],
            temperature_c=[-90, 60], relative_humidity_pct=[0, 100], wind_speed_kmh=[0, 400])
fc = dict(model_file="risk_xgb_EXPERIMENTAL.json", status="EXPERIMENTAL", labels_are_synthetic=True, validated_on_real_data=False, features=F, classes={str(i): CL[i] for i in range(3)},
          hard_valid_ranges=HARD, training_ranges=tr_stats, integer_features=["crack_count", "loose_rock_count", "rockfall_count"], detection_confidence_threshold=0.25,
          missing_value_policy="REJECT: all 10 features are required; no imputation. Callers must report 'insufficient inputs' instead of predicting.",
          consistency_rules=["avg_confidence must be 0 when the three counts are all 0, and > 0 otherwise"],
          feature_definitions=dict(
              crack_count="number of YOLO 'crack' detections (conf >= 0.25) in the analysed image of the zone", loose_rock_count="number of YOLO 'loose_rock' detections (conf >= 0.25) in the same image",
              rockfall_count="number of YOLO 'rockfall' detections (conf >= 0.25) in the same image", avg_confidence="mean confidence over ALL detections of those three classes in that image; 0.0 if none",
              elevation_m="mean DEM elevation (Copernicus GLO-30 DSM) inside the zone polygon", slope_deg="mean Horn slope (deg, geodesic pixel size) inside the zone polygon from the 30 m DSM",
              rainfall_24h_mm="sum of hourly Open-Meteo precipitation over the 24 h ending at the observation hour (>=80 % coverage)", temperature_c="Open-Meteo 2 m temperature at the observation hour",
              relative_humidity_pct="Open-Meteo 2 m relative humidity at the observation hour", wind_speed_kmh="Open-Meteo 10 m wind speed at the observation hour"),
          disclaimer="Experimental prototype trained on SYNTHETIC rule-derived labels. Not validated, not a certified mine-safety warning. Professional geotechnical review is required before any operational use.",
          training=dict(rules_version=cfg["version"], dataset=DATA.name, dataset_sha256=hashlib.sha256(DATA.read_bytes()).hexdigest(), n_train=len(tr), n_val=len(va), n_test=len(te),
                        best_iteration=int(m.best_iteration), params={k: v for k, v in PARAMS.items()}, xgboost=xgb.__version__, sklearn=sklearn.__version__, python=platform.python_version()))
json.dump(fc, open(ML / "configs/feature_config.json", "w"), indent=2)
out = dict(WARNING="EXPERIMENTAL. Labels are synthetic and rule-derived. Scores measure agreement with that rule, NOT real-world predictive accuracy.", metrics=res, test_confusion_matrix=dict(labels=CL, matrix=cm.tolist()),
           test_classification_report=rep, importance=dict(gain=gain, mean_abs_shap_predicted_class=shap_d, permutation_macro_f1_drop=perm), behaviour_sweeps=sweeps)
json.dump(out, open(REP / "xgboost_evaluation.json", "w"), indent=2, default=float); (REP / "classification_report_test.txt").write_text("EXPERIMENTAL - synthetic rule-derived labels (agreement with rule, not real accuracy)\n\n" + rep_txt)
# ---- figures ----
fig, ax = plt.subplots(1, 2, figsize=(11, 4.6))
for a, mat, t, fmt in ((ax[0], cm, "Counts", "d"), (ax[1], cm / cm.sum(1, keepdims=True), "Row-normalised", ".2f")):
    a.imshow(mat, cmap="Blues"); a.set_xticks(range(3), CL); a.set_yticks(range(3), CL); a.set_xlabel("Predicted"); a.set_ylabel("Synthetic label"); a.set_title(t)
    for i in range(3):
        for j in range(3): a.text(j, i, format(mat[i, j], fmt), ha="center", va="center", color="white" if mat[i, j] > mat.max() / 2 else "black")
fig.suptitle("EXPERIMENTAL model - test split vs SYNTHETIC labels (not real-world accuracy)", fontsize=10); fig.tight_layout(); fig.savefig(REP / "confusion_matrix_test.png", dpi=130); plt.close()
order = sorted(F, key=lambda f: perm[f]["mean"]); fig, ax = plt.subplots(1, 2, figsize=(12, 4.8))
ax[0].barh(order, [perm[f]["mean"] for f in order], xerr=[perm[f]["std"] for f in order], color="#c0504d"); ax[0].set_title("Permutation importance (macro-F1 drop, test)")
ax[1].barh(order, [shap_d[f] for f in order], color="#4f81bd"); ax[1].set_title("Mean |TreeSHAP| of predicted class (log-odds)")
fig.suptitle("Feature importance - reflects the SYNTHETIC rule, not real geotechnics", fontsize=10); fig.tight_layout(); fig.savefig(REP / "feature_importance.png", dpi=130); plt.close()
print(json.dumps({k: {m_: round(v, 4) if isinstance(v, float) else v for m_, v in r.items()} for k, r in res.items()}, indent=1)); print(rep_txt); print("confusion (test):\n", cm)
print("permutation drop:", {f: round(perm[f]["mean"], 4) for f in order[::-1]}); print("sweeps non-decreasing:", {k: v["non_decreasing_expected_class"] for k, v in sweeps.items()})
