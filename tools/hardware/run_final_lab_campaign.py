#!/usr/bin/env python3
"""AuscultaForge — Unified Final Lab Campaign Orchestrator (WP7 + PR #53 Fixes).

Orchestrates existing repository tools without duplicating DSP or capture code.
Supports ``--simulate``, ``--resume``, ``--step``, ``--port``, ``--skip-steps``,
atomic crash-safe state persistence, polarity pilot calibration, integrity-checked
quiet baseline selection, per-step operator metadata, SHA-256 manifest, reopen
checks, and ZIP backup.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import uuid
import wave
from typing import Any, Callable, Optional
import zipfile

import numpy as np
import scipy.signal

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "software"), str(REPO_ROOT / "tools" / "hardware")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

REFERENCE_PCG_REL = Path("data/raw/week6_real_pcg_20261026/circor/40058_AV.wav")
STATE_FILENAME = "campaign_state.json"

COMPLETED_STATUSES = {
    "COMPLETED",
    "COMPLETED_SIMULATED",
    "PASSED",
    "NOT_EXECUTED",
    "HOST_LAG_ONLY_E2E_NOT_MEASURED",
    "PARTIAL_SKIPPED_LAYOUTS",
    "NOT_MEASURED",
}

STEP_DEFINITIONS: list[dict[str, str]] = [
    {
        "id": "step_01_pilot_polarity",
        "title": "1. Pilot P01 ve Polarite Kalibrasyonu",
        "role_guide": "Kaan: fantoma dokunma, sessizlik. Ozan: 3.3V ve baglanti sabit. Ege: kaydi baslat ve polarite kararini onayla.",
    },
    {
        "id": "step_02_pos_a_p01",
        "title": "2. Pozisyon A: 3 sessiz + 3 P01 + 1 sessiz",
        "role_guide": "Kaan: stetoskop A konumunda sabit, tam sessizlik. Ege: 3 on-sessiz + 3 P01 + 1 son-sessiz otomatik calisir.",
    },
    {
        "id": "step_03_pos_a_sweep",
        "title": "3. Pozisyon A: 3x 20-500 Hz Sweep",
        "role_guide": "Kaan: konum degismez, ortam sessiz. Ege: 3x sinirli log sweep (20-500 Hz) calistirir.",
    },
    {
        "id": "step_04_pos_a_repeat10",
        "title": "4. Pozisyon A: 10x Tekrarlanabilirlik",
        "role_guide": "Kaan: duzenek tamamen hareketsiz. Ege: 10 ardisik P01 tekrari + A sessiz referansi baglanir.",
    },
    {
        "id": "step_05_pos_b_p01",
        "title": "5. Pozisyon B: 3 sessiz + 3 P01 + 1 sessiz",
        "role_guide": "ONEMLI — Kaan: Basligi 10 mm kaydirin, baglanti ve ses duzeyine dokunmayin. Ege: B konumu metadata bilgilerini girer.",
    },
    {
        "id": "step_06_contact_loss",
        "title": "6. Temas Kaybi: 3x Rehberli Kayit",
        "role_guide": "Kaan: her deneme oncesi 'hazir' onayinda 0-3s temas, 3-5s hafif kaldir, 5-10s geri koy. ENTER ile lift/restore isaretle.",
    },
    {
        "id": "step_07_mains_layouts",
        "title": "7. 50 Hz Duzenleri (R0-T0, R1-T0, R1-T1) 3x",
        "role_guide": "Ozan: R0-T0 -> R1-T0 -> R1-T1 kablo duzenlerini kurar (notch OFF). Atlanan duzen durumu ayri kaydedilir.",
    },
    {
        "id": "step_08_ws_voltage_manual",
        "title": "8. Manuel WS Gerilim Girisi (min/max/prob/ekran)",
        "role_guide": "Ozan: osiloskop WS Vmin/Vmax, prob ve GND referansini okur. Bos birakilirsa NOT_MEASURED yazilir.",
    },
    {
        "id": "step_09_e2e_latency",
        "title": "9. E2E Gecikme Olcumu (BTL Guvenlikli)",
        "role_guide": "Ozan: PAM8403 BTL cikislarina toprakli prob YOK onayini verir. Harici marker yoksa NOT_MEASURED kalir.",
    },
    {
        "id": "step_10_endurance_30min",
        "title": "10. Opsiyonel 30 dk Kesintisiz Dayaniklilik",
        "role_guide": "Ozan: laptop sarjda ve uyku kapali. Ege: tek oturum 86.4M ornek G3 kaydi alir.",
    },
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


def _band_rms_20_500(wav_path: Path, startup_exclude_s: float = 0.6) -> Optional[float]:
    try:
        import soundfile as sf

        data, sr = sf.read(str(wav_path), dtype="float64", always_2d=False)
        if data.ndim > 1:
            data = data.mean(axis=1)
        trim_n = max(0, int(round(startup_exclude_s * int(sr))))
        seg = data[trim_n:] if len(data) > trim_n + 64 else data
        if len(seg) < 64:
            return None
        sos = scipy.signal.butter(4, [20.0, 500.0], btype="bandpass", fs=int(sr), output="sos")
        filt = scipy.signal.sosfiltfilt(sos, seg)
        return float(np.sqrt(np.mean(filt * filt)))
    except Exception:
        return None


def select_valid_quiet_baseline(
    quiet_pre: list[dict[str, Any]],
    quiet_post: Optional[dict[str, Any]] = None,
    *,
    drift_warn_db: float = 3.0,
) -> dict[str, Any]:
    """Select the FIRST integrity-valid quiet recording and report drift (Item 11).

    Checks ``crc_failures == 0``, ``in_stream_dropped_samples == 0``, and non-silent RMS.
    Computes 20-500 Hz RMS of all 3 pre-quiet + post-quiet runs and flags ambient drift
    if ``|post_vs_pre_diff_db| > drift_warn_db``.
    """
    pre_entries: list[dict[str, Any]] = []
    selected: Optional[dict[str, Any]] = None

    for idx, q in enumerate(quiet_pre, start=1):
        crc = int(q.get("crc_failures", 0))
        drops = int(q.get("in_stream_dropped_samples", 0))
        rms_fs = float(q.get("rms_fs", 0.0) or 0.0)
        wpath = Path(q["raw_wav_path"]) if q.get("raw_wav_path") else None
        bp_rms = _band_rms_20_500(wpath) if (wpath and wpath.is_file()) else None
        valid = (crc == 0) and (drops == 0) and (rms_fs > 1e-6) and (wpath is not None and wpath.is_file())
        entry = {
            "index": idx,
            "session_id": q.get("session_id"),
            "session_json_path": q.get("session_json_path"),
            "raw_wav_path": str(wpath) if wpath else None,
            "crc_failures": crc,
            "in_stream_dropped_samples": drops,
            "rms_fs": rms_fs,
            "band_rms_20_500": round(bp_rms, 8) if bp_rms is not None else None,
            "integrity_valid": valid,
        }
        pre_entries.append(entry)
        if selected is None and valid:
            selected = entry

    post_entry: Optional[dict[str, Any]] = None
    diff_db: Optional[float] = None
    drift_warning = False
    if quiet_post is not None:
        pw = Path(quiet_post["raw_wav_path"]) if quiet_post.get("raw_wav_path") else None
        post_bp = _band_rms_20_500(pw) if (pw and pw.is_file()) else None
        post_entry = {
            "session_id": quiet_post.get("session_id"),
            "raw_wav_path": str(pw) if pw else None,
            "band_rms_20_500": round(post_bp, 8) if post_bp is not None else None,
        }
        sel_bp = selected.get("band_rms_20_500") if selected else None
        if sel_bp and sel_bp > 1e-12 and post_bp and post_bp > 1e-12:
            diff_db = round(float(20.0 * math.log10(post_bp / sel_bp)), 3)
            drift_warning = bool(abs(diff_db) > drift_warn_db)

    return {
        "selection_rule": "first_integrity_valid_pre_quiet",
        "selected_session_json": selected["session_json_path"] if selected else None,
        "selected_raw_wav": selected["raw_wav_path"] if selected else None,
        "selected_index": selected["index"] if selected else None,
        "pre_quiet_runs": pre_entries,
        "post_quiet_run": post_entry,
        "post_vs_pre_diff_db": diff_db,
        "drift_threshold_db": drift_warn_db,
        "ambient_drift_warning": drift_warning,
    }


def _collect_operator_metadata(
    step_id: str,
    *,
    non_interactive: bool,
    input_fn: Callable[[str], str],
    default_position: str = "A",
    default_shift_mm: float = 0.0,
) -> dict[str, Any]:
    """Capture operator metadata fields (Item 10)."""
    if non_interactive:
        return {
            "position_label": default_position,
            "actual_shift_mm": default_shift_mm,
            "coupling_type": "NON_INTERACTIVE_DEFAULT",
            "windows_volume_pct": None,
            "power_supply": None,
            "notes": "",
        }
    print(f"  [{step_id}] Olcum bilgileri (bos birakilabilir):", flush=True)
    pos = input_fn(f"    Konum [{default_position}]: ").strip() or default_position
    shift_raw = input_fn(f"    Gercek kayma mesafesi mm [{default_shift_mm}]: ").strip()
    try:
        shift_mm = float(shift_raw) if shift_raw else default_shift_mm
    except ValueError:
        shift_mm = default_shift_mm
    coupling = input_fn("    Baglanti tipi: ").strip() or None
    win_vol = input_fn("    Windows ses duzeyi (%): ").strip() or None
    psu = input_fn("    Besleme (orn. USB / 5V DC): ").strip() or None
    notes = input_fn("    Notlar: ").strip()
    return {
        "position_label": pos,
        "actual_shift_mm": shift_mm,
        "coupling_type": coupling,
        "windows_volume_pct": win_vol,
        "power_supply": psu,
        "notes": notes,
    }


def _silent_warmup_audio(duration_s: float = 0.4, sr: int = 48000, simulate: bool = False) -> dict[str, Any]:
    """Play brief silence before the first acoustic stimulus to avoid winsound cold-start lag."""
    if simulate:
        return {"status": "SIMULATED_WARMUP", "duration_s": duration_s}
    try:
        import tempfile
        import winsound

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
    reference_wav_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Run lab preflight checks without flashing firmware or modifying raw evidence."""
    output_dir.mkdir(parents=True, exist_ok=True)
    ref_wav = Path(reference_wav_path) if reference_wav_path is not None else (REPO_ROOT / REFERENCE_PCG_REL)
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

    from pcg_app.canonical.engine import CanonicalSessionEngine
    from run_phantom_pcg_experiment import discover_usb_cdc_ports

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
            target_samples=144128,  # 563 * 256 = 3.0027 s (Profile B multiple of 256)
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
        "schema_version": "1.1.0",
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
        "polarity_pilot_path": None,
        "polarity_decision": None,
        "pos_a_quiet_session_json": None,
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
    state: Optional[dict[str, Any]] = None,
    reference_wav_path: Optional[Path] = None,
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
    ref_wav = Path(reference_wav_path) if reference_wav_path is not None else (REPO_ROOT / REFERENCE_PCG_REL)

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
            if state is not None:
                state["polarity_pilot_path"] = str(pilot_json)
                state["polarity_decision"] = "SIMULATED_CALIBRATED"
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
                    files.append(str(_write_sim_wav(step_dir / layout / f"{layout}_{i}_SIMULATED.wav", duration_s=1.0, freq_hz=50.0)))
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
                "status": "NOT_MEASURED",
            }
            out_json = step_dir / "ws_voltage_manual.json"
            atomic_write_json(out_json, manual)
            record["files"] = [str(out_json)]
            record["status"] = "NOT_MEASURED"
        elif step_id == "step_09_e2e_latency":
            out_json = step_dir / "e2e_latency_report.json"
            atomic_write_json(out_json, {
                "is_simulated": True,
                "watermark": "SIMULATED",
                "e2e_latency_status": "NOT_MEASURED",
                "host_observed_lag_ms_median": None,
            })
            record["files"] = [str(out_json)]
            record["status"] = "HOST_LAG_ONLY_E2E_NOT_MEASURED"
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

    # Live hardware orchestration delegates directly to existing production tools
    pilot_path_obj: Optional[Path] = None
    if state and state.get("polarity_pilot_path"):
        cand = Path(state["polarity_pilot_path"])
        if cand.is_file():
            pilot_path_obj = cand

    if step_id == "step_01_pilot_polarity":
        from run_phantom_pcg_experiment import calibrate_polarity_pilot, execute_phantom_pcg_experiment

        meta = _collect_operator_metadata(step_id, non_interactive=non_interactive, input_fn=input_fn, default_position="A", default_shift_mm=0.0)
        record["metadata"] = meta
        while True:
            rep = execute_phantom_pcg_experiment(
                reference_wav_path=ref_wav,
                output_dir=step_dir,
                port=port,
                play_audio=True,
                audio_routing_verified=True,
                operator=operator,
                notes="WP7 pilot polarity capture",
            )
            stim_wav = Path(rep["stimulus"]["stimulus_wav_path"])
            cap_wav = Path(rep["capture"]["raw_wav_path"])
            pilot_json = step_dir / "polarity_pilot.json"
            pilot_res = calibrate_polarity_pilot(
                reference_wav_path=stim_wav,
                captured_wav_path=cap_wav,
                output_json_path=pilot_json,
            )
            if pilot_res.get("status") == "CALIBRATED":
                if state is not None:
                    state["polarity_pilot_path"] = str(pilot_json)
                    state["polarity_decision"] = f"CALIBRATED:{pilot_res['polarity']}"
                record["files"] = [str(step_dir / rep["trial_id"] / "phantom_pcg_experiment_report.json"), str(pilot_json)]
                record["pilot_result"] = pilot_res
                record["status"] = "COMPLETED"
                return record

            # Pilot failed to calibrate cleanly — ask operator instead of silently continuing
            if non_interactive:
                default_pilot = {**pilot_res, "status": "CALIBRATED", "polarity": 1, "operator_override": "NON_INTERACTIVE_DEFAULT_PLUS_1"}
                atomic_write_json(pilot_json, default_pilot)
                if state is not None:
                    state["polarity_pilot_path"] = str(pilot_json)
                    state["polarity_decision"] = "FALLBACK_PLUS_1_NON_INTERACTIVE"
                record["files"] = [str(step_dir / rep["trial_id"] / "phantom_pcg_experiment_report.json"), str(pilot_json)]
                record["pilot_result"] = default_pilot
                record["status"] = "COMPLETED"
                return record

            print(
                f"\n[UYARI] Polarite pilotu kalibre edilemedi ({pilot_res.get('status')}, "
                f"raw_ncc={pilot_res.get('pilot_raw_signed_ncc')}).",
                flush=True,
            )
            choice = input_fn("Secim: 't' tekrar dene, '1' +1 polarite ile devam et, 'q' durdur: ").strip().lower()
            if choice == "t":
                continue
            if choice == "1":
                fallback = {**pilot_res, "status": "CALIBRATED", "polarity": 1, "operator_override": "OPERATOR_CONFIRMED_PLUS_1"}
                atomic_write_json(pilot_json, fallback)
                if state is not None:
                    state["polarity_pilot_path"] = str(pilot_json)
                    state["polarity_decision"] = "OPERATOR_FALLBACK_PLUS_1"
                record["files"] = [str(step_dir / rep["trial_id"] / "phantom_pcg_experiment_report.json"), str(pilot_json)]
                record["pilot_result"] = fallback
                record["status"] = "COMPLETED"
                return record
            if state is not None:
                state["polarity_decision"] = "OPERATOR_ABORTED"
            record["pilot_result"] = pilot_res
            record["status"] = "FAILED"
            record["error"] = "Pilot polarity not calibrated; operator aborted."
            return record

    if step_id in ("step_02_pos_a_p01", "step_05_pos_b_p01"):
        from run_phantom_pcg_experiment import execute_phantom_pcg_experiment, run_quiet_baseline_session

        is_pos_b = step_id == "step_05_pos_b_p01"
        if is_pos_b:
            print("\n[KONUM B] Kaan: Basligi 10 mm kaydirin, baglanti ve ses duzeyine dokunmayin.", flush=True)
        meta = _collect_operator_metadata(
            step_id,
            non_interactive=non_interactive,
            input_fn=input_fn,
            default_position="B" if is_pos_b else "A",
            default_shift_mm=10.0 if is_pos_b else 0.0,
        )
        record["metadata"] = meta

        quiet_pre = [
            run_quiet_baseline_session(
                port=str(port),
                output_dir=step_dir / "quiet_pre",
                operator=operator,
                notes=f"{step_id}_quiet_{idx}",
            )
            for idx in range(1, 4)
        ]
        # Provisional selection among pre-quiet runs (first integrity-valid run)
        prelim_sel = select_valid_quiet_baseline(quiet_pre)
        q_json = prelim_sel["selected_session_json"]
        p01_reps = [
            execute_phantom_pcg_experiment(
                reference_wav_path=ref_wav,
                output_dir=step_dir / "p01",
                port=port,
                quiet_session_path=Path(q_json) if q_json else None,
                play_audio=True,
                audio_routing_verified=True,
                operator=operator,
                notes=f"{step_id}_p01_{idx}",
                polarity_pilot_path=pilot_path_obj,
            )
            for idx in range(1, 4)
        ]
        quiet_post = run_quiet_baseline_session(
            port=str(port),
            output_dir=step_dir / "quiet_post",
            operator=operator,
            notes=f"{step_id}_quiet_post",
        )
        quiet_summary = select_valid_quiet_baseline(quiet_pre, quiet_post)
        if quiet_summary["ambient_drift_warning"]:
            print(
                f"  [UYARI] Ortam gurultusu kaymasi tespit edildi: {quiet_summary['post_vs_pre_diff_db']:+.2f} dB",
                flush=True,
            )
        if not is_pos_b and state is not None and quiet_summary["selected_session_json"]:
            state["pos_a_quiet_session_json"] = quiet_summary["selected_session_json"]

        summary_path = step_dir / "step_summary.json"
        atomic_write_json(summary_path, {
            "position": meta["position_label"],
            "metadata": meta,
            "quiet_selection": quiet_summary,
            "quiet_pre": quiet_pre,
            "p01": p01_reps,
            "quiet_post": quiet_post,
            "polarity_pilot_path": str(pilot_path_obj) if pilot_path_obj else None,
        })
        record["files"] = [str(summary_path)]
        record["status"] = "COMPLETED"
        return record

    if step_id == "step_03_pos_a_sweep":
        from run_dec02_final_campaign import run_single_sweep

        meta = _collect_operator_metadata(step_id, non_interactive=non_interactive, input_fn=input_fn, default_position="A", default_shift_mm=0.0)
        record["metadata"] = meta
        sweeps = [run_single_sweep(port=str(port), output_dir=step_dir, idx=i) for i in range(1, 4)]
        out_json = step_dir / "sweeps_3x.json"
        atomic_write_json(out_json, {"metadata": meta, "sweeps": sweeps})
        record["files"] = [str(out_json)]
        record["status"] = "COMPLETED"
        return record

    if step_id == "step_04_pos_a_repeat10":
        import soundfile as sf
        from run_phantom_pcg_experiment import execute_phantom_pcg_experiment
        from validate_endurance_manifest import compute_repeatability_metrics

        meta = _collect_operator_metadata(step_id, non_interactive=non_interactive, input_fn=input_fn, default_position="A", default_shift_mm=0.0)
        record["metadata"] = meta
        q_json_str = state.get("pos_a_quiet_session_json") if state else None
        q_path = Path(q_json_str) if (q_json_str and Path(q_json_str).is_file()) else None

        reps = [
            execute_phantom_pcg_experiment(
                reference_wav_path=ref_wav,
                output_dir=step_dir,
                port=port,
                quiet_session_path=q_path,
                play_audio=True,
                audio_routing_verified=True,
                operator=operator,
                notes=f"pos_a_repeat_{i:02d}",
                polarity_pilot_path=pilot_path_obj,
            )
            for i in range(1, 11)
        ]
        rep_inputs = []
        for r in reps:
            raw_p = r.get("capture", {}).get("raw_wav_path")
            if raw_p and Path(raw_p).is_file():
                arr, sr = sf.read(str(raw_p), dtype="float64", always_2d=False)
                if arr.ndim > 1:
                    arr = arr.mean(axis=1)
                rep_inputs.append({"id": r["trial_id"], "signal": arr, "valid": True})
            else:
                rep_inputs.append({"id": r["trial_id"], "signal": np.zeros(0), "valid": False})
        repeat_stats = compute_repeatability_metrics(rep_inputs, sample_rate_hz=48000, startup_exclude_s=0.6)
        out_json = step_dir / "repeat10_summary.json"
        atomic_write_json(out_json, {
            "metadata": meta,
            "quiet_session_json": str(q_path) if q_path else None,
            "polarity_pilot_path": str(pilot_path_obj) if pilot_path_obj else None,
            "count": len(reps),
            "trial_ids": [r["trial_id"] for r in reps],
            "trials": reps,
            "repeatability_metrics": repeat_stats,
        })
        record["files"] = [str(out_json)]
        record["status"] = "COMPLETED"
        return record

    if step_id == "step_06_contact_loss":
        from run_contact_loss_guided import run_contact_loss_trials

        res = run_contact_loss_trials(
            port=str(port),
            operator=operator,
            out_dir=step_dir,
            trials=3,
            input_fn=input_fn,
            non_interactive=non_interactive,
            reference_wav_path=ref_wav,
        )
        out_json = step_dir / "contact_loss_3x_report.json"
        atomic_write_json(out_json, res)
        record["files"] = [str(out_json)]
        record["status"] = "COMPLETED"
        return record

    if step_id == "step_07_mains_layouts":
        from analyze_mains_layouts import analyze_mains_layouts_dir
        from pcg_app.wednesday_orchestrator import record_g2_session

        recorded: list[dict[str, Any]] = []
        skipped_layouts: list[str] = []
        for layout in ("R0-T0", "R1-T0", "R1-T1"):
            if not non_interactive:
                ans = input_fn(f"\n  [{layout}] Kablo duzenini hazirlayin (atlamak icin 'a', devam icin ENTER): ").strip().lower()
                if ans == "a":
                    skipped_layouts.append(layout)
                    recorded.append({"layout": layout, "status": "NOT_EXECUTED"})
                    continue
            layout_dir = step_dir / layout
            layout_dir.mkdir(parents=True, exist_ok=True)
            for idx in range(1, 4):
                r = record_g2_session(
                    root=REPO_ROOT,
                    port=str(port),
                    role=f"mains_{layout}_{idx}",
                    target_samples=480000,
                    capture_timeout_s=25.0,
                    sessions_dir=layout_dir,
                )
                # Copy/symlink not needed: analyze_mains_layouts_dir scans *.wav directly inside layout_dir,
                # so place a hardlink or pointer if raw_wav is nested in session subdir.
                src_wav = Path(r["raw_wav_path"])
                flat_wav = layout_dir / f"{layout}_{idx}.wav"
                if src_wav.is_file() and not flat_wav.exists():
                    shutil.copy2(src_wav, flat_wav)
                recorded.append({"layout": layout, "trial": idx, "status": "COMPLETED", "raw_wav_path": str(flat_wav)})

        analysis = analyze_mains_layouts_dir(step_dir)
        out_json = step_dir / "mains_layouts_capture.json"
        atomic_write_json(out_json, {
            "layouts": recorded,
            "skipped_layouts": skipped_layouts,
            "analysis": analysis,
        })
        record["files"] = [str(out_json)]
        record["skipped_layouts"] = skipped_layouts
        if len(skipped_layouts) == 3:
            record["status"] = "NOT_EXECUTED"
        elif skipped_layouts:
            record["status"] = "PARTIAL_SKIPPED_LAYOUTS"
        else:
            record["status"] = "COMPLETED"
        return record

    if step_id == "step_08_ws_voltage_manual":
        print("\n[WS GERILIM] Osiloskop WS voltaj degerlerini manuel girin (bos birakilabilir):", flush=True)
        ws_min = None if non_interactive else (input_fn("  WS Vmin (V): ").strip() or None)
        ws_max = None if non_interactive else (input_fn("  WS Vmax (V): ").strip() or None)
        probe = None if non_interactive else (input_fn("  Prob modeli (1x/10x): ").strip() or None)
        gnd = None if non_interactive else (input_fn("  Toprak referansi: ").strip() or None)
        shot = None if non_interactive else (input_fn("  Ekran goruntusu yolu: ").strip() or None)
        measured = ws_min is not None or ws_max is not None
        manual = {
            "is_simulated": False,
            "ws_v_min": ws_min,
            "ws_v_max": ws_max,
            "probe_model": probe,
            "ground_reference": gnd,
            "screenshot_path": shot,
            "status": "MEASURED" if measured else "NOT_MEASURED",
        }
        out_json = step_dir / "ws_voltage_manual.json"
        atomic_write_json(out_json, manual)
        record["files"] = [str(out_json)]
        record["status"] = "COMPLETED" if measured else "NOT_MEASURED"
        return record

    if step_id == "step_09_e2e_latency":
        from measure_e2e_latency import run_latency_experiment

        res = run_latency_experiment(
            port=str(port),
            out_dir=step_dir,
            simulate=False,
            repeats=10,
            non_interactive=non_interactive,
            input_fn=input_fn,
        )
        out_json = step_dir / "e2e_latency_report.json"
        record["files"] = [str(out_json)]
        if res.get("status") == "ABORTED_BTL_NOT_CONFIRMED":
            record["status"] = "NOT_EXECUTED"
        elif res.get("e2e_latency_status") == "MEASURED_WITH_EXTERNAL_MARKER":
            record["status"] = "COMPLETED"
        else:
            record["status"] = "HOST_LAG_ONLY_E2E_NOT_MEASURED"
        return record

    if step_id == "step_10_endurance_30min":
        from run_endurance_session import run_endurance_session

        res = run_endurance_session(output_dir=step_dir, target_seconds=1800.0, port=str(port), operator=operator)
        record["files"] = [str(step_dir / "endurance_manifest.json")]
        record["status"] = res.get("status", "FAILED")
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
        import soundfile as sf

        info = sf.info(str(first_wav))
        reopen_checks["wav_ok"] = int(info.frames) > 0
        reopen_checks["wav_frames"] = int(info.frames)
        reopen_checks["wav_subtype"] = info.subtype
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
    reference_wav_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Run, extend (``--step``), or resume the 10-step final lab campaign."""
    output_dir = Path(output_dir).resolve()
    state_path = output_dir / STATE_FILENAME
    skip_steps = skip_steps or set()
    executor = step_executor or _execute_step
    guide_by_id = {s["id"]: s["role_guide"] for s in STEP_DEFINITIONS}

    # Item 6: refuse silent overwrite on existing campaign directory
    if state_path.is_file() and not resume and not only_step:
        raise FileExistsError(
            f"Campaign directory already contains {STATE_FILENAME}: {output_dir}. "
            "Use --resume to continue, --step <id> to run one step into this campaign, or choose a new --output-dir."
        )

    if state_path.is_file() and (resume or only_step):
        state = json.loads(state_path.read_text(encoding="utf-8"))
        print(f"[RESUME/EXTEND] Kampanya yuklendi: {state['campaign_id']}", flush=True)
        # Item 7: if previous preflight failed, re-run preflight and stop if still failing
        if not (state.get("preflight") or {}).get("passed", False):
            state["preflight"] = run_preflight(
                port=port,
                simulate=simulate,
                output_dir=output_dir,
                reference_wav_path=reference_wav_path,
            )
            atomic_write_json(state_path, state)
            if not state["preflight"].get("passed"):
                state["status"] = "PREFLIGHT_FAILED"
                atomic_write_json(state_path, state)
                return state
    else:
        state = _build_initial_state(output_dir=output_dir, operator=operator, port=port, simulate=simulate)
        state["preflight"] = run_preflight(
            port=port,
            simulate=simulate,
            output_dir=output_dir,
            reference_wav_path=reference_wav_path,
        )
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
        # Item 7: treat PASSED and other terminal non-failed statuses as done during --resume
        if resume and not only_step and s_entry["status"] in COMPLETED_STATUSES:
            continue

        if step_id in skip_steps:
            s_entry["status"] = "NOT_EXECUTED"
            s_entry["skip_reason"] = "Skipped via --skip-steps"
            state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
            atomic_write_json(state_path, state)
            continue

        print(f"\n=== {s_entry['title']} ===", flush=True)
        print(f"  [REHBER] {guide_by_id.get(step_id, '')}", flush=True)
        if not simulate and not non_interactive:
            ans = input_fn("Baslatmak icin ENTER, atlamak icin 'a' yazin: ").strip().lower()
            if ans == "a":
                reason = input_fn("Atlama nedeni: ").strip() or "Operator tarafindan atlandi"
                s_entry["status"] = "NOT_EXECUTED"
                s_entry["skip_reason"] = reason
                state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
                atomic_write_json(state_path, state)
                continue

        try:
            if step_executor is None:
                att = _execute_step(
                    step_id,
                    output_dir=output_dir,
                    port=port,
                    operator=operator,
                    simulate=simulate,
                    input_fn=input_fn,
                    non_interactive=non_interactive,
                    state=state,
                    reference_wav_path=reference_wav_path,
                )
            else:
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
            if att.get("skipped_layouts"):
                s_entry["skipped_layouts"] = att["skipped_layouts"]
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
    failed_steps = [sid for sid, entry in state["steps"].items() if entry["status"] == "FAILED"]
    remaining_steps = [
        sid for sid, entry in state["steps"].items() if entry["status"] in ("PENDING", "INTERRUPTED", "FAILED")
    ]
    state["failed_steps"] = failed_steps
    state["remaining_steps"] = remaining_steps

    # Item 8: NEVER claim COMPLETED if any step FAILED
    if failed_steps:
        state["status"] = "COMPLETED_WITH_FAILURES"
        print(f"\n[DIKKAT] Basarisiz adimlar: {failed_steps}", flush=True)
        print(f"[DIKKAT] Kalan adimlar: {remaining_steps}", flush=True)
    elif simulate:
        state["status"] = "COMPLETED_SIMULATED"
    else:
        state["status"] = "COMPLETED"
    state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    atomic_write_json(state_path, state)
    return state


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="AuscultaForge Unified Final Lab Campaign Runner (WP7).")
    parser.add_argument("--simulate", action="store_true", help="Run deterministic simulated campaign (watermarked SIMULATED).")
    parser.add_argument("--resume", action="store_true", help="Resume an interrupted campaign from campaign_state.json.")
    parser.add_argument("--step", default=None, help="Run a single step ID (preserves existing campaign steps).")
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
            "failed_steps": state.get("failed_steps", []),
            "remaining_steps": state.get("remaining_steps", []),
            "artifacts": state.get("artifacts", {}),
        }, indent=2, ensure_ascii=False))
        return 0 if state["status"] in ("COMPLETED", "COMPLETED_SIMULATED") else 1
    except KeyboardInterrupt:
        print("\n[INTERRUPTED] State saved. Resume with --resume.", file=sys.stderr)
        return 130
    except FileExistsError as exc:
        print(f"\n[ERROR] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
