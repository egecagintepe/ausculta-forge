<div align="center">

<img src="assets/brand/logo-mark.svg" width="72" alt="AuscultaForge mark" />

# AuscultaForge

**Smart Digital Stethoscope — Phonocardiographic (`20–500 Hz`) Acquisition, DSP & Quality Metrology Platform**

[![Course](https://img.shields.io/badge/EEE495%20%2F%20EEE496-SDP4%20Senior%20Design-0f766e?style=flat-square)](docs/sdp/)
[![MCU](https://img.shields.io/badge/MCU-ESP32--S3--N16R8-1d4ed8?style=flat-square&logo=espressif&logoColor=white)](firmware/)
[![Firmware](https://img.shields.io/badge/ESP--IDF-v5.5.1-2563eb?style=flat-square)](firmware/)
[![Audio](https://img.shields.io/badge/I2S-INMP441%20%7C%2048%20kHz%2024--bit-0284c7?style=flat-square)](firmware/main/i2s_source.c)
[![Backend](https://img.shields.io/badge/Backend-Python%203.11%20%7C%20FastAPI-059669?style=flat-square&logo=python&logoColor=white)](software/pcg_app/)
[![Frontend](https://img.shields.io/badge/Frontend-React%20%2B%20TypeScript%20%2B%20Vite-0ea5e9?style=flat-square&logo=react&logoColor=white)](software/frontend/)

</div>

> [!NOTE]
> **Engineering Prototype & Non-Clinical Notice:**
> AuscultaForge is an undergraduate electrical and electronics engineering instrumentation platform focused on cardiac phonocardiography (**PCG**, `20–500 Hz`). It is **not** a certified medical device, makes **no** diagnostic claims, excludes lung auscultation and human-subject recordings, and conducts all physical characterization on an acoustic phantom and bench test rigs.

---

## Overview & Scope

AuscultaForge provides a reproducible end-to-end digital stethoscope pipeline from acoustic transduction to quantitative signal-quality metrology:

- **Cardiac Phonocardiography (`20–500 Hz`):** Centered on S1/S2 heart-sound characterization (`20–600 Hz` extended development filter preset).
- **Phantom-Based Acoustic Characterization:** Controlled excitation chain (`PC AUX` $\rightarrow$ `PAM8403` amplifier $\rightarrow$ `12 Ω` exciter $\rightarrow$ silicone breast phantom $\rightarrow$ stethoscope chestpiece & tubing $\rightarrow$ `INMP441` MEMS microphone).
- **Deterministic Embedded Streaming:** `48 kHz` mono `24-bit` (in `32-bit` I2S slot) acquisition on `ESP32-S3-N16R8` over native TinyUSB `CDC-ACM` using binary **Profile B** framing (`256` samples/frame, `CRC-32`, monotonic sequence, microsecond timestamps, 72-byte firmware telemetry).
- **Real-Time Host DSP & Persistence:** Single-owner USB session engine (`CanonicalSessionEngine`), causal SOS Butterworth filtering (`StreamingBandpass`), Welch PSD, cross-correlation alignment (`estimate_phantom_alignment`), coherence & S1/S2 correspondence, multidimensional signal-quality evaluation (`assess_signal_quality`), and `float32` WAV + `SHA-256` sidecar persistence (`SessionRecorder`).

---

## System Architecture

```mermaid
flowchart LR
  subgraph Physical["Physical & Acoustic Bench"]
    EXC["PC AUX -> PAM8403 -> 12Ω Exciter"] --> PH["Silicone Phantom + Stethoscope"]
    PH --> MIC["INMP441 Digital MEMS Mic (I2S: BCLK=4, WS=5, DIN=6, L/R=GND)"]
    G1["Deterministic G1 Generator (source_mode=1)"]
  end

  subgraph MCU["Embedded Unit: ESP32-S3-N16R8 (ESP-IDF v5.5.1)"]
    MIC --> I2S["I2S DMA Driver (48 kHz, 24-in-32)"]
    I2S --> ACQ["Acquisition Seam (source_mode 0 / 1)"]
    G1 --> ACQ
    ACQ --> FRM["Profile B Packetizer (256 samples/frame, CRC-32, Seq)"]
    FRM --> USB["TinyUSB Native USB CDC-ACM (VID 0x303A / PID 0x4001)"]
  end

  subgraph Host["Windows Host & Workstation"]
    USB --> ENG["CanonicalSessionEngine (Single-Owner USB Worker)"]
    ENG --> API["FastAPI REST + WebSocket Bridge (:8000)"]
    ENG --> CLI["Hardware & Metrology Runners (tools/hardware/)"]
    API --> DSP["SampleBlock DSP (Bandpass, Welch PSD, SignalQuality)"]
    DSP --> REC["Float32 raw.wav + session.json + SHA-256"]
    API --> UI["React + Vite Desktop UI (:3000)"]
  end
```

---

## Key Features & Modules

| Layer | Technology & Components | Capabilities |
| :--- | :--- | :--- |
| **Module A — Acoustic & Hardware** *(Kaan)* | `INMP441` MEMS Mic, `PAM8403`, `12 Ω` Exciter, RTV-2 Silicone Phantom, Dual-Head Stethoscope | Controlled acoustic phantom excitation, quiet-floor characterization, relative `20–500 Hz` swept response, digital headroom, and 10-repeat physical campaigns. |
| **Module B — Embedded & USB** *(Ozan)* | `ESP32-S3-N16R8`, `ESP-IDF v5.5.1`, `I2S DMA`, `TinyUSB CDC-ACM`, `Profile B` | Deterministic `G1` (`source_mode=1`) and live `I2S` (`source_mode=0`) streaming at `48 kHz`, `CRC-32` integrity, sequence/timestamp continuity, and `O(1)` endurance/backpressure tooling. |
| **Module C — Software, DSP & UI** *(Ege Çağın Tepe)* | `Python 3.11`, `FastAPI`, `SciPy/NumPy`, `React + TypeScript + Vite` | Single-owner USB runtime, causal SOS Butterworth DSP, Welch PSD, S1/S2 envelope correspondence, multidimensional quality checks, automated test suites, and `SHA-256` evidence packaging. |

---

## Hardware Pinout & Wire Protocol

| Signal | ESP32-S3 GPIO | INMP441 Pin | Notes |
| :--- | :---: | :---: | :--- |
| **Power** | `3V3` / `GND` | `VDD` / `GND` | Strictly `3.3 V` (`5 V` damages INMP441) |
| **Channel Select** | `GND` | `L/R` | Left I2S slot (`slot = 0`) |
| **Bit Clock (BCLK)** | `GPIO 4` | `SCK` | `48 kHz` $\times$ `64` (`3.072 MHz`) |
| **Word Select (LRCLK)** | `GPIO 5` | `WS` | `48 kHz` frame clock |
| **Serial Data (DOUT)** | `GPIO 6` | `SD` | `24-bit` two's complement in `32-bit` slot |

---

## Quick Start (Windows)

```powershell
# 1. Automated environment setup (.venv, Python & frontend dependencies)
.\scripts\handoff\windows_setup.ps1

# 2. Passive environment & firmware manifest verification
.\scripts\handoff\windows_preflight.ps1

# 3. Launch Desktop Workstation (FastAPI :8000 + React UI :3000)
.\scripts\dev.ps1

# 4. Run unified Final Lab Campaign (or offline simulation)
.\START_LAB_FINAL.ps1 -Simulate -NonInteractive
# Live hardware example:
.\START_LAB_FINAL.ps1 -Port COM10 -Operator "Kaan_Ozan_Ege"

# 5. Build thesis-ready CSV + 300 dpi PNG/SVG results from a campaign directory
.\.venv\Scripts\python.exe tools\hardware\build_thesis_results.py --campaign-dir experiments\final_lab_campaign
```

## Firmware Baseline & Known Limits

- **Final Firmware:** `G3` (`1.2.0`) — frozen for Semester I; rollback baseline: `G2` (`1.1.0`). Do not flash without verified rollback package and operator approval.
- **Acoustic Cutoff:** `INMP441` lower `-3 dB` acoustic cutoff is `~60 Hz` (`60 Hz–15 kHz`); sub-60 Hz S1 energy experiences roll-off.
- **BTL Safety:** `PAM8403` speaker outputs are bridge-tied load (BTL) and must **never** be connected to a grounded oscilloscope probe or common GND.
- **E2E Latency:** Hardware-synchronized DAC-to-ADC latency requires an external marker or common clock; without it, tools report `NOT_MEASURED` and label software timing strictly `host_observed_lag_ms`.
- **Single-Session 30-Min Endurance:** Late-December single-session `86,400,000`-sample manifest is pending from Ozan (Dec 9 combined `30.50 min` run does not satisfy single-session acceptance).
- **Documentation Entry Points:** [PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md) · [LAB_DAY_GUIDE_TR.md](docs/lab/final-campaign/LAB_DAY_GUIDE_TR.md) · [CANONICAL_PROTOCOL_SPEC.md](docs/review/2026-12-18/CANONICAL_PROTOCOL_SPEC.md) · [p01_v1_v2_rescore.csv](docs/review/p01_v1_v2_rescore.csv)

### Automated Verification
```powershell
# Core Python, protocol & hardware-harness suites
.\.venv\Scripts\python.exe -m pytest -q --ignore=research/ml/tests/test_pipeline.py

# Optional ML / AI bundle verification (separate .venv_ml environment)
.\.venv_ml\Scripts\python.exe -m pytest -q research/ml/tests/test_pipeline.py software/tests/test_research_ai_integration.py

# Frontend lint, tests & production build
Push-Location software/frontend; npm.cmd run lint; npm.cmd test; npm.cmd run build; Pop-Location
```

---

## Repository Structure

```text
ausculta-forge/
├── firmware/           # ESP-IDF v5.5.1 C/FreeRTOS firmware, C host unit tests & release manifests
├── software/
│   ├── pcg_core/       # DSP, Welch PSD, phantom alignment, S1/S2 correspondence & quality metrology
│   ├── pcg_app/        # Single-owner USB engine, FastAPI + WebSocket bridge & session persistence
│   ├── frontend/       # React + TypeScript + Vite desktop workstation
│   └── tests/          # Automated unit, integration & fault-injection test suites
├── tools/
│   ├── hardware/       # Phantom PCG, sweep, endurance, USB backpressure & lab runners
│   └── protocol_lab/   # Profile A/B binary wire codec & verification tools
├── docs/               # Architecture specs, protocol docs, SDP4 submissions & lab reports
├── scripts/            # Windows setup, preflight & delivery packaging scripts
└── data/               # Reference clinical PCG datasets (e.g., CirCor 40058_AV.wav)
```

---

## Team & License

- **Module A (Hardware & Acoustics):** Kaan (`@kaan0443-crypto`)
- **Module B (Embedded & USB):** Ozan (`@0zan0`)
- **Module C (Software, DSP & Integration):** Ege Çağın Tepe (`@egecagintepe`)
- **Course:** EEE495 / EEE496 Senior Design Project (`SDP4`)
