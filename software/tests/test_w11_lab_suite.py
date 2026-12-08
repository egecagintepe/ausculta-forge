"""Unit and integration tests for W11 (Dec 2, 2026) metrology suite and launcher."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
from scipy.io import wavfile

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "software"))
sys.path.insert(0, str(REPO_ROOT / "tools" / "hardware"))

from pcg_core.metrology.w11_suite import (
    NOMINAL_FS,
    analyze_test02_quiet_floor,
    analyze_test03_frequency_response,
    analyze_test05_repeatability,
    check_capture_validity,
    check_offline_preflight,
    compute_dual_window_metrics,
    generate_test07_artifact_variants,
)
from w11_lab_launcher import run_simulated_dry_run


def test_all_zero_i2s_capture_rejected_even_with_zero_crc_and_drops() -> None:
    zeros = np.zeros(NOMINAL_FS * 2, dtype=np.float64)
    res = check_capture_validity(zeros, sr=NOMINAL_FS, crc_errors=0, in_stream_drops=0)
    assert res["valid"] is False
    assert res["reason"] == "ALL_ZERO_I2S_CAPTURE"


def test_constant_signal_rejected() -> None:
    const = np.full(NOMINAL_FS, 0.05, dtype=np.float64)
    res = check_capture_validity(const, sr=NOMINAL_FS, crc_errors=0, in_stream_drops=0)
    assert res["valid"] is False
    assert res["reason"] == "CONSTANT_SIGNAL_STUCK_I2S"


def test_dual_window_metrics_preserves_full_and_steady_state() -> None:
    t = np.arange(10 * NOMINAL_FS, dtype=np.float64) / NOMINAL_FS
    x = 0.002 * np.sin(2.0 * np.pi * 80.0 * t)
    # Inject 0-1s startup transient
    x[:NOMINAL_FS] += 0.5 * np.sin(2.0 * np.pi * 150.0 * t[:NOMINAL_FS])
    res = compute_dual_window_metrics(x, sr=NOMINAL_FS, settle_s=1.0)
    assert res["full_record"]["rms_fs"] > res["steady_state"]["rms_fs"]
    assert res["steady_state"]["samples"] == 9 * NOMINAL_FS


def test_test02_bounded_10s_marked_partial(tmp_path: Path) -> None:
    rng = np.random.default_rng(42)
    paths = []
    for i in range(3):
        wav_p = tmp_path / f"quiet_10s_{i}.wav"
        x = 0.001 * rng.standard_normal(10 * NOMINAL_FS)
        wavfile.write(str(wav_p), NOMINAL_FS, (x * 32767.0).astype(np.int16))
        paths.append(wav_p)
    res = analyze_test02_quiet_floor(paths, condition="AMP_OFF", target_duration_s=30.0)
    assert res["bounded_10s_limitation"] is True
    assert res["verdict"] == "PARTIAL"


def test_test03_frequency_response(tmp_path: Path) -> None:
    ref_p = tmp_path / "sweep_ref.wav"
    cap_p = tmp_path / "sweep_cap.wav"
    t = np.arange(5 * NOMINAL_FS, dtype=np.float64) / NOMINAL_FS
    f_inst = 20.0 * (500.0 / 20.0) ** (t / 5.0)
    x_ref = 0.2 * np.sin(2.0 * np.pi * f_inst * t)
    x_cap = 0.16 * np.sin(2.0 * np.pi * f_inst * t)
    wavfile.write(str(ref_p), NOMINAL_FS, (x_ref * 32767.0).astype(np.int16))
    wavfile.write(str(cap_p), NOMINAL_FS, (x_cap * 32767.0).astype(np.int16))
    res = analyze_test03_frequency_response(cap_p, reference_wav=ref_p)
    assert res["verdict"] == "PASS"
    assert res["label"] == "UNCLIBRATED_DIGITAL_SYSTEM_RESPONSE"
    assert res["relative_level_vs_100hz_db"]["100"] == 0.0


def test_test05_repeatability_stats() -> None:
    trials = [{"attempt": i + 1, "valid": True, "rms_20_500_hz": 0.1 + 0.001 * i} for i in range(10)]
    res = analyze_test05_repeatability(trials)
    assert res["verdict"] == "PASS"
    assert res["valid_count"] == 10
    assert res["cv_pct"] > 0.0


def test_test07_artifact_generation_non_destructive(tmp_path: Path) -> None:
    clean_p = tmp_path / "clean.wav"
    t = np.arange(8 * NOMINAL_FS, dtype=np.float64) / NOMINAL_FS
    x = 0.15 * np.sin(2.0 * np.pi * 80.0 * t)
    wavfile.write(str(clean_p), NOMINAL_FS, (x * 32767.0).astype(np.int16))
    res = generate_test07_artifact_variants(clean_p, tmp_path / "artifacts")
    assert res["source_type"] == "SOFTWARE_INJECTED_ARTIFACT"
    assert Path(res["variants"]["clipping"]["path"]).is_file()
    assert Path(res["variants"]["contact_loss"]["path"]).is_file()
    assert Path(res["variants"]["hum_50hz"]["path"]).is_file()


def test_offline_preflight_never_claims_hardware_ready() -> None:
    res = check_offline_preflight(REPO_ROOT)
    assert res["software_state"] == "SOFTWARE_READY"
    assert res["hardware_state"] == "HARDWARE_NOT_CHECKED"


def test_simulated_dry_run_end_to_end(tmp_path: Path) -> None:
    res = run_simulated_dry_run(operator="CI_Test", output_root=tmp_path)
    assert res["execution_mode"] == "SIMULATED"
    assert res["hardware_state"] == "HARDWARE_NOT_CHECKED"
    assert Path(res["evidence_zip"]["zip_path"]).is_file()
