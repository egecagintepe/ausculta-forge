# PCG Alignment and Acceptance Audit

- **Startup Transient Fix (`software/pcg_core/phantom.py`):** Added `startup_mask_s=0.5` for physical 10s captures during lag estimation (`estimate_phantom_alignment`) without modifying raw WAVs, thresholds, or signed correlation polarity.
- **Stage B P01 (`trial_20261202_102828_b0fbfb`):** `SNR = 12.26 dB (PASS)`, `NCC = 0.02345 (FAIL < 0.35)`, `Coherence = 0.3054 (FAIL < 0.40)`, `S1/S2 = 58.82% (INCONCLUSIVE < 70%)`, `Near-Clipping = 0.0015% (FAIL, 0–0.5s startup transient)`.
- **Stage D 10-Repeat Summary:** `SNR` mean `11.704 dB` (SD `0.151305`), `S1/S2` mean `76.47%` (all 10 >= 70%), `Coherence` mean `0.29274`, `Signed NCC` mean `0.014283`, steady RMS `CV = 1.59%`.
- **Why Signed NCC & Coherence Remain Below Gate:** Acoustic phase shift / polarity inversion across the experimental plastic-bag sleeve + chestpiece cavity (`~3 ms` half-cycle ambiguity) and fixed exciter drive level.

- **Windows Master Output Correction:** Per `OPERATOR_CORRECTION_20261202_WINDOWS_100PCT.json`, Windows master output volume was **100%** during every December 2 physical experiment (PAM8403 gain `FIXED / NOT ADJUSTABLE`, DC supply nominal `5 V`).
