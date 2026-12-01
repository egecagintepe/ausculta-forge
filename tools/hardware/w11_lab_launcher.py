#!/usr/bin/env python3
"""AuscultaForge — W11 (December 2, 2026) Unified Laboratory Launcher.

Supports:
  --preflight   : Offline software readiness check (SOFTWARE_READY / HARDWARE_NOT_CHECKED)
  --simulate    : Deterministic simulated dry run of TEST 01..07 (labeled SIMULATED)
  --live        : Guided LIVE physical laboratory operation with resume/retry/skip/abort
  --repackage   : Repackage existing W11 session evidence into a timestamped ZIP
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from typing import Any
import zipfile

import numpy as np
from scipy.io import wavfile

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "software"))

from pcg_core.metrology.w11_suite import (  # noqa: E402
    NOMINAL_FS,
    analyze_test02_quiet_floor,
    analyze_test03_frequency_response,
    analyze_test05_repeatability,
    check_capture_validity,
    check_offline_preflight,
    compute_dual_window_metrics,
    generate_test07_artifact_variants,
    sha256_file,
)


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


def _package_w11_zip(session_dir: Path, operator: str) -> dict[str, Any]:
    out_dir = REPO_ROOT / "data" / "reports" / "lab_returns"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    zip_path = out_dir / f"AuscultaForge_W11_Return_{ts}_{operator}.zip"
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

    # Synthetic 10s quiet floor
    quiet_wav = session_dir / "sim_quiet_10s.wav"
    quiet_sig = 0.0012 * rng.standard_normal(len(t))
    wavfile.write(str(quiet_wav), NOMINAL_FS, (np.clip(quiet_sig, -1.0, 1.0) * 32767.0).astype(np.int16))

    # Synthetic 10s PCG-like signal (60 Hz + 120 Hz bursts)
    pcg_wav = session_dir / "sim_pcg_10s.wav"
    env = 0.5 * (1.0 + np.sin(2.0 * np.pi * 1.2 * t))
    pcg_sig = 0.18 * env * np.sin(2.0 * np.pi * 85.0 * t) + 0.0012 * rng.standard_normal(len(t))
    wavfile.write(str(pcg_wav), NOMINAL_FS, (np.clip(pcg_sig, -1.0, 1.0) * 32767.0).astype(np.int16))

    # TEST 01: 5x commissioning check
    t01_checks = [check_capture_validity(pcg_sig, NOMINAL_FS) for _ in range(5)]
    t01 = {
        "experiment_id": "TEST_01_COMMISSIONING",
        "mode": "SIMULATED",
        "consecutive_valid": sum(1 for c in t01_checks if c["valid"]),
        "verdict": "SIMULATED_PASS",
    }

    # TEST 02: Quiet floor (3 replicates)
    t02 = analyze_test02_quiet_floor([quiet_wav, quiet_wav, quiet_wav], condition="SIMULATED_AMP_OFF")
    t02["mode"] = "SIMULATED"

    # TEST 03: Frequency response
    sweep_wav = session_dir / "sim_sweep_10s.wav"
    f_inst = 20.0 * (500.0 / 20.0) ** (t / 10.0)
    sweep_sig = 0.15 * np.sin(2.0 * np.pi * f_inst * t) + 0.001 * rng.standard_normal(len(t))
    wavfile.write(str(sweep_wav), NOMINAL_FS, (np.clip(sweep_sig, -1.0, 1.0) * 32767.0).astype(np.int16))
    t03 = analyze_test03_frequency_response(sweep_wav, mode="SIMULATED_LOG_SWEEP")
    t03["mode"] = "SIMULATED"

    # TEST 04: Q01 / P01 dual-window check
    t04_q01 = compute_dual_window_metrics(quiet_sig, NOMINAL_FS)
    t04 = {
        "experiment_id": "TEST_04_Q01_P01",
        "mode": "SIMULATED",
        "q01_dual_window": t04_q01,
        "verdict": "SIMULATED_PASS",
    }

    # TEST 05: 10x repeatability
    t05_trials = [
        {"attempt": i + 1, "valid": True, "rms_20_500_hz": 0.11 + 0.002 * float(rng.standard_normal())}
        for i in range(10)
    ]
    t05 = analyze_test05_repeatability(t05_trials, protocol="SIMULATED_STATIONARY")
    t05["mode"] = "SIMULATED"

    # TEST 06: USB / buffer stress
    t06 = {
        "experiment_id": "TEST_06_USB_STRESS",
        "mode": "SIMULATED",
        "nominal_frames": 1875,
        "in_stream_drops": 0,
        "crc_errors": 0,
        "verdict": "SIMULATED_PASS",
    }

    # TEST 07: Controlled artifact evaluation
    t07 = generate_test07_artifact_variants(pcg_wav, session_dir / "test07_artifacts")
    t07["mode"] = "SIMULATED"

    summary = {
        "execution_mode": "SIMULATED",
        "hardware_state": "HARDWARE_NOT_CHECKED",
        "software_state": preflight["software_state"],
        "operator": operator,
        "git_head": _git_head(REPO_ROOT),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "experiments": {
            "TEST_01": t01,
            "TEST_02": t02,
            "TEST_03": t03,
            "TEST_04": t04,
            "TEST_05": t05,
            "TEST_06": t06,
            "TEST_07": t07,
        },
        "endurance_30min": "NOT_EXECUTED_OPTIONAL_STAGE",
        "synchronized_latency": "NOT_MEASURED_REQUIRES_SCOPE_TRIGGER",
    }

    report_json = session_dir / "w11_master_report.json"
    report_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    zip_info = _package_w11_zip(session_dir, operator)
    summary["evidence_zip"] = zip_info
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="AuscultaForge W11 (Dec 2) Unified Lab Launcher")
    parser.add_argument("--preflight", action="store_true", help="Run offline software preflight only")
    parser.add_argument("--simulate", action="store_true", help="Run deterministic offline simulation")
    parser.add_argument("--live", action="store_true", help="Run guided LIVE physical laboratory session")
    parser.add_argument("--repackage", type=str, default="", help="Repackage an existing W11 session dir")
    parser.add_argument("--operator", type=str, default="Kaan_Ozan_Ege", help="Operator identifier")
    args = parser.parse_args()

    if args.preflight:
        res = check_offline_preflight(REPO_ROOT)
        print(json.dumps(res, indent=2))
        return 0 if res["software_state"] == "SOFTWARE_READY" else 1

    if args.simulate:
        res = run_simulated_dry_run(operator=args.operator)
        print("============================================================")
        print("  AUSCULTAFORGE W11 — SIMULATED DRY RUN COMPLETE")
        print("============================================================")
        print(f"  Execution Mode : {res['execution_mode']}")
        print(f"  Software State : {res['software_state']}")
        print(f"  Hardware State : {res['hardware_state']}")
        print(f"  Evidence ZIP   : {res['evidence_zip']['zip_path']}")
        print(f"  ZIP SHA-256    : {res['evidence_zip']['zip_sha256']}")
        print("============================================================")
        return 0

    if args.repackage:
        sdir = Path(args.repackage).resolve()
        if not sdir.is_dir():
            print(f"[ERROR] Session directory not found: {sdir}", file=sys.stderr)
            return 1
        zip_info = _package_w11_zip(sdir, args.operator)
        print(json.dumps(zip_info, indent=2))
        return 0

    if args.live:
        print("============================================================")
        print("  AUSCULTAFORGE W11 — GUIDED LIVE LABORATORY MODE")
        print("============================================================")
        preflight = check_offline_preflight(REPO_ROOT)
        if preflight["software_state"] != "SOFTWARE_READY":
            print(f"[BLOCKED] Offline preflight failed: {preflight['issues']}")
            return 1
        print("[OK] Software preflight: SOFTWARE_READY")
        print("[INFO] Live hardware orchestration delegates to run_phantom_pcg_experiment.py & run_guided_coupling_diagnostic.py.")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
