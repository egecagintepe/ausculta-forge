# Future Physical Lab Checklist (Remaining W08 / W09 / W10 / W11 Items)

## Safety & Prerequisites (Mandatory Before Any Run)
- **Equipment:** ESP32-S3 (`COM10`), INMP441 (`VDD=3.3V`, `GND`, `L/R->GND`, `SCK->GPIO4`, `WS->GPIO5`, `SD->GPIO6`), 5 V DC Supply (nominal 5 V), PAM8403 (`FIXED` gain), 12-ohm exciter, silicone phantom, stethoscope chestpiece + rigid/gasket coupling (replace experimental plastic-bag sleeve if targeting formal P01 NCC/Coherence PASS), oscilloscope / logic analyzer (for E2E latency ONLY).
- **Safety:** Verify `3.3 V` on INMP441 `VDD-GND`; **NEVER connect a grounded oscilloscope clip to PAM8403 BTL speaker outputs** (measure single-ended DAC/AUX input or use isolated/differential probe); keep Windows volume at documented `100%`; stop immediately for heat, odor, or saturation.
- **Firmware Authorization:** Required ONLY for Test 1 (30-min endurance) because frozen G2 firmware `firmware/components/g1/include/g1.h` caps `G1_TARGET_SAMPLES = 480000U` (`10 s`). Preserve rollback backup before any flash.

---

## Remaining Physical Tests

| Test | Owner | Prerequisites | Exact Command | Expected Measurements & Pass/Fail Criteria |
|---|---|---|---|---|
| **1. 30-Min Endurance (`W08-B-ENDURANCE`)** | Ozan | Approved endurance firmware (`G1_TARGET_SAMPLES >= 86400000U`) flashed with rollback preserved; `COM10` free | `.venv\Scripts\python.exe tools\hardware\run_endurance_session.py --port COM10 --target-seconds 1800 --operator "Kaan_Ozan_Ege"` | `>= 86,400,000` samples (`1,800 s`, `48 kHz`), `337,500` frames, `0` CRC errors, `sequence_gaps == 0`, bounded RAM, intact WAV + SHA-256. |
| **2. USB Host-Read Backpressure (`W11-B-STRESS`)** | Ozan | Frozen G2 firmware OK; `COM10` free | `.venv\Scripts\python.exe tools\hardware\run_usb_backpressure_test.py --port COM10 --target-samples 48000 --output experiments\w11_lab\usb_stress_live.json` | Requested vs observed stalls (`0, 20, 100, 500 ms`), `sequence_gaps == 0`, `crc_errors == 0`, clean post-stress recovery (`status == PASS`). |
| **3. Shared-Clock Hardware E2E Latency (`W08-B-LATENCY`)** | Ozan / Kaan | Oscilloscope or logic analyzer on AUX single-ended input + ESP32 GPIO/USB marker (NO grounded clip on BTL) | Trigger capture on pulse/chirp edge; log `StartAck`, first sample, and scope `delta_t` | Measured electrical-to-acoustic/USB `delta_t` median, p95, max, and uncertainty. |
| **4. Formal P01 PCG Retest (`W09-A/C-PCG`)** | Kaan / Ege | Proper gasket/sealed chestpiece-to-INMP441 coupling (replacing plastic-bag sleeve); `COM10` free; clean quiet baseline | `.venv\Scripts\python.exe tools\hardware\run_phantom_pcg_experiment.py --port COM10 --reference data\raw\week6_real_pcg_20261026\circor\40058_AV.wav --quiet-session <CLEAN_QUIET_JSON> --play-audio --verify-audio-routing` | `SNR >= 12.0 dB`, `Signed NCC >= 0.35`, `Coherence (20-250 Hz) >= 0.40`, `S1/S2 >= 70%`, `Near-clipping <= 0.01%`. |
| **5. Physical 50 Hz & Contact-Loss Captures (`W10-C-CAL`)** | Ege | `COM10` free; controlled physical contact-loss (lift chestpiece cleanly) & mains/50 Hz condition | `.venv\Scripts\python.exe tools\hardware\run_phantom_pcg_experiment.py --quiet-baseline-only --port COM10 --notes "W10_PHYSICAL_ARTIFACT"` | Independent held-out physical `TP/FP/FN`, Precision/Recall for contact-loss & 50 Hz hum. |
