# AuscultaForge — Project Context (Semester I Software Closeout)

**Course:** EEE495 / EEE496 Senior Design Project (`SDP4`)
**Team:**
- **Module A (Hardware & Acoustics):** Kaan (`@kaan0443-crypto`)
- **Module B (Embedded & USB):** Ozan (`@0zan0`)
- **Module C (Software, DSP & Integration):** Ege Çağın Tepe (`@egecagintepe`)

## Scope & Frozen Baselines

- **Primary Sensing Path (Semester I):** Digital `INMP441` MEMS microphone (`I2S`, `48 kHz`, 24-bit in 32-bit slot, `SCK=GPIO4`, `WS=GPIO5`, `SD=GPIO6`, `L/R=GND`) coupled via stethoscope tubing to a silicone phantom excited by `PC AUX -> PAM8403 -> 12 Ω exciter`.
- **Semester II Scope (Deferred):** Kingstate transducer comparison, analog front-end/ECM/ADC, custom PCB, and expanded physical validation.
- **Firmware Baseline:** Frozen — **`G3` (`1.2.0`)** final, **`G2` (`1.1.0`)** rollback. Zero firmware changes are part of the Semester I software closeout.
- **Wire Protocol:** Binary **Profile B** (`1,068 B` frame = `40 B` header + `1,024 B` payload for 256 samples + `4 B` CRC-32). Duplicate-frame rejection (`B-OPEN-01`) is fixed on host side in `software/pcg_app/canonical/session.py`, `engine.py`, and `tools/hardware/run_endurance_session.py`.
- **Backend API:** `93` HTTP endpoints and `1` WebSocket endpoint (`94` registered routes via `tools/audit_fastapi_routes.py`).

## Evaluation Standards

- **P01 v1 (Official / Preserved):** `NCC >= 0.35`, `coherence (20–250 Hz) >= 0.40`, `S1/S2 match >= 70%`, `mean timing jitter <= 45 ms`, `level ratio >= 12 dB`.
- **P01 v2 (Proposed — Pending Advisor Sign-off):** Configured in `config/p01_eval_v2.json` (zero-phase 4th-order Butterworth `20–500 Hz`, `0.6 s` startup trim before filtering, causal lag window `[0, 1200] ms`, fixed polarity from pilot or default `+1`). Never flips polarity per trial; inverted-without-pilot diagnostics are tagged `POST_HOC`.
- **Storage Rate:** `48,000 samples/s × 3 bytes/sample × 3,600 s = 518.4 MB/hour` (24-bit mono raw WAV).
- **Acoustic Sensor Limits:** `INMP441` SCK `0.5–3.2 MHz`, lower `-3 dB` cutoff `~60 Hz` (`60 Hz–15 kHz`); originally specified `PUI DMM-4026-B-I2S-R` SNR is `64 dBA` (datasheet).

## Key Workflows & Tools

| Task | Command / File |
|---|---|
| Unified Final Lab Campaign | `.\START_LAB_FINAL.ps1 -Port COMxx` (`-Simulate` for offline smoke) |
| P01 Rescoring (v1 vs v2) | `tools/hardware/rescore_p01.py` → `docs/review/p01_v1_v2_rescore.{csv,json}` |
| Contact Loss (3× guided) | `tools/hardware/run_contact_loss_guided.py` |
| Quality Detection Eval | `tools/hardware/evaluate_quality_detection.py` |
| 50 Hz Mains Layouts | `tools/hardware/analyze_mains_layouts.py` |
| E2E Latency (BTL-safe) | `tools/hardware/measure_e2e_latency.py` |
| Single-Session 30-min Validator | `tools/hardware/validate_endurance_manifest.py` |
| Thesis Results Builder | `tools/hardware/build_thesis_results.py` |

## Honest Status Reminders

- Missing physical measurements are always marked `NOT_MEASURED` or `NOT_EXECUTED`.
- Simulated campaigns carry `SIMULATED` watermarks on every plot and table.
- AI research models are **default OFF** and require separate `.venv_ml` for PyTorch inference.
- Raw WAVs containing ambient speech or private lab recordings stay local and out of GitHub.
