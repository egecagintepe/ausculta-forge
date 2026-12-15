# EEE 495 INTERIM REPORT DRAFT (PROPOSED FORMAT)

**Title:** AuscultaForge: Design, Embedded Acquisition, and Acoustic Phantom Characterisation of a Smart Digital Stethoscope  
**Course:** EEE 495 Senior Design Project I (Semester I)  
**Date:** 15 December 2026 (Prepared for 18 December 2026 Supervisor Review)  
**Team:** Ünal Kaan Öztürk (Module A), Ozan (Module B), Ege Çağıntepe (Module C)  
**Format Note:** *This draft follows a proposed EEE 495 interim-report structure aligned with `docs/official-docs/SDP4_Digital_Stethoscope_Plan_EN.docx` and `SDP_Assessment_Criteria_for_Students.docx`.*

---

## Abstract
AuscultaForge is an open-source, USB-powered digital phonocardiography (PCG) acquisition and analysis prototype targeting the `20–500 Hz` cardiac auscultation band. During Semester I, the team implemented and physically evaluated a complete end-to-end bench chain comprising an RTV-2 silicone acoustic phantom driven by a `12 Ω` exciter and PAM8403 amplifier, a stethoscope chestpiece coupled to an `INMP441` digital MEMS microphone (`48 kHz`, 24-bit I²S), an `ESP32-S3` microcontroller running canonical framed USB CDC firmware (`G2 1.1.0` / `G3 1.2.0`), and a Python/React desktop application with classical DSP and advisory quality checks. Across November 25, December 2, and December 9 laboratory campaigns, the system demonstrated physical acoustic transmission (`120 Hz` `+26.85 dB`, `240 Hz` `+30.70 dB`), `12-minute` uninterrupted zero-loss streaming (`34,560,000` samples, `0` CRC errors, `0` sequence gaps), `30.50-minute` cumulative capture across two sessions (`0.00729%` packet loss), oscilloscope-verified I²S clocks (`BCLK 3.07–3.08 MHz`, `WS 47.994–48.008 kHz`), and `1.59%` RMS repeatability across ten PCG repeats. Strict waveform cross-correlation (`NCC ≥ 0.35`) and uninterrupted `30-minute` endurance remain open engineering targets for Semester II alongside the deferred analogue transducer comparison (`KECG2740PBJ`). All validation was performed on an acoustic phantom; no human subjects were recorded and no diagnostic claim is made.

---

## 1. Introduction & Engineering Problem
Cardiac auscultation concentrates diagnostic acoustic energy in `20–500 Hz` (primarily `20–250 Hz` for S1/S2). Conventional acoustic stethoscopes lack digital archiving and quantitative quality feedback, whereas naive microphone-to-PC setups lack deterministic timing, packet-loss telemetry, and acoustic phantom validation. The Semester I engineering problem is to establish a repeatable, measurable digital acquisition chain from phantom to host software, characterising noise floor, relative frequency response, mains interference (`50 Hz`), repeatability, and protocol integrity.

---

## 2. Measurable Requirements (Modules A, B, C)
*Approved baseline requirements (`SDP4_Digital_Stethoscope_Plan_EN.docx`) vs newly proposed quantitative targets (`[PROPOSED]` pending Dec 18 advisor confirmation):*
- **Module A (Hardware & Acoustics):** Cardiac band `20–500 Hz`; quiet floor `< 0.002 FS` `[PROPOSED]`; zero-clipping steady headroom `> 12 dB`; repeatability `CV < 5%` `[PROPOSED]`; 50 Hz mains prominence documented; matched analogue vs digital comparison (`KECG2740PBJ` deferred to Semester II).
- **Module B (Embedded & Protocol):** `48 kHz`, 24-bit I²S (`BCLK = 64 × f_s = 3.072 MHz`, `WS = 48 kHz`); `256` samples/frame (`5.333 ms`/frame); CRC-16/CCITT per frame; monotonic sequence & `µs` timestamp; USB throughput `≥ 200.25 kB/s` (`1,068 B/frame × 187.5 fps`).
- **Module C (Host App, DSP & QC):** Live waveform/spectrogram; lossless 24-bit WAV + SHA-256 manifest; `20–500 Hz` Butterworth bandpass + `50/100/150 Hz` notch; automated quality check (`clipping`, `50 Hz hum`, `silence/contact_loss`); non-diagnostic advisory AI research pipeline.

---

## 3. System Architecture
```
[CirCor 40058_AV.wav] -> [Laptop AUX 100%] -> [PAM8403 5V BTL] -> [12Ω Exciter]
    -> [RTV-2 Silicone Phantom] -> [Stethoscope Chestpiece + Tubing] -> [INMP441 I2S]
    -> [ESP32-S3 (G2 1.1.0 / G3 1.2.0)] -> [USB CDC 1068 B/frame] -> [Host Python/React]
```
- **INMP441 Pinout:** `VDD -> 3.3V`, `GND -> GND`, `L/R -> GND`, `SCK -> GPIO4`, `WS -> GPIO5`, `SD -> GPIO6`.
- **Canonical Frame Spec:** `1,068` bytes/frame (`256` 24-bit/32-bit packed samples + header + `µs` timestamp + `sample_index_start` + CRC), `187.5` frames/s = `200,250 B/s` (`195.56 KiB/s`, `1.602 Mbps`).

---

## 4. Module Contributions
- **Module A (Ünal Kaan Öztürk):** RTV-2 silicone phantom fabrication, suspended/plastic-sleeve stethoscope coupling, PAM8403/exciter assembly, W05/W07/W08/W09/W10/W11 physical measurement protocols and PDF reports.
- **Module B (Ozan):** ESP32-S3 + INMP441 hardware bring-up, I²S clock/pin verification (`BCLK 3.07–3.08 MHz`, `WS 47.994–48.008 kHz`), G2/G3 firmware flashing & rollback verification, USB CDC backpressure stress testing.
- **Module C (Ege Çağıntepe):** Canonical session engine (`G3 1.2.0` compatibility), automated phantom/sweep/contact-loss test harnesses, longitudinal DSP optimization, isolated `.venv_ml` AI bundle evaluation, regression suites, and repository/release engineering.

---

## 5. Experimental Methods & Results (Physical vs Simulated Separated)

### 5.1 Noise Floor & 50 Hz Mains Interference (W05 / W12 — Physical)
- **Dec 02 Clean Lab:** `OFF` steady `20–500 Hz` RMS `0.000568–0.000816 FS`; `ON` `0.000722–0.000959 FS`. `50 Hz` prominence rose from `+4.34..+9.76 dB` (`OFF`) to `+13.79..+15.39 dB` (`ON`), with `100 Hz` (`+21.9..+26.9 dB`) and `150 Hz` (`+24.3..+26.7 dB`) PSU/amp harmonics.
- **Dec 09 Crowded Lab:** `OFF` steady RMS `0.005277–0.008054 FS`, `ON` `0.002837–0.003185 FS`, with `300–3400 Hz` speech-band spikes (`>2.5×` median). Retained private; `50 Hz` prominence `+17.07..+20.74 dB` (`ON`).

### 5.2 Relative Frequency Response & Repeatability (W06 / W08 / W11 — Physical)
- **Aligned `20–500 Hz` Sweeps:** Mean coherence `0.383–0.409` (Dec 02) and `0.224–0.338` (Dec 09). Low-frequency attenuation `-10.5 to -14.2 dB` below `75 Hz` relative to `100 Hz`; upper-band emphasis `+7.7 to +14.4 dB` at `300–500 Hz`. Relative end-to-end only (no electrical `H1(f)` reference).
- **10-Repeat Level Stability (Dec 02 Stage D):** Mean RMS CV `1.59%`, mean S1/S2 event agreement `76.47%`.

### 5.3 Endurance, USB Stress & Oscilloscope Clocks (W08 / W11 — Physical)
- **G2 USB Backpressure:** `0 ms` & `20 ms` delays -> `0` gaps, `0` CRC (`PASS`); `100 ms` -> `4` gaps, `1` CRC; `500 ms` -> `72` gaps; `RECOVERY` -> `0` gaps, `0` CRC (`PASS`).
- **G3 Endurance:** Attempt 1 (`g3_endurance`) aborted at `1,111.063 s` (`53,268,224` samples, `25` gaps, `1` CRC on `seq 208104` -> `FAILED`, preserved). Post-error recovery passed (`96,000` samples, `0` errors). Attempt 2 (`12 min`) **PASSED** (`34,560,000` samples, `135,000` frames, `0` CRC, `0` gaps). Combined `30.50 min` (`87,828,224` samples, `0.00729%` loss across 2 sessions; not uninterrupted).
- **Oscilloscope:** `BCLK 3.07–3.08 MHz` (`PASS`), `WS 47.994–48.008 kHz` (`PASS`), `64×` ratio (`PASS`). Active `WS` overshoot (`-2.30 to +4.93 V`) marked `INCONCLUSIVE` (probable probe-ground inductance artifact). Real acoustic E2E latency `NOT_MEASURED`.

### 5.4 Phantom PCG Feasibility & DSP Filtering (W09 / W10 — Physical + Offline DSP)
- **Dec 02 `PCG_V2`:** Steady SNR `15.48 dB`, `NCC -0.0472`, Coherence `0.1585`, S1/S2 `57.1%` (`bp_20_500`).
- **Dec 09 `P01`:** Steady SNR `-2.63 dB` (due to `3.3–4.4×` higher crowded-lab noise floor), `NCC +0.1554` (`bp_20_500`), Coherence `0.0904`, S1/S2 `56.2%` (`9/16`) / `62.5%` (`10/16` with `bp_20_250`).
- **Contact Loss (Dec 09):** `0` CRC, `0` drops (`PASS`); `32.3%` RMS drop observed (`0.002772 -> 0.001876 FS`, `PASS`); automated detector `INCONCLUSIVE` due to room noise & `1–2 s` PowerShell countdown lag.

---

## 6. Supplementary AI Research (Non-Diagnostic)
Evaluated `auscultaforge_research_models_v1.zip` (`11/11` SHA-256 verified) in isolated `.venv_ml`: `HeartClean` consistently improved 4-second `|NCC|` across all physical captures (`+8.8%` to `+68.4%`), whereas `HeartQC` and `AST LoRA Seed 51` exhibited domain shift on uncalibrated noisy hardware audio (`Q01_ON_1` scored `0.6301` on `AST`).

---

## 7. Discussion, Limitations & Semester II Roadmap
Key limitations: experimental plastic-bag coupler attenuates `<75 Hz`, `0.6 s` I²S startup transient clips near `1.0 FS`, `KECG2740PBJ` analogue comparison is deferred, and uninterrupted `30-min` USB streaming needs ring-buffer/host hardening. Semester II addresses rigid 3D-printed coupling, `KECG2740PBJ` + `MCP6022` AFE comparison, differential E2E latency measurement, hardware-domain AI calibration, and soldered PCB hardening.

---

## 8. References
1. PhysioNet CirCor DigiScope Phonocardiogram Dataset (`40058_AV.wav`).  
2. `docs/official-docs/SDP4_Digital_Stethoscope_Plan_EN.docx` & `SDP_Assessment_Criteria_for_Students.docx`.  
3. Repository evidence: `docs/lab/2026-11-25/`, `docs/lab/2026-12-02/`, `docs/lab/2026-12-09/reports/`.
