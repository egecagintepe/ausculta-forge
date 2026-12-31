# Lab Results Archive — 2026-12-31

Structured archive of the 2026-12-31 digital microphone lab experiments and reproducible verification script.

## Contents
- `LAB_pcm_check.json` — Overall PCM check summary (54 files, threshold `0.04489`).
- `LAB_position_summary.csv` — D06 position summary (A1–A3, B1–B3).
- `LAB_quiet.csv` — D06 quiet reference levels (QA1–QB3).
- `LAB_mains.csv` — D07/08 mains noise attenuation across `R0-T0`, `R1-T0`, `R1-T1`.
- `LAB_latency_summary.json` — D11 latency summary statistics.
- `LAB_10s_frame_counter_example.csv` — D12 10 s frame counter nominal vs missing frame 901.
- `LAB_calibration.csv` — D13 calibration power values (`CAL_clean_1..4`, `CAL_hum_1..4`).
- `LAB_quality_detection.json` — D13 quality detection aggregate results.
- `data/D06/LAB_diagnostic_only_unbounded.csv` — D06 unbounded diagnostic metrics.
- `data/D06/LAB_event_matches.csv` — D06 event match counts and missing event indices.
- `data/D11/LAB_latency.csv` — D11 per-repeat marker and `aux→pc` total latencies.
- `data/D13/LAB_test_predictions.csv` — D13 per-file test predictions.
- `supplement_from_eee495/D07_08/ws_voltage_manual.json` — Manual WS voltage probe measurements.
- `supplement_from_eee495/D11/e2e_latency_report.json` — E2E latency report values.
- `supplement_from_eee495/D11/latency_measurements.csv` — Individual latency list.
- `supplement_from_eee495/D12/endurance_manifest.json` — 30-minute endurance manifest (`G3 1.2.0`).
- `analyze_lab_results.py` — Reproducible Python script computing all summary statistics.
- `computed_metrics_summary.json` — Output of `analyze_lab_results.py`.

## Re-run Verification
```powershell
python experiments/lab_results_20261231/analyze_lab_results.py
```
