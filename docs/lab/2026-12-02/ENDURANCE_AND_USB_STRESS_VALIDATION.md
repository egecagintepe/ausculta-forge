# Endurance and USB Backpressure Validation

- **30-Minute Endurance (`tools/hardware/run_endurance_session.py`):** Implemented live `CanonicalSessionEngine` + `O(1)` `IncrementalWavWriter` disk-backed streaming, sequence/CRC/drift tracking, and `KeyboardInterrupt` partial preservation. Unit-tested with mocked transport (`PASS`).
- **Firmware Blocker for Physical 30-Min Run:** Frozen G2 firmware `firmware/components/g1/include/g1.h` line 6 enforces `#define G1_TARGET_SAMPLES 480000U` (`10.0 s` max), and `g1.c` line 88 rejects `req.target_samples > G1_TARGET_SAMPLES` with `G1_ERR_CONFIG`. Physical 30-min status: **`NOT_TESTED`**.
- **USB Backpressure Harness (`tools/hardware/run_usb_backpressure_test.py`):** Implemented `0 / 20 / 100 / 500 ms` host-read stall suite + post-stress recovery. Unit-tested (`PASS`). Physical stress execution: **`STRESS_NOT_TESTED`**.
- **Nominal Physical USB Integrity:** `23` captures, `11,040,000` samples, `0` CRC errors, `0` dropped frames (`PASS`).
