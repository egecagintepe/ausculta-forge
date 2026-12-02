# AuscultaForge — EEE495 W01–W10 Final Compliance Report (Dec 2, 2026)

- **Academic Week:** W10 (with early W11 10-repeat repeatability campaign completed)
- **Operators:** Kaan, Ozan, Ege
- **Git Base:** `b1acb496603953e634010ca7af62d2271ab898a2`
- **Documented Audio Condition:** Windows master output **100%**, PAM8403 hardware gain **FIXED / NOT ADJUSTABLE**, DC Supply nominal **5 V**

## Summary of Genuine Physical & Software Evidence
- **23 Campaign Captures:** `11,040,000` samples (`48 kHz`), `0` CRC failures, `0` dropped frames, `0` in-stream drops (`PASS`).
- **Quiet Floor (3x PAM8403 OFF + 3x PAM8403 ON, steady 1–10s 20–500 Hz):** OFF `0.000568–0.000816 FS`, ON `0.000722–0.000959 FS` (`PARTIAL` for official Q01 due to `0–0.5s` I2S startup transient and 10s vs 30s duration).
- **120/240 Hz Physical Transmission (`trial_20261202_100504_afccf5`):** `120 Hz +26.85 dB`, `240 Hz +30.70 dB`, `Coherence 0.6234`, `NCC 0.36483` (`PHYSICAL_TRANSMISSION_VERIFIED`).
- **Real PCG Validation (`trial_20261202_102828_b0fbfb`):** `SNR = 12.26 dB (PASS)`, `NCC = 0.02345 (FAIL)`, `Coherence = 0.3054 (FAIL)`, `S1/S2 = 58.82% (INCONCLUSIVE)` -> Official `PHYSICAL_GATE_INCONCLUSIVE`.
- **Frequency Response (3x Bounded 20–500 Hz Sweeps):** `full_range_captured = True`, Coherence `0.391–0.409` (`PARTIAL`, `RELATIVE_END_TO_END_FREQUENCY_RESPONSE`).
- **Early W11 10-Repeat PCG (`Stage D`):** `10/10` valid captures, steady RMS `CV = 1.59%`, S1/S2 mean `76.47%` (`PASS` repeatability).
- **W10 Quality Detector (`N=16`):** `TP=2`, `FP=0`, `FN=1`, `TN=13`, Precision `1.0`, Recall `0.6667`, FPR `0.0` (`PARTIAL`: offline digital injection on physical parent; `contact_loss` sub-interval missed).
- **30-Min Endurance & USB Stress:** Host-side `run_endurance_session.py` live path and `run_usb_backpressure_test.py` (`0/20/100/500 ms` stalls) implemented and unit-tested (`23/23` pytest PASS); physical execution **`NOT_TESTED`** (frozen G2 firmware caps `G1_TARGET_SAMPLES = 480000U` = 10s).
- **Hardware E2E Latency:** **`NOT_MEASURED`** (no oscilloscope/common-clock trigger).
