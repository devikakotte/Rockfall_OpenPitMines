"""Generate the EXPERIMENTAL SYNTHETIC risk dataset.
Real part : elevation_m, slope_deg  (DEM-derived zone-sized blocks; see build_terrain_samples.py)
Synthetic : detection counts, avg_confidence, rainfall, temperature, humidity, wind (arbitrary, documented distributions; NOT calibrated to Ramagundam)
Labels    : rule-derived (configs/risk_rules.yaml) + documented label noise. Every row carries is_synthetic=True. Nothing here is a real observation."""
from pathlib import Path
import numpy as np, pandas as pd
import risk_rules as R
ML = Path(__file__).resolve().parents[1]; cfg = R.load_rules(); g = cfg["generator"]; rng = np.random.default_rng(g["seed"])
blocks = pd.read_csv(ML / "data" / "terrain_block_samples.csv")
# assign TERRAIN BLOCKS to splits (no block in two splits)
ids = rng.permutation(blocks.terrain_block_id.to_numpy()); f = g["split_fractions"]; n = len(ids)
split_of = {i: "train" for i in ids[: int(f["train"] * n)]} | {i: "val" for i in ids[int(f["train"] * n): int((f["train"] + f["val"]) * n)]} | {i: "test" for i in ids[int((f["train"] + f["val"]) * n):]}
blocks["split"] = blocks.terrain_block_id.map(split_of)
rows = []
for sp, frac in f.items():
    nrow = int(round(g["n_rows"] * frac)); pool = blocks[blocks.split == sp]
    rows.append(pool.sample(nrow, replace=True, random_state=int(rng.integers(1e9))).reset_index(drop=True))
df = pd.concat(rows, ignore_index=True); N = len(df)
# ---- synthetic detection evidence: latent hazard h in [0,1], mildly increasing with slope ----
slope_n = np.clip(df.slope_deg / 20, 0, 1); h = np.clip(0.65 * rng.beta(0.8, 2.2, N) + 0.35 * slope_n * rng.uniform(0.3, 1.0, N), 0, 1)
df["crack_count"] = rng.poisson(2.5 * h ** 2); df["loose_rock_count"] = rng.poisson(6.0 * h); df["rockfall_count"] = rng.poisson(8.0 * h)
tot = df[["crack_count", "loose_rock_count", "rockfall_count"]].sum(axis=1)
df["avg_confidence"] = np.where(tot > 0, np.round(0.25 + 0.6 * rng.beta(6, 6, N), 4), 0.0)       # 0.0 means "no detections" (not low confidence); detector threshold 0.25
# ---- synthetic weather (arbitrary but plausible ranges; not calibrated to real climatology) ----
wet = rng.random(N) < 0.35
rain = np.where(wet, np.minimum(rng.lognormal(np.log(10), 0.9, N), 300), np.where(rng.random(N) < 0.3, rng.uniform(0, 1.5, N), 0.0))
df["rainfall_24h_mm"] = np.round(rain, 2); df["temperature_c"] = np.round(np.clip(rng.normal(30, 7, N), 12, 46), 1)
df["relative_humidity_pct"] = np.round(np.clip(rng.normal(55, 18, N) + np.where(rain > 2, 15, 0), 10, 100), 1); df["wind_speed_kmh"] = np.round(np.clip(rng.gamma(2.2, 3.2, N), 0, 60), 1)
df["elevation_m"] = df.elevation_m.round(2); df["slope_deg"] = df.slope_deg.round(3)
# ---- labels ----
df["rule_score"] = np.round(R.score(df, cfg), 5); df["label_clean"] = R.label(df.rule_score.to_numpy(), cfg)
ln = cfg["label_noise"]; nr = np.random.default_rng(ln["seed"]); flip = nr.random(N) < ln["fraction"]
shift = np.where(df.label_clean == 0, 1, np.where(df.label_clean == 2, -1, nr.choice([-1, 1], N)))
df["label"] = np.where(flip, df.label_clean + shift, df.label_clean).astype(int); df["label_was_noised"] = flip
df["risk_class"] = df.label.map(cfg["classes"]); df["is_synthetic"] = True
df["data_origin"] = "EXPERIMENTAL: synthetic detections+weather, DEM-derived terrain, rule-derived labels"
df = df.insert(0, "obs_id", [f"SYN{i:05d}" for i in range(N)]) or df
out = ML / "data" / "synthetic" / "synthetic_risk_dataset_EXPERIMENTAL.csv"; df.to_csv(out, index=False)
print("rows", N, "->", out.name); print("split sizes:\n", df.split.value_counts().to_string())
print("class balance (noisy label):\n", df.risk_class.value_counts(normalize=True).round(3).to_string()); print("clean-rule balance:", df.label_clean.value_counts(normalize=True).sort_index().round(3).to_dict())
print("rule score pct 10/50/90:", np.percentile(df.rule_score, [10, 50, 90]).round(3)); print("noise realised:", round(float(flip.mean()), 3))
