
"""Record one canonical Profile B session to a bounded-memory, 24-bit PCM WAV."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import queue
import shutil
import sys
import threading
import time
from typing import Any, Callable
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "software"))

from pcg_app.canonical.codec import (
    g2_post_target_drain,
    FRAME_FLAG_DMA_BUFFER_OVERFLOW, FRAME_FLAG_SAMPLE_DISCONTINUITY,
    FRAME_FLAG_SIMULATED_SOURCE, FRAME_FLAG_TIMESTAMP_VALID, FRAME_FLAG_USB_QUEUE_OVERFLOW,
)
from pcg_app.canonical.engine import CanonicalSessionEngine

NOMINAL_FS = 48000
FRAME_SAMPLES = 256
MAX_SAMPLES = 345600000


def _sha256_file(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


@dataclass
class CaptureCounters:
    frames: int = 0
    samples: int = 0
    sequence_gaps: int = 0
    duplicate_frames: int = 0
    next_sequence: int = 0
    last_sequence: int | None = None
    index_errors: int = 0
    timestamp_errors: int = 0
    format_errors: int = 0
    flagged_frames: int = 0
    first_timestamp_us: int | None = None
    last_timestamp_us: int | None = None

    def observe(self, packet: Any, *, strict_clock: bool, simulated: bool) -> bool:
        if self.last_sequence is not None and packet.sequence_id == self.last_sequence:
            self.duplicate_frames += 1
            return False
        if packet.sequence_id != self.next_sequence:
            gap = (packet.sequence_id - self.next_sequence) & 0xFFFFFFFF
            self.sequence_gaps += max(1, gap)
        self.last_sequence = packet.sequence_id
        self.next_sequence = (packet.sequence_id + 1) & 0xFFFFFFFF
        if packet.sample_index_start != self.samples:
            self.index_errors += 1
        if not packet.is_profile_b or packet.sample_rate_hz != NOMINAL_FS or packet.sample_count != FRAME_SAMPLES:
            self.format_errors += 1
        if packet.flags & (FRAME_FLAG_SAMPLE_DISCONTINUITY | FRAME_FLAG_DMA_BUFFER_OVERFLOW | FRAME_FLAG_USB_QUEUE_OVERFLOW):
            self.flagged_frames += 1
        if not simulated and packet.flags & FRAME_FLAG_SIMULATED_SOURCE:
            self.format_errors += 1
        ts = packet.timestamp_us
        if self.first_timestamp_us is None:
            self.first_timestamp_us = ts
        nominal = self.first_timestamp_us + packet.sample_index_start * 1000000 // NOMINAL_FS
        if (not packet.flags & FRAME_FLAG_TIMESTAMP_VALID
                or (self.last_timestamp_us is not None and ts <= self.last_timestamp_us)
                or (strict_clock and ts != nominal)):
            self.timestamp_errors += 1
        self.last_timestamp_us = ts
        self.frames += 1
        self.samples += packet.sample_count
        return True


def capture_wire_session(
    port: str,
    target_samples: int,
    *,
    on_packet: Callable[[Any], None] | None = None,
    before_read: Callable[[], None] | None = None,
    strict_clock: bool = True,
    engine_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Run HELLO, START, receive and STOP once, preserving partial capture evidence."""
    counts = CaptureCounters()
    done = threading.Event()
    error = None
    interrupted = False
    final = None
    drain = 0
    started = False
    offline = port.upper() in {"SIMULATED", "SIMULATED_ESP32_S3", "LOOPBACK"}
    started_at = time.monotonic()

    def fail(reason: str) -> None:
        nonlocal error
        error = error or reason
        done.set()

    def receive(packet: Any) -> None:
        if done.is_set():
            if error is None and counts.samples >= target_samples:
                fail("Device sent audio beyond the requested sample count.")
            return
        try:
            accepted = counts.observe(packet, strict_clock=strict_clock, simulated=offline)
            if accepted and on_packet is not None:
                on_packet(packet)
        except Exception as exc:
            fail(f"Recording failed: {exc}")
            return
        if counts.samples >= target_samples:
            done.set()

    engine = (engine_factory or CanonicalSessionEngine)(
        on_audio_packet=receive, on_disconnect=fail, before_read=before_read,
    )
    try:
        caps = engine.connect(port, timeout_s=4.0).result(timeout=6.0)
        if strict_clock and not offline and (
            caps.firmware_version_major, caps.firmware_version_minor
        ) != (1, 2):
            raise RuntimeError("Endurance requires the G3 firmware HELLO version (1.2.x).")
        engine.start_acquisition(target_samples=target_samples, source_mode=int(offline)).result(timeout=6.0)
        started = True
        if not done.wait(timeout=target_samples / NOMINAL_FS + 15.0):
            fail("Timed out waiting for the requested samples.")
    except KeyboardInterrupt:
        interrupted = True
        done.set()
    except Exception as exc:
        fail(str(exc))
    finally:
        if started:
            try:
                reply = engine.stop_acquisition().result(timeout=4.0)
                final = asdict(reply) if reply is not None else None
                if reply is not None and not offline and not strict_clock:
                    drain = g2_post_target_drain(reply, caps, target_samples)
            except Exception as exc:
                fail(f"STOP failed: {exc}")
        try:
            engine.disconnect().result(timeout=4.0)
        except Exception as exc:
            fail(f"Disconnect failed: {exc}")

    crc_errors = engine.session.decoder.total_frames_corrupted
    transport_ok = final is not None and all(final[field] == 0 for field in (
        "dma_overflow_events", "ring_overflow_events",
        "usb_timeout_events", "error_code", "usb_disconnect_events",
    ))
    clean_stop = (
        transport_ok and final["generated_samples"] == target_samples + drain
        and final["fully_queued_samples"] == target_samples and final["dropped_samples"] == drain
        and final["audio_frames_queued"] == counts.frames
        and (not strict_clock or offline or final["stop_reason"] == 0)
    )
    passed = (
        counts.samples == target_samples and counts.frames == target_samples // FRAME_SAMPLES
        and not any((error, interrupted, crc_errors, counts.sequence_gaps, counts.duplicate_frames,
                     counts.index_errors, counts.timestamp_errors, counts.format_errors, counts.flagged_frames))
        and clean_stop
    )
    return {
        **asdict(counts), "samples_received": counts.samples, "frames_received": counts.frames,
        "error": error, "interrupted": interrupted, "crc_errors": crc_errors, "stop_ack": final,
        "post_target_drained_samples": drain if passed else 0,
        "elapsed_s": round(time.monotonic() - started_at, 3),
        "status": "PASSED" if passed else "INTERRUPTED_PARTIAL_PRESERVED" if interrupted else "FAILED",
        "mode": "SIMULATED_WIRE" if offline else "PHYSICAL" if engine.physical_transport_opened else "BLOCKED",
    }


def _write_pcm24(handle: wave.Wave_write, samples: np.ndarray) -> None:
    packed = np.asarray(samples, dtype="<i4").view(np.uint8).reshape(-1, 4)
    handle.writeframesraw(packed[:, :3].tobytes())


def run_endurance_session(
    output_dir: Path,
    target_seconds: float = 1800.0,
    sample_rate_hz: int = NOMINAL_FS,
    port: str | None = None,
    simulate: bool = False,
    accelerated: bool = False,
    operator: str = "Team_AuscultaForge",
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Record a single live session or generate a deterministic offline disk test."""
    if sample_rate_hz != NOMINAL_FS or not math.isfinite(target_seconds) or target_seconds <= 0:
        raise ValueError("Use a positive finite duration at 48000 Hz.")
    nominal_samples = target_seconds * NOMINAL_FS
    if math.isclose(nominal_samples, round(nominal_samples), rel_tol=0, abs_tol=1e-6):
        nominal_samples = round(nominal_samples)
    target_frames = math.ceil(nominal_samples / FRAME_SAMPLES)
    target_samples = target_frames * FRAME_SAMPLES
    if target_samples > MAX_SAMPLES:
        raise ValueError("G3 supports up to 345,600,000 samples in one session.")

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    wav_path = output_dir / "endurance_raw.wav"
    manifest_path = output_dir / "endurance_manifest.json"
    if wav_path.exists() or manifest_path.exists():
        raise FileExistsError(f"Choose a fresh output directory: {output_dir}")

    report: dict[str, Any] = {
        "candidate_id": "G3_ENDURANCE_30MIN_CANDIDATE",
        "timestamp_utc_start": datetime.now(timezone.utc).isoformat(),
        "operator": operator, "port": port, "target_seconds": target_seconds,
        "target_samples": target_samples, "total_frames_expected": target_frames,
        "sample_rate_hz": sample_rate_hz, "sample_width_bytes": 3,
    }
    started_at = time.monotonic()
    samples_written = 0
    max_host_read_stall_ms = 0.0
    if not simulate and (not port or port.upper() in {"SIMULATED", "SIMULATED_ESP32_S3", "LOOPBACK"}):
        report.update(mode="BLOCKED", status="FAILED", error="A physical serial port is required.")
    elif shutil.disk_usage(output_dir).free < target_samples * 3 + 65536:
        report.update(mode="BLOCKED", status="FAILED", error="Insufficient space for the requested WAV.")
    else:
        write_q: queue.Queue[np.ndarray | None] = queue.Queue(maxsize=256)
        writer_errors: list[str] = []
        last_enqueue_ns = [time.perf_counter_ns()]

        try:
            with wav_path.open("xb") as file, wave.open(file, "wb") as wav:
                wav.setparams((1, 3, sample_rate_hz, 0, "NONE", "not compressed"))

                def _writer_loop() -> None:
                    nonlocal samples_written
                    try:
                        while True:
                            item = write_q.get()
                            if item is None:
                                break
                            _write_pcm24(wav, item)
                            samples_written += len(item)
                            if progress_callback and (samples_written >= target_samples or samples_written // 256 % 188 == 0):
                                progress_callback({
                                    "frames_received": samples_written // FRAME_SAMPLES,
                                    "total_expected_frames": target_frames,
                                    "samples_received": samples_written, "target_samples": target_samples,
                                    "elapsed_s": round(time.monotonic() - started_at, 2),
                                })
                    except Exception as exc:
                        writer_errors.append(str(exc))

                writer_thread = threading.Thread(target=_writer_loop, daemon=True)
                writer_thread.start()

                def append(samples: np.ndarray) -> None:
                    nonlocal max_host_read_stall_ms
                    t_enq0 = time.perf_counter_ns()
                    if writer_errors:
                        raise RuntimeError(f"Background writer failed: {writer_errors[0]}")
                    write_q.put(np.asarray(samples, dtype=np.int32), timeout=5.0)
                    stall_ms = (time.perf_counter_ns() - t_enq0) / 1_000_000.0
                    if stall_ms > max_host_read_stall_ms:
                        max_host_read_stall_ms = stall_ms
                    last_enqueue_ns[0] = t_enq0

                try:
                    if simulate:
                        report["mode"] = "SIMULATED_ACCELERATED" if accelerated else "SIMULATED"
                        chunk = FRAME_SAMPLES * (188 if accelerated else 10)
                        for start in range(0, target_samples, chunk):
                            t = np.arange(start, min(start + chunk, target_samples)) / sample_rate_hz
                            signal = 0.25 * np.sin(2 * np.pi * 120 * t) + 0.10 * np.sin(2 * np.pi * 240 * t)
                            append(np.rint(signal * 8388608).astype(np.int32))
                            if not accelerated:
                                time.sleep(len(t) / sample_rate_hz)
                        report.update(status="PASSED", sequence_gaps=0, crc_errors=0, frames_received=target_frames)
                    else:
                        report.update(capture_wire_session(port, target_samples, on_packet=lambda p: append(p.raw_samples)))
                finally:
                    write_q.put(None)
                    writer_thread.join(timeout=15.0)
                    if writer_errors:
                        report.update(status="FAILED", error=f"Background writer failed: {writer_errors[0]}")
        except KeyboardInterrupt:
            report["status"] = "INTERRUPTED_PARTIAL_PRESERVED"
        except OSError as exc:
            report.update(status="FAILED", error=str(exc))

    report["timestamp_utc_end"] = datetime.now(timezone.utc).isoformat()
    report["samples_received"] = samples_written
    report["host_elapsed_seconds"] = round(time.monotonic() - started_at, 3)
    report["max_host_read_stall_ms"] = round(max_host_read_stall_ms, 3)
    if wav_path.is_file():
        report.update(raw_wav_path=str(wav_path), raw_wav_sha256=_sha256_file(wav_path),
                      file_size_bytes=wav_path.stat().st_size)
        try:
            with wave.open(str(wav_path), "rb") as wav:
                if wav.getnframes() != samples_written or wav_path.stat().st_size != 44 + 3 * samples_written:
                    raise ValueError("WAV length disagrees with the number of samples written.")
        except (wave.Error, EOFError, ValueError) as exc:
            report.update(status="FAILED", error=str(exc))
    manifest_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--target-seconds", type=float, default=1800.0)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "experiments/sessions/endurance_session_candidate")
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--accelerated", action="store_true")
    parser.add_argument("--operator", default="Kaan_Ozan_Ege")
    args = parser.parse_args()
    report = run_endurance_session(**vars(args))
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
