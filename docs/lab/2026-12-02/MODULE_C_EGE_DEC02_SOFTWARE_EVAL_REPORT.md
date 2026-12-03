# Module C (Ege) — December 2, 2026 Software, DSP & Integration Report

- **Module Owner:** Ege (`@egecagintepe`, Module C — Software, DSP, Analysis, Integration)
- **Execution Date:** 2026-12-02 (Academic Week 10; includes early W11 evaluation)

## 1. Software, DSP & Orchestration Contributions
- **PCG Alignment Fix (`software/pcg_core/phantom.py`):** Added `startup_mask_s=0.5` for physical 10s captures in `estimate_phantom_alignment()` so the `0–0.5s` I2S turn-on transient does not hijack lag estimation, while preserving raw WAVs, signed correlation polarity, and official acceptance thresholds.
- **Batch Campaign & Guided Harnesses:**
  - `tools/hardware/run_dec02_final_campaign.py`: Resumable physical campaign orchestrator (`Stages A–G` + SHA-256 exit ZIP).
  - `tools/hardware/generate_dec02_compliance_package.py`: Deterministic generator for compliance reports (`A`–`G`) and 160-row syllabus CSV.
  - `tools/hardware/run_contact_loss_guided.py`: Guided 10s physical contact-loss runner for next lab session.
- **W10 Quality Detector Evaluation (`W10_QUALITY_DETECTOR_EVALUATION.md`):**
  - Evaluated `assess_signal_quality` on `N=16` recordings (`13` steady-state Dec 2 physical captures + `3` Stage G offline digital injections on physical parent): `TP=2`, `FP=0`, `FN=1` (`contact_loss` sub-interval), `TN=13`, Precision `1.0`, Recall `0.6667`, FPR `0.0` (`PARTIAL`; physical contact-loss deferred).
- **Regression Suite & Evidence:**
  - Core software & hardware-harness suite (`pytest -q --ignore=research/ml/tests/test_pipeline.py`): **`645 passed, 4 skipped`** (`148.47s`).
  - `research/ml/tests/test_pipeline.py`: Collection error (`ModuleNotFoundError: No module named 'torch'`) — explicitly reported, not hidden.
  - Updated 160-row compliance matrix: `docs/lab/2026-12-02/SYLLABUS_COMPLIANCE_UPDATE_2026-12-02.csv`.
