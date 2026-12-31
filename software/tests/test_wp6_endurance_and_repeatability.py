"""Tests for WP6 endurance manifest validator, non-blocking writer, and repeatability helper."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, rel: str):
    path = REPO_ROOT / rel
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _valid_manifest() -> dict:
    return {
        "status": "PASSED",
        "samples_received": 86_400_000,
        "frames_received": 337_500,
        "sequence_gaps": 0,
        "crc_errors": 0,
        "duplicate_frames": 0,
        "firmware_version": "1.2.0",
        "timestamp_utc_start": "2026-12-30T12:00:00+00:00",
        "stop_ack": {
            "dma_overflow_events": 0,
            "ring_overflow_events": 0,
            "usb_timeout_events": 0,
            "usb_disconnect_events": 0,
            "error_code": 0,
            "stop_reason": 0,
            "dropped_samples": 0,
            "generated_samples": 86_400_000,
            "fully_queued_samples": 86_400_000,
            "audio_frames_queued": 337_500,
        },
    }


def test_validator_accepts_clean_single_session_and_rejects_corrupt_or_combined():
    mod = _load("val_endurance_wp6", "tools/hardware/validate_endurance_manifest.py")
    assert mod.validate_endurance_manifest(_valid_manifest())["valid"] is True

    combined = _valid_manifest()
    combined["combined_sessions"] = ["s1", "s2"]
    res_comb = mod.validate_endurance_manifest(combined)
    assert res_comb["valid"] is False
    assert any("COMBINED" in e for e in res_comb["errors"])

    for bad_field, bad_val in [("sequence_gaps", 1), ("crc_errors", 1), ("duplicate_frames", 1)]:
        m = _valid_manifest()
        m[bad_field] = bad_val
        assert mod.validate_endurance_manifest(m)["valid"] is False

    no_fw = _valid_manifest()
    del no_fw["firmware_version"]
    assert mod.validate_endurance_manifest(no_fw)["valid"] is False


def test_repeatability_metrics_ddof1_and_invalid_preserved():
    mod = _load("val_repeat_wp6", "tools/hardware/validate_endurance_manifest.py")
    sr = 48000
    t = np.arange(sr * 3) / sr
    caps = []
    for i, amp in enumerate([0.10, 0.11, 0.09, 0.10]):
        caps.append({"id": f"r{i}", "signal": amp * np.sin(2.0 * np.pi * 80.0 * t)})
    caps.append({"id": "r_bad", "signal": np.zeros(sr * 3)})

    res = mod.compute_repeatability_metrics(caps, sample_rate_hz=sr, startup_exclude_s=0.6)
    assert res["status"] == "COMPUTED"
    assert res["total_count"] == 5
    assert res["valid_count"] == 4
    assert len(res["invalid_captures"]) == 1
    assert res["invalid_captures"][0]["id"] == "r_bad"
    assert res["cv_pct"] is not None and 5.0 < res["cv_pct"] < 12.0


def test_endurance_nonblocking_writer_records_max_stall_ms(tmp_path: Path):
    mod = _load("run_end_wp6", "tools/hardware/run_endurance_session.py")
    rep = mod.run_endurance_session(
        output_dir=tmp_path / "end_sim",
        target_seconds=0.5,
        simulate=True,
        accelerated=True,
    )
    assert rep["status"] == "PASSED"
    assert "max_host_read_stall_ms" in rep
    assert rep["max_host_read_stall_ms"] >= 0.0
