"""Tests for WP4 E2E latency measurement tool."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
_PATH = REPO_ROOT / "tools" / "hardware" / "measure_e2e_latency.py"


def _load():
    spec = importlib.util.spec_from_file_location("measure_e2e_latency_wp4", _PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_latency_without_external_marker_is_not_measured(tmp_path: Path):
    mod = _load()
    summary = mod.run_latency_experiment(port=None, out_dir=tmp_path, simulate=True, repeats=10)
    assert summary["e2e_latency_status"] == "NOT_MEASURED"
    assert summary["is_simulated"] is True
    assert summary["watermark"] == "SIMULATED"
    assert summary["repeats_detected"] == 10
    assert summary["false_triggers_total"] == 0
    assert summary["host_observed_lag_ms_median"] is not None
    assert "BTL" in summary["btl_safety_warning"]
    assert all(r["first_crossing_sequence_id"] is not None for r in summary["repeats"])


def test_latency_manual_marker_csv_import(tmp_path: Path):
    mod = _load()
    csv_path = tmp_path / "markers.csv"
    csv_path.write_text(
        "repeat,marker_latency_ms,marker_uncertainty_ms\n"
        "1,42.5,1.2\n"
        "2,43.1,1.0\n",
        encoding="utf-8",
    )
    summary = mod.run_latency_experiment(
        port=None, out_dir=tmp_path / "out", simulate=True, repeats=2, manual_markers_csv=csv_path
    )
    assert summary["e2e_latency_status"] == "MEASURED_WITH_EXTERNAL_MARKER"
    assert summary["marker_latency_ms_median"] == 42.8


def test_silence_spike_counted_as_false_trigger():
    mod = _load()
    sr = 48000
    frames = []
    for seq in range(150):
        arr = np.full(256, 0.0005, dtype=np.float64)
        if seq == 20:
            arr[:] = 0.05  # spurious spike during silence prefix
        if seq == 120:
            arr[:] = 0.12  # real tone burst
        frames.append({
            "sequence_id": seq,
            "sample_index_start": seq * 256,
            "timestamp_us": seq * 5333,
            "perf_counter_ns": 1_000_000_000 + seq * 5_333_333,
            "samples": arr,
        })
    res = mod.analyze_frame_sequence(frames, repeat=1, stimulus_start_perf_ns=1_000_000_000, min_threshold_fs=0.01)
    assert res.false_triggers_in_silence == 1
    assert res.detected is True
    assert res.first_crossing_sequence_id == 120
