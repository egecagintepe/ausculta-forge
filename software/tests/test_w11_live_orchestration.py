"""Mocked-live integration tests traversing the actual --live orchestration."""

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


def _make_mock_adapter(
    tmp_path: Path,
    ports: list[dict] | None = None,
    mode: str = "healthy",
    prompts: list[str] | None = None,
) -> launcher.LiveHardwareAdapter:
    counter = {"n": 0}
    rng = np.random.default_rng(12345)
    prompt_iter = iter(prompts or ["EVET", "", "", "", "", "", ""])

    def _discover():
        if ports is not None:
            return ports
        return [{"device": "COM14", "is_espressif_usb_cdc": True}]

    def _record(port: str, duration_s: float, output_dir: Path) -> dict:
        counter["n"] += 1
        idx = counter["n"]
        output_dir.mkdir(parents=True, exist_ok=True)
        wav_p = output_dir / "raw.wav"
        n_samp = int(duration_s * NOMINAL_FS)
        t = np.arange(n_samp, dtype=np.float64) / NOMINAL_FS

        if mode == "all_zero" and idx == 1:
            sig = np.zeros(n_samp, dtype=np.float64)
        elif mode == "constant" and idx == 1:
            sig = np.full(n_samp, 0.05, dtype=np.float64)
        elif mode == "q01_fail" and "test04_q01" in str(output_dir):
            sig = 0.05 * np.sin(2.0 * np.pi * 60.0 * t)
        elif "test03_sweep" in str(output_dir):
            f_inst = 20.0 * (500.0 / 20.0) ** (t / 10.0)
            sig = 0.15 * np.sin(2.0 * np.pi * f_inst * t) + 0.001 * rng.standard_normal(n_samp)
        elif mode == "insufficient_repeats" and "test05_rep_10" in str(output_dir):
            sig = np.zeros(n_samp, dtype=np.float64)
        else:
            sig = 0.15 * np.sin(2.0 * np.pi * 85.0 * t) + 0.0015 * rng.standard_normal(n_samp)

        wavfile.write(str(wav_p), NOMINAL_FS, (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16))
        crc_err = 1 if (mode == "crc_loss" and idx == 1) else 0
        return {
            "session_id": f"mock_sess_{idx}",
            "raw_wav_path": str(wav_p),
            "source_mode": 0,
            "sample_rate_hz": NOMINAL_FS,
            "sample_count": n_samp,
            "crc_errors": crc_err,
            "in_stream_drops": 0,
        }

    def _run_phantom(port: str, reference_wav: Path, quiet_wav: Path, operator: str) -> dict:
        if mode == "p01_fail":
            return {"overall_gate": "FAIL", "snr_db": 4.2, "quiet_wav": str(quiet_wav)}
        return {"overall_gate": "PASS", "snr_db": 18.5, "quiet_wav": str(quiet_wav)}

    def _prompt(msg: str) -> str:
        try:
            return next(prompt_iter)
        except StopIteration:
            return ""

    return launcher.LiveHardwareAdapter(
        discover_ports=_discover,
        record_session=_record,
        run_phantom_experiment=_run_phantom,
        analyze_coupling=lambda p: {"verdict": "PASS"},
        play_wav=lambda p: None,
        prompt_fn=_prompt,
    )


def test_mocked_live_campaign_success_and_zip_manifest(tmp_path: Path) -> None:
    adapter = _make_mock_adapter(tmp_path, mode="healthy")
    sdir = tmp_path / "live_sess"
    zdir = tmp_path / "zips"
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=sdir, zip_out_dir=zdir)
    assert res["final_state"] == "LAB_PARTIAL" or res["final_state"] == "LAB_COMPLETED"
    assert res["exit_code"] == 0
    zip_p = Path(res["evidence_zip"]["zip_path"])
    assert zip_p.is_file()
    with zipfile.ZipFile(zip_p, "r") as zf:
        names = zf.namelist()
        assert "w11_master_report.json" in names
        assert "w11_session_state.json" in names


def test_mocked_live_no_device_blocked(tmp_path: Path) -> None:
    adapter = _make_mock_adapter(tmp_path, ports=[])
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_BLOCKED"
    assert res["exit_code"] == 2


def test_mocked_live_ambiguous_ports_prompts_and_blocks_on_invalid(tmp_path: Path) -> None:
    ports = [{"device": "COM3", "is_espressif_usb_cdc": True}, {"device": "COM4", "is_espressif_usb_cdc": True}]
    adapter = _make_mock_adapter(tmp_path, ports=ports, prompts=["COM99"])
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_BLOCKED"
    assert res["exit_code"] == 2


def test_mocked_live_missing_ref_wav_blocked(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(launcher, "check_offline_preflight", lambda _: {"software_state": "FAILED", "issues": ["missing wav"]})
    adapter = _make_mock_adapter(tmp_path)
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_BLOCKED"
    assert res["exit_code"] == 2


def test_mocked_live_all_zero_i2s_fails_fast(tmp_path: Path) -> None:
    adapter = _make_mock_adapter(tmp_path, mode="all_zero")
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_FAILED"
    assert res["exit_code"] == 1


def test_mocked_live_constant_i2s_fails_fast(tmp_path: Path) -> None:
    adapter = _make_mock_adapter(tmp_path, mode="constant")
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_FAILED"
    assert res["exit_code"] == 1


def test_mocked_live_crc_loss_fails_fast(tmp_path: Path) -> None:
    adapter = _make_mock_adapter(tmp_path, mode="crc_loss")
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_FAILED"
    assert res["exit_code"] == 1


def test_mocked_live_p01_fail_preserves_evidence_and_continues(tmp_path: Path) -> None:
    adapter = _make_mock_adapter(tmp_path, mode="p01_fail")
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_PARTIAL"
    assert res["state"]["completed_stages"]["TEST_04"]["verdict"] == "FAIL"
    assert "TEST_05" in res["state"]["completed_stages"]
    assert "TEST_07" in res["state"]["completed_stages"]


def test_mocked_live_insufficient_repeats_marks_partial(tmp_path: Path) -> None:
    adapter = _make_mock_adapter(tmp_path, mode="insufficient_repeats")
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=tmp_path / "s", zip_out_dir=tmp_path / "z")
    assert res["final_state"] == "LAB_PARTIAL"
    assert res["state"]["completed_stages"]["TEST_05"]["valid_count"] == 9
    assert res["state"]["completed_stages"]["TEST_05"]["verdict"] == "PARTIAL"


def test_mocked_live_resume_skips_completed_stages(tmp_path: Path) -> None:
    sdir = tmp_path / "resume_sess"
    sdir.mkdir(parents=True, exist_ok=True)
    # Pre-populate TEST_01 as already completed
    dummy_wav = sdir / "prev.wav"
    wavfile.write(str(dummy_wav), NOMINAL_FS, np.ones(NOMINAL_FS, dtype=np.int16) * 1000)
    (sdir / "w11_session_state.json").write_text(
        json.dumps({"completed_stages": {"TEST_01": {"verdict": "PASS", "records": [{"raw_wav_path": str(dummy_wav)}]}}}),
        encoding="utf-8",
    )
    adapter = _make_mock_adapter(tmp_path, mode="healthy")
    res = launcher.run_live_campaign("Ege", adapter=adapter, session_dir=sdir, zip_out_dir=tmp_path / "z")
    assert res["state"]["completed_stages"]["TEST_01"]["records"][0]["raw_wav_path"] == str(dummy_wav)
    assert "TEST_02" in res["state"]["completed_stages"]
