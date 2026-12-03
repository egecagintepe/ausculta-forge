# AuscultaForge — Smart Digital Stethoscope (`EEE495 / EEE496`)

**Phonocardiographic (`20–500 Hz`) Acquisition, Signal Processing & Quality Metrology Platform**  
Department of Electrical and Electronics Engineering — Senior Design Project (`SDP4`)

> [!NOTE]
> **Engineering Prototype & Non-Clinical Notice:**
> AuscultaForge is an undergraduate engineering instrumentation platform for cardiac phonocardiography (**PCG**, `20–500 Hz`). It is **not** a certified medical device, makes **no** clinical or diagnostic claims, excludes lung auscultation and human-subject trials, and conducts all physical validation on an acoustic phantom and bench test rigs.

---

## 1. Project Purpose & Scope

AuscultaForge implements an end-to-end digital stethoscope acquisition and characterization pipeline:

- **Acoustic Modality:** Cardiac phonocardiography (**PCG**) focused on the `20–500 Hz` band (`20–600 Hz` extended development filter preset).
- **Phantom-Only Physical Testing:** Acoustic validation uses a controlled excitation chain (laptop AUX -> `PAM8403` amplifier -> 12-ohm exciter -> silicone breast phantom -> stethoscope chestpiece/tubing -> `INMP441` MEMS microphone).
- **Module Ownership (`SDP4`):**
  - **Module A (Kaan):** Acoustic transducer selection, analog/phantom rig, chestpiece coupling, and physical bench characterization.
  - **Module B (Ozan):** Embedded acquisition (`ESP32-S3`), I2S DMA driver, Profile B framing, native USB CDC-ACM transport, timing/endurance, and stress verification.
  - **Module C (Ege Çağın Tepe):** Host runtime (`CanonicalSessionEngine`), FastAPI/WebSocket bridge, React/Vite desktop workstation, DSP/filtering, quality assessment, automated test suites, and integration.

---

## 2. System Architecture & Components

```mermaid
flowchart LR
  subgraph Physical["Physical & Acoustic Layer"]
    PH["Silicone Phantom + Stethoscope Chestpiece"] --> MIC["INMP441 Digital MEMS Mic (I2S: BCLK=4, WS=5, DIN=6, L/R=GND)"]
    G1SRC["Deterministic G1 Generator (source_mode=1)"]
  end

  subgraph MCU["Embedded Unit: ESP32-S3-N16R8"]
    I2S["I2S DMA Driver (48 kHz, 24-in-32)"] --> ACQ["Acquisition Seam (source_mode 0 or 1)"]
    G1SRC --> ACQ
    ACQ --> FRM["Profile B Packetizer (256 samples/frame, CRC-32, Seq)"]
    FRM --> USB["TinyUSB Native USB CDC-ACM (VID 0x303A / PID 0x4001)"]
  end

  subgraph Host["Windows Host & AuscultaForge App"]
    USB --> ENG["CanonicalSessionEngine (Single-Owner USB Worker)"]
    ENG --> API["FastAPI REST + WebSocket Bridge (:8000)"]
    ENG --> CLI["Hardware Runners (tools/hardware/)"]
    API --> DSP["SampleBlock DSP (StreamingBandpass, Welch PSD, SignalQuality)"]
    DSP --> REC["Float32 raw.wav + session.json + SHA-256"]
    API --> UI["React + Vite Desktop UI (:3000)"]
  end
```

### Core Components
- **Firmware (`firmware/`):** ESP-IDF v5.5.1 C/FreeRTOS firmware supporting deterministic G1 (`source_mode=1`) and live I2S INMP441 (`source_mode=0`) streaming at `48 kHz` mono over TinyUSB CDC-ACM (`Profile B`, 256 samples/frame, `CRC-32`, monotonic sequence & microsecond timestamps).
- **DSP & Metrology (`software/pcg_core/`):** Causal SOS Butterworth filtering (`StreamingBandpass`), Welch PSD, cross-correlation alignment (`estimate_phantom_alignment`), coherence & S1/S2 envelope correspondence, multidimensional signal-quality assessment (`assess_signal_quality`), and `SessionRecorder` (`float32` WAV + `SHA-256`).
- **Desktop Application (`software/pcg_app/` & `software/frontend/`):** Single-owner USB session engine, FastAPI + WebSocket server (`:8000`), and React/Vite Device Center & Lab Mode UI (`:3000`).
- **Hardware & Lab Runners (`tools/hardware/`):** Phantom PCG validation (`run_phantom_pcg_experiment.py`), W11 lab launcher (`w11_lab_launcher.py`), `O(1)` disk-backed endurance logger (`run_endurance_session.py`), USB backpressure harness (`run_usb_backpressure_test.py`), and guided contact-loss runner (`run_contact_loss_guided.py`).

---

## 3. Syllabus Structure (`W01–W14`)

- **W01–W04 (Foundation & Design):** Team roles, cardiac-band and MCU/protocol studies, quality metric prototyping, component selection, and requirements specification.
- **W05–W08 (Bring-up & Acquisition):** Live streaming UI/recording, `48 kHz` real-input acquisition, packet-loss detection, frequency response, latency, and endurance infrastructure.
- **W09–W12 (Phantom & Quality Validation):** Synchronized clinical PCG (`40058_AV.wav`) phantom feasibility, quality-detector calibration, repeatability, USB stress, and mains-interference checks.
- **W13–W14 (Integration & Final Review):** Hardware/embedded/software chapters, baseline characterization, and integrated system rehearsal.

> Detailed weekly execution status, compliance matrices, and lab reports are indexed in [`docs/sdp/`](docs/sdp/) and [`docs/lab/2026-12-02/`](docs/lab/2026-12-02/).

---

## 4. Quick Setup & Running (Windows)

```powershell
# 1. Automated environment setup (.venv, Python & frontend dependencies)
.\scripts\handoff\windows_setup.ps1

# 2. Passive preflight & manifest verification
.\scripts\handoff\windows_preflight.ps1

# 3. Launch Desktop App (FastAPI :8000 + React UI :3000)
.\scripts\dev.ps1
```

### Automated Verification
```powershell
.\.venv\Scripts\python.exe -m pytest -q --ignore=research/ml/tests/test_pipeline.py
Push-Location software/frontend; npm.cmd run lint; npm.cmd test; npm.cmd run build; Pop-Location
```

---

## 5. Repository Layout

- `firmware/` — ESP32-S3 C/FreeRTOS firmware, C host unit tests, and staged release/rollback manifests.
- `software/` — Python DSP/metrology (`pcg_core`), USB/FastAPI runtime (`pcg_app`), React frontend (`frontend`), and pytest suites (`tests`).
- `tools/` — Hardware experiment runners (`tools/hardware/`) and Profile A/B protocol laboratory (`tools/protocol_lab/`).
- `docs/` — SDP4 weekly submissions, syllabus compliance matrices, architecture specs, and dated lab reports.
- `data/` — Clinical reference PCG datasets (`40058_AV.wav`) and manifests.
