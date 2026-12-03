# EEE495 — Continuous Performance & Optimization Backlog

**Note:** None of the future DSP optimization tasks below have been applied to the raw December 2 recordings. Original `raw.wav` files and official `INCONCLUSIVE` / `FAIL` / `PARTIAL` verdicts are preserved untouched.

## 1. W09 PCG DSP & Coupling Optimization (`PERFORMANCE_VALIDATION_PENDING`)
- **Band-pass filter optimization:** Evaluate narrower cardiac-band shaping (`25–250 Hz` vs `20–500 Hz`) while keeping raw WAVs separate from processed outputs.
- **Digital signal preprocessing & spectral denoising:** Suppress stationary DC-supply/room noise floor without distorting S1/S2 transient envelopes.
- **Temporal alignment & phase/polarity analysis:** Investigate why acoustic cavity + plastic-bag coupling yields `~3 ms` half-cycle polarity inversion (`-0.43` vs `+0.20` signed NCC) and `~0.13–0.96 s` Windows `winsound` startup offset.
- **Acoustic transfer-function compensation:** Use `Stage C` `3x` sweep data (`150–300 Hz` `+21–22 dB` relative peak) to characterize cavity resonance; replace plastic-bag sleeve with rigid gasketed coupling for formal `P01` retest.
- **S1/S2 extraction improvement:** Reduce envelope jitter and improve peak-match consistency (`58.82%` in Stage B `P01` vs `76.47%` mean in Stage D 10-repeat).

## 2. W10 Quality Detector (`CONTINUOUS_IMPROVEMENT`)
- **Contact-loss interval detection improvement:** Replace whole-record `is_silent` RMS check with sliding-window (`0.5–1.0 s`) energy-drop detection so sub-interval contact loss (`FN=1` in `Stage G`) is caught without raising `FPR`.
- **Threshold optimization & held-out validation:** Calibrate on independent physical contact-loss (`tools/hardware/run_contact_loss_guided.py`) and 50 Hz captures in the next lab session.

## 3. W08 / W11 Deferred Hardware Executions
- **30-Min Continuous Endurance (`W08-B-ENDURANCE`):** Build/flash authorized G3 endurance firmware (`G1_TARGET_SAMPLES >= 86400000U`, `uint64_t` counters, `esp_task_wdt`, USB/ring checks) and run `tools/hardware/run_endurance_session.py --port COM10 --target-seconds 1800`.
- **Hardware E2E Latency (`W08-B-LATENCY`):** Oscilloscope/shared-clock trigger on single-ended AUX + ESP32 marker (never grounded clip on PAM8403 BTL outputs).
- **USB Backpressure Stress (`W11-B-STRESS`):** Run `tools/hardware/run_usb_backpressure_test.py --port COM10`.
