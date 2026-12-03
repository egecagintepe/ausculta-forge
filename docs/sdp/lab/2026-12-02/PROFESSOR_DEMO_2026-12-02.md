# AuscultaForge — Professor Demo Guide (December 2, 2026)

**Presenter:** Ege (with Kaan & Ozan)  
**Architecture:** Single digital INMP441 → ESP32-S3 → USB CDC → FastAPI/React Desktop App

## 1. Launch Commands
```powershell
# Terminal 1: Backend (from repo root)
.\.venv\Scripts\python.exe -m uvicorn pcg_app.app:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 2: Frontend
cd software/frontend
npm run dev
```
Open `http://127.0.0.1:5173` in Chrome/Edge.

## 2. Live Demo Sequence
1. **Home / Device Center:** Show ESP32-S3 USB CDC detection (`VID 0x303A`), `source_mode=0`, `48 kHz` profile, and G2 firmware telemetry.
2. **Live Capture Controls:** Start a 10s live capture on the phantom rig, show real-time waveform & spectrogram, then stop cleanly.
3. **DSP Filter & Quality Metrics:** Toggle bandpass/cardiac filter presets, show SNR, clipping (`< 0.05%`), and S1/S2 envelope alignment.
4. **Export & Report Viewing:** Show the generated `raw.wav`, session JSON, and SHA-256 manifest.

## 3. OFFLINE BACKUP DEMO (If Live Hardware Is Unavailable)
- **Label:** `OFFLINE BACKUP DEMO` (never represent as live capture).
- Use **Recorded WAV Playback/Import** in the UI to load the archived November 25 physical phantom capture (`raw.wav`) and demonstrate waveform, spectrogram, DSP filters, and quality metrics.
