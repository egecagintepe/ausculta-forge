# Module B (Ozan) — December 2, 2026 Embedded System & USB Report

- **Module Owner:** Ozan (`@0zan0`, Module B — ESP32-S3, Firmware, USB, Embedded Systems)
- **Execution Date:** 2026-12-02 (Academic Week 10; includes early W11 prep)

## 1. Embedded & USB Acquisition Evidence
- **Hardware & Firmware:** `ESP32-S3 (UID: 0xb1aa7cc4)` on `COM10` (`VID: 0x303a`, `PID: 0x4001`), INMP441 I2S (`SCK=GPIO4`, `WS=GPIO5`, `SD=GPIO6`, `L/R=GND`), frozen G2 firmware `1.1.0` (`48 kHz`, `source_mode=0`, Profile B 256-sample frames).
- **Nominal USB Integrity (`Stage F`):** Across **23 physical captures** (`11,040,000` samples = `230 s`), total CRC failures = **`0`**, total dropped frames = **`0`**, total in-stream dropped samples = **`0`** (`VERIFIED_PASS` for `W07-B-LOSS`).
- **Host Session Overhead (`N=23`):** Median `1034.8 ms`, p95 `1043.02 ms`, max `1044.09 ms`, min `1025.82 ms` (control + drain overhead).

## 2. Firmware Audit & Prepared Next-Session Tooling (Not Flashed / Not Physically Executed)
- **10-Second Firmware Cap (`firmware/components/g1/include/g1.h` & `g1.c`):** Frozen G2 enforces `#define G1_TARGET_SAMPLES 480000U` (`10.0 s` max) and rejects larger requests with `G1_ERR_CONFIG`.
- **G3 30-Min Endurance Prep:**
  - Host `O(1)` disk-backed live streaming writer + `KeyboardInterrupt` recovery implemented in `tools/hardware/run_endurance_session.py` and offline-tested (`PASS`).
  - Firmware preparation spec documented in `firmware/releases/g3_endurance_candidate_prep/README.md` (`G1_TARGET_SAMPLES`, `uint64_t` counters, `esp_task_wdt`, USB/ring overflow). Physical 30-min run remains **`NOT_EXECUTED`**.
- **USB Backpressure Stress Harness:**
  - Controlled `0 / 20 / 100 / 500 ms` host-read stall + recovery harness implemented in `tools/hardware/run_usb_backpressure_test.py` and unit-tested (`PASS`). Physical stress run remains **`STRESS_NOT_TESTED`**.
- **Hardware E2E Latency:** **`NOT_MEASURED`** (oscilloscope/shared-clock trigger deferred to next lab session; grounded scope clip must NOT touch PAM8403 BTL speaker outputs).
