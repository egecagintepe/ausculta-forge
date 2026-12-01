"""Real-API contract tests and mocked-live integration tests for W11 orchestration."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import zipfile

import numpy as np
from scipy.io import wavfile

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "software"))
sys.path.insert(0, str(REPO_ROOT / "tools" / "hardware"))

from pcg_core.metrology.w11_suite import NOMINAL_FS  # noqa: E402
import w11_lab_launcher as launcher  # noqa: E402


def test_build_default_adapter_imports_and_initializes() -> None:
    """Verify production adapter imports real repo functions without ImportError."""
    adapter = launcher.build_default_adapter()
    assert callable(adapter.discover_ports)
    assert callable(adapter.record_session)
    assert callable(adapter.run_phantom_experiment)
    assert callable(adapter.analyze_coupling)
    assert callable(adapter.play_wav_async)


def test_default_adapter_record_wrapper_passes_exact_g2_kwargs(tmp_path: Path, monkeypatch) -> None:
    """Patch only record_g2_session boundary and verify exact keyword arguments."""
    captured_kwargs: dict = {}

    def _fake_record_g2_session(**kwargs):
        captured_kwargs.update(kwargs)
        return {"samples": 480000, "in_stream_dropped_samples": 0, "crc_failures": 0, "raw_wav_path": str(tmp_path / "raw.wav")}

    import pcg_app.wednesday_orchestrator as wo
    monkeypatch.setattr(wo, "record_g2_session", _fake_record_g2_session)

    adapter = launcher.build_default_adapter()
    cb = lambda: None
    res = adapter.record_session(port="COM14", duration_s=10.0, output_dir=tmp_path, role="test_role", on_capture_started=cb)
    assert captured_kwargs["port"] == "COM14"
    assert captured_kwargs["role"] == "test_role"
    assert captured_kwargs["target_samples"] == 480000
    assert captured_kwargs["sessions_dir"] == tmp_path
    assert captured_kwargs["on_capture_started"] is cb
    assert res["samples"] == 480000


def test_generate_log_sweep_wav_chirp_trajectory(tmp_path: Path) -> None:
    """Verify logarithmic chirp spans 20 Hz to 500 Hz."""
    out = launcher.generate_log_sweep_wav(tmp_path / "chirp.wav", duration_s=10.0, f0=20.0, f1=500.0)
    sr, arr = wavfile.read(str(out))
    assert sr == NOMINAL_FS
    assert len(arr) == 10 * NOMINAL_FS
    # Early 1s should be low-freq (~20-35 Hz), last 1s should be high-freq (~350-500 Hz)
    x = arr.astype(np.float64) / 32767.0
    zc_early = np.sum(np.diff(np.signbit(x[:NOMINAL_FS]))) / 2.0
    zc_late = np.sum(np.diff(np.signbit(x[-NOMINAL_FS:]))) / 2.0
    assert 15.0 <= zc_early <= 45.0
    assert 300.0 <= zc_late <= 520.0


def _make_mock_adapter(
    tmp_path: Path,
    ports: list[dict] | None = None,
    mode: str = "healthy",
    prompts: list[str] | None = None,
) -> tuple[launcher.LiveHardwareAdapter, list[Path]]:
    counter = {"n": 0}
    played_files: list[Path] = []
    rng = np.random.default_rng(12345)
    prompt_iter = iter(prompts or ["EVET", "", "", "", "", "", "", ""])

    def _discover():
        return ports if ports is not None else [{"device": "COM14", "is_espressif_usb_cdc": True}]

    def _record(port: str, duration_s: float, output_dir: Path, role: str = "cap", on_capture_started=None) -> dict:
        counter["n"] += 1
        idx = counter["n"]
        output_dir.mkdir(parents=True, exist_ok=True)
        if on_capture_started is not None:
            on_capture_started()
        wav_p = output_dir / "raw.wav"
        n_samp = int(duration_s * NOMINAL_FS)
        t = np.arange(n_samp, dtype=np.float64) / NOMINAL_FS

        if mode == "all_zero" and idx == 2:
            sig = np.zeros(n_samp, dtype=np.float64)
        elif mode == "constant" and idx == 2:
            sig = np.full(n_samp, 0.05, dtype=np.float64)
        elif "test03_sweep" in str(output_dir):
            from scipy.signal import chirp
            sig = 0.16 * chirp(t, f0=20.0, f1=500.0, t1=duration_s, method="logarithmic") + 0.001 * rng.standard_normal(n_samp)
        elif mode == "insufficient_repeats" and "test05_rep_10" in str(output_dir):
            sig = np.zeros(n_samp, dtype=np.float64)
        else:
            sig = 0.15 * np.sin(2.0 * np.pi * 85.0 * t) + 0.0015 * rng.standard_normal(n_samp)

        wavfile.write(str(wav_p), NOMINAL_FS, (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16))
        if mode == "missing_telemetry" and idx == 2:
            return {"raw_wav_path": str(wav_p)}
        crc_err = 1 if (mode == "crc_loss" and idx == 2) else 0
        return {
            "session_id": f"mock_sess_{idx}",
            "raw_wav_path": str(wav_p),
            "raw_wav_sha256": f"mock_sha_{idx}",
            "samples": n_samp,
            "crc_failures": crc_err,
            "in_stream_dropped_samples": 0,
            "dropped_frames": 0,
            "firmware_telemetry": {"source_mode": 0},
        }

    def _run_phantom(port: str, reference_wav: Path, quiet_wav: Path, output_dir: Path, operator: str) -> dict:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "phantom_pcg_experiment_report.json").write_text('{"ok": true}', encoding="utf-8")
        if mode == "p01_fail":
            return {"gates": {"overall_pass": False}, "gate_status": "FAIL", "snr_db": 4.2}
        return {"gates": {"overall_pass": True}, "gate_status": "PASS", "snr_db": 18.5}

    def _play_async(wav_p: Path) -> None:
        played_files.append(wav_p)

    def _prompt(msg: str) -> str:
        try:
            return next(prompt_iter)
        except StopIteration:
            return ""

    return (
        launcher.LiveHardwareAdapter(
            discover_ports=_discover,
            record_session=_record,
            run_phantom_experiment=_run_phantom,
            analyze_coupling=lambda p: {"verdict": "PASS", "coupling_verified": True},
            play_wav_async=_play_async,
            prompt_fn=_prompt,
        ),
        played_files,
    )


def test_mocked_live_campaign_success_concurrent_playback_and_zip(tmp_path: Path) -> None:
    adapter, played = _make_mock_adapter(tmp_path, mode="healthy")
    sdir = tmp_path / "live_sess"
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=sdir, zip_out_dir=tmp_path / "z")
    assert res["exit_code"] == 0
    # 1 sweep playback (TEST 03) + 10 PCG playbacks (TEST 05) = 11 concurrent playbacks
    assert len(played) == 11
    with zipfile.ZipFile(res["evidence_zip"]["zip_path"], "r") as zf:
        names = zf.namelist()
        assert "w11_master_report.json" in names
        assert "test04_p01/phantom_pcg_experiment_report.json" in names


def test_mocked_live_missing_telemetry_fails_fast(tmp_path: Path) -> None:
    adapter, _ = _make_mock_adapter(tmp_path, mode="missing_telemetry")
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_FAILED"
    assert res["exit_code"] == 1


def test_mocked_live_all_zero_and_crc_fail_fast(tmp_path: Path) -> None:
    for m in ("all_zero", "constant", "crc_loss"):
        adapter, _ = _make_mock_adapter(tmp_path, mode=m)
        res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / m, zip_out_dir=tmp_path / "z")
        assert res["final_state"] == "LAB_FAILED"
        assert res["exit_code"] == 1


def test_mocked_live_p01_fail_preserves_evidence_and_continues(tmp_path: Path) -> None:
    adapter, _ = _make_mock_adapter(tmp_path, mode="p01_fail")
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_PARTIAL"
    assert res["state"]["completed_stages"]["TEST_04"]["verdict"] == "FAIL"
    assert "TEST_05" in res["state"]["completed_stages"]
    assert "TEST_07" in res["state"]["completed_stages"]


def test_test01_fails_when_coupling_not_verified(tmp_path: Path) -> None:
    adapter, _ = _make_mock_adapter(tmp_path, mode="healthy")
    adapter.analyze_coupling = lambda p: {"coupling_verified": False}
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_FAILED"
    assert res["exit_code"] == 1


def test_test07_uses_nested_session_subdir_raw_wav_path(tmp_path: Path) -> None:
    adapter, _ = _make_mock_adapter(tmp_path, mode="healthy")
    orig_record = adapter.record_session

    def _nested_record(port: str, duration_s: float, output_dir: Path, role: str = "cap", on_capture_started=None) -> dict:
        return orig_record(port, duration_s, output_dir / "nested_session_id", role, on_capture_started)

    adapter.record_session = _nested_record
    adapter.analyze_coupling = lambda p: {"coupling_verified": True}
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["exit_code"] == 0
    assert res["state"]["completed_stages"]["TEST_07"]["verdict"] in ("PASS", "PARTIAL")


def test_q01_20_500hz_band_limited_vs_broadband_rms() -> None:
    from pcg_core.metrology.w11_suite import Q01_MAX_RMS_FS, compute_dual_window_metrics
    t = np.arange(10 * NOMINAL_FS, dtype=np.float64) / NOMINAL_FS
    # 2 Hz sub-band drift (RMS ~0.014 > 0.005) + 100 Hz quiet floor (RMS ~0.0007 < 0.005)
    sig = 0.02 * np.sin(2.0 * np.pi * 2.0 * t) + 0.001 * np.sin(2.0 * np.pi * 100.0 * t)
    dual = compute_dual_window_metrics(sig, NOMINAL_FS)
    assert dual["full_record"]["rms_fs"] > Q01_MAX_RMS_FS
    assert dual["full_record"]["rms_20_500_hz"] < Q01_MAX_RMS_FS


def test_playback_error_fails_stage_and_stops_playback(tmp_path: Path) -> None:
    adapter, _ = _make_mock_adapter(tmp_path, mode="healthy")
    adapter.analyze_coupling = lambda p: {"coupling_verified": True}
    stopped = {"count": 0}

    def _fail_play(p: Path) -> None:
        raise RuntimeError("Audio device disconnected")

    def _stop() -> None:
        stopped["count"] += 1

    adapter.play_wav_async = _fail_play
    adapter.stop_playback = _stop
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["state"]["completed_stages"]["TEST_03"]["verdict"] == "FAIL"
    assert stopped["count"] >= 1
