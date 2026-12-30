# AuscultaForge — Semester I Software Closeout Report

**Date:** 2026-12-30  
**Branch:** `feature/semester-1-final` (off `main @ a6d830e`)  
**Firmware Status:** **FROZEN** — `G3` (`1.2.0`) final, `G2` (`1.1.0`) rollback (`git diff main -- firmware/` is empty).

---

## 1. Work Package Summary (WP1–WP11)

| WP | Commit | Scope | Verification | Status |
|---|---|---|---|---|
| WP1 | `3fb01eb` | Duplicate audio frame rejection & 32-bit wraparound (`B-OPEN-01`) in `session.py`, `engine.py`, `run_endurance_session.py`, `CANONICAL_PROTOCOL_SPEC.md` | `test_duplicate_packet_handling.py` + endurance + G3 compat (`20 passed`) | Done |
| WP2 | `348cb4b` | Proposed P01 evaluation v2 (`config/p01_eval_v2.json`), causal lag alignment fixing `< 600 ms` lags with pre-filter `0.6 s` startup trim, polarity pilot CLI, `rescore_p01.py` | `test_p01_eval_v2.py` (`6 passed`), `15/15` trials rescored | Done |
| WP7 | `775682d` | Unified `START_LAB_FINAL.ps1` + `run_final_lab_campaign.py` (preflight, silent warm-up, 10 TR steps, atomic resume, skip `NOT_EXECUTED`, SHA-256 manifest, reopen check, backup ZIP) | `test_wp7_final_campaign.py` (`3 passed`) + full `-Simulate` smoke | Done |
| WP5 | `5a06073` | `START_ACK`-anchored `run_contact_loss_guided.py` (3× trials, unmarked → `INCONCLUSIVE`), `evaluate_quality_detection.py` (parent-level split, preserves `21/24` offline eval) | `test_wp5_contact_and_quality.py` (`2 passed`) | Done |
| WP3 | `0a2a155` | Fixed `48–52 Hz` spectral resolution / empty-mask handling in `w11_suite.py`, `signal_quality.py`, `analysis.py`, `signal_doctor.py`; added `analyze_mains_layouts.py` (`R0-T0/R1-T0/R1-T1`) | `test_wp3_mains_analysis.py` (`3 passed`) | Done |
| WP6 | `3c72b98` | Single-session `validate_endurance_manifest.py` (rejects combined manifests) + `compute_repeatability_metrics` (`ddof=1`, `% CV`), `"Relative to 100 Hz"` label, non-blocking writer + `max_host_read_stall_ms` | `test_wp6_endurance_and_repeatability.py` + endurance + S1/S2 (`19 passed`) | Done |
| WP4 | `2bf8eaa` | BTL-safe `measure_e2e_latency.py` (silence-calibrated threshold, false triggers, `ExternalMarkerProvider` + manual CSV, `NOT_MEASURED` without external marker) | `test_wp4_e2e_latency.py` (`3 passed`) | Done |
| WP8 | `5be1497` | `build_thesis_results.py` (`master_results.{csv,md}`, per-experiment CSV, 300 dpi PNG + SVG English axes, `NOT_MEASURED` for missing, `SIMULATED` watermark) | `test_wp8_thesis_results.py` (`1 passed`) + simulated smoke | Done |
| WP9 | `ffeb32a` | Removed unused `@google/genai` (36 packages removed); audited frontend serial/API contract | `lint` + 10 `tsx` test suites + `vite build` PASS | Done |
| WP10 | `2d24752` | Binary handle in `research/ml/ausculta_ml/inference.py`, added `python-multipart` to `research/ml/requirements.txt`, updated `ADR-0005` (`~60 Hz`, PUI `64 dBA`), `ADR-0006` (`0.5–3.2 MHz`, `518.4 MB/hour`), `ADR-0013` (`93 HTTP / 1 WS = 94 routes`), RTM fixes (`W07-B-LOSS`, `W10-C-CAL`), softened `680 ms` wording | `.venv_ml` `15 passed` | Done |
| WP11 | `a89d95a` | Updated `README.md`, created `docs/PROJECT_CONTEXT.md` & printable `docs/lab/final-campaign/LAB_DAY_GUIDE_TR.md`, prepended redirects to 5 old `START_HERE*.md`, expanded `.github/workflows/offline-validation.yml` (+ `soundfile`) | Clean clone + `validate_model.py` exit `0` | Done |

---

## 2. Final Verification Results

| Suite | Result |
|---|---|
| `.venv` core pytest (`--ignore=research/ml/tests/test_pipeline.py`) | **`699 passed, 8 skipped, 2 warnings, 0 failed`** (`175.13 s`) |
| `.venv_ml` ML & AI integration (`test_pipeline.py` + `test_research_ai_integration.py`) | **`15 passed, 2 warnings, 0 failed`** (`69.29 s`) |
| `firmware/candidates/g3_endurance/tests/validate_model.py` | **PASS** (exit `0`, both repo and clean clone) |
| Frontend (`npm.cmd run lint && npm.cmd test && npm.cmd run build`) | **PASS** (10 `tsx` test suites, `vite build` in `4.30 s`) |
| `START_LAB_FINAL.ps1 -Simulate -NonInteractive` | **`COMPLETED_SIMULATED`**, `46` files manifested, WAV/JSON reopen PASS, backup ZIP created |
| `build_thesis_results.py` (on simulated campaign) | `WATERMARK_MD=True`, `WATERMARK_SVG=True`, 7 CSVs + `master_results.{csv,md}` + 300 dpi PNG + SVG |
| `git diff main -- firmware/` | **Empty** (zero firmware modifications) |
| Clean local clone (`feature/semester-1-final`) | All key files present; `validate_model.py` exit `0` |

---

## 3. P01 Rescoring Highlights (`docs/review/p01_v1_v2_rescore.csv`)

- **Coverage:** **`15/15` preserved physical trials rescored (`0` missing raw WAVs)**; every `raw.wav` SHA-256 matched its report metadata (`True`).
- **`Nov25_Cardboard_P01`:** v1 NCC `0.06105`, coherence `0.1427`, S1/S2 `0.0%` → v2 **`lag=143.167 ms`, `signed_ncc=-0.62481` (`abs=0.62481`, `POST_HOC`), `envelope_ncc=0.80507`, `coherence=0.636`, `S1/S2=70.59%`, `jitter=18.6 ms`, `level_ratio=17.104 dB`**.
- **`Dec02_StageB_P01`:** v2 `lag=671.667 ms` (likely `winsound` cold-start latency), `signed_ncc=-0.33137` (`POST_HOC`), `envelope_ncc=0.66028`, `coherence=0.3186`, `S1/S2=58.82%`, `level_ratio=11.694 dB`.
- **`Dec02_StageD_R01..R10` (10 repeats):** v2 **`lag=123.7–159.0 ms`, `signed_ncc=-0.315..-0.333` (`POST_HOC`), `envelope_ncc=0.655–0.676`, `coherence=0.290–0.307`, `S1/S2=70.59–82.35%`, `jitter=11.9–17.7 ms`, `level_ratio=10.81–11.19 dB`**.
- **`Dec09_P01_Real`:** v2 `lag=162.729 ms`, `signed_ncc=+0.15737`, `envelope_ncc=0.4201`, `coherence=0.0803`, `S1/S2=58.82%` (quiet baseline `dec09_q01_on_1/raw.wav` is absent locally / speech-contaminated on the lab laptop).
- Official **v1 verdicts and thresholds remain completely unchanged**; no polarity was flipped per trial (`POST_HOC` tag used for inverted diagnostics without a pilot run).

---

## 4. Pending Physical Items & Pre-Lab Tasks

- **Late-December single-session 30-min endurance manifest:** **Ozan'dan bekleniyor** (only the Dec 9 `g3_endurance` run exists locally, which stopped at `1,111.063 s` with 25 gaps and 1 CRC error; combined `30.50 min` does not satisfy single-session acceptance).
- **Kaan (Module A):** Prepare phantom/stethoscope fixture, Pos A & Pos B markers, controlled contact-loss execution (`3×` with ENTER timestamps), quiet-room discipline during `Q01` captures.
- **Ozan (Module B):** Verify `INMP441 VDD = 3.3 V`, `L/R = GND`, `GPIO4/5/6`, run `50 Hz` cable layouts (`R0-T0`, `R1-T0`, `R1-T1`), perform BTL-safe oscilloscope WS voltage capture (manual entry + screenshot), and deliver the single-session 30-min `G3 1.2.0` endurance manifest.
- **Ege (Module C):** Run `.\START_LAB_FINAL.ps1 -Port COMxx`, verify single-COM ownership, archive `campaign_backup.zip`, generate `results/` via `build_thesis_results.py`, and perform manual desktop GUI inspection per `DEMO_RUNBOOK.md §1B`.

---

## 5. Single Advisor Question (P01 v2)

> **Question for Advisor:** Should the team adopt `config/p01_eval_v2.json` (zero-phase 4th-order Butterworth `20–500 Hz`, `0.6 s` pre-filter startup trim, causal lag window `[0, 1200] ms`, and a single **pilot-calibrated fixed polarity** rather than default `+1`, while keeping all v1 numerical thresholds unchanged) as the official Semester I/II P01 evaluation specification?

---

## 6. Branch Hygiene & Release Recommendation

- **`58` remote branches** are already merged into `main` (none deleted automatically). Full list is inspectable via `git branch -r --merged main`.
- **Recommendation:** After merging this PR and archiving the final physical campaign results, tag `v1.0.0-sem1-software-closeout` on `main` and consider pruning stale merged branches manually once the team confirms no open local checkouts rely on them.

---

## 7. Known Uncertainties & Limitations

- `cargo` / Rust toolchain is **not installed** in this Windows environment; Tauri Rust backend changes were not modified and were not recompiled locally (only verified via source inspection and prior PR #52).
- `Dec 9 q01_*` raw WAV files are not stored in this workspace (kept private/local on the lab laptop due to ambient speech contamination).
- `E2E` physical acoustic latency remains **`NOT_MEASURED`** pending a common clock or external marker.
- `Kingstate` transducer comparison, analog ECM/ADC front-end, and custom PCB are **Semester II** scope.
- `REQUIREMENTS_TRACEABILITY_MATRIX.csv` exists as a single canonical copy under `docs/review/2026-12-18/`; both `W07-B-LOSS` and `W10-C-CAL` were updated directly there (no duplicate copy found in repo).
