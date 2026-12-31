"""Tests for WP3 50 Hz spectral resolution fixes and mains layout analysis."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import numpy as np
import soundfile as sf

from pcg_app.diagnostics.signal_doctor import SignalQualityDoctor
from pcg_core.scientific.signal_quality import assess_signal_quality

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_mains_mod():
    path = REPO_ROOT / "tools" / "hardware" / "analyze_mains_layouts.py"
    spec = importlib.util.spec_from_file_location("analyze_mains_layouts_wp3", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_signal_doctor_resolves_50hz_at_48khz():
    sr = 48000
    t = np.arange(sr * 2) / sr
    rng = np.random.default_rng(0)
    sig = (0.05 * np.sin(2.0 * np.pi * 50.0 * t) + rng.normal(0.0, 0.002, size=len(t))).astype(np.float32)

    doc = SignalQualityDoctor()
    snap = doc.analyze_window(sig, sample_rate_hz=sr)
    assert snap.mains_50hz_ratio is not None
    assert snap.mains_50hz_ratio > 50.0

    # Short signal unable to resolve 48-52 Hz cleanly returns None (not fake 1.0)
    assert doc._estimate_mains_ratio(sig[:1024], sr) is None


def test_signal_quality_reports_mains_computable_status():
    sr = 48000
    t = np.arange(sr * 2) / sr
    sig = (0.05 * np.sin(2.0 * np.pi * 50.0 * t)).astype(np.float32)
    q = assess_signal_quality(sig, sr)
    assert q.spectral_contamination["mains_hum_50hz_status"] == "COMPUTED"
    assert q.spectral_contamination["mains_hum_50hz_ratio"] > 0.5
    assert q.spectral_contamination["spectral_resolution_hz"] <= 1.0

    # Very short buffer cannot resolve 48-52 Hz bins cleanly
    q_short = assess_signal_quality(sig[:256], sr)
    assert q_short.spectral_contamination["mains_hum_50hz_status"] == "NOT_COMPUTABLE"


def test_mains_layouts_effects_and_missing_not_executed(tmp_path: Path):
    mod = _load_mains_mod()
    sr = 48000
    t = np.arange(sr * 6) / sr
    rng = np.random.default_rng(1)

    for name, amp_50, amp_100 in [("R0-T0", 0.002, 0.0005), ("R1-T0", 0.04, 0.01)]:
        d = tmp_path / name
        d.mkdir()
        for idx in range(3):
            sig = (
                amp_50 * np.sin(2.0 * np.pi * 50.0 * t)
                + amp_100 * np.sin(2.0 * np.pi * 100.0 * t)
                + rng.normal(0.0, 0.001, size=len(t))
            )
            sf.write(str(d / f"rep_{idx}.wav"), sig, sr)

    res = mod.analyze_mains_layouts_dir(tmp_path)
    assert res["layouts"]["R0-T0"]["status"] == "COMPUTED"
    assert res["layouts"]["R1-T0"]["status"] == "COMPUTED"
    assert res["layouts"]["R1-T1"]["status"] == "NOT_EXECUTED"
    cable = res["effects"]["cable_effect_R1T0_minus_R0T0"]
    assert cable["status"] == "RESOLVED"
    assert cable["diff_db"] > 10.0
    assert res["effects"]["reference_effect_R1T1_minus_R1T0"]["status"] == "NOT_EXECUTED"
