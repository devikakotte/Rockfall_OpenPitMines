"""Real DEM-derived terrain samples: mean elevation & mean Horn slope of 30x30-pixel (~0.9 km) blocks of the Ramagundam analysis window
(from terrain/outputs rasters made in Stage 3). Slope-stratified so the full 0-25 deg range is represented. REAL terrain values at
arbitrary window locations - not mine locations."""
import sys
from pathlib import Path
import numpy as np, pandas as pd, rasterio
ROOT = Path(__file__).resolve().parents[3]; OUT = Path(__file__).resolve().parents[1] / "data" / "terrain_block_samples.csv"
with rasterio.open(ROOT/"terrain/outputs/slope_deg.tif") as s: sl = s.read(1); tr = s.transform
with rasterio.open(ROOT/"terrain/outputs/dem_processed.tif") as s: dm = s.read(1)
sl = np.where(sl < -9000, np.nan, sl); dm = np.where(dm < -9000, np.nan, dm); B = 30; rows = []
for i in range(1, sl.shape[0] - B - 1, 15):
    for j in range(1, sl.shape[1] - B - 1, 15):
        b = sl[i:i+B, j:j+B]
        if np.isfinite(b).all() and np.isfinite(dm[i:i+B, j:j+B]).all():
            rows.append(dict(row=i, col=j, lon=tr.c + (j + B/2) * tr.a, lat=tr.f + (i + B/2) * tr.e, elevation_m=float(dm[i:i+B, j:j+B].mean()), slope_deg=float(b.mean())))
df = pd.DataFrame(rows); rng = np.random.default_rng(42)
bins = [0, 2, 5, 10, 15, 30]; df["bin"] = pd.cut(df.slope_deg, bins, right=False)
keep = pd.concat([g.sample(min(len(g), 160), random_state=42) for _, g in df.groupby("bin", observed=True)]).drop(columns="bin").reset_index(drop=True)
keep.insert(0, "terrain_block_id", [f"B{k:04d}" for k in range(len(keep))]); keep.to_csv(OUT, index=False)
print(f"{len(df)} candidate blocks -> {len(keep)} stratified blocks; slope pct 5/50/95:", np.percentile(keep.slope_deg, [5, 50, 95]).round(2)); print(keep.groupby(pd.cut(keep.slope_deg, bins, right=False), observed=True).size())
