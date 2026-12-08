# Latency Measurement Report

- **Host Session Control + Drain Overhead (`N=23` captures):** Median `1034.8 ms`, p95 `1043.02 ms`, Max `1044.09 ms`, Min `1025.82 ms`.
- **Software Playback + Acoustic Cross-Correlation Lag (Stage C Sweeps):** `[695.15, 128.38, 125.69]` ms (non-deterministic Windows `winsound` buffering + acoustic path; NOT absolute hardware E2E latency).
- **Physical Hardware E2E Latency (Shared-Clock / Oscilloscope):** **`NOT_MEASURED`** (instrument unavailable; grounded scope clip must NOT be connected to PAM8403 BTL speaker outputs).
