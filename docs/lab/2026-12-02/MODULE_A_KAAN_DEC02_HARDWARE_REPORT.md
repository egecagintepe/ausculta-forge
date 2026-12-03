# Module A (Kaan) — December 2, 2026 Physical Hardware & Acoustic Report

- **Module Owner:** Kaan (`@kaan0443-crypto`, Module A — Hardware, Phantom, Acoustic Measurement)
- **Execution Date:** 2026-12-02 (Academic Week 10; includes early W11 10-repeat repeatability campaign)
- **Documented Audio / Power State:** Windows master volume **100%**, DC Supply nominal **5 V**, PAM8403 hardware gain **FIXED / NOT ADJUSTABLE**

## 1. Physical Rig & Mechanical Coupling
- **Signal Chain:** Laptop Realtek 3.5 mm AUX (`100%`) -> Replacement PAM8403 (`FIXED` gain) -> 12-ohm exciter -> Silicone breast phantom -> Stethoscope diaphragm + tubing -> Experimental plastic-bag sleeve (`EXPERIMENTAL_BAG_COUPLING_V1`) -> Third INMP441 (`VDD=3.3V`, `L/R=GND`, `SCK=GPIO4`, `WS=GPIO5`, `SD=GPIO6`) -> ESP32-S3 (`COM10`).
- **Coupling & Hardware Limitations:**
  - Guided 3-tap coupling gate (`TEST 01`) failed twice (`w11_live_20261202_095030`: `COUPLING_UNVERIFIED`) and is preserved as `FAIL`.
  - DC Supply emits an audible hum when powered ON (potential confounder between `PAM8403_OFF` and `PAM8403_ON_SILENT` quiet baselines).
  - Plastic-bag coupling introduces phase/polarity shift and band shaping, leaving formal `P01` `Signed NCC` and `Coherence` below acceptance gates despite `SNR = 12.26 dB PASS`.

## 2. Physical Measurements Completed (Dec 2, 2026)
- **Quiet Baselines (`Stage A`, steady `1–10s`, `20–500 Hz`):**
  - `3x PAM8403 OFF`: `0.000738`, `0.000568`, `0.000816` FS (`Q01` official: `1 PASS`, `2 FAIL` due to `0–0.5s` I2S startup transient).
  - `3x PAM8403 ON (Silent)`: `0.000722`, `0.000959`, `0.000788` FS (`Q01` official: `1 PASS`, `2 FAIL` due to startup transient).
- **120/240 Hz Physical Transmission (`trial_20261202_100504_afccf5`):** `120 Hz +26.85 dB`, `240 Hz +30.70 dB`, `Coherence = 0.6234`, `NCC = 0.36483` (`PHYSICAL_TRANSMISSION_VERIFIED`).
- **Real PCG Validation (`Stage B`, `trial_20261202_102828_b0fbfb`):** `SNR = 12.26 dB (PASS)`, `NCC = 0.02345 (FAIL)`, `Coherence = 0.3054 (FAIL)`, `S1/S2 = 58.82% (INCONCLUSIVE)` -> `PHYSICAL_GATE_INCONCLUSIVE`.
- **3x Bounded 20–500 Hz Sweeps (`Stage C`, `RELATIVE_END_TO_END_FREQUENCY_RESPONSE`):** All 3 captured full `20–500 Hz` inside `10s`; Coherence `0.391`, `0.409`, `0.3957`; repeat spread `< 1.6 dB` (`PARTIAL`: no independent electrical reference for $H_1(f)$).
- **10-Repeat Physical PCG (`Stage D`, Early W11):** `10/10` valid captures; steady `20–500 Hz RMS` mean `0.002635`, SD `0.000042`, **`CV = 1.59%`**, 95% CI `±0.000026`; `SNR` mean `11.704 dB` (SD `0.151`); `S1/S2` mean **`76.47%`** (`10/10 >= 70%`) -> **Repeatability `VERIFIED_PASS`**.
- **3-Level Digital Headroom (`Stage E`):** Steady peak `0.0603–0.0729 FS`, crest `3.87–4.91`, headroom `22.74–24.39 dB` (`PARTIAL`: fixed PAM8403 gain).

## 3. Local Raw Evidence & SHA-256
- Raw WAVs and session bundles are preserved locally in `experiments/w11_lab/dec02_final_campaign/` and archived in `AuscultaForge_Dec02_Complete_W01_W10_Package_20261202_105244.zip` (`SHA-256: 440e70a4e6fa555a583e0810d8ac5ee6fc8d41c1dd0b2d82aa77f16745cbd47c`, `139` files, `45` WAVs).
