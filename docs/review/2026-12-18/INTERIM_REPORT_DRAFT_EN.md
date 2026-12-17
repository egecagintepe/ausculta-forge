# EEE 495 INTERIM REPORT DRAFT (PROPOSED FORMAT)

**Title:** AuscultaForge: Design, Embedded Acquisition, and Acoustic Phantom Characterisation of a Smart Digital Stethoscope  
**Course:** EEE 495 Senior Design Project I (Semester I)  
**Date:** 15 December 2026 (Prepared for 18 December 2026 Supervisor Review)  
**Team:** Ünal Kaan Öztürk (Module A), Özgür Ozan Yıldız (Module B), Ege Çağın Tepe (Module C)  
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
- **Module A (Hardware & Acoustics):** Cardiac band `20–500 Hz`; quiet floor `< 0.002 FS` `[PROPOSED]`; zero-clipping steady headroom `> 12 dB`; repeatability `CV < 5%` `[PROPOSED]`; 50 Hz mains prominence documented; matched analogue vs digital comparison (`Kingstate KECG2740PBJ` parts received; deferral to EEE 496 discussed verbally with the advisor, written confirmation requested on 18 Dec under `DEC-01`).
- **Module B (Embedded & Protocol):** `48 kHz`, 24-bit I²S (`BCLK = 64 × f_s = 3.072 MHz`, `WS = 48 kHz`); `256` samples/frame (`5.3333 ms`/frame); **CRC-32** IEEE 802.3 per frame (CRC-16/CCITT belongs to legacy Profile A); monotonic sequence & `µs` timestamp; USB throughput `≥ 200.25 kB/s` (`1,068 B/frame × 187.5 fps`).
- **Module C (Host App, DSP & QC):** Live waveform/spectrogram; `float32 raw.wav` (host recorder) and `3-byte` packed PCM24 `endurance_raw.wav` + SHA-256 manifest; `20–500 Hz` Butterworth bandpass + `50/100/150 Hz` notch; automated quality check (`clipping`, `50 Hz hum`, `silence/contact_loss`); non-diagnostic advisory AI research pipeline.

---

## 3. System Architecture
```
[CirCor 40058_AV.wav] -> [Laptop AUX 100%] -> [PAM8403 5V BTL] -> [12Ω Exciter]
    -> [RTV-2 Silicone Phantom] -> [Stethoscope Chestpiece + Tubing] -> [INMP441 I2S]
    -> [ESP32-S3 (G2 1.1.0 / G3 1.2.0)] -> [USB CDC 1068 B/frame] -> [Host Python/React]
```
- **INMP441 Pinout:** `VDD -> 3.3V`, `GND -> GND`, `L/R -> GND`, `SCK -> GPIO4`, `WS -> GPIO5`, `SD -> GPIO6`.
- **Canonical Frame Spec:** `1,068` bytes/frame (`40 B` header + `256 × 4 B` int32 payload + `4 B` CRC-32), `187.5` frames/s = `200,250 B/s` (`195.56 KiB/s`, `1.602 Mbps`).

---

## 4. Module Contributions *(to be confirmed by each member)*
- **Module A (Ünal Kaan Öztürk):** RTV-2 silicone phantom fabrication, suspended/plastic-sleeve stethoscope coupling, PAM8403/exciter assembly, W05/W07/W08/W09/W10/W11 physical measurement protocols and PDF reports.
- **Module B (Özgür Ozan Yıldız):** ESP32-S3 + INMP441 hardware bring-up, I²S clock/pin verification (`BCLK 3.07–3.08 MHz`, `WS 47.994–48.008 kHz`), G2/G3 firmware flashing & rollback verification, USB CDC backpressure stress testing (firmware/protocol implementation attribution subject to commit/member confirmation).
- **Module C (Ege Çağın Tepe):** Canonical session engine (`G3 1.2.0` compatibility), automated phantom/sweep/contact-loss test harnesses, longitudinal DSP optimization, isolated `.venv_ml` AI bundle evaluation, regression suites, and repository/release engineering.

---

## 5. Experimental Methods & Results (Physical vs Simulated Separated)

### 5.1 Noise Floor & 50 Hz Mains Interference (W05 / W12 — Physical)
- **Dec 02 Clean Lab:** `OFF` steady `20–500 Hz` RMS `0.000568–0.000816 FS`; `ON` `0.000722–0.000959 FS`. `50 Hz` prominence rose from `+4.34..+9.76 dB` (`OFF`) to `+13.79..+15.39 dB` (`ON`), with `100 Hz` (`+21.9..+26.9 dB`) and `150 Hz` (`+24.3..+26.7 dB`) PSU/amp harmonics.
- **Dec 09 Crowded Lab:** `OFF` steady RMS `0.005277–0.008054 FS`, `ON` `0.002837–0.003185 FS`, with `300–3400 Hz` speech-band spikes (`>2.5×` median). Retained private; `50 Hz` prominence `+17.07..+20.74 dB` (`ON`).

### 5.2 Relative Frequency Response & Repeatability (W06 / W08 / W11 — Physical)
- **Aligned `20–500 Hz` Sweeps (`H1 = |Pxy / Pxx|` over well-excited `γ² ≥ 0.5` bins):** Mean coherence `0.383–0.409` (Dec 02) and `0.224–0.338` (Dec 09). On Dec 02 official sweeps 1–3, `H1` peaked at `208.01 Hz` (`+22.12 to +23.41 dB` vs `100 Hz`), measured `-0.40 to -0.68 dB` at `75 Hz`, and rolled off at `300–400 Hz` (`-5.24 to -12.49 dB`). On Dec 09 sweeps 1–3, `H1` measured `-13.01 to -13.17 dB` at `75 Hz`, peaked at `161.13 Hz` (`+5.54 to +6.18 dB` in sweeps 1 & 3), and rolled off at `400 Hz` (`-8.82 to -11.98 dB`). Relative end-to-end only (no electrical `H1(f)` reference).
- **10-Repeat Level Stability (Dec 02 Stage D):** Mean RMS CV `1.59%`, mean S1/S2 event agreement `76.47%`.

### 5.3 Endurance, USB Stress & Oscilloscope Clocks (W08 / W11 — Physical)
- **G2 USB Backpressure:** `0 ms` & `20 ms` delays -> `0` gaps, `0` CRC (`PASS`); `100 ms` -> `4` gaps, `1` CRC; `500 ms` -> `72` gaps; `RECOVERY` -> `0` gaps, `0` CRC (`PASS`).
- **G3 Endurance:** Attempt 1 (`g3_endurance`) aborted at `1,111.063 s` (`53,268,224` samples, `25` gaps, `1` CRC on `seq 208104` -> `FAILED`, preserved). Post-error recovery passed (`96,000` samples, `0` errors). Attempt 2 (`12 min`) **PASSED** (`34,560,000` samples, `135,000` frames, `0` CRC, `0` gaps). Combined `30.50 min` (`87,828,224` samples, `0.00729%` loss across 2 sessions; not uninterrupted).
- **Oscilloscope:** `BCLK 3.07–3.08 MHz` (`PASS`), `WS 47.994–48.008 kHz` (`PASS`), `64×` ratio (`PASS`). Active `WS` overshoot (`-2.30 to +4.93 V`) marked `INCONCLUSIVE` (probable probe-ground inductance artifact). Real acoustic E2E latency `NOT_MEASURED`.

### 5.4 Phantom PCG Feasibility & DSP Filtering (W09 / W10 — Physical + Offline DSP)
*Metric note: reported "SNR" is `20·log10(RMS(capture)/RMS(quiet))` between two separate recordings—an `(S+N)/N` cross-recording level ratio, not a same-window SNR.*
- **Nov 25 `Cardboard_P01`:** Same-day quiet ref (`session_20261125_093843_959d7eb0`) steady level ratio `17.30 dB` (cross-session Dec 02 ref `23.47 dB`); signed NCC `-0.2456` raw (`-0.5858` `bp_20_500`); S1/S2 `25.0%` raw, `62.5%` (`10/16`) `bp_20_500`, `93.8%` (`15/16`) `bp_20_250`.
- **Dec 02 `PCG_V2`:** Steady level ratio `15.48 dB`, signed NCC `-0.0472`, Coherence `0.1585`, S1/S2 `42.9%` raw / `57.1%` (`bp_20_500`).
- **Dec 09 `P01`:** Steady level ratio `-2.63 dB` (reflecting that the speech-contaminated `Q01_ON_1` reference period was louder than the P01 period—invalid under non-stationary noise, **not** proof that PCG was below noise), signed NCC `+0.1554` (`bp_20_500`), `bp_20_500` Coherence `0.0904`, S1/S2 `56.2%` (`9/16`) `bp_20_500` / `62.5%` (`10/16`) `bp_20_250`.
- **Contact Loss (Dec 09):** `0` CRC, `0` drops (`PASS`); `32.3%` RMS amplitude drop observed (`0.002772 -> 0.001876 FS`; squared-RMS `~54.2%`, `PASS`); automated detector `INCONCLUSIVE` due to room noise & `1–2 s` PowerShell countdown lag.

---

## 6. Supplementary AI Research (Non-Diagnostic)
Evaluated `auscultaforge_research_models_v1.zip` (`11/11` SHA-256 verified) in isolated `.venv_ml`: `HeartClean` increased 4-second `|NCC|` in 7 of 9 evaluated windows (decreasing on `Dec09_ContactLoss_5_9s` `0.0784→0.0753` and `Clinical_Ref_40058_AV` `0.1777→0.1458`), whereas `HeartQC` exhibited domain shift (`clipping` on unclipped hardware captures) and local `AST LoRA Seed 51` failed strict parity (`0.6274` vs `0.4341`), so AST scores are not interpretable as model output.

---

## 7. Discussion, Limitations & Semester II Roadmap
Key limitations: Dec 09 plastic-sleeve coupler showed `-13 dB` attenuation at `75 Hz`, `0.6 s` I²S startup transient clips near `1.0 FS`, `Kingstate KECG2740PBJ` parts arrived and analogue comparison deferral to EEE 496 was discussed verbally with the advisor (written confirmation requested `DEC-01`), and uninterrupted `30-min` USB streaming needs hardening. Semester II addresses rigid 3D-printed coupling, `KECG2740PBJ` + `MCP6022` AFE comparison, differential E2E latency measurement, hardware-domain AI calibration, and soldered PCB hardening.

---

## 8. References
1. PhysioNet CirCor DigiScope Phonocardiogram Dataset (`40058_AV.wav`).  
2. `docs/official-docs/SDP4_Digital_Stethoscope_Plan_EN.docx` & `SDP_Assessment_Criteria_for_Students.docx`.  
3. Repository evidence: `docs/lab/2026-11-25/`, `docs/lab/2026-12-02/`, `docs/lab/2026-12-09/reports/`.
