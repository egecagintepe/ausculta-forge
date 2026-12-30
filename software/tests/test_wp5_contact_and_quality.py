"""Tests for WP5 contact-loss timestamp evaluation and quality detection splits."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import wave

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


def _write_wav(path: Path, sig: np.ndarray, sr: int = 48000) -> Path:
    pcm = np.clip(sig * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def test_contact_loss_unmarked_is_inconclusive(tmp_path: Path):
    mod = _load("run_contact_loss_wp5", "tools/hardware/run_contact_loss_guided.py")
    sr = 48000
    t = np.arange(sr * 10) / sr
    sig = 0.2 * np.sin(2.0 * np.pi * 80.0 * t)
    sig[3 * sr : 5 * sr] *= 0.1
    wav = _write_wav(tmp_path / "cl.wav", sig, sr)

    res_unmarked = mod.evaluate_contact_loss_wav(wav, lift_s=None, restore_s=None)
    assert res_unmarked["status"] == "INCONCLUSIVE"
    assert res_unmarked["contact_drop_observed"] is None

    res_marked = mod.evaluate_contact_loss_wav(wav, lift_s=3.0, restore_s=5.0)
    assert res_marked["status"] == "EVALUATED"
    assert res_marked["contact_drop_observed"] is True
    assert res_marked["during_rms_20_500"] < 0.25 * res_marked["pre_rms_20_500"]


def test_quality_detection_parent_split_and_not_computable():
    mod = _load("eval_quality_wp5", "tools/hardware/evaluate_quality_detection.py")
    sr = 48000
    t = np.arange(sr * 8) / sr
    clean_a = 0.08 * np.sin(2.0 * np.pi * 90.0 * t)
    clean_b = 0.08 * np.sin(2.0 * np.pi * 110.0 * t)
    already_clipped = np.clip(20.0 * clean_a, -1.0, 1.0)

    parents = [
        {"parent_id": "parent_A", "sample_rate_hz": sr, "signal": clean_a},
        {"parent_id": "parent_B", "sample_rate_hz": sr, "signal": clean_b},
        {"parent_id": "parent_C_clipped", "sample_rate_hz": sr, "signal": already_clipped},
    ]
    res = mod.evaluate_digital_and_physical(parents)
    # Parent split must be disjoint
    assert set(res["calibration_parent_ids"]).isdisjoint(set(res["test_parent_ids"]))
    assert "parent_C_clipped" in res["digital_injected"]["excluded_already_clipped_parents"]

    # Digital injected test split detects attenuation and hum on clean parent (clipped square masks small 0.12 hum)
    test_tbl = res["digital_injected"]["test_split"]
    assert test_tbl["attenuation"]["recall"] == 1.0
    assert test_tbl["hum_50hz"]["TP"] == 1
    assert mod.detect_artifact_flags(mod.make_derived_artifacts(clean_b, sr)["hum_50hz"], sr)["hum_50hz"] is True

    # Empty physical table reports NOT_COMPUTABLE (never 0.0 / fabricated 1.0)
    assert res["physical"]["per_class"]["clipping"]["recall"] == "NOT_COMPUTABLE"
    assert res["physical"]["per_class"]["hum_50hz"]["fpr"] == "NOT_COMPUTABLE"

    # Preserved 21/24 evaluation file remains untouched
    assert res["preserved_offline_contact_loss_eval"]["exists"] is True
