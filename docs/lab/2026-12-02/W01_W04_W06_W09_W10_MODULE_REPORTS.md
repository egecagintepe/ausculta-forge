# Corrected Weekly Module Reports (W01, W04, W06, W09, W10)

---

## Week 01 — Team Formation, Scope & Repository Setup (Team: Kaan, Ozan, Ege)
### Weekly Objectives
Form the three-module senior design team, understand cardiac phonocardiography scope, and initialize shared version control.
### Work Performed
Repository initialized (`c7751bf`, `667daa7`), meeting notes recorded (`2026-09-26-team-hardware-decisions.md`), and W02 planning documents created.
### Actual Experiments and Measurements
N/A (planning and scope week).
### Technical Deliverables
`docs/meeting-notes/2026-09-26-team-hardware-decisions.md`, `docs/sdp/week-02/meeting-brief.md`, Git commits `c7751bf`, `667daa7`.
### Execution Completion
**`EXECUTION_COMPLETED`** (all W01 engineering activities performed; formal W01 dated owner-acknowledgement text classified as **`DOCUMENTATION_RECONCILIATION`**).
### Acceptance / Performance Results
`VERIFIED_PASS` on team formation, shared Git, cardiac-only and phantom-only scope; `PARTIAL` on retrospective dated acknowledgements.
### Future Optimization and Refinement
Document dated retrospective acknowledgements for instructor review (`DOCUMENTATION_RECONCILIATION`).
### Remaining Academic Dependencies
Instructor sign-off on W01 attribution.

---

## Week 04 — Hardware Selection & Acquisition Requirements (Module A: Kaan, Module B: Ozan)
### Weekly Objectives
Select transducer candidates and MCU/interface architecture; specify gain, bandwidth, noise floor, and clipping targets; document component orders.
### Work Performed
- **Module A (Kaan):** Selected INMP441 digital MEMS microphone (and Kingstate electret alternative), silicone phantom, stethoscope, 12-ohm exciter, PAM8403 amplifier; documented orders (`W04_B_actual-orders_2026-10-16_v01.csv`) and acquisition target draft (`W04_A_acquisition-requirements-freeze.md`).
- **Module B (Ozan):** Selected ESP32-S3, I2S (`48 kHz`), USB CDC-ACM transport, Profile B framing, and timestamping/buffering specs.
### Actual Experiments and Measurements
Physical verification completed on 2026-12-02: INMP441 (`3.3 V`), ESP32-S3 (`COM10`, `0xb1aa7cc4`), `23` captures with `0` CRC/drops, quiet floor `0.00057–0.00096 FS`, digital headroom `22.74–24.39 dB`.
### Technical Deliverables
`W04_A_acquisition-requirements-freeze.md`, `W04_B_actual-orders_2026-10-16_v01.csv`, `procurement-closeout.md`, `MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md`, `MODULE_B_OZAN_DEC02_EMBEDDED_USB_REPORT.md`.
### Execution Completion
**`EXECUTION_COMPLETED`** for hardware selection, ordering, and digital architecture.
### Acceptance / Performance Results
`VERIFIED_PASS` on amplifier/ECM orders; `REQUIRES_ADVISOR_DECISION` (`SCOPE_MAPPING_PENDING`) for analog-only `Vout/Vin` / shorted-input wording.
### Future Optimization and Refinement
Finalize digital target thresholds once advisor scope ruling is received.
### Remaining Academic Dependencies
Written advisor confirmation of `Advisor Q1–Q3` (`docs/sdp/ADVISOR_SCOPE_CLARIFICATION.md`).

---

## Week 06 — Acquisition, Gain, Bandwidth & Timestamp Continuity (Module A: Kaan, Module B: Ozan)
### Weekly Objectives
Verify real-input `48 kHz` acquisition, frame timestamp continuity, relative `20–500 Hz` bandwidth, noise floor, and clipping/headroom.
### Work Performed
- **Module B (Ozan):** Audited `23` physical Dec 2 sessions (`w06_timestamp_continuity_audit.json`), verifying `first_seq=0`, `last_seq=1874`, `total_blocks=1875`, `0` sequence discontinuities, `0` timestamp regressions, `0` sample-rate changes, and mean frame delta `5.3333–5.3334 ms` (nominal `256/48000 = 5.3333 ms`). *Note: `session.json` stores aggregate continuity endpoints/counters rather than raw per-frame timestamp arrays.*
- **Module A (Kaan):** Executed `3x` bounded `20–500 Hz` sweeps (`Stage C`), `3x` digital headroom runs (`Stage E`), and `3xOFF + 3xON` quiet baselines (`Stage A`).
- **Historical `Vout/Vin` Search:** Repository audit confirmed **zero** physical analog `Vout/Vin` measurements exist; analog gain items are **`SCOPE_MAPPING_PENDING`** under the digital INMP441 chain.
### Actual Experiments and Measurements
Sweeps Coherence `0.391–0.409` (`< 1.6 dB` spread); Headroom `22.74–24.39 dB` (`steady peak 0.0603–0.0729 FS`); `23` captures `0` CRC/drops.
### Technical Deliverables
`w06_timestamp_continuity_audit.json`, `Stage A/C/E` datasets in `campaign_state.json`.
### Execution Completion
**`EXECUTION_COMPLETED`** for digital acquisition, timestamp audit, sweeps, and headroom.
### Acceptance / Performance Results
`PARTIAL` (no independent electrical reference for $H_1(f)$; PAM8403 gain `FIXED / NOT ADJUSTABLE`; analog `Vout/Vin` `SCOPE_MAPPING_PENDING`).
### Future Optimization and Refinement
Collect referenced sweep if an electrical reference channel becomes available.
### Remaining Academic Dependencies
Advisor ruling on `Q3` (`docs/sdp/ADVISOR_SCOPE_CLARIFICATION.md`).

---

## Week 09 — Physical PCG Experiment & Repeatability (Module A: Kaan, Module C: Ege)
### Weekly Objectives
Play known clinical PCG (`40058_AV.wav`) through the physical phantom, capture via INMP441/ESP32-S3, and evaluate SNR, NCC, coherence, and S1/S2 correspondence.
### Work Performed
Executed `120/240 Hz` transmission test (`trial_20261202_100504_afccf5`), formal `P01` (`trial_20261202_102828_b0fbfb`), and `10` physical repetitions (`Stage D`) at documented Windows `100%` volume and `FIXED` PAM8403 gain.
### Actual Experiments and Measurements
- `120/240 Hz`: `+26.85 dB` / `+30.70 dB`, `Coherence = 0.6234`, `NCC = 0.36483` (`PHYSICAL_TRANSMISSION_VERIFIED`).
- `Stage B P01`: `SNR = 12.26 dB (PASS)`, `Signed NCC = 0.02345 (FAIL)`, `Coherence = 0.3054 (FAIL)`, `S1/S2 = 58.82% (INCONCLUSIVE)` -> Official `PHYSICAL_GATE_INCONCLUSIVE`.
- `Stage D (10 repeats)`: `10/10` valid, steady `20–500 Hz RMS CV = 1.59%`, `S1/S2` mean `76.47%` (`VERIFIED_PASS` repeatability).
### Technical Deliverables
`PCG_ALIGNMENT_AND_ACCEPTANCE_AUDIT.md`, `software/pcg_core/phantom.py` (`startup_mask_s=0.5`), raw WAVs + SHA-256.
### Execution Completion
**`EXPERIMENT_COMPLETED`** (Physical Data Collection: `COMPLETED`; Reference Comparison: `COMPLETED`).
### Acceptance / Performance Results
**`PERFORMANCE_VALIDATION_PENDING`** (`Formal PCG Acceptance: INCONCLUSIVE` — original P01 gates and raw WAVs preserved untouched).
### Future Optimization and Refinement
Active DSP optimization (`EEE495_PERFORMANCE_AND_OPTIMIZATION_BACKLOG.md`): band-pass tuning, denoising, temporal/phase alignment, cavity compensation, gasketed coupling retest.
### Remaining Academic Dependencies
`Advisor Q4` (acceptable window & progression disposition).

---

## Week 10 — Quality Detection Baseline & Initial Calibration (Module C: Ege)
### Weekly Objectives
Implement recording quality detector, run initial labeled evaluation, and establish baseline thresholds.
### Work Performed
Implemented `assess_signal_quality` (`pcg_core.scientific.signal_quality`), generated `Stage G` offline digital artifact variants on an untouched Dec 2 physical parent, evaluated `N=16` recordings, and exported `w10_detector_initial_thresholds.json`.
### Actual Experiments and Measurements
`N=16` (`13` steady-state physical + `3` digital injections): `TP=2, FP=0, FN=1` (`contact_loss` sub-interval), `TN=13`, `Precision = 1.0`, `Recall = 0.6667`, `FPR = 0.0`.
### Technical Deliverables
`W10_QUALITY_DETECTOR_EVALUATION.md`, `w10_detector_initial_thresholds.json`, `645 passed, 4 skipped` core pytest suite (`test_pipeline.py` missing `torch`).
### Execution Completion
**`EXECUTION_COMPLETED`** for implementation and initial evaluation.
### Acceptance / Performance Results
**`PARTIAL`** (initial baseline only; calibration NOT final-accepted; physical contact-loss & 50 Hz captures deferred).
### Future Optimization and Refinement
`CONTINUOUS_IMPROVEMENT`: sliding-window contact-loss detection, threshold optimization, held-out physical validation (`run_contact_loss_guided.py`).
### Remaining Academic Dependencies
`Advisor Q6–Q7` (`docs/sdp/ADVISOR_SCOPE_CLARIFICATION.md`).
