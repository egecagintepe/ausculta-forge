#!/usr/bin/env python3
"""AuscultaForge — W11 (December 2, 2026) Unified Laboratory Launcher.

Supports:
  --preflight   : Offline software readiness check (SOFTWARE_READY / HARDWARE_NOT_CHECKED)
  --simulate    : Deterministic offline dry run of TEST 01..07 (labeled SIMULATED)
  --live        : Guided LIVE physical laboratory orchestration (TEST 01..07 + ZIP)
  --resume      : Resume an interrupted LIVE session directory
  --repackage   : Repackage existing W11 session evidence into a timestamped ZIP
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable, Optional
import zipfile

import numpy as np
from scipy.io import wavfile
from scipy.signal import chirp

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "software"))
sys.path.insert(0, str(REPO_ROOT / "tools" / "hardware"))

from pcg_core.metrology.w11_suite import (  # noqa: E402
    EXPECTED_REF_WAV_REL,
    NOMINAL_FS,
    Q01_MAX_NEAR_CLIP_PCT,
    Q01_MAX_RMS_FS,
    analyze_test02_quiet_floor,
    analyze_test03_frequency_response,
    analyze_test05_repeatability,
    analyze_test06_usb_stress,
    check_capture_validity,
    check_offline_preflight,
    compute_dual_window_metrics,
    generate_test07_artifact_variants,
    load_wav_float,
    sha256_file,
)


@dataclass
class LiveHardwareAdapter:
    """Adapter wrapping real hardware tools (injectable for mocked-live testing)."""

    discover_ports: Callable[[], list[dict[str, Any]]]
    record_session: Callable[..., dict[str, Any]]
    run_phantom_experiment: Callable[..., dict[str, Any]]
    analyze_coupling: Callable[[Path], dict[str, Any]]
    play_wav_async: Callable[[Path], None]
    stop_playback: Callable[[], None] = lambda: None
    prompt_fn: Callable[[str], str] = input


def _default_play_wav_async(wav_path: Path) -> None:
    import winsound

    winsound.PlaySound(str(wav_path), winsound.SND_FILENAME | winsound.SND_ASYNC)


def _default_stop_playback() -> None:
    import winsound

    winsound.PlaySound(None, winsound.SND_PURGE)


def build_default_adapter() -> LiveHardwareAdapter:
    """Build production adapter wrapping real repo hardware functions."""
    from pcg_app.wednesday_orchestrator import record_g2_session
    from run_guided_coupling_diagnostic import analyze_coupling_wav
    from run_phantom_pcg_experiment import discover_usb_cdc_ports, execute_phantom_pcg_experiment

    def _record_wrapper(
        port: str,
        duration_s: float,
        output_dir: Path,
        role: str = "w11_capture",
        on_capture_started: Optional[Callable[[], None]] = None,
    ) -> dict[str, Any]:
        raw_samples = int(round(duration_s * NOMINAL_FS))
        target_samples = max(256, (raw_samples // 256) * 256)
        return record_g2_session(
            root=REPO_ROOT,
            port=port,
            role=role,
            target_samples=target_samples,
            capture_timeout_s=max(25.0, duration_s + 15.0),
            sessions_dir=output_dir,
            on_capture_started=on_capture_started,
        )

    def _phantom_wrapper(
        port: str,
        reference_wav: Path,
        quiet_wav: Path,
        output_dir: Path,
        operator: str,
    ) -> dict[str, Any]:
        return execute_phantom_pcg_experiment(
            reference_wav_path=reference_wav,
            output_dir=output_dir,
            port=port,
            quiet_session_path=quiet_wav,
            simulate=False,
            play_audio=True,
            audio_routing_verified=True,
            operator=operator,
        )

    return LiveHardwareAdapter(
        discover_ports=discover_usb_cdc_ports,
        record_session=_record_wrapper,
        run_phantom_experiment=_phantom_wrapper,
        analyze_coupling=analyze_coupling_wav,
        play_wav_async=_default_play_wav_async,
        stop_playback=_default_stop_playback,
        prompt_fn=input,
    )


def generate_log_sweep_wav(out_path: Path, duration_s: float = 10.0, f0: float = 20.0, f1: float = 500.0) -> Path:
    """Generate a mathematically exact logarithmic chirp from f0 to f1 Hz."""
    t = np.arange(int(duration_s * NOMINAL_FS), dtype=np.float64) / NOMINAL_FS
    sig = 0.2 * chirp(t, f0=f0, f1=f1, t1=duration_s, method="logarithmic")
    wavfile.write(str(out_path), NOMINAL_FS, (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16))
    return out_path


def _git_head(repo_root: Path) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except Exception:
        return "UNKNOWN"


def _package_w11_zip(session_dir: Path, operator: str, out_dir: Path | None = None) -> dict[str, Any]:
    target_dir = out_dir or (REPO_ROOT / "data" / "reports" / "lab_returns")
    target_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    zip_path = target_dir / f"AuscultaForge_W11_Return_{ts}_{operator}.zip"
    file_count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in session_dir.rglob("*"):
            if p.is_file():
                zf.write(p, p.relative_to(session_dir))
                file_count += 1
    return {
        "zip_path": str(zip_path),
        "zip_sha256": sha256_file(zip_path),
        "file_count": file_count,
    }


def _select_port(ports: list[dict[str, Any]], explicit_port: str, prompt_fn: Callable[[str], str]) -> str | None:
    if explicit_port:
        return explicit_port
    esp_ports = [p for p in ports if p.get("is_espressif_usb_cdc")]
    if len(esp_ports) == 1:
        return str(esp_ports[0]["device"])
    if len(esp_ports) == 0:
        return None
    devices = [str(p["device"]) for p in esp_ports]
    choice = prompt_fn(f"Multiple Espressif ports found {devices}. Enter exact COM port: ").strip()
    return choice if choice in devices else None


def run_live_campaign(
    operator: str,
    port: str = "",
    adapter: LiveHardwareAdapter | None = None,
    session_dir: Path | None = None,
    zip_out_dir: Path | None = None,
) -> dict[str, Any]:
    """Execute the guided LIVE W11 physical laboratory campaign (TEST 01..07)."""
    hw = adapter or build_default_adapter()
    preflight = check_offline_preflight(REPO_ROOT)
    if preflight["software_state"] != "SOFTWARE_READY":
        return {
            "final_state": "LAB_BLOCKED",
            "exit_code": 2,
            "reason": f"OFFLINE_PREFLIGHT_FAILED: {preflight['issues']}",
            "preflight": preflight,
        }

    ports = hw.discover_ports()
    selected_port = _select_port(ports, port, hw.prompt_fn)
    if not selected_port:
        return {
            "final_state": "LAB_BLOCKED",
            "exit_code": 2,
            "reason": "NO_UNIQUE_ESPRESSIF_USB_CDC_PORT",
            "ports": ports,
        }

    safety = hw.prompt_fn(
        "Confirm PAM8403 5V isolated, INMP441 3.3V verified, BTL floating, pot at minimum (EVET/ABORT): "
    ).strip().upper()
    if safety != "EVET":
        return {
            "final_state": "LAB_ABORTED",
            "exit_code": 3,
            "reason": "OPERATOR_DECLINED_SAFETY_GATE",
        }

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    sdir = session_dir or (REPO_ROOT / "experiments" / "w11_lab" / f"w11_live_{ts}")
    sdir.mkdir(parents=True, exist_ok=True)
    state_file = sdir / "w11_session_state.json"

    state: dict[str, Any] = {
        "execution_mode": "LIVE_PHYSICAL",
        "operator": operator,
        "port": selected_port,
        "git_head": _git_head(REPO_ROOT),
        "completed_stages": {},
        "invalid_attempts": [],
    }
    if state_file.is_file():
        loaded = json.loads(state_file.read_text(encoding="utf-8"))
        state["completed_stages"] = loaded.get("completed_stages", {})
        state["invalid_attempts"] = loaded.get("invalid_attempts", [])

    def _save_state() -> None:
        state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")

    def _record_and_validate(
        tag: str,
        duration_s: float = 10.0,
        on_capture_started: Optional[Callable[[], None]] = None,
    ) -> tuple[bool, dict[str, Any]]:
        rec = hw.record_session(
            port=selected_port,
            duration_s=duration_s,
            output_dir=sdir / tag,
            role=tag,
            on_capture_started=on_capture_started,
        )
        # Validate mandatory real telemetry fields (do not default missing telemetry to zero)
        required_keys = ("samples", "in_stream_dropped_samples", "crc_failures", "raw_wav_path")
        missing = [k for k in required_keys if k not in rec]
        if missing:
            rec["valid"] = False
            rec["reason"] = f"MISSING_MANDATORY_TELEMETRY: {missing}"
            state["invalid_attempts"].append({"tag": tag, "record": rec})
            _save_state()
            return False, rec

        wav_p = Path(rec["raw_wav_path"])
        sr, x = load_wav_float(wav_p)
        val = check_capture_validity(
            x,
            sr=sr,
            crc_errors=int(rec["crc_failures"]),
            in_stream_drops=int(rec["in_stream_dropped_samples"]),
        )
        rec["validity"] = val
        rec["sha256"] = rec.get("raw_wav_sha256") or sha256_file(wav_p)
        if not val["valid"]:
            state["invalid_attempts"].append({"tag": tag, "record": rec})
            _save_state()
            return False, rec
        return True, rec

    # TEST 01: Guided 3-tap coupling + 5 consecutive valid captures
    if "TEST_01" not in state["completed_stages"]:
        hw.prompt_fn("TEST 01: Perform 3-tap coupling (taps at 2-3s, 4-5s, 6-7s) & 5x commissioning. Press ENTER...")
        def _print_tap_cues() -> None:
            print("  [3-TAP CUES] 0-2s SILENT | 2-3s TAP 1 | 3-4s SILENT | 4-5s TAP 2 | 5-6s SILENT | 6-7s TAP 3 | 7-10s SILENT")
        tap_ok, tap_rec = _record_and_validate("test01_3tap", 10.0, on_capture_started=_print_tap_cues)
        coupling_res = hw.analyze_coupling(Path(tap_rec["raw_wav_path"])) if tap_ok else {"coupling_verified": False}
        coupling_ok = bool(coupling_res.get("coupling_verified", False))
        ok_5x = tap_ok and coupling_ok
        comm_records = [tap_rec]
        if ok_5x:
            for i in range(1, 6):
                ok, rec = _record_and_validate(f"test01_comm_{i}", 10.0)
                comm_records.append(rec)
                if not ok:
                    ok_5x = False
                    break
        if not ok_5x:
            state["completed_stages"]["TEST_01"] = {
                "verdict": "FAIL",
                "coupling": coupling_res,
                "records": comm_records,
            }
            _save_state()
            zip_info = _package_w11_zip(sdir, operator, zip_out_dir)
            return {
                "final_state": "LAB_FAILED",
                "exit_code": 1,
                "reason": "TEST_01_COUPLING_OR_COMMISSIONING_FAILED",
                "state": state,
                "evidence_zip": zip_info,
            }
        state["completed_stages"]["TEST_01"] = {
            "verdict": "PASS",
            "coupling": coupling_res,
            "consecutive_valid": 5,
            "records": comm_records,
        }
        _save_state()

    # TEST 02: W05 Digital Quiet Floor (3 distinct repeats)
    if "TEST_02" not in state["completed_stages"]:
        hw.prompt_fn("TEST 02: Ensure Exciter OFF / Amp OFF and room SILENT. Press ENTER...")
        q_paths = []
        for i in range(1, 4):
            ok, rec = _record_and_validate(f"test02_quiet_{i}", 10.0)
            if ok:
                q_paths.append(Path(rec["raw_wav_path"]))
        t02 = analyze_test02_quiet_floor(q_paths, condition="AMP_OFF") if len(q_paths) >= 3 else {"verdict": "FAIL"}
        state["completed_stages"]["TEST_02"] = t02
        _save_state()

    # TEST 03: W06/W08 Phantom Frequency Response (concurrent chirp playback)
    if "TEST_03" not in state["completed_stages"]:
        hw.prompt_fn("TEST 03: Amp ON, safe level. Press ENTER to play 20-500 Hz chirp...")
        sweep_ref = generate_log_sweep_wav(sdir / "test03_sweep_ref.wav", duration_s=10.0)
        playback_err: list[str] = []
        def _play_sweep() -> None:
            try:
                hw.play_wav_async(sweep_ref)
            except Exception as exc:
                playback_err.append(str(exc))
        try:
            ok, rec = _record_and_validate("test03_sweep_cap", 10.0, on_capture_started=_play_sweep)
        finally:
            hw.stop_playback()
        if playback_err:
            t03 = {"verdict": "FAIL", "reason": f"PLAYBACK_ERROR: {playback_err[0]}"}
        else:
            t03 = analyze_test03_frequency_response(Path(rec["raw_wav_path"]), sweep_ref) if ok else {"verdict": "FAIL"}
        state["completed_stages"]["TEST_03"] = t03
        _save_state()

    # TEST 04: W09/W10 Official Q01 & P01 (20-500 Hz band-limited RMS + full-band preserved)
    if "TEST_04" not in state["completed_stages"]:
        hw.prompt_fn("TEST 04: Press ENTER to run Q01 & P01 feasibility gate...")
        q01_ok, q01_rec = _record_and_validate("test04_q01", 10.0)
        if q01_ok:
            sr_q, x_q = load_wav_float(Path(q01_rec["raw_wav_path"]))
            dual_q = compute_dual_window_metrics(x_q, sr_q)
            q01_pass = (
                dual_q["full_record"]["rms_20_500_hz"] < Q01_MAX_RMS_FS
                and dual_q["full_record"]["near_clip_pct"] < Q01_MAX_NEAR_CLIP_PCT
            )
            p01_res = hw.run_phantom_experiment(
                port=selected_port,
                reference_wav=REPO_ROOT / EXPECTED_REF_WAV_REL,
                quiet_wav=Path(q01_rec["raw_wav_path"]),
                output_dir=sdir / "test04_p01",
                operator=operator,
            )
            p01_pass = bool(p01_res.get("gates", {}).get("overall_pass", False))
            state["completed_stages"]["TEST_04"] = {
                "verdict": "PASS" if (q01_pass and p01_pass) else "FAIL",
                "q01_pass": q01_pass,
                "q01_dual_window": dual_q,
                "p01_gate_status": p01_res.get("gate_status", "FAIL"),
                "p01": p01_res,
            }
        else:
            state["completed_stages"]["TEST_04"] = {"verdict": "FAIL", "q01": q01_rec}
        _save_state()

    # TEST 05: W11 Repeatability (>=10 distinct valid PCG captures with concurrent playback)
    if "TEST_05" not in state["completed_stages"]:
        hw.prompt_fn("TEST 05: Press ENTER to run 10-repeat physical PCG campaign...")
        ref_pcg = REPO_ROOT / EXPECTED_REF_WAV_REL
        trials = []
        valid_wav_paths: list[str] = []
        for i in range(1, 11):
            pb_err: list[str] = []
            def _play_pcg() -> None:
                try:
                    hw.play_wav_async(ref_pcg)
                except Exception as exc:
                    pb_err.append(str(exc))
            try:
                ok, rec = _record_and_validate(f"test05_rep_{i}", 10.0, on_capture_started=_play_pcg)
            finally:
                hw.stop_playback()
            if ok and not pb_err:
                sr, x = load_wav_float(Path(rec["raw_wav_path"]))
                dual = compute_dual_window_metrics(x, sr)
                valid_wav_paths.append(str(rec["raw_wav_path"]))
                trials.append({
                    "attempt": i,
                    "session_id": rec.get("session_id", f"rep_{i}"),
                    "sha256": rec["sha256"],
                    "raw_wav_path": str(rec["raw_wav_path"]),
                    "valid": True,
                    "rms_20_500_hz": dual["steady_state"]["rms_20_500_hz"],
                })
            else:
                reason = f"PLAYBACK_ERROR: {pb_err[0]}" if pb_err else rec.get("reason", "INVALID")
                trials.append({"attempt": i, "valid": False, "reason": reason})
        t05_res = analyze_test05_repeatability(trials)
        t05_res["valid_wav_paths"] = valid_wav_paths
        state["completed_stages"]["TEST_05"] = t05_res
        _save_state()

    # TEST 06: USB / Buffer Stress (multiple controlled captures)
    if "TEST_06" not in state["completed_stages"]:
        hw.prompt_fn("TEST 06: Press ENTER to run USB/buffer stress telemetry check (3 captures)...")
        stress_sessions = []
        for i in range(1, 4):
            ok, rec = _record_and_validate(f"test06_usb_stress_{i}", 10.0)
            stress_sessions.append({
                "capture": i,
                "sample_count": rec.get("samples", 0),
                "crc_errors": rec.get("crc_failures", 0),
                "in_stream_drops": rec.get("in_stream_dropped_samples", 0),
                "valid": ok,
            })
        state["completed_stages"]["TEST_06"] = analyze_test06_usb_stress(stress_sessions)
        _save_state()

    # TEST 07: Controlled Artifact Evaluation on a confirmed clean physical PCG capture
    if "TEST_07" not in state["completed_stages"]:
        t05_paths = [Path(p) for p in state.get("completed_stages", {}).get("TEST_05", {}).get("valid_wav_paths", []) if Path(p).is_file()]
        if t05_paths:
            t07 = generate_test07_artifact_variants(t05_paths[0], sdir / "test07_artifacts")
        else:
            t07 = {"verdict": "FAIL", "reason": "NO_CLEAN_PCG_CAPTURE_AVAILABLE"}
        state["completed_stages"]["TEST_07"] = t07
        _save_state()

    required_stages = {"TEST_01", "TEST_02", "TEST_03", "TEST_04", "TEST_05", "TEST_06", "TEST_07"}
    missing_stages = sorted(required_stages - set(state["completed_stages"].keys()))
    verdicts = [v.get("verdict", "FAIL") for v in state["completed_stages"].values()]
    has_fail = any(v in ("FAIL", "FAILED") for v in verdicts)
    has_partial = any(v == "PARTIAL" for v in verdicts)
    final_state = "LAB_PARTIAL" if (missing_stages or has_fail or has_partial) else "LAB_COMPLETED"

    master_report = sdir / "w11_master_report.json"
    master_report.write_text(json.dumps(state, indent=2), encoding="utf-8")
    zip_info = _package_w11_zip(sdir, operator, zip_out_dir)

    return {
        "final_state": final_state,
        "exit_code": 0 if final_state in ("LAB_COMPLETED", "LAB_PARTIAL") else 1,
        "state": state,
        "evidence_zip": zip_info,
    }


def run_simulated_dry_run(operator: str, output_root: Path | None = None) -> dict[str, Any]:
    """Run all 7 experiments deterministically in SIMULATED mode (no hardware/audio)."""
    preflight = check_offline_preflight(REPO_ROOT)
    if preflight["software_state"] != "SOFTWARE_READY":
        raise RuntimeError(f"Offline preflight failed: {preflight['issues']}")

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    base = output_root or (REPO_ROOT / "experiments" / "w11_lab")
    session_dir = base / f"w11_sim_{ts}"
    session_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(20261202)
    t = np.arange(10 * NOMINAL_FS, dtype=np.float64) / NOMINAL_FS

    q_paths = []
    for i in range(3):
        qp = session_dir / f"sim_quiet_10s_{i+1}.wav"
        qsig = 0.0012 * rng.standard_normal(len(t))
        wavfile.write(str(qp), NOMINAL_FS, (np.clip(qsig, -1.0, 1.0) * 32767.0).astype(np.int16))
        q_paths.append(qp)

    pcg_wav = session_dir / "sim_pcg_10s.wav"
    env = 0.5 * (1.0 + np.sin(2.0 * np.pi * 1.2 * t))
    pcg_sig = 0.18 * env * np.sin(2.0 * np.pi * 85.0 * t) + 0.0012 * rng.standard_normal(len(t))
    wavfile.write(str(pcg_wav), NOMINAL_FS, (np.clip(pcg_sig, -1.0, 1.0) * 32767.0).astype(np.int16))

    t01 = {"experiment_id": "TEST_01_COMMISSIONING", "mode": "SIMULATED", "consecutive_valid": 5, "verdict": "SIMULATED_PASS"}
    t02 = analyze_test02_quiet_floor(q_paths, condition="SIMULATED_AMP_OFF")
    t02["mode"] = "SIMULATED"

    sweep_ref = generate_log_sweep_wav(session_dir / "sim_sweep_ref_10s.wav", duration_s=10.0)
    _, sw_ref_sig = load_wav_float(sweep_ref)
    sweep_cap = session_dir / "sim_sweep_cap_10s.wav"
    sw_cap_sig = 0.8 * sw_ref_sig + 0.001 * rng.standard_normal(len(sw_ref_sig))
    wavfile.write(str(sweep_cap), NOMINAL_FS, (np.clip(sw_cap_sig, -1.0, 1.0) * 32767.0).astype(np.int16))
    t03 = analyze_test03_frequency_response(sweep_cap, sweep_ref, mode="SIMULATED_LOG_SWEEP")
    t03["mode"] = "SIMULATED"

    t04 = {"experiment_id": "TEST_04_Q01_P01", "mode": "SIMULATED", "q01_dual_window": compute_dual_window_metrics(pcg_sig, NOMINAL_FS), "verdict": "SIMULATED_PASS"}
    t05_trials = [{"attempt": i + 1, "session_id": f"sim_{i+1}", "sha256": f"hash_{i+1}", "valid": True, "rms_20_500_hz": 0.11 + 0.002 * float(rng.standard_normal())} for i in range(10)]
    t05 = analyze_test05_repeatability(t05_trials, protocol="SIMULATED_STATIONARY")
    t05["mode"] = "SIMULATED"
    t06 = analyze_test06_usb_stress([{"sample_count": 480000, "crc_errors": 0, "in_stream_drops": 0}])
    t06["mode"] = "SIMULATED"
    t07 = generate_test07_artifact_variants(pcg_wav, session_dir / "test07_artifacts")
    t07["mode"] = "SIMULATED"

    summary = {
        "execution_mode": "SIMULATED",
        "hardware_state": "HARDWARE_NOT_CHECKED",
        "software_state": preflight["software_state"],
        "operator": operator,
        "git_head": _git_head(REPO_ROOT),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "experiments": {"TEST_01": t01, "TEST_02": t02, "TEST_03": t03, "TEST_04": t04, "TEST_05": t05, "TEST_06": t06, "TEST_07": t07},
    }
    (session_dir / "w11_master_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    summary["evidence_zip"] = _package_w11_zip(session_dir, operator)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="AuscultaForge W11 (Dec 2) Unified Lab Launcher")
    parser.add_argument("--preflight", action="store_true", help="Run offline software preflight only")
    parser.add_argument("--simulate", action="store_true", help="Run deterministic offline simulation")
    parser.add_argument("--live", action="store_true", help="Run guided LIVE physical laboratory session")
    parser.add_argument("--resume", type=str, default="", help="Resume an interrupted LIVE session dir")
    parser.add_argument("--port", type=str, default="", help="Explicit COM port override")
    parser.add_argument("--repackage", type=str, default="", help="Repackage an existing W11 session dir")
    parser.add_argument("--operator", type=str, default="Kaan_Ozan_Ege", help="Operator identifier")
    args = parser.parse_args()

    if args.preflight:
        res = check_offline_preflight(REPO_ROOT)
        print(json.dumps(res, indent=2))
        return 0 if res["software_state"] == "SOFTWARE_READY" else 1

    if args.simulate:
        res = run_simulated_dry_run(operator=args.operator)
        print(f"SIMULATED DRY RUN COMPLETE | ZIP: {res['evidence_zip']['zip_path']}")
        return 0

    if args.repackage:
        sdir = Path(args.repackage).resolve()
        if not sdir.is_dir():
            return 1
        print(json.dumps(_package_w11_zip(sdir, args.operator), indent=2))
        return 0

    if args.live or args.resume:
        sdir = Path(args.resume).resolve() if args.resume else None
        res = run_live_campaign(operator=args.operator, port=args.port, session_dir=sdir)
        print(json.dumps({"final_state": res["final_state"], "exit_code": res["exit_code"]}, indent=2))
        return int(res["exit_code"])

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
