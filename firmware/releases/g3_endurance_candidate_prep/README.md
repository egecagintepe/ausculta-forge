# G3 30-Minute Endurance Firmware Candidate Preparation (Not Flashed)

- **Frozen G2 Blocker:** `firmware/components/g1/include/g1.h` line 6 defines `#define G1_TARGET_SAMPLES 480000U` (`10.0 s` max at `48 kHz`), and `firmware/components/g1/g1.c` line 88 rejects `req.target_samples > G1_TARGET_SAMPLES` with `G1_ERR_CONFIG`.
- **Preserved Rollback:** `firmware/g1_rollback_backup/` and `firmware/releases/g2_candidate_20261117/` remain untouched.
- **Prepared Candidate Change (For Future Authorized Lab Session Only):**
  - Update `G1_TARGET_SAMPLES` from `480000U` to `86400000U` (`1,800 s` at `48 kHz`) in an isolated branch/build before `idf.py build` and operator-authorized `idf.py -p COM10 flash`.
  - Verify `uint64_t` sample/timestamp counters (`reference_us`, `generated_samples`, `target`), `uint32_t` frame `sequence` (`337,500` frames fits without 32-bit wrap), I2S DMA/ring buffer overflow counters, `esp_task_wdt` watchdog feeding across 1,800 s, and USB CDC TX backpressure handling.
  - Pair with `tools/hardware/run_endurance_session.py --port COM10 --target-seconds 1800` (already implemented and offline-tested with `O(1)` `IncrementalWavWriter`, bounded RAM, and `KeyboardInterrupt` partial preservation).
- **Status:** `PREPARED_NOT_FLASHED` (no unauthorized firmware modification or flash performed).
