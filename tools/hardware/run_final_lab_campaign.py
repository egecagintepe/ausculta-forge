#!/usr/bin/env python3
"""AuscultaForge — Unified Final Lab Campaign Orchestrator (WP7).

Orchestrates existing repository tools without duplicating DSP or capture code.
Supports ``--simulate``, ``--resume``, ``--step``, ``--port``, ``--skip-steps``,
atomic crash-safe state persistence, SHA-256 manifest, reopen checks, and ZIP backup.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import uuid
import wave
from typing import Any, Callable, Optional
import zipfile

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "software"), str(REPO_ROOT / "tools" / "hardware")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

REFERENCE_PCG_REL = Path("data/raw/week6_real_pcg_20261026/circor/40058_AV.wav")
STATE_FILENAME = "campaign_state.json"

STEP_DEFINITIONS: list[dict[str, str]] = [
    {"id": "step_01_pilot_polarity", "title": "1. Pilot P01 ve Polarite Kalibrasyonu"},
    {"id": "step_02_pos_a_p01", "title": "2. Pozisyon A: 3 sessiz + 3 P01 + 1 sessiz"},
    {"id": "step_03_pos_a_sweep", "title": "3. Pozisyon A: 3x 20-500 Hz Sweep"},
    {"id": "step_04_pos_a_repeat10", "title": "4. Pozisyon A: 10x Tekrarlanabilirlik"},
    {"id": "step_05_pos_b_p01", "title": "5. Pozisyon B: 3 sessiz + 3 P01 + 1 sessiz"},
    {"id": "step_06_contact_loss", "title": "6. Temas Kaybi: 3x Rehberli Kayit"},
    {"id": "step_07_mains_layouts", "title": "7. 50 Hz Duzenleri (R0-T0, R1-T0, R1-T1) 3x"},
    {"id": "step_08_ws_voltage_manual", "title": "8. Manuel WS Gerilim Girisi (min/max/prob/ekran)"},
    {"id": "step_09_e2e_latency", "title": "9. E2E Gecikme Olcumu (BTL Guvenlikli)"},
    {"id": "step_10_endurance_30min", "title": "10. Opsiyonel 30 dk Kesintisiz Dayaniklilik"},
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, path)


def _write_sim_wav(path: Path, duration_s: float = 2.0, sr: int = 48000, freq_hz: float = 65.0) -> Path:
    """Create a clearly tagged deterministic synthetic WAV for --simulate runs only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(duration_s * sr))
    t = np.arange(n, dtype=np.float64) / sr
    sig = 0.15 * np.sin(2.0 * np.pi * freq_hz * t)
    pcm16 = np.clip(sig * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())
    return path


def _silent_warmup_audio(duration_s: float = 0.4, sr: int = 48000, simulate: bool = False) -> dict[str, Any]:
    """Play brief silence before the first acoustic stimulus to avoid winsound cold-start lag."""
    if simulate:
        return {"status": "SIMULATED_WARMUP", "duration_s": duration_s}
    try:
        import winsound
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tmp_wav = Path(tf.name)
        try:
            with wave.open(str(tmp_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(np.zeros(int(round(duration_s * sr)), dtype="<i2").tobytes())
            winsound.PlaySound(str(tmp_wav), winsound.SND_FILENAME)
            return {"status": "COMPLETED", "duration_s": duration_s}
        finally:
            tmp_wav.unlink(missing_ok=True)
    except Exception as exc:
        return {"status": "FAILED", "error": str(exc)}


def run_preflight(
    *,
    port: Optional[str],
    simulate: bool,
    output_dir: Path,
    min_free_gb: float = 2.0,
) -> dict[str, Any]:
    """Run lab preflight checks without flashing firmware or modifying raw evidence."""
    output_dir.mkdir(parents=True, exist_ok=True)
    ref_wav = REPO_ROOT / REFERENCE_PCG_REL
    free_gb = shutil.disk_usage(output_dir).free / (1024 ** 3)
    checks: dict[str, Any] = {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "free_disk_gb": round(free_gb, 2),
        "disk_ok": free_gb >= min_free_gb,
        "reference_wav_path": str(ref_wav),
        "reference_wav_exists": ref_wav.is_file(),
        "reference_wav_sha256": sha256_file(ref_wav) if ref_wav.is_file() else None,
        "simulate": simulate,
        "port": port or ("SIMULATED" if simulate else None),
        "firmware_hello": None,
        "audio_output_check": "SIMULATED" if simulate else "PENDING_OPERATOR_CONFIRMATION",
        "smoke_capture_3s": None,
    }

    if simulate:
        smoke_wav = _write_sim_wav(output_dir / "preflight" / "smoke_3s_SIMULATED.wav", duration_s=3.0)
        checks["firmware_hello"] = {"status": "SIMULATED", "firmware_version": "SIMULATED"}
        checks["smoke_capture_3s"] = {"status": "SIMULATED_PASS", "wav_path": str(smoke_wav), "is_simulated": True}
        checks["passed"] = bool(checks["disk_ok"] and checks["reference_wav_exists"])
        return checks

    from run_phantom_pcg_experiment import discover_usb_cdc_ports
    from pcg_app.canonical.engine import CanonicalSessionEngine

    ports = discover_usb_cdc_ports()
    checks["discovered_ports"] = ports
    if not port:
        checks["passed"] = False
        checks["error"] = "Canli modda --port COMxx gerekli."
        return checks

    engine = CanonicalSessionEngine()
    try:
        caps = engine.connect(port, timeout_s=4.0).result(timeout=6.0)
        fw_ver = f"{caps.firmware_version_major}.{caps.firmware_version_minor}.{caps.firmware_version_patch}"
        checks["firmware_hello"] = {
            "status": "OK",
            "firmware_version": fw_ver,
            "sample_rate_hz": caps.hardware_sample_rate_hz,
            "max_frame_samples": caps.max_frame_samples,
        }
    except Exception as exc:
        checks["firmware_hello"] = {"status": "FAILED", "error": str(exc)}
        checks["passed"] = False
        return checks
    finally:
        try:
            engine.disconnect().result(timeout=4.0)
        except Exception:
            pass

    from pcg_app.wednesday_orchestrator import record_g2_session

    try:
        smoke = record_g2_session(
            root=REPO_ROOT,
            port=port,
            role="preflight_smoke_3s",
            target_samples=144000,
            capture_timeout_s=12.0,
            sessions_dir=output_dir / "preflight",
        )
        checks["smoke_capture_3s"] = {
            "status": "PASS",
            "session_id": smoke["session_id"],
            "raw_wav_path": smoke["raw_wav_path"],
            "crc_failures": int(smoke.get("crc_failures", 0)),
        }
    except Exception as exc:
        checks["smoke_capture_3s"] = {"status": "FAILED", "error": str(exc)}
        checks["passed"] = False
        return checks

    checks["passed"] = bool(checks["disk_ok"] and checks["reference_wav_exists"])
    return checks


def _build_initial_state(
    *,
    output_dir: Path,
    operator: str,
    port: Optional[str],
    simulate: bool,
) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "campaign_id": f"final_lab_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "operator": operator,
        "port": port or ("SIMULATED" if simulate else None),
        "is_simulated": simulate,
        "watermark": "SIMULATED" if simulate else "",
        "output_dir": str(output_dir),
        "preflight": None,
        "audio_warmup": None,
        "steps": {
            s["id"]: {
                "id": s["id"],
                "title": s["title"],
                "status": "PENDING",
                "skip_reason": None,
                "attempts": [],
            }
            for s in STEP_DEFINITIONS
        },
        "artifacts": {},
        "status": "INITIALIZED",
    }


def _execute_step(
    step_id: str,
    *,
    output_dir: Path,
    port: Optional[str],
    operator: str,
    simulate: bool,
    input_fn: Callable[[str], str],
    non_interactive: bool,
) -> dict[str, Any]:
    attempt_id = f"{step_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    step_dir = output_dir / step_id / attempt_id
    step_dir.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = {
        "attempt_id": attempt_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "is_simulated": simulate,
        "watermark": "SIMULATED" if simulate else "",
        "dir": str(step_dir),
        "files": [],
    }

    if simulate:
        if step_id == "step_01_pilot_polarity":
            wav = _write_sim_wav(step_dir / "pilot_SIMULATED.wav", duration_s=2.0, freq_hz=70.0)
            pilot_json = step_dir / "polarity_pilot.json"
            atomic_write_json(pilot_json, {
                "status": "CALIBRATED",
                "polarity": 1,
                "is_simulated": True,
                "watermark": "SIMULATED",
                "captured_wav": str(wav),
            })
            record["files"] = [str(wav), str(pilot_json)]
            record["status"] = "COMPLETED_SIMULATED"
        elif step_id in ("step_02_pos_a_p01", "step_05_pos_b_p01"):
            files = []
            for label in ("quiet_1", "quiet_2", "quiet_3", "p01_1", "p01_2", "p01_3", "quiet_post"):
                files.append(str(_write_sim_wav(step_dir / f"{label}_SIMULATED.wav", duration_s=1.0)))
            record["files"] = files
            record["status"] = "COMPLETED_SIMULATED"
        elif step_id == "step_03_pos_a_sweep":
            record["files"] = [
                str(_write_sim_wav(step_dir / f"sweep_{i}_SIMULATED.wav", duration_s=1.0)) for i in range(1, 4)
            ]
            record["status"] = "COMPLETED_SIMULATED"
        elif step_id == "step_04_pos_a_repeat10":
            record["files"] = [
                str(_write_sim_wav(step_dir / f"repeat_{i:02d}_SIMULATED.wav", duration_s=0.5)) for i in range(1, 11)
            ]
            record["status"] = "COMPLETED_SIMULATED"
        elif step_id == "step_06_contact_loss":
            record["files"] = [
                str(_write_sim_wav(step_dir / f"contact_loss_{i}_SIMULATED.wav", duration_s=1.0)) for i in range(1, 4)
            ]
            record["status"] = "COMPLETED_SIMULATED"
        elif step_id == "step_07_mains_layouts":
            files = []
            for layout in ("R0-T0", "R1-T0", "R1-T1"):
                for i in range(1, 4):
                    files.append(str(_write_sim_wav(step_dir / f"{layout}_{i}_SIMULATED.wav", duration_s=1.0, freq_hz=50.0)))
            record["files"] = files
            record["status"] = "COMPLETED_SIMULATED"
        elif step_id == "step_08_ws_voltage_manual":
            manual = {
                "is_simulated": True,
                "watermark": "SIMULATED",
                "ws_v_min": None,
                "ws_v_max": None,
                "probe_model": "SIMULATED",
                "ground_reference": "SIMULATED",
                "screenshot_path": None,
                "status": "SIMULATED_PLACEHOLDER",
            }
            out_json = step_dir / "ws_voltage_manual.json"
            atomic_write_json(out_json, manual)
            record["files"] = [str(out_json)]
            record["status"] = "COMPLETED_SIMULATED"
        elif step_id == "step_09_e2e_latency":
            out_json = step_dir / "e2e_latency_report.json"
            atomic_write_json(out_json, {
                "is_simulated": True,
                "watermark": "SIMULATED",
                "e2e_latency_status": "NOT_MEASURED",
                "host_observed_lag_ms": None,
            })
            record["files"] = [str(out_json)]
            record["status"] = "COMPLETED_SIMULATED"
        elif step_id == "step_10_endurance_30min":
            out_json = step_dir / "endurance_skipped_sim.json"
            atomic_write_json(out_json, {
                "is_simulated": True,
                "watermark": "SIMULATED",
                "status": "SIMULATED_SKIPPED_FULL_30MIN",
            })
            record["files"] = [str(out_json)]
            record["status"] = "COMPLETED_SIMULATED"
        else:
            raise ValueError(f"Unknown step_id: {step_id}")
        return record

    # Live hardware orchestration delegates directly to existing tools
    if step_id == "step_08_ws_voltage_manual":
        print("\n[WS GERILIM] Osiloskop WS voltaj degerlerini manuel girin (bos birakilabilir):")
        manual = {
            "is_simulated": False,
            "ws_v_min": None if non_interactive else input_fn("  WS Vmin (V): ").strip() or None,
            "ws_v_max": None if non_interactive else input_fn("  WS Vmax (V): ").strip() or None,
            "probe_model": None if non_interactive else input_fn("  Prob modeli (1x/10x): ").strip() or None,
            "ground_reference": None if non_interactive else input_fn("  Toprak referansi: ").strip() or None,
            "screenshot_path": None if non_interactive else input_fn("  Ekran goruntusu yolu: ").strip() or None,
        }
        out_json = step_dir / "ws_voltage_manual.json"
        atomic_write_json(out_json, manual)
        record["files"] = [str(out_json)]
        record["status"] = "COMPLETED"
        return record

    if step_id in ("step_01_pilot_polarity", "step_02_pos_a_p01", "step_05_pos_b_p01"):
        from run_phantom_pcg_experiment import execute_phantom_pcg_experiment, run_quiet_baseline_session

        ref_wav = REPO_ROOT / REFERENCE_PCG_REL
        if step_id == "step_01_pilot_polarity":
            rep = execute_phantom_pcg_experiment(
                reference_wav_path=ref_wav,
                output_dir=step_dir,
                port=port,
                play_audio=True,
                audio_routing_verified=True,
                operator=operator,
                notes="WP7 pilot polarity capture",
            )
            record["files"] = [str(step_dir / rep["trial_id"] / "phantom_pcg_experiment_report.json")]
            record["status"] = "COMPLETED"
            return record

        quiet_reps = []
        for idx in range(1, 4):
            quiet_reps.append(run_quiet_baseline_session(port=str(port), output_dir=step_dir / "quiet_pre", operator=operator, notes=f"{step_id}_quiet_{idx}"))
        q_json = quiet_reps[0].get("session_json_path")
        p01_reps = []
        for idx in range(1, 4):
            p01_reps.append(execute_phantom_pcg_experiment(
                reference_wav_path=ref_wav,
                output_dir=step_dir / "p01",
                port=port,
                quiet_session_path=Path(q_json) if q_json else None,
                play_audio=True,
                audio_routing_verified=True,
                operator=operator,
                notes=f"{step_id}_p01_{idx}",
            ))
        quiet_post = run_quiet_baseline_session(port=str(port), output_dir=step_dir / "quiet_post", operator=operator, notes=f"{step_id}_quiet_post")
        summary_path = step_dir / "step_summary.json"
        atomic_write_json(summary_path, {"quiet_pre": quiet_reps, "p01": p01_reps, "quiet_post": quiet_post})
        record["files"] = [str(summary_path)]
        record["status"] = "COMPLETED"
        return record

    if step_id == "step_06_contact_loss":
        from run_contact_loss_guided import run_contact_loss_trials

        res = run_contact_loss_trials(port=str(port), operator=operator, out_dir=step_dir, trials=3)
        out_json = step_dir / "contact_loss_3x_report.json"
        atomic_write_json(out_json, res)
        record["files"] = [str(out_json)]
        record["status"] = "COMPLETED"
        return record

    if step_id == "step_07_mains_layouts":
        from pcg_app.wednesday_orchestrator import record_g2_session

        recorded = []
        for layout in ("R0-T0", "R1-T0", "R1-T1"):
            if not non_interactive:
                ans = input_fn(f"\n  [{layout}] Kablo duzenini hazirlayin (atlamak icin 'a', devam icin ENTER): ").strip().lower()
                if ans == "a":
                    recorded.append({"layout": layout, "status": "NOT_EXECUTED"})
                    continue
            for idx in range(1, 4):
                r = record_g2_session(
                    root=REPO_ROOT,
                    port=str(port),
                    role=f"mains_{layout}_{idx}",
                    target_samples=480000,
                    capture_timeout_s=25.0,
                    sessions_dir=step_dir / layout,
                )
                recorded.append({"layout": layout, "trial": idx, "status": "COMPLETED", "raw_wav_path": r["raw_wav_path"]})
        out_json = step_dir / "mains_layouts_capture.json"
        atomic_write_json(out_json, {"layouts": recorded})
        record["files"] = [str(out_json)]
        record["status"] = "COMPLETED"
        return record

    if step_id in ("step_03_pos_a_sweep", "step_04_pos_a_repeat10"):
        from run_phantom_pcg_experiment import execute_phantom_pcg_experiment
        from run_dec02_final_campaign import run_single_sweep

        ref_wav = REPO_ROOT / REFERENCE_PCG_REL
        if step_id == "step_03_pos_a_sweep":
            sweeps = [run_single_sweep(port=str(port), output_dir=step_dir, idx=i) for i in range(1, 4)]
            out_json = step_dir / "sweeps_3x.json"
            atomic_write_json(out_json, {"sweeps": sweeps})
            record["files"] = [str(out_json)]
            record["status"] = "COMPLETED"
            return record
        reps = [
            execute_phantom_pcg_experiment(
                reference_wav_path=ref_wav,
                output_dir=step_dir,
                port=port,
                play_audio=True,
                audio_routing_verified=True,
                operator=operator,
                notes=f"pos_a_repeat_{i:02d}",
            )
            for i in range(1, 11)
        ]
        out_json = step_dir / "repeat10_summary.json"
        atomic_write_json(out_json, {"count": len(reps), "trial_ids": [r["trial_id"] for r in reps]})
        record["files"] = [str(out_json)]
        record["status"] = "COMPLETED"
        return record

    if step_id == "step_09_e2e_latency":
        from measure_e2e_latency import run_latency_experiment

        res = run_latency_experiment(port=str(port), out_dir=step_dir, simulate=False, repeats=10)
        out_json = step_dir / "e2e_latency_report.json"
        atomic_write_json(out_json, res)
        record["files"] = [str(out_json)]
        record["status"] = "COMPLETED"
        return record

    if step_id == "step_10_endurance_30min":
        from run_endurance_session import run_endurance_session

        res = run_endurance_session(output_dir=step_dir, target_seconds=1800.0, port=str(port), operator=operator)
        record["files"] = [str(step_dir / "endurance_manifest.json")]
        record["status"] = res.get("status", "COMPLETED")
        return record

    raise ValueError(f"Unsupported step_id: {step_id}")


def finalize_campaign_bundle(output_dir: Path, state: dict[str, Any]) -> dict[str, Any]:
    """Generate SHA-256 manifest, reopen 1 WAV + 1 JSON report, and create backup ZIP."""
    manifest_entries: list[dict[str, Any]] = []
    first_wav: Optional[Path] = None
    first_json: Optional[Path] = None

    for p in sorted(output_dir.rglob("*")):
        if not p.is_file() or p.name in ("sha256_manifest.json", "campaign_backup.zip"):
            continue
        if p.suffix.lower() == ".tmp":
            continue
        rel = str(p.relative_to(output_dir))
        manifest_entries.append({"relpath": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p)})
        if first_wav is None and p.suffix.lower() == ".wav":
            first_wav = p
        if first_json is None and p.suffix.lower() == ".json" and p.name != STATE_FILENAME:
            first_json = p

    reopen_checks: dict[str, Any] = {"wav_ok": False, "json_ok": False, "wav_path": None, "json_path": None}
    if first_wav is not None:
        with wave.open(str(first_wav), "rb") as wf:
            reopen_checks["wav_ok"] = wf.getnframes() > 0
            reopen_checks["wav_frames"] = wf.getnframes()
            reopen_checks["wav_path"] = str(first_wav.relative_to(output_dir))
    if first_json is not None:
        loaded = json.loads(first_json.read_text(encoding="utf-8"))
        reopen_checks["json_ok"] = isinstance(loaded, dict)
        reopen_checks["json_path"] = str(first_json.relative_to(output_dir))

    manifest_path = output_dir / "sha256_manifest.json"
    atomic_write_json(manifest_path, {
        "campaign_id": state["campaign_id"],
        "is_simulated": state["is_simulated"],
        "watermark": state["watermark"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "file_count": len(manifest_entries),
        "reopen_checks": reopen_checks,
        "files": manifest_entries,
    })

    zip_path = output_dir / "campaign_backup.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(output_dir.rglob("*")):
            if not p.is_file() or p == zip_path or p.suffix.lower() == ".tmp":
                continue
            zf.write(p, arcname=str(p.relative_to(output_dir)))

    return {
        "sha256_manifest_path": str(manifest_path),
        "backup_zip_path": str(zip_path),
        "file_count": len(manifest_entries),
        "reopen_checks": reopen_checks,
    }


def run_campaign(
    *,
    output_dir: Path,
    port: Optional[str] = None,
    operator: str = "Kaan_Ozan_Ege",
    simulate: bool = False,
    resume: bool = False,
    only_step: Optional[str] = None,
    skip_steps: Optional[set[str]] = None,
    non_interactive: bool = False,
    input_fn: Callable[[str], str] = input,
    step_executor: Optional[Callable[..., dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Run or resume the 10-step final lab campaign."""
    output_dir = Path(output_dir).resolve()
    state_path = output_dir / STATE_FILENAME
    skip_steps = skip_steps or set()
    executor = step_executor or _execute_step

    if resume and state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        print(f"[RESUME] Kampanya devam ediyor: {state['campaign_id']}", flush=True)
    else:
        state = _build_initial_state(output_dir=output_dir, operator=operator, port=port, simulate=simulate)
        state["preflight"] = run_preflight(port=port, simulate=simulate, output_dir=output_dir)
        atomic_write_json(state_path, state)
        if not state["preflight"].get("passed"):
            state["status"] = "PREFLIGHT_FAILED"
            atomic_write_json(state_path, state)
            return state

    if state.get("audio_warmup") is None:
        state["audio_warmup"] = _silent_warmup_audio(simulate=simulate)
        atomic_write_json(state_path, state)

    target_ids = [only_step] if only_step else [s["id"] for s in STEP_DEFINITIONS]
    for step_id in target_ids:
        if step_id not in state["steps"]:
            raise ValueError(f"Unknown step: {step_id}")
        s_entry = state["steps"][step_id]
        if resume and s_entry["status"] in ("COMPLETED", "COMPLETED_SIMULATED", "NOT_EXECUTED"):
            continue

        if step_id in skip_steps:
            s_entry["status"] = "NOT_EXECUTED"
            s_entry["skip_reason"] = "Skipped via --skip-steps"
            state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
            atomic_write_json(state_path, state)
            continue

        if not simulate and not non_interactive:
            print(f"\n=== {s_entry['title']} ===", flush=True)
            ans = input_fn("Baslatmak icin ENTER, atlamak icin 'a' yazin: ").strip().lower()
            if ans == "a":
                reason = input_fn("Atlama nedeni: ").strip() or "Operator tarafindan atlandi"
                s_entry["status"] = "NOT_EXECUTED"
                s_entry["skip_reason"] = reason
                state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
                atomic_write_json(state_path, state)
                continue

        try:
            att = executor(
                step_id,
                output_dir=output_dir,
                port=port,
                operator=operator,
                simulate=simulate,
                input_fn=input_fn,
                non_interactive=non_interactive,
            )
            s_entry["attempts"].append(att)
            s_entry["status"] = att.get("status", "COMPLETED")
        except KeyboardInterrupt:
            s_entry["status"] = "INTERRUPTED"
            state["status"] = "INTERRUPTED"
            state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
            atomic_write_json(state_path, state)
            raise
        except Exception as exc:
            s_entry["attempts"].append({
                "attempt_id": f"{step_id}_FAILED_{uuid.uuid4().hex[:6]}",
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "status": "FAILED",
                "error": str(exc),
            })
            s_entry["status"] = "FAILED"
        state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        atomic_write_json(state_path, state)

    state["artifacts"] = finalize_campaign_bundle(output_dir, state)
    state["status"] = "COMPLETED_SIMULATED" if simulate else "COMPLETED"
    state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    atomic_write_json(state_path, state)
    return state


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="AuscultaForge Unified Final Lab Campaign Runner (WP7).")
    parser.add_argument("--simulate", action="store_true", help="Run deterministic simulated campaign (watermarked SIMULATED).")
    parser.add_argument("--resume", action="store_true", help="Resume an interrupted campaign from campaign_state.json.")
    parser.add_argument("--step", default=None, help="Run a single step ID (e.g. step_02_pos_a_p01).")
    parser.add_argument("--port", default=None, help="ESP32-S3 USB CDC COM port (required for live hardware).")
    parser.add_argument("--operator", default="Kaan_Ozan_Ege", help="Operator names.")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "experiments/final_lab_campaign")
    parser.add_argument("--skip-steps", default="", help="Comma-separated step IDs to skip (recorded NOT_EXECUTED).")
    parser.add_argument("--non-interactive", action="store_true", help="Skip interactive confirmation prompts.")
    args = parser.parse_args(argv)

    skip = {s.strip() for s in args.skip_steps.split(",") if s.strip()}
    try:
        state = run_campaign(
            output_dir=args.output_dir,
            port=args.port,
            operator=args.operator,
            simulate=args.simulate,
            resume=args.resume,
            only_step=args.step,
            skip_steps=skip,
            non_interactive=args.non_interactive,
        )
        print(json.dumps({
            "campaign_id": state["campaign_id"],
            "status": state["status"],
            "is_simulated": state["is_simulated"],
            "artifacts": state.get("artifacts", {}),
        }, indent=2, ensure_ascii=False))
        return 0 if state["status"] in ("COMPLETED", "COMPLETED_SIMULATED") else 1
    except KeyboardInterrupt:
        print("\n[INTERRUPTED] State saved. Resume with --resume.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
