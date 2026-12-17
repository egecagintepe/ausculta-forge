# SEMESTER II ROADMAP (EEE 496 — SPRING 2027)

1. **Module A — Rigid Coupler & Analogue Comparison (Weeks 1–4):**
   - Replace experimental plastic-bag sleeve with a rigid O-ring-sealed 3D-printed coupler (`INMP441` concentric with chestpiece tubing) and controlled mounting load to recover `<75 Hz` response.
   - Build `Kingstate KECG2740PBJ` + `MCP6022` analogue front end (parts received; deferral to EEE 496 discussed verbally with the advisor, written confirmation requested on 18 Dec under `DEC-01`) and execute `N=10` paired alternating `INMP441` vs `KECG2740PBJ` phantom trials in a quiet enclosure.
   - Measure calibrated acoustic sensitivity / `H1(f)` electrical reference.
2. **Module B — PCB Hardening, Differential Latency & 30-min Streaming (Weeks 2–6):**
   - Move from breadboard jumpers to a soldered prototype PCB (eliminating jumper intermittency and probe-ground ringing).
   - Add `0.6 s` I²S startup mute/mask in firmware so initial samples do not clip near `1.0 FS`.
   - Harden USB CDC ring buffer + host reader for uninterrupted `30-minute` (`86,400,000` samples) zero-loss streaming.
   - Perform safe differential oscilloscope `AUX -> I²S` E2E latency measurement.
3. **Module C — Hardware-Domain AI & Contact-Loss Calibration (Weeks 4–8):**
   - Fine-tune `HeartQC` and `AST` on labelled phantom/hardware recordings to eliminate the `clipping` / room-noise domain shift observed in Semester I.
   - Add visual countdown synchronization (`StartAck`-locked 10 Hz timer) and adaptive noise-floor thresholding for `contact_loss_intervals`.
