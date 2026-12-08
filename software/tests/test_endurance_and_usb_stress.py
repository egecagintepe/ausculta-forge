
"""Exercise the recorder and stress harness without opening a physical port."""

from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path
import sys
from types import SimpleNamespace
import wave

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "software")]

from pcg_app.canonical.codec import DecodedPacket, StatusTelemetry
from tools.hardware import run_endurance_session as endurance
from tools.hardware.run_usb_backpressure_test import run_backpressure_suite


class FakeEngine:
    physical_transport_opened = True

    def __init__(self, *, on_audio_packet, on_disconnect, before_read, fault=None):
        self.receive = on_audio_packet
        self.disconnect_callback = on_disconnect
        self.before_read = before_read
        self.fault = fault
        self.session = SimpleNamespace(decoder=SimpleNamespace(total_frames_corrupted=0))
        self.frames = 0

    @staticmethod
    def reply(value=None):
        future = Future()
        future.set_result(value)
        return future

    def connect(self, port, timeout_s):
        return self.reply(SimpleNamespace(firmware_version_major=1, firmware_version_minor=2,
                                          firmware_version_patch=0))

    def start_acquisition(self, target_samples, source_mode):
        for i in range(target_samples // 256):
            if self.before_read:
                self.before_read()
            if i == 8 and self.fault == "interrupt":
                raise KeyboardInterrupt
            if i == 8 and self.fault == "disconnect":
                self.disconnect_callback("USB cable removed")
                break
            pcm = np.arange(-128, 128, dtype=np.int32)
            p = DecodedPacket(i, i * 256 * 1000000 // 48000, i * 256, 256, 48000,
                              24, 129, 1, 0, True, True, pcm, pcm.astype(np.float32) / 8388608)
            if i == 8 and self.fault == "crc":
                self.session.decoder.total_frames_corrupted += 1
            if i == 8 and self.fault == "index":
                p = replace(p, sample_index_start=p.sample_index_start + 256)
            if i == 8 and self.fault == "timestamp":
                p = replace(p, timestamp_us=p.timestamp_us - 8000)
            self.receive(p)
            self.frames += 1
        return self.reply()

    def stop_acquisition(self):
        if self.fault == "stop":
            return self.reply()
        n = self.frames * 256
        return self.reply(StatusTelemetry(1, n, n, 0, self.frames, 0, 0, 0, 0, 0, 1068*self.frames, 0, 0))

    def disconnect(self):
        return self.reply()


@pytest.mark.parametrize(("fault", "status", "frames"), [
    (None, "PASSED", 20), ("interrupt", "INTERRUPTED_PARTIAL_PRESERVED", 8),
    ("crc", "FAILED", 20), ("index", "FAILED", 20), ("timestamp", "FAILED", 20), ("stop", "FAILED", 20),
    ("disconnect", "FAILED", 8),
])
def test_endurance_live_gates_and_preserves_wav(tmp_path, monkeypatch, fault, status, frames):
    monkeypatch.setattr(endurance, "CanonicalSessionEngine", lambda **kw: FakeEngine(fault=fault, **kw))
    report = endurance.run_endurance_session(tmp_path, target_seconds=20 * 256 / 48000, port="COM99")
    assert report["status"] == status
    assert report["samples_received"] == frames * 256
    assert (tmp_path / "endurance_manifest.json").is_file()
    assert len(report["raw_wav_sha256"]) == 64
    with wave.open(report["raw_wav_path"], "rb") as wav:
        assert wav.getparams()[:4] == (1, 3, 48000, frames * 256)
        assert int.from_bytes(wav.readframes(1), "little", signed=True) == -128
    with pytest.raises(FileExistsError):
        endurance.run_endurance_session(tmp_path, target_seconds=1, port="COM99")


def test_usb_backpressure_on_canonical_wire_loopback(tmp_path):
    report = run_backpressure_suite("SIMULATED", (0.0, 20.0, 100.0, 500.0), target_samples=20 * 256,
                                    output_json=tmp_path / "usb.json")
    assert report["status"] == report["recovery"]["status"] == "PASS"
    assert report["recovery"]["mode"] == "SIMULATED_WIRE"
    assert all(r["observed_stall_count"] > 0 for r in report["suite"][1:])
    assert (tmp_path / "usb.json").is_file()


def test_usb_backpressure_detects_loss_and_checks_recovery():
    factories = iter(("index", None))
    report = run_backpressure_suite("COM99", (100.0,), target_samples=20 * 256,
                                    engine_factory=lambda **kw: FakeEngine(fault=next(factories), **kw),
                                    sleep_fn=lambda _: None)
    assert report["status"] == "FAIL"
    assert report["suite"][0]["index_errors"] == 1
    assert report["recovery"]["status"] == "PASS"


@pytest.mark.parametrize(("minor", "crc_errors", "status"), [(1, 0, "PASSED"), (1, 1, "FAILED"), (2, 0, "FAILED")])
def test_g2_tail_never_overrides_wire_integrity(minor, crc_errors, status):
    class TailEngine(FakeEngine):
        def connect(self, port, timeout_s):
            self.session.decoder.total_frames_corrupted = crc_errors
            return self.reply(SimpleNamespace(firmware_version_major=1, firmware_version_minor=minor,
                                              firmware_version_patch=0))

        def stop_acquisition(self):
            clean = super().stop_acquisition().result()
            return self.reply(replace(clean, generated_samples=clean.generated_samples + 256,
                                      dropped_samples=256, stop_reason=1))

    report = endurance.capture_wire_session("COM99", 5120, strict_clock=False, engine_factory=TailEngine)
    assert report["status"] == status
    assert report["post_target_drained_samples"] == (256 if status == "PASSED" else 0)
