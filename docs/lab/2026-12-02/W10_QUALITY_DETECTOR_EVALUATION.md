# W10 Quality & Artifact Detector Evaluation

- **Dataset (`N=16`):** `10` steady-state Stage D physical PCG captures + `3` steady-state Stage A-ON quiet captures + `3` Stage G offline digital artifact injections (`50hz_hum`, `clipping`, `contact_loss`) on untouched physical parent.
- **Metrics:** `TP=2`, `FP=0`, `FN=1`, `TN=13`, Precision `1.0`, Recall `0.6667`, FPR `0.0`.
- **Findings:** `50hz_hum` and `clipping` detected (`TP`); sub-interval `contact_loss` missed (`FN`) by whole-record `is_silent` check. Digital injection is explicitly separated from real physical playback (`PARTIAL`).
