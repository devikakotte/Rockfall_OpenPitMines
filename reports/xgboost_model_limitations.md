# XGBoost Risk Model - Limitations Report (Stage 5)
**Status: EXPERIMENTAL PROTOTYPE. Trained on SYNTHETIC, rule-derived labels. Not validated. Not a mine-safety warning.**

## 1. Why synthetic labels
The Zenodo Slope Failure dataset was inspected (Stage 1): it is from Century Mine, **Queensland, Australia**, not Ramagundam; it holds seismic events, prism/radar deformation and daily rainfall only; it has **no Low/Moderate/High or failure labels, no images, and no temperature, humidity or wind**; coordinates are local mine-grid metres. None of the ten planned features exists in it, and Zenodo records must not be treated as Ramagundam observations. No other source of real labelled rockfall-risk observations was supplied. Therefore no model trained on real risk labels is possible with the provided data.

## 2. What was built
- Ten features, defined once (configs/feature_config.json): crack/loose_rock/rockfall detection counts and mean confidence for one analysed image of a zone; zone-mean elevation and mean slope from the 30 m DSM; 24 h rainfall sum, 2 m temperature, 2 m humidity, 10 m wind at the observation hour (Open-Meteo, same zone coordinates and hour).
- Synthetic dataset (6,000 rows, `is_synthetic=True`, kept in `data/synthetic/`): **real** DEM-derived elevation/slope of 712 slope-stratified blocks; **synthetic** detections and weather drawn from arbitrary documented distributions (not calibrated to Ramagundam climatology or to real YOLO output); labels from a documented scoring rule (`configs/risk_rules.yaml`) with 8 % one-class label noise.
- Rule: weighted sum of detection evidence (40 %), slope (30 %), rainfall (20 %), humidity (6 %), wind (4 %) plus a rain x slope term; thresholds 0.18 / 0.36. **Elevation and temperature have zero weight** (no basis). The weights and thresholds are the author's assumptions, not geotechnical standards.
- XGBoost multi-class classifier (xgboost 3.4.1; depth 4; early stopping at iteration 177). Terrain blocks were assigned to train/val/test before sampling, so no terrain block is in two splits.

## 3. Results - how to read them
Test split (900 rows): accuracy 0.848, balanced accuracy 0.847, macro-F1 0.839, kappa 0.757; majority-class baseline 0.421; agreement with the *noise-free* rule 0.923; ceiling from label noise about 0.903. Per class (F1): Low 0.894, Moderate 0.818, High 0.804. Confusions are almost entirely between neighbouring classes.
**These numbers say only that XGBoost can reproduce a rule that the author wrote. They are NOT real-world accuracy, NOT evidence of rockfall-predictive skill, and must not be quoted as such.** Because the rule gives elevation and temperature no weight, their near-zero permutation importance (-0.0004, -0.0012) is an expected sanity check, not a geotechnical finding. Feature importance ranking (slope > rainfall > rockfall count) simply mirrors the rule weights.

## 4. Known limitations
1. No real labels; no real-world validation; no independent test. Synthetic distributions are arbitrary.
2. Slope comes from a 30 m surface model: bench slopes (often 40-60 deg) are smoothed to roughly 10-16 deg in the illustrative zones; the rule scale was set for this DEM-derived range and does not represent physical stability.
3. Zones are illustrative DEM-derived windows, not surveyed mine boundaries.
4. YOLO inputs are weak: test mAP50 about 0.16, Crack not learned, web-image training data. Detection counts depend on image framing and scale; counts are per image, not per area or time.
5. Weather is gridded model data, not on-site gauges; rainfall is 24 h only (no antecedent-rainfall, blasting, geology, groundwater, joint orientation, deformation monitoring).
6. Missing inputs are rejected (no imputation). Out-of-training-range inputs are flagged in the output, not corrected.
7. Aspect and surface roughness (named in the project slides) are not in the ten features; adding them needs a documented change and new labels.
8. Alerts and dashboards built on this model must carry the experimental label; professional geotechnical review is required before any operational use.

## 5. Needed to make the model meaningful
Real, expert-reviewed risk or incident labels per zone/time from Ramagundam (or similar) mines; slope-radar or prism deformation records; higher-resolution terrain (drone DEM/LiDAR); a real mine detection dataset with cracks and loose rocks; independent, time- or site-split validation. Zenodo deformation data could be used only for separate exploratory research on rainfall-deformation relationships, not as Ramagundam ground truth.
