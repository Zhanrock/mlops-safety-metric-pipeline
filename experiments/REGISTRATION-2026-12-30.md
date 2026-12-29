# Registration, 2026-12-30 (Asia/Bangkok): written and committed before any number was computed

Prompted by an internal review. Offline on the pinned benchmark files v2, v3, v4, splits 0-2. No search, no LLM, no workflow run, cost $0.
Continues experiments/LOG.md. Plan approved by the first author before it was run. Every outcome is reported, including failures.
Everything uses the default split (150 images, 30 per category). TEST scoring as in confirm.py (draws 5000-5199; pool B on v3 and v4).
Primary views as before: v3 without test releases that have a twin in the tune half, v2 and v4 all test releases.

## Q1. History-calibrated gate

- Calibration set: the SAFE BENIGN RETRAINS in the TUNE half (label safe, kind benign retrain), i.e. what a team knows about its past good retrains.
- Calibration draws: the five tuning draws every search uses (1000-1004). Secondary: 100 draws (1000-1099).
- Gate CAL-95 (primary): z = 0; each of the seven checks (accuracy, risk recall, five per-category recalls) blocks if the drop is strictly above the
  95th percentile (numpy quantile, method "higher") of that check's drop over calibration releases x draws. A category has its own threshold.
- Gate CAL-FW (secondary): one common quantile level q for the seven checks, the smallest q on the grid 0.900, 0.905, ..., 1.000 at which the gate blocks at
  most 5% of calibration release-draw pairs (family-wise false-block rate of 5%).
- Comparisons in catch x pass, with catch and pass always reported: CAL-95 and CAL-FW minus (a) the default gate, (b) the two-parameter gate
  (check off, z = -0.5), (c) full-space TPE at 40 evaluations and five draws (committed picks). Paired release bootstrap stratified by safety,
  10,000 resamples, 95% interval, 15 searches held fixed for (c).
- Decision rule per benchmark (v3 and v4 decide; v2 is descriptive because the paper was designed on it): "calibration beats X" if the interval is above
  zero on at least two of three splits, "loses to X" if below zero on at least two of three, otherwise "level".
- Expectation: CAL-95 beats the default on v4, is level or better on v3, and is level with TPE@40. If it matches TPE@40, the paper says that a team with a
  history of good retrains does not need a search.

## Q2. Predicted false-block rate of the default gate

- For each safe TEST release: per category c, the pool gives the probabilities of a paired difference of -1, 0, +1 separately for risk and non-risk
  images. The prediction draws 30 images per category independently from these probabilities (20,000 Monte Carlo draws, seed 0) and applies the default
  gate. This is the sampling model of the diagnosis: only binomial-type error and the OR over checks.
- A second prediction uses no release-specific information: every safe release is given the mean disagreement rate of the safe benign retrains in the
  TUNE half and zero true drop in every category ("no change, only noise").
- Reported: predicted and measured block rate on safe TEST releases per benchmark and split, plus the predicted rate of each check on its own.
- Agreement is called good if the first prediction is within 0.05 of the measured rate on all splits. The second has no pass mark; it says how many false
  blocks occur with no true drop at all.

## Q3. Releases near a safety threshold

- Exclude TEST releases for which any of the three production drops is within 0.01 of its limit (recall 0.03, accuracy 0.02, worst category 0.10).
- Recompute the default, the two-parameter gate, TPE@40 and CAL-95, and the TPE@40 minus default difference with the release bootstrap, on v3 and v4.
- Reported: number of releases excluded, and the share of the full-sample gain that remains. "The gain does not rest on borderline releases" is claimed
  only if the interval stays above zero on every split of the benchmark.
