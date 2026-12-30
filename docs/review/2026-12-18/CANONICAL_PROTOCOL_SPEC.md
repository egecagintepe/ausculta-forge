# CANONICAL DEVICE-TO-COMPUTER PROTOCOL SPECIFICATION (PROFILE B)

**Status:** Draft Complete — **Module B (Özgür Ozan Yıldız) Sign-Off: PENDING** | **Module C (Ege Çağın Tepe) Sign-Off: PENDING**  
**Date:** 17 December 2026 (Verified against commit `37ea41132a464398506815c60f9609ca9f923fee`)  
**Source Implementation:** `software/pcg_app/canonical/codec.py`, `software/pcg_app/canonical/session.py`, `software/pcg_app/canonical/acceptance.py`, `firmware/components/g1/g1.c`, `firmware/candidates/g3_endurance/components/g1/g1.c`

---

## 1. Supported Firmware Versions & Transport
- `SUPPORTED_FIRMWARE_VERSIONS = ((1, 0, 0), (1, 1, 0), (1, 2, 0))` (`G1/G2` `1.0.0`/`1.1.0` and `G3` `1.2.0`).
- **Transport:** USB CDC virtual serial port (`VID: 0x303A`, `PID: 0x4001`, e.g., `COM10`).
- **Audio Parameters:** `48,000 Hz`, mono (`1` channel), `24` meaningful bits in `32`-bit signed little-endian `int32` container (`encoding = 1`). Host persistence writes `3-byte` packed PCM24 (`endurance_raw.wav`) or `float32` (`raw.wav`).
- **Throughput:** `256` samples/frame (`5.3333 ms`/frame) = `1,068` bytes/frame × `187.5` frames/s = **`200,250 B/s`** (`195.56 KiB/s`, `1.602 Mbps`), matching measured G3 telemetry (`144,180,000 bytes / 135,000 frames = 1,068 B/frame`).

---

## 2. Profile B Frame Layout (`40 + 256×4 + 4 = 1,068 B` for Audio)

### 2.1. 40-Byte Little-Endian Header (`struct.pack("<4sBBHIIQQHBBBBH", ...)`)
| Offset | Size (B) | Format | Field | Notes |
|---:|---:|---|---|---|
| `0` | `4` | `4s` | `magic` | `PROFILE_B_MAGIC` |
| `4` | `1` | `B` | `protocol_version` | `1` |
| `5` | `1` | `B` | `msg_type` | `AUDIO_DATA`, `HELLO_REQ/ACK`, `STREAM_START_REQ/ACK`, `STREAM_STOP_REQ/ACK`, `STATUS`, `ERROR_NOTIFICATION` |
| `6` | `2` | `H` | `flags` | 16-bit bitmask (Section 3) |
| `8` | `4` | `I` | `sequence_id` | Monotonic `u32` packet sequence |
| `12` | `4` | `I` | `sample_rate_hz` | Nominal `48,000` |
| `16` | `8` | `Q` | `timestamp_us` | `u64` microseconds (Section 4) |
| `24` | `8` | `Q` | `sample_index_start` | `0` for control frames; increments by `sample_count` for audio |
| `32` | `2` | `H` | `sample_count` | `0` for control frames; `256` for Profile B audio frames |
| `34` | `1` | `B` | `meaningful_bits` | `24` |
| `35` | `1` | `B` | `container_bits` | `32` |
| `36` | `1` | `B` | `channels` | `1` |
| `37` | `1` | `B` | `encoding` | `1` (`signed_pcm`) |
| `38` | `2` | `H` | `mcu_buffer_drops` | Telemetry drop counter clamped to `65535` (`g1.c`) |

### 2.2. Payload & Trailer
- **Audio Payload (`256 × 4 = 1,024 B`):** `int32` little-endian (`<i4`), 24 meaningful bits in 32-bit container.
- **Trailer (`4 B`):** IEEE 802.3 **CRC-32** (`binascii.crc32(data) & 0xFFFFFFFF`, `<I`) computed over `header + payload` (40 + 1,024 = 1,064 B). Total audio frame = `40 + 1,024 + 4 = 1,068 B`. (Note: CRC-16/CCITT belongs to legacy Profile A only.)

---

## 3. 16-Bit Frame Flags (`codec.py` & `g1.c`)
| Bit | Mask | Constant (`codec.py`) | Set by current `g1.c`? |
|---:|---|---|---|
| `0` | `0x0001` | `FRAME_FLAG_TIMESTAMP_VALID` | Yes (all audio & control frames) |
| `1` | `0x0002` | `FRAME_FLAG_SAMPLE_DISCONTINUITY` | Conditional (`dropped_samples \|\| dma_overflow_events`) |
| `2` | `0x0004` | `FRAME_FLAG_DMA_BUFFER_OVERFLOW` | Conditional (`dma_overflow_events > 0`) |
| `3` | `0x0008` | `FRAME_FLAG_USB_QUEUE_OVERFLOW` | Conditional (`dropped_samples > source_drops`) |
| `4` | `0x0010` | `FRAME_FLAG_CLIPPING_DETECTED` | **Not set** in `firmware/components/g1/g1.c` or `firmware/candidates/g3_endurance/components/g1/g1.c` |
| `5` | `0x0020` | `FRAME_FLAG_SIMULATED_SOURCE` | Conditional (`source_mode == SOURCE_MODE_SYNTH_RAMP` only) |
| `6` | `0x0040` | `FRAME_FLAG_DIAGNOSTIC_TONE` | **Not set** in `firmware/components/g1/g1.c` or `firmware/candidates/g3_endurance/components/g1/g1.c` |
| `7` | `0x0080` | `FRAME_FLAG_SESSION_ACTIVE` | Yes (audio frames, `START_ACK`, `STATUS`) |
| `8–15` | `0xFF00` | Reserved | `0` |

- **Base Flags by Mode:**
  - **G1 Synthetic (`SOURCE_MODE_SYNTH_RAMP`):** `0x0001 | 0x0020 | 0x0080 = 0x00A1` (NOT `0xB1`).
  - **Physical I²S (`source_mode=0`):** `0x0001 | 0x0080 = 0x0081`.
  - **Note on `acceptance.py`:** The mask `not (flags & ~0xb1)` in `acceptance.py` applies to the **G1 synthetic acceptance policy only**.

---

## 4. Timestamps, Commands, Error Behaviour & Recovery
- **Timestamps (`g1.c` L225–226):** Synthetic frames (`SOURCE_MODE_SYNTH_RAMP`) are stamped with `reference_us + index * 1,000,000U / 48,000U` (enforced by G1 `acceptance.py`). Physical I²S frames use `meta.timestamp_us` from the acquisition path.
- **Commands:** `HELLO_REQ` -> `HELLO_ACK` -> `STREAM_START_REQ` (`source_mode=0`, `48 kHz`, `1 ch`) -> `STREAM_START_ACK` (`session_reference_time_us`, triggers `on_capture_started`) -> `AUDIO_DATA` -> `STREAM_STOP_REQ` -> `STREAM_STOP_ACK` (72 B telemetry).
- **Error Behaviour (`session.py`):**
  - CRC-32 failure -> transitions to `SessionState.ERROR` (`stop_ack = null`, raw WAV preserved up to abort).
  - Device `ERROR_NOTIFICATION` or `sample_count == 0` -> transitions to `SessionState.ERROR`.
  - Sequence gap (`AF-STR-001`) or duplicate sequence (`AF-STR-002`) -> emits diagnostic `WARNING` + decoder counters (does **not** transition to `ERROR`).
  - Sample-index discontinuity (`AF-STR-003`) -> increments `host_index_discontinuities` + emits `WARNING` (does **not** transition to `ERROR`, which is why `g3_endurance` continued through `25` missing frames and stopped only at the CRC-32 error on `seq 208104`).
- **Recovery:** Host closes/reopens CDC session and issues a fresh `HELLO` -> `START` sequence (physically verified after `100/500 ms` USB backpressure and `g3_endurance`).
- **Open Item (`B-OPEN-01`, Fixed in Semester I software closeout — pending merge):** `HostProtocolSession._handle_audio_frame` now rejects duplicate `sequence_id` frames before incrementing `host_samples_accepted` / `host_audio_frames_accepted` / `received_audio_frames`, increments `host_duplicate_frames`, emits `AF-STR-002` `WARNING` with a counter snapshot, and sets `last_packet_was_duplicate = True` so `CanonicalSessionEngine` skips downstream WAV/callback forwarding. `CaptureCounters.observe()` in `tools/hardware/run_endurance_session.py` likewise tracks `duplicate_frames` with 32-bit sequence wraparound and fails `passed` on duplicates. Covered by `software/tests/test_duplicate_packet_handling.py`.
