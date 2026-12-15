# CANONICAL DEVICE-TO-COMPUTER PROTOCOL SPECIFICATION (PROFILE B)

**Status:** Draft Complete — **Module B (Ozan) Sign-Off: PENDING** | **Module C (Ege) Sign-Off: PENDING**  
**Date:** 15 December 2026  
**Source Implementation:** `software/pcg_app/canonical/session.py`, `software/pcg_app/canonical/acceptance.py`

---

## 1. Supported Firmware Versions
- `SUPPORTED_FIRMWARE_VERSIONS = ((1, 0, 0), (1, 1, 0), (1, 2, 0))` (`G1/G2` `1.0.0`/`1.1.0` and `G3` `1.2.0`).

## 2. Transport & Frame Layout
- **Transport:** USB CDC virtual serial port (`VID: 0x303A`, `PID: 0x4001`, e.g., `COM10`).
- **Audio Parameters:** `48,000 Hz`, mono (`1` channel), `24-bit` meaningful resolution (`encoding = 1`, written as `3-byte` packed PCM in `endurance_raw.wav` / float32 in `raw.wav`).
- **Frame Size:** `256` samples/frame (`5.333 ms`/frame) = **`1,068` bytes/frame** on wire (verified from G3 telemetry: `144,180,000 bytes / 135,000 frames = 1,068 B/frame`).
- **Sustained Wire Throughput:** `48,000 / 256 = 187.5 frames/s` × `1,068 B` = **`200,250 B/s`** (`195.56 KiB/s`, `1.602 Mbps`).

## 3. Header, Sequence, Timestamps & Integrity
- **Sequence ID:** Strictly monotonic `sequence_id` starting at `0` (`sequence_errors` increments on any gap/duplicate/reorder).
- **Sample Index & Timestamp:** `sample_index_start` increments by `256` per frame; `timestamp_us` tracks `session_reference_time_us + sample_index_start * 1,000,000 // 48,000`.
- **Flags & Drops:** Profile B flags (`0x20 | 0x01 | 0x80 = 0xB1`), `mcu_buffer_drops` counter per frame.
- **CRC:** Per-frame CRC verification (`crc_ok`); any CRC failure transitions the host state machine immediately.

## 4. Commands, Error Behaviour & Recovery
1. **Handshake & Start:** `HELLO` (capabilities & version check) -> `START` (`source_mode=0` for physical `INMP441`, `48 kHz`, `1 ch`) -> `START_ACK` (establishes `session_reference_time_us` and triggers synchronized `on_capture_started` callback).
2. **Streaming & Stop:** `AUDIO` frames (`256` samples each) -> `STOP` -> `STOP_ACK` (returns `generated_samples`, `fully_queued_samples`, `dropped_samples`, `dma_overflow_events`, `ring_overflow_events`, `usb_partial_write_events`, `audio_bytes_queued`, `stop_reason`, `error_code`).
3. **Error Behaviour:** Any CRC error or sample-index discontinuity transitions `CanonicalSessionEngine` into `SessionState.ERROR`, rejecting subsequent frames (`stop_ack = null`, raw WAV preserved up to failure point).
4. **Recovery:** Host closes/reopens CDC session and issues a fresh `HELLO` -> `START` sequence (physically verified after both `100/500 ms` USB stress and `g3_endurance` CRC abort).
