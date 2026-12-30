"""Live-path E2E, known-answer, and edge-case tests (Items 13, 14, 15).

Fakes ONLY the lowest layer:
- Serial/wire engine (`CanonicalSessionEngine`) emitting real `DecodedPacket` frames.
- Audio playback (`winsound.PlaySound` / `PlaybackController` trigger hook).

NO step function and NO `step_executor` are mocked in the full 10-step live-path test.
"""

from __future__ import annotations

from concurrent.futures import Future
import csv
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import time
import types
import wave

import numpy as np
import pytest
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "software"), str(REPO_ROOT / "tools" / "hardware")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pcg_app.canonical.codec import (  # noqa: E402
    MSG_TYPE_AUDIO_DATA,
    DecodedPacket,
    HelloAck,
    StatusTelemetry,
    StreamingProtocolDecoder,
)


def _load(name: str, rel: str):
    path = REPO_ROOT / rel
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_ref_pcg_wav(path: Path, sr: int = 48000, duration_s: float = 8.0) -> Path:
    t = np.arange(int(sr * duration_s)) / sr
    sig = np.zeros_like(t)
    t0 = 0.4
    while t0 < duration_s - 0.6:
        sig += 0.55 * np.exp(-0.5 * ((t - t0) / 0.025) ** 2) * np.sin(2.0 * np.pi * 65.0 * (t - t0))
        t2 = t0 + 0.30
        if t2 < duration_s - 0.4:
            sig += 0.38 * np.exp(-0.5 * ((t - t2) / 0.018) ** 2) * np.sin(2.0 * np.pi * 95.0 * (t - t2))
        t0 += 60.0 / 72.0
    sf.write(str(path), sig, sr, subtype="PCM_16")
    return path


class _FakeSession:
    def __init__(self) -> None:
        self.decoder = StreamingProtocolDecoder()
        self.host_duplicate_frames = 0
        self.last_packet_was_duplicate = False
        self.host_samples_accepted = 0
        self.host_audio_frames_accepted = 0
        self.host_index_discontinuities = 0
        self.host_sample_value_errors = 0
        self.device_capabilities = None


class _LowestLayerFakeEngine:
    """Minimal fake CanonicalSessionEngine emitting Profile B DecodedPackets."""

    def __init__(self, *, signal_provider, on_audio_packet=None, on_disconnect=None, **kwargs) -> None:
        from pcg_app.canonical.session import SessionState
        self._SessionState = SessionState
        self._signal_provider = signal_provider
        self.on_audio_packet = on_audio_packet
        self.on_disconnect = on_disconnect
        self.is_simulated = False
        self.physical_transport_opened = True
        self.session = _FakeSession()
        self.state = SessionState.DISCONNECTED
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._target = 0
        self._sent = 0
        self._frames = 0

    def connect(self, port: str, timeout_s: float = 4.0) -> Future:
        fut: Future = Future()
        ack = HelloAck(
            nonce_echo=0,
            protocol_version_major=1,
            protocol_version_minor=0,
            supported_profiles_mask=2,
            supported_encodings_mask=1,
            hardware_sample_rate_hz=48000,
            firmware_version_major=1,
            firmware_version_minor=2,
            firmware_version_patch=0,
            reserved=0,
            max_frame_samples=256,
            capability_flags=0,
            device_uid_low=1,
        )
        self.session.device_capabilities = ack
        self.state = self._SessionState.READY
        fut.set_result(ack)
        return fut

    def start_acquisition(self, target_samples: int = 480000, source_mode: int = 0, **kwargs) -> Future:
        self._target = int(target_samples)
        self._sent = 0
        self._frames = 0
        self.session.host_samples_accepted = 0
        self.session.host_audio_frames_accepted = 0
        self.state = self._SessionState.STREAMING
        self._stop.clear()

        def _stream():
            # Brief acoustic start delay so on_capture_started() can trigger PlaySound first
            time.sleep(0.02)
            sig = np.asarray(self._signal_provider(self._target), dtype=np.float64)
            if sig.size < self._target:
                sig = np.pad(sig, (0, self._target - sig.size))
            sig_i32 = np.clip(np.rint(sig[: self._target] * 8388608.0), -8388608, 8388607).astype(np.int32)
            frame_n = 256
            seq = 0
            while not self._stop.is_set() and self._sent < self._target:
                chunk = sig_i32[self._sent : self._sent + frame_n]
                if chunk.size == 0:
                    break
                pkt = DecodedPacket(
                    sequence_id=seq,
                    timestamp_us=(self._sent * 1_000_000) // 48000,
                    sample_index_start=self._sent,
                    sample_count=int(chunk.size),
                    sample_rate_hz=48000,
                    meaningful_bits=24,
                    flags=1,
                    encoding=1,
                    mcu_buffer_drops=0,
                    is_profile_b=True,
                    crc_ok=True,
                    raw_samples=chunk,
                    normalized_samples=chunk.astype(np.float32) / 8388608.0,
                    msg_type=MSG_TYPE_AUDIO_DATA,
                )
                if self.on_audio_packet:
                    self.on_audio_packet(pkt)
                self._sent += int(chunk.size)
                self._frames += 1
                self.session.host_samples_accepted = self._sent
                self.session.host_audio_frames_accepted = self._frames
                seq += 1

        self._thread = threading.Thread(target=_stream, daemon=True)
        self._thread.start()
        fut: Future = Future()
        fut.set_result(True)
        return fut

    def stop_acquisition(self, **kwargs) -> Future:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10.0)
        self.state = self._SessionState.READY
        fut: Future = Future()
        fut.set_result(StatusTelemetry(
            session_id=1,
            generated_samples=self._sent,
            fully_queued_samples=self._sent,
            dropped_samples=0,
            audio_frames_queued=self._frames,
            dma_overflow_events=0,
            ring_overflow_events=0,
            usb_partial_write_events=0,
            usb_timeout_events=0,
            usb_disconnect_events=0,
            audio_bytes_queued=self._sent * 3,
            stop_reason=0,
            error_code=0,
        ))
        return fut

    def disconnect(self, **kwargs) -> Future:
        self.state = self._SessionState.DISCONNECTED
        fut: Future = Future()
        fut.set_result(True)
        return fut


def test_full_live_path_10_steps_and_known_answers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Items 13 & 14: real simulate=False 10-step campaign with known lag, polarity, CV, and 50 Hz."""
    import pcg_app.canonical.engine as eng_mod

    camp_mod = _load("run_final_lab_campaign_e2e", "tools/hardware/run_final_lab_campaign.py")
    builder_mod = _load("build_thesis_results_e2e", "tools/hardware/build_thesis_results.py")
    end_mod = _load("run_endurance_session_e2e", "tools/hardware/run_endurance_session.py")

    ref_wav = _make_ref_pcg_wav(tmp_path / "ref_pcg_known.wav", sr=48000, duration_s=8.0)
    out_dir = tmp_path / "live_e2e_campaign"

    known_lag_ms = 150.0
    known_polarity = -1.0
    repeat_amps = [0.45, 0.55] * 5  # known CV = ddof=1 SD / mean = 0.052705 / 0.5 = 10.54%
    state_ctx = {
        "last_played_wav": None,
        "step_name": "",
        "repeat_idx": 0,
        "mains_layout": "R0-T0",
        "mains_counter": 0,
    }

    # Fake ONLY winsound.PlaySound (lowest-layer audio output)
    fake_winsound = types.ModuleType("winsound")
    fake_winsound.SND_FILENAME = 1
    fake_winsound.SND_ASYNC = 2
    fake_winsound.SND_PURGE = 4

    def _fake_play_sound(path_str, flags=0):
        if path_str:
            state_ctx["last_played_wav"] = str(path_str)
            time.sleep(0.005)

    fake_winsound.PlaySound = _fake_play_sound
    monkeypatch.setitem(sys.modules, "winsound", fake_winsound)

    # Also track current mains layout cleanly via role / call order
    orig_exec_step = camp_mod._execute_step

    def _track_and_run_step(step_id, *args, **kwargs):
        state_ctx["step_name"] = step_id
        state_ctx["last_played_wav"] = None
        if step_id == "step_04_pos_a_repeat10":
            state_ctx["repeat_idx"] = 0
        if step_id == "step_07_mains_layouts":
            state_ctx["mains_counter"] = 0
        return orig_exec_step(step_id, *args, **kwargs)

    # Keep step logic 100% real; only wrap to tag which physical signal the fake mic "hears"
    monkeypatch.setattr(camp_mod, "_execute_step", _track_and_run_step)

    def _fake_signal_provider(target_samples: int) -> np.ndarray:
        sr = 48000
        rng = np.random.default_rng(7)
        t = np.arange(target_samples, dtype=np.float64) / sr
        noise = rng.normal(0.0, 0.0008, size=target_samples)
        step = state_ctx["step_name"]

        if step == "step_07_mains_layouts":
            idx = state_ctx["mains_counter"]
            state_ctx["mains_counter"] += 1
            layout = ("R0-T0", "R1-T0", "R1-T1")[min(2, idx // 3)]
            amp_50 = 0.04 if layout == "R1-T0" else 0.001
            return amp_50 * np.sin(2.0 * np.pi * 50.0 * t) + noise

        if step == "step_09_e2e_latency":
            burst = np.where((t >= 0.62) & (t < 0.77), 0.15 * np.sin(2.0 * np.pi * 120.0 * t), 0.0)
            return burst + noise

        if step == "step_06_contact_loss":
            sig = 0.2 * np.sin(2.0 * np.pi * 80.0 * t)
            sig[int(3.0 * sr) : int(5.0 * sr)] *= 0.1
            return sig + noise

        if step == "step_10_endurance_30min":
            return 0.05 * np.sin(2.0 * np.pi * 80.0 * t) + noise

        played = state_ctx["last_played_wav"]
        if played and Path(played).is_file():
            arr, psr = sf.read(played, dtype="float64", always_2d=False)
            if arr.ndim > 1:
                arr = arr.mean(axis=1)
            lag_n = int(round(known_lag_ms * sr / 1000.0))
            out = noise.copy()
            gain = 0.5
            if step == "step_04_pos_a_repeat10":
                gain = repeat_amps[min(9, state_ctx["repeat_idx"])]
                state_ctx["repeat_idx"] += 1
            pol = known_polarity if step in ("step_01_pilot_polarity", "step_02_pos_a_p01", "step_04_pos_a_repeat10", "step_05_pos_b_p01") else 1.0
            n_copy = min(len(arr), max(0, target_samples - lag_n))
            out[lag_n : lag_n + n_copy] += pol * gain * arr[:n_copy]
            return out
        return noise

    def _fake_engine_factory(*args, **kwargs):
        return _LowestLayerFakeEngine(signal_provider=_fake_signal_provider, *args, **kwargs)

    # Inject lowest-layer fake engine everywhere CanonicalSessionEngine is used
    monkeypatch.setattr(eng_mod, "CanonicalSessionEngine", _fake_engine_factory)
    import pcg_app.wednesday_orchestrator as orch_mod
    monkeypatch.setattr(orch_mod, "CanonicalSessionEngine", _fake_engine_factory)
    monkeypatch.setattr(end_mod, "CanonicalSessionEngine", _fake_engine_factory)
    # record_g2_session binds engine_factory default at import time; pass our lowest-layer fake factory through
    orig_record_g2 = orch_mod.record_g2_session

    def _record_g2_with_fake_engine(*args, **kwargs):
        role = str(kwargs.get("role", ""))
        if "quiet" in role or "smoke" in role:
            state_ctx["last_played_wav"] = None
        kwargs.setdefault("engine_factory", _fake_engine_factory)
        return orig_record_g2(*args, **kwargs)

    monkeypatch.setattr(orch_mod, "record_g2_session", _record_g2_with_fake_engine)
    import run_dec02_final_campaign as dec02_mod
    monkeypatch.setattr(dec02_mod, "record_g2_session", _record_g2_with_fake_engine)
    orig_single_sweep = dec02_mod.run_single_sweep
    monkeypatch.setattr(dec02_mod, "run_single_sweep", lambda *a, **k: orig_single_sweep(*a, record_fn=_record_g2_with_fake_engine, **k))
    import run_contact_loss_guided as cl_mod
    monkeypatch.setattr(cl_mod, "record_g2_session", _record_g2_with_fake_engine)
    orig_cl_trials = cl_mod.run_contact_loss_trials
    monkeypatch.setattr(cl_mod, "run_contact_loss_trials", lambda *a, **k: orig_cl_trials(*a, record_fn=_record_g2_with_fake_engine, **k))

    # Keep end_mod loaded under its real module name for Step 10 patch
    import run_endurance_session as real_end_mod
    monkeypatch.setattr(real_end_mod, "CanonicalSessionEngine", _fake_engine_factory)
    orig_real_end = real_end_mod.run_endurance_session
    monkeypatch.setattr(real_end_mod, "run_endurance_session", lambda *a, **k: orig_real_end(*a, **{**k, "target_seconds": 0.25}))

    # Avoid real port discovery blocking on Windows COM
    import run_phantom_pcg_experiment as ref_exp_mod
    monkeypatch.setattr(ref_exp_mod, "discover_usb_cdc_ports", lambda: [{"device": "COM_FAKE"}])

    state = camp_mod.run_campaign(
        output_dir=out_dir,
        port="COM_FAKE",
        simulate=False,
        non_interactive=True,
        reference_wav_path=ref_wav,
    )

    assert state["status"] == "COMPLETED", f"Preflight={state.get('preflight')} Failed={state.get('failed_steps')}"
    assert state["failed_steps"] == []
    assert state["polarity_pilot_path"] is not None
    pilot = json.loads(Path(state["polarity_pilot_path"]).read_text(encoding="utf-8"))
    assert pilot["status"] == "CALIBRATED"
    assert pilot["polarity"] == -1
    assert state["pos_a_quiet_session_json"] is not None
    assert state["steps"]["step_08_ws_voltage_manual"]["status"] == "NOT_MEASURED"
    assert state["steps"]["step_09_e2e_latency"]["status"] == "HOST_LAG_ONLY_E2E_NOT_MEASURED"

    # Build real thesis results from the live-path campaign directory
    built = builder_mod.build_thesis_results(out_dir)
    assert len(built["figures"]) == 14  # 7 plots * (PNG + SVG)
    # Persist sample master_results.md copy in temp dir for inspection
    sample_out = Path(os.environ.get("TEMP", str(tmp_path))) / "sample_master_results_e2e.md"
    sample_out.write_text(Path(built["master_md"]).read_text(encoding="utf-8"), encoding="utf-8")
    with Path(built["master_csv"]).open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    by_key = {(r["experiment"], r["metric"]): r for r in rows}

    # Known-answer checks:
    pos_a_ncc = float(by_key[("P01_PosA", "v2_signed_ncc")]["measured"])
    pos_a_lag = float(by_key[("P01_PosA", "v2_lag_ms")]["measured"])
    assert pos_a_ncc > 0.90, f"Expected >0.90 with calibrated -1 pilot, got {pos_a_ncc}"
    assert abs(pos_a_lag - known_lag_ms) <= 5.0, f"Expected lag ~{known_lag_ms} ms, got {pos_a_lag}"
    assert int(by_key[("P01_PosA", "v2_signed_ncc")]["N"]) == 3

    rep_cv = float(by_key[("Repeatability_10x", "rms_20_500hz_cv_pct")]["measured"])
    assert int(by_key[("Repeatability_10x", "rms_20_500hz_cv_pct")]["N"]) == 10
    assert abs(rep_cv - 10.54) <= 1.5, f"Expected CV ~10.54%, got {rep_cv}"

    r0_db = float(by_key[("Mains_50Hz_R0-T0", "prominence_50hz_db")]["measured"])
    r1_db = float(by_key[("Mains_50Hz_R1-T0", "prominence_50hz_db")]["measured"])
    assert (r1_db - r0_db) > 20.0, f"Expected R1-T0 > R0-T0 + 20 dB, got {r1_db} vs {r0_db}"


def test_step_preserves_prior_steps_and_refuses_overwrite(tmp_path: Path):
    """Item 15: --step preserves existing steps; fresh run refuses to wipe existing dir."""
    camp_mod = _load("run_final_lab_campaign_step", "tools/hardware/run_final_lab_campaign.py")
    ref_wav = _make_ref_pcg_wav(tmp_path / "ref.wav", duration_s=2.0)
    out_dir = tmp_path / "camp_preserve"

    camp_mod.run_campaign(
        output_dir=out_dir, simulate=True, non_interactive=True, reference_wav_path=ref_wav,
    )
    with pytest.raises(FileExistsError):
        camp_mod.run_campaign(
            output_dir=out_dir, simulate=True, non_interactive=True, reference_wav_path=ref_wav,
        )

    updated = camp_mod.run_campaign(
        output_dir=out_dir,
        simulate=True,
        only_step="step_03_pos_a_sweep",
        non_interactive=True,
        reference_wav_path=ref_wav,
    )
    assert len(updated["steps"]["step_03_pos_a_sweep"]["attempts"]) == 2
    assert updated["steps"]["step_02_pos_a_p01"]["status"] == "COMPLETED_SIMULATED"
    assert len(updated["steps"]["step_02_pos_a_p01"]["attempts"]) == 1


def test_resume_skips_passed_and_reruns_failed_preflight(tmp_path: Path):
    """Item 7: --resume treats PASSED as complete and re-runs failed preflight."""
    camp_mod = _load("run_final_lab_campaign_res7", "tools/hardware/run_final_lab_campaign.py")
    ref_wav = _make_ref_pcg_wav(tmp_path / "ref.wav", duration_s=2.0)
    out_dir = tmp_path / "camp_res7"
    out_dir.mkdir(parents=True)

    # Seed state with failed preflight -> resume must stay PREFLIGHT_FAILED when ref missing
    bad_state = camp_mod._build_initial_state(output_dir=out_dir, operator="T", port="SIMULATED", simulate=True)
    bad_state["preflight"] = {"passed": False}
    camp_mod.atomic_write_json(out_dir / camp_mod.STATE_FILENAME, bad_state)

    r_fail = camp_mod.run_campaign(
        output_dir=out_dir, simulate=True, resume=True, non_interactive=True,
        reference_wav_path=tmp_path / "does_not_exist.wav",
    )
    assert r_fail["status"] == "PREFLIGHT_FAILED"

    # Now provide valid ref + mark step_10 PASSED -> resume runs preflight, skips step_10
    st = json.loads((out_dir / camp_mod.STATE_FILENAME).read_text(encoding="utf-8"))
    st["steps"]["step_10_endurance_30min"]["status"] = "PASSED"
    camp_mod.atomic_write_json(out_dir / camp_mod.STATE_FILENAME, st)
    called: list[str] = []

    def _rec_exec(step_id, **kwargs):
        called.append(step_id)
        return {"attempt_id": step_id, "status": "COMPLETED_SIMULATED"}

    r_ok = camp_mod.run_campaign(
        output_dir=out_dir, simulate=True, resume=True, non_interactive=True,
        reference_wav_path=ref_wav, step_executor=_rec_exec,
    )
    assert r_ok["status"] == "COMPLETED_SIMULATED"
    assert "step_10_endurance_30min" not in called


def test_contact_loss_without_enter_never_blocks_and_is_inconclusive(tmp_path: Path):
    """Item 15: unanswered contact-loss trial returns cleanly as INCONCLUSIVE."""
    cl_mod = _load("run_contact_loss_noenter", "tools/hardware/run_contact_loss_guided.py")
    ref_wav = _make_ref_pcg_wav(tmp_path / "ref.wav", duration_s=2.0)

    def _fake_record(root, port, role, target_samples, capture_timeout_s, sessions_dir, on_capture_started=None):
        w = Path(sessions_dir) / "raw.wav"
        w.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(w), np.full(48000 * 2, 0.05), 48000, subtype="PCM_16")
        if on_capture_started:
            on_capture_started()
        time.sleep(0.08)
        return {"session_id": "s1", "raw_wav_path": str(w), "crc_failures": 0, "in_stream_dropped_samples": 0}

    class _NoopPb:
        def __init__(self, path):
            pass
        def start(self):
            pass
        def stop(self):
            pass

    prompts: list[str] = []
    summary = cl_mod.run_contact_loss_trials(
        port="COM_FAKE",
        operator="T",
        out_dir=tmp_path / "cl_out",
        trials=2,
        non_interactive=False,
        input_fn=lambda p: (prompts.append(p) or ""),
        reference_wav_path=ref_wav,
        playback_factory=_NoopPb,
        record_fn=_fake_record,
        key_poll_fn=lambda: None,  # Simulate NO keypress during recording
    )
    assert len(prompts) == 2
    assert summary["trials_completed"] == 2
    assert all(t["evaluation"]["status"] == "INCONCLUSIVE" for t in summary["trials"])


def test_failed_step_sets_completed_with_failures_and_nonzero_exit(tmp_path: Path):
    """Items 8 & 15: any FAILED step -> COMPLETED_WITH_FAILURES and CLI exit code 1."""
    camp_mod = _load("run_final_lab_campaign_fail", "tools/hardware/run_final_lab_campaign.py")
    ref_wav = _make_ref_pcg_wav(tmp_path / "ref.wav", duration_s=2.0)
    out_dir = tmp_path / "camp_fail"

    def _boom(step_id, **kwargs):
        if step_id == "step_03_pos_a_sweep":
            raise RuntimeError("Sweep failed")
        return {"attempt_id": step_id, "status": "COMPLETED_SIMULATED"}

    st = camp_mod.run_campaign(
        output_dir=out_dir, simulate=True, non_interactive=True,
        step_executor=_boom, reference_wav_path=ref_wav,
    )
    assert st["status"] == "COMPLETED_WITH_FAILURES"
    assert st["failed_steps"] == ["step_03_pos_a_sweep"]
    assert "step_03_pos_a_sweep" in st["remaining_steps"]
