"""Tests for WP7 unified final lab campaign workflow (clean-clone safe, Item 12)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import wave
import zipfile

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = REPO_ROOT / "tools" / "hardware" / "run_final_lab_campaign.py"


def _load_mod():
    spec = importlib.util.spec_from_file_location("run_final_lab_campaign_wp7", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_temp_ref_wav(path: Path, sr: int = 48000, duration_s: float = 2.0) -> Path:
    t = np.arange(int(sr * duration_s)) / sr
    sig = 0.2 * np.sin(2.0 * np.pi * 65.0 * t)
    pcm = np.clip(sig * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def test_simulate_full_campaign_and_bundle_reopen(tmp_path: Path):
    mod = _load_mod()
    ref_wav = _make_temp_ref_wav(tmp_path / "ref_pcg.wav")
    out_dir = tmp_path / "sim_campaign"
    state = mod.run_campaign(
        output_dir=out_dir,
        simulate=True,
        non_interactive=True,
        skip_steps={"step_10_endurance_30min"},
        reference_wav_path=ref_wav,
    )
    assert state["status"] == "COMPLETED_SIMULATED"
    assert state["is_simulated"] is True
    assert state["watermark"] == "SIMULATED"
    assert state["steps"]["step_10_endurance_30min"]["status"] == "NOT_EXECUTED"
    assert state["steps"]["step_01_pilot_polarity"]["status"] == "COMPLETED_SIMULATED"
    assert state["audio_warmup"]["status"] == "SIMULATED_WARMUP"

    art = state["artifacts"]
    assert art["reopen_checks"]["wav_ok"] is True
    assert art["reopen_checks"]["json_ok"] is True
    assert Path(art["sha256_manifest_path"]).is_file()
    zip_path = Path(art["backup_zip_path"])
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path, "r") as zf:
        assert "campaign_state.json" in zf.namelist()
        assert "sha256_manifest.json" in zf.namelist()


def test_interrupt_and_resume_preserves_completed_steps(tmp_path: Path):
    mod = _load_mod()
    ref_wav = _make_temp_ref_wav(tmp_path / "ref_pcg.wav")
    out_dir = tmp_path / "resume_campaign"
    calls: list[str] = []

    def flaky_exec(step_id: str, **kwargs):
        calls.append(step_id)
        if step_id == "step_03_pos_a_sweep" and calls.count(step_id) == 1:
            raise KeyboardInterrupt("Simulated operator interrupt")
        return {"attempt_id": f"{step_id}_{len(calls)}", "status": "COMPLETED_SIMULATED", "is_simulated": True}

    with pytest.raises(KeyboardInterrupt):
        mod.run_campaign(
            output_dir=out_dir,
            simulate=True,
            non_interactive=True,
            step_executor=flaky_exec,
            reference_wav_path=ref_wav,
        )

    state_mid = json.loads((out_dir / "campaign_state.json").read_text(encoding="utf-8"))
    assert state_mid["status"] == "INTERRUPTED"
    assert state_mid["steps"]["step_01_pilot_polarity"]["status"] == "COMPLETED_SIMULATED"
    assert state_mid["steps"]["step_02_pos_a_p01"]["status"] == "COMPLETED_SIMULATED"
    assert state_mid["steps"]["step_03_pos_a_sweep"]["status"] == "INTERRUPTED"

    state_end = mod.run_campaign(
        output_dir=out_dir,
        simulate=True,
        resume=True,
        non_interactive=True,
        step_executor=flaky_exec,
        reference_wav_path=ref_wav,
    )
    assert state_end["status"] == "COMPLETED_SIMULATED"
    assert calls.count("step_01_pilot_polarity") == 1
    assert calls.count("step_02_pos_a_p01") == 1
    assert calls.count("step_03_pos_a_sweep") == 2


def test_failed_attempt_is_preserved_with_new_id_and_marks_completed_with_failures(tmp_path: Path):
    mod = _load_mod()
    ref_wav = _make_temp_ref_wav(tmp_path / "ref_pcg.wav")
    out_dir = tmp_path / "fail_retry"
    seen: list[str] = []

    def fail_once(step_id: str, **kwargs):
        seen.append(step_id)
        if step_id == "step_01_pilot_polarity" and seen.count(step_id) == 1:
            raise RuntimeError("Transient USB error")
        return {"attempt_id": f"ok_{len(seen)}", "status": "COMPLETED_SIMULATED"}

    s1 = mod.run_campaign(
        output_dir=out_dir,
        simulate=True,
        only_step="step_01_pilot_polarity",
        non_interactive=True,
        step_executor=fail_once,
        reference_wav_path=ref_wav,
    )
    assert s1["status"] == "COMPLETED_WITH_FAILURES"
    assert s1["steps"]["step_01_pilot_polarity"]["status"] == "FAILED"
    assert "step_01_pilot_polarity" in s1["failed_steps"]

    s2 = mod.run_campaign(
        output_dir=out_dir,
        simulate=True,
        resume=True,
        only_step="step_01_pilot_polarity",
        non_interactive=True,
        step_executor=fail_once,
        reference_wav_path=ref_wav,
    )
    attempts = s2["steps"]["step_01_pilot_polarity"]["attempts"]
    assert len(attempts) == 2
    assert attempts[0]["status"] == "FAILED"
    assert attempts[1]["status"] == "COMPLETED_SIMULATED"
    assert attempts[0]["attempt_id"] != attempts[1]["attempt_id"]
