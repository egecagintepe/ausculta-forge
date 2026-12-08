
"""Reproducible processing checks. All test signals are generated offline."""

import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
from scipy import signal
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "software")]

from pcg_core.metrology.w11_suite import sha256_file
from pcg_core.scientific.contact_loss import contact_loss_intervals
from tools.hardware.compare_w11_pcg_dsp import evaluate


def test_windowed_detector_localizes_short_drop():
    sr = 4000
    x = 0.1 * np.sin(np.arange(8 * sr) * np.pi * 240 / sr)
    kw = dict(ratio=0.4, minimum_s=0.5)
    assert contact_loss_intervals(x, sr, **kw) == []
    assert contact_loss_intervals(np.zeros_like(x), sr, **kw) == []
    x[3*sr:4*sr] *= 0.09
    assert contact_loss_intervals(x, sr, **kw) == [(3.0, 4.0)]


def test_frozen_dsp_recovers_inverted_delayed_reference(tmp_path):
    sr = 4000
    rng = np.random.default_rng(42)
    rows = []
    for group in ("development", "held_out"):
        template = signal.sosfilt(signal.butter(4, [35, 220], "bandpass", fs=sr, output="sos"),
                                 rng.normal(0, 0.2, sr * 8))
        delay = sr // 8
        quiet = 0.005 * rng.normal(size=len(template))
        cap = -np.pad(template, (delay, 0))[:len(template)] + quiet
        cap += 0.03 * np.sin(np.arange(len(cap)) * 2 * np.pi * 950 / sr)
        row = dict(split=group, group=group)
        for role, samples in (("reference", template), ("capture", cap), ("quiet", quiet)):
            path = tmp_path / f"{group}_{role}.wav"
            wavfile.write(path, sr, samples.astype(np.float32))
            row[role] = dict(path=path.name, sha256=sha256_file(path))
        rows.append(row)
    path = tmp_path / "pairs.json"
    path.write_text(json.dumps({"scope": "test simulated fixtures", "pairs": rows}), encoding="utf-8")
    out = tmp_path / "report"
    render_figures = importlib.util.find_spec("matplotlib") is not None
    row = evaluate(path, report_dir=out if render_figures else None)["held_out"][0]
    if render_figures:
        assert (out / "capture_01/psd_overlay.svg").is_file()
        assert (out / "paired_differences.csv").is_file()
    assert row["alignment_lag_ms"] == 125
    results = row["results"]
    assert results["raw"]["signed_ncc"] < -0.5
    assert abs(results["bandpass"]["signed_ncc"]) > abs(results["raw"]["signed_ncc"])
    assert "stationary_quiet_floor" in results
    assert json.dumps(results, allow_nan=False)
