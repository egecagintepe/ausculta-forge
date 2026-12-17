# FRIDAY DEMO RUNBOOK — 18 DECEMBER 2026

**Duration:** ~5–7 minutes  
**Safety & Scope:** USB-powered ESP32-S3 + INMP441 only; phantom/recorded playback only; no human subjects; no diagnostic claim.

---

## 1. Pre-Demo Verification (Offline / No Hardware Required)
1. Confirm backend starts cleanly without AI dependencies (`.venv`):
   ```powershell
   .\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'software'); from pcg_app.app import create_app; a = create_app(); print('FastAPI app OK:', len(a.routes), 'routes')"
   ```
2. Confirm frontend TypeScript/unit suite (`software/frontend`): `npm.cmd test` (runs the `tsx` regression chain; `-- --run` is a Vitest flag not used here) and `npm.cmd run lint; npm.cmd run build`.

---

## 1B. Manual GUI Verification Checklist (Run by Ege)
1. Launch `.\scripts\dev.ps1`.
2. Load `40058_AV.wav` and `Nov25_Cardboard_P01`.
3. Check the waveform, spectrogram and playback.
4. Toggle bandpass `20–500 Hz` and the `50 Hz` notch.
5. Record and stop, then confirm the session appears in the library.
6. Export the manifest.
7. Open the Research AI panel and confirm it shows `"disabled"`.
8. Take one screenshot per step, with no private speech audio.

---

## 2. Primary Sequence (If Hardware Is Connected on Bench)
1. **Port Discovery:** `.\.venv\Scripts\python.exe .\tools\hardware\run_phantom_pcg_experiment.py --discover-ports` (expect `VID:0x303A PID:0x4001`, e.g., `COM10`).
2. **Short 10 s Live Capture:** Run `run_endurance_session` (`target_seconds=10`) or launch the desktop UI and show live `48 kHz` waveform + `20–500 Hz` spectrogram + zero CRC/drop telemetry (`G3 1.2.0`).
3. **Live DSP Toggle:** Toggle `20–500 Hz` Butterworth bandpass and `50 Hz` notch filter on the recorded signal.

---

## 3. Explicitly Labelled Offline Replay Fallback (Recommended for Fast Review)
If lab hardware is not connected or room noise is high, label the demo explicitly as **`[OFFLINE_REPLAY_FALLBACK — PRE-RECORDED PHYSICAL PHANTOM DATA]`**:
1. **Reference Clinical Playback:** Play `data/raw/week6_real_pcg_20261026/circor/40058_AV.wav` in the desktop UI Audition player.
2. **Pre-Recorded Physical Phantom Replay:** Load `Nov25_Cardboard_P01` (`trial_20261125_095717_275ae8`) or `Dec02_StageD_Repeat1` (`0` CRC, `0` drops) and show each filter variant separately (never combining variants; distinguishing signed NCC from `|NCC|`):
   - `Nov25_Cardboard_P01` (`w09_w10_p01_dsp_comparison.csv`): `raw` (signed NCC `-0.2456`, `|NCC| 0.2456`, S1/S2 `25.0%` `4/16`), `bp_20_500` (signed NCC `-0.5858`, `|NCC| 0.5858`, S1/S2 `62.5%` `10/16`), `bp_20_250` (signed NCC `-0.4703`, `|NCC| 0.4703`, S1/S2 `93.8%` `15/16`), `bp_20_500_notch50` (signed NCC `-0.5855`, `|NCC| 0.5855`, S1/S2 `56.2%` `9/16`).
   - Longitudinal figures (`docs/lab/2026-12-09/reports/figures/fig1..fig4.png`).
3. **Advisory AI Demo (`.venv_ml`):** Show `dec09_ai_bundle_evaluation.csv` (`HeartClean` enhancement vs `HeartQC`/`AST Seed 51` domain-shift warning).
4. **Verified Offline Execution Evidence:** Automated end-to-end backend run (`tools/hardware/run_offline_desktop_demo.py`) captured in `DEMO_EXECUTION_EVIDENCE.json` (reference & phantom WAV upload `200`, DSP filter toggle `200`, stream/record `200`, analysis-summary & manifest export `200`, AI disabled fallback `403`).
