"""Tests for endurance live streaming writer and USB host-read backpressure harness."""

from __future__ import annotations

from pathlib import Path
import sys
import types

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "software"))

from tools.hardware.run_endurance_session import run_endurance_session
from tools.hardware.run_usb_backpressure_test import run_backpressure_suite


class _FakeBlock:
    def __init__(self, seq: int, n: int = 256, rate: int = 48000):
        self.sequence = seq
        self.timestamp_s = (seq * n) / float(rate)
        self.samples = (0.05 * np.sin(np.linspace(0, 1, n))).astype(np.float32)


class _Future:
    def __init__(self, fn=None):
        self._fn = fn

    def result(self, timeout=None):
        if self._fn:
            return self._fn()
        return None


class _FakeEngine:
    def __init__(self, total_frames: int = 20, drop_at: int | None = None, interrupt_at: int | None = None, on_audio_packet=None, on_disconnect=None):
        self.total_frames = total_frames
        self.drop_at = drop_at
        self.interrupt_at = interrupt_at
        self.crc_errors = 0
        self._cb = on_audio_packet
        self._disc = on_disconnect

    def connect(self, port, timeout_s=4.0):
        return _Future()

    def start_acquisition(self, target_samples=480000, source_mode=0):
        def _run():
            for i in range(self.total_frames):
                if self.interrupt_at is not None and i == self.interrupt_at:
                    raise KeyboardInterrupt()
                seq = i + 1 if (self.drop_at is not None and i >= self.drop_at) else i
                self._cb(_FakeBlock(seq=seq))
        return _Future(_run)

    def stop_acquisition(self):
        return _Future()

    def disconnect(self):
        return None

    # Compatibility for run_usb_backpressure_test
    def open_and_hello(self):
        return None

    def start_stream(self, on_frame=None):
        self._cb = lambda blk: on_frame(None, blk)

    def wait_complete(self, timeout_s=10.0):
        self.start_acquisition().result()

    def stop_stream(self):
        return None

    def close(self):
        return None


def test_endurance_live_path_streams_and_preserves_wav(tmp_path, monkeypatch):
    import pcg_app.canonical.engine as eng_mod

    monkeypatch.setattr(eng_mod, "CanonicalSessionEngine", lambda **kw: _FakeEngine(total_frames=20, **kw))
    res = run_endurance_session(output_dir=tmp_path / "end_live", target_seconds=20 * 256 / 48000.0, port="COM99", simulate=False)
    assert res["samples_received"] == 20 * 256
    assert res["sequence_gaps"] == 0
    assert Path(res["raw_wav_path"]).is_file()
    assert len(res["raw_wav_sha256"]) == 64


def test_endurance_live_keyboard_interrupt_preserves_partial_wav(tmp_path, monkeypatch):
    import pcg_app.canonical.engine as eng_mod

    monkeypatch.setattr(eng_mod, "CanonicalSessionEngine", lambda **kw: _FakeEngine(total_frames=20, interrupt_at=8, **kw))
    res = run_endurance_session(output_dir=tmp_path / "end_int", target_seconds=20 * 256 / 48000.0, port="COM99", simulate=False)
    assert res["status"] == "INTERRUPTED_PARTIAL_PRESERVED"
    assert res["samples_received"] == 8 * 256
    assert Path(res["raw_wav_path"]).is_file()


def test_usb_backpressure_suite_tracks_stalls_and_drops(tmp_path):
    sleeps: list[float] = []

    def _fake_sleep(dt: float) -> None:
        sleeps.append(dt)

    rep = run_backpressure_suite(
        port="COM99",
        stalls_ms=(0.0, 20.0, 100.0, 500.0),
        target_samples=20 * 256,
        output_json=tmp_path / "bp.json",
        engine_factory=lambda **kw: _FakeEngine(total_frames=20, **kw),
        sleep_fn=_fake_sleep,
    )
    assert len(rep["suite"]) == 4
    assert all(r["status"] == "PASS" for r in rep["suite"])
    assert rep["recovery"]["status"] == "PASS"
    assert (tmp_path / "bp.json").is_file()
    assert len(sleeps) > 0

    rep_drop = run_backpressure_suite(
        port="COM99",
        stalls_ms=(100.0,),
        target_samples=20 * 256,
        engine_factory=lambda **kw: _FakeEngine(total_frames=20, drop_at=5, **kw),
        sleep_fn=_fake_sleep,
    )
    assert rep_drop["suite"][0]["sequence_gaps"] >= 1
    assert rep_drop["suite"][0]["status"] == "DEGRADED_OR_FAIL"
