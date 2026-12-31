"""Regression tests for proposed P01 evaluation v2 and pilot polarity calibration."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import numpy as np
import pytest
import scipy.signal
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parents[2]
_EXP_PATH = REPO_ROOT / "tools" / "hardware" / "run_phantom_pcg_experiment.py"


def _load_exp():
    spec = importlib.util.spec_from_file_location("run_phantom_pcg_experiment_wp2", _EXP_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _synthetic_pcg(sr: int = 48000, duration_s: float = 8.0, hr_bpm: float = 72.0, seed: int = 0) -> np.ndarray:
    t = np.arange(int(sr * duration_s)) / sr
    sig = np.zeros_like(t)
    beat_period = 60.0 / hr_bpm
    t0 = 0.4
    while t0 < duration_s - 0.6:
        # S1 burst (~60 Hz)
        env1 = np.exp(-0.5 * ((t - t0) / 0.025) ** 2)
        sig += 0.55 * env1 * np.sin(2.0 * np.pi * 65.0 * (t - t0))
        # S2 burst (~95 Hz), 0.30 s later
        t2 = t0 + 0.30
        if t2 < duration_s - 0.4:
            env2 = np.exp(-0.5 * ((t - t2) / 0.018) ** 2)
            sig += 0.38 * env2 * np.sin(2.0 * np.pi * 95.0 * (t - t2))
        t0 += beat_period
    return sig.astype(np.float64)


def _delayed_capture(ref: np.ndarray, sr: int, lag_ms: float, polarity: float = 1.0, transient: bool = False) -> np.ndarray:
    lag_n = int(round(lag_ms * sr / 1000.0))
    cap = np.zeros(len(ref) + lag_n + sr, dtype=np.float64)
    cap[lag_n : lag_n + len(ref)] = polarity * 0.4 * ref
    if transient:
        # Large turn-on spike inside first 0.5 s (must NOT corrupt trimmed v2 lag/NCC)
        cap[: int(0.12 * sr)] = 0.999
    return cap


def test_v2_known_lag_recovers_delay_and_passes_signal_gates():
    exp = _load_exp()
    sr = 48000
    ref = _synthetic_pcg(sr, 8.0)
    cap = _delayed_capture(ref, sr, lag_ms=720.0, polarity=1.0, transient=False)
    quiet = np.random.default_rng(1).normal(0.0, 0.001, size=len(cap))

    res = exp.evaluate_p01_v2(ref, cap, sr, quiet=quiet)
    assert res["evaluation_status"] == "PROPOSED_PENDING_ADVISOR"
    assert len(res["config_sha256"]) == 64
    assert abs(res["lag_ms"] - 720.0) <= 2.0
    assert res["signed_ncc"] >= 0.95
    assert res["abs_ncc"] >= 0.95
    assert res["envelope_ncc"] >= 0.95
    assert res["coherence_20_250"] >= 0.90
    assert res["s1_s2_matched_fraction"] >= 0.90
    assert res["steady_level_ratio_db"] > 20.0
    assert res["gates_v2"]["overall_signal_pass"] is True


def test_v2_short_causal_lag_below_startup_trim_still_recovered():
    exp = _load_exp()
    sr = 48000
    ref = np.concatenate([np.zeros(int(0.5 * sr)), _synthetic_pcg(sr, 7.5)])
    cap = _delayed_capture(ref, sr, lag_ms=140.0, polarity=1.0, transient=True)
    quiet = np.random.default_rng(7).normal(0.0, 0.001, size=len(cap))

    res = exp.evaluate_p01_v2(ref, cap, sr, quiet=quiet)
    assert abs(res["lag_ms"] - 140.0) <= 2.0
    assert res["signed_ncc"] >= 0.95
    assert res["full_file_clipping"]["clipping_detected"] is True


def test_v2_startup_transient_isolated_while_full_peak_preserved():
    exp = _load_exp()
    sr = 48000
    ref = _synthetic_pcg(sr, 8.0)
    cap = _delayed_capture(ref, sr, lag_ms=750.0, polarity=1.0, transient=True)
    quiet = np.random.default_rng(2).normal(0.0, 0.001, size=len(cap))

    res = exp.evaluate_p01_v2(ref, cap, sr, quiet=quiet)
    assert res["full_file_peak_fs"] >= 0.99
    assert res["full_file_clipping"]["clipping_detected"] is True
    assert abs(res["lag_ms"] - 750.0) <= 2.0
    assert res["signed_ncc"] >= 0.95


def test_v2_inverted_polarity_without_pilot_stays_negative():
    exp = _load_exp()
    sr = 48000
    ref = _synthetic_pcg(sr, 8.0)
    cap = _delayed_capture(ref, sr, lag_ms=700.0, polarity=-1.0)
    res = exp.evaluate_p01_v2(ref, cap, sr)

    assert res["applied_polarity"] == 1
    # Official lag maximizes applied_polarity * ncc, so it must NOT lock onto the inverted peak at 700 ms
    assert abs(res["lag_ms"] - 700.0) > 2.0
    # Diagnostic abs peak still records the true inverted peak separately
    assert abs(res["diagnostic_abs_peak_lag_ms"] - 700.0) <= 2.0
    assert res["diagnostic_abs_peak_ncc"] < -0.90
    assert res["signed_ncc"] < abs(res["diagnostic_abs_peak_ncc"])


def test_v2_official_search_ignores_inverted_half_period_peak():
    exp = _load_exp()
    sr = 48000
    # Asymmetric damped pulse train: true positive lag at 680 ms, slightly larger inverted artifact elsewhere
    ref = _synthetic_pcg(sr, 8.0)
    cap = _delayed_capture(ref, sr, lag_ms=680.0, polarity=1.0)
    # Add an inverted copy shifted by half period (~8 ms) at 687.7 ms with higher magnitude
    # Because applied_polarity=+1, official search must prefer positive correlation at 680 ms
    half_shift = int(round(0.0077 * sr))
    start_true = int(round(0.680 * sr))
    cap[start_true + half_shift : start_true + half_shift + len(ref)] += -0.65 * ref

    res = exp.evaluate_p01_v2(ref, cap, sr)
    assert res["applied_polarity"] == 1
    assert abs(res["lag_ms"] - 680.0) <= 2.0
    assert res["signed_ncc"] > 0.0
    assert res["diagnostic_abs_peak_ncc"] < 0.0


def test_v2_inverted_polarity_with_calibrated_pilot_passes(tmp_path: Path):
    exp = _load_exp()
    sr = 48000
    ref = _synthetic_pcg(sr, 8.0)
    cap = _delayed_capture(ref, sr, lag_ms=700.0, polarity=-1.0)

    ref_wav = tmp_path / "ref.wav"
    cap_wav = tmp_path / "pilot.wav"
    pilot_json = tmp_path / "polarity_pilot.json"
    sf.write(str(ref_wav), ref, sr)
    sf.write(str(cap_wav), cap, sr)

    pilot = exp.calibrate_polarity_pilot(ref_wav, cap_wav, pilot_json)
    assert pilot["status"] == "CALIBRATED"
    assert pilot["polarity"] == -1

    res = exp.evaluate_p01_v2(ref, cap, sr, polarity_pilot_path=pilot_json)
    assert res["applied_polarity"] == -1
    assert res["signed_ncc"] > 0.90
    assert res["gates_v2"]["signed_ncc_pass"] is True


def test_v2_noise_only_silent_and_wrong_pcg_fail():
    exp = _load_exp()
    sr = 48000
    ref = _synthetic_pcg(sr, 8.0, hr_bpm=72.0)

    noise = np.random.default_rng(42).normal(0.0, 0.05, size=len(ref) + sr)
    res_noise = exp.evaluate_p01_v2(ref, noise, sr)
    assert res_noise["gates_v2"]["signed_ncc_pass"] is False
    assert res_noise["gates_v2"]["overall_signal_pass"] is False

    silent = np.zeros(len(ref) + sr, dtype=np.float64)
    res_silent = exp.evaluate_p01_v2(ref, silent, sr)
    assert res_silent["is_silent_or_invalid"] is True
    assert res_silent["gates_v2"]["overall_signal_pass"] is False

    # Distinct patient PCG: different HR, valve frequencies, and systolic interval
    t = np.arange(len(ref)) / sr
    wrong_ref = np.zeros_like(t)
    t0 = 0.25
    while t0 < 7.4:
        wrong_ref += 0.55 * np.exp(-0.5 * ((t - t0) / 0.022) ** 2) * np.sin(2.0 * np.pi * 82.0 * (t - t0))
        t2 = t0 + 0.22
        if t2 < 7.6:
            wrong_ref += 0.38 * np.exp(-0.5 * ((t - t2) / 0.016) ** 2) * np.sin(2.0 * np.pi * 128.0 * (t - t2))
        t0 += 60.0 / 103.0
    cap_wrong = _delayed_capture(wrong_ref, sr, lag_ms=700.0, polarity=1.0)
    res_wrong = exp.evaluate_p01_v2(ref, cap_wrong, sr)
    assert res_wrong["gates_v2"]["signed_ncc_pass"] is False
    assert res_wrong["gates_v2"]["overall_signal_pass"] is False
