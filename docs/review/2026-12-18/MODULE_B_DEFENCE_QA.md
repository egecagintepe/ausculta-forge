# MODULE B DEFENCE Q&A — OZAN (EMBEDDED ACQUISITION & COMMUNICATION)

1. **Q: Verify your I²S clock math and oscilloscope measurements.**  
   **A:** At `f_s = 48 kHz` with 32-bit I²S slots per stereo channel (`2 × 32 = 64` bits/frame), theoretical `BCLK = 64 × 48,000 = 3.072 MHz` and `WS = 48.000 kHz`. Our oscilloscope measured `BCLK = 3.07–3.08 MHz` and `WS = 47.994–48.008 kHz` (`64×` ratio verified, `PASS`).

2. **Q: Why did active `WS` show `-2.30 V` to `+4.93 V` (`7.24 Vpp`) on the oscilloscope?**  
   **A:** Idle `WS` measured `3.17–3.41 V` (nominal `3.3 V` logic). The active overshoot/undershoot (`-2.30..+4.93 V`) is classified `INCONCLUSIVE` because a standard long ground-lead probe introduces inductive ringing on fast `3.08 MHz` edges; a short spring-ground tip measurement is needed in Semester II before concluding IC overvoltage.

3. **Q: Calculate your USB CDC frame size and required throughput.**  
   **A:** From `g3_endurance_part2_12min` telemetry (`144,180,000 bytes / 135,000 frames`), each frame is exactly `1,068 bytes` carrying `256` samples (`256 / 48,000 = 5.333 ms`). Frame rate is `48,000 / 256 = 187.5 frames/s`, giving `187.5 × 1,068 = 200,250 B/s ≈ 195.56 KiB/s ≈ 1.602 Mbps` (well within USB Full-Speed `12 Mbps` theoretical, `~1.6 Mbps` sustained CDC).

4. **Q: What caused the 30-minute endurance failure (`g3_endurance`), and why did 12-minute (`part2`) pass?**  
   **A:** `g3_endurance` ran cleanly for `~658 s`, then suffered `2` host-USB backpressure/ring-overflow bursts (`8` frames at `31,584,512`, `17` frames at `53,183,744` = `25` frames = `133.33 ms`, `0.012%`), followed by a single `CRC` error on `seq 208104` at `1,111.063 s` that transitioned `CanonicalSessionEngine` to `SessionState.ERROR`. In `part2` (`12 min`, `34,560,000` samples, `135,000` frames), `usb_partial_write_events = 0` and `ring_overflow_events = 0` (`PASS`). Combined across both sessions: `30.50 min` (`0.00729%` loss).

5. **Q: Why was `50 Hz` prominence higher when `PAM8403` / `5 V DC` supply was ON (`+13.8..+20.7 dB`) vs OFF (`+4.3..+9.8 dB`)?**  
   **A:** Powering the `5 V` bench DC supply and `PAM8403` introduced audible/electromagnetic `50 Hz` and `100/150 Hz` harmonics (`+21.9..+26.9 dB` at `100 Hz` on Dec 02), whereas the `ESP32-S3 + INMP441` USB-only chain (`OFF`) had a much lower mains signature.

6. **Q: Why was real acoustic E2E latency `NOT_MEASURED`?**  
   **A:** Safely measuring `AUX -> I²S` delay requires a common ground reference without touching the `PAM8403` BTL (`L+/L-`) speaker outputs (short-circuit hazard). Because safe differential probing was not available within the Dec 09 time budget, acoustic E2E latency remains `NOT_MEASURED`.
