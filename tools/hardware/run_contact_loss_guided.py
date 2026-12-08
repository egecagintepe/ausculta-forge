#!/usr/bin/env python3
"""Guided 10s physical contact-loss recording and automated window evaluation."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import threading
import time
from typing import Any

import numpy as np
import scipy.signal

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "software"))

from pcg_app.wednesday_orchestrator import record_g2_session
from pcg_core.metrology.w11_suite import load_wav_float
from pcg_core.scientific.contact_loss import contact_loss_intervals
from pcg_core.scientific.signal_quality import assess_signal_quality
from tools.hardware.run_phantom_pcg_experiment import PlaybackController


def _run_countdown() -> None:
    cues = [
        (0.0, "[0-3s] NORMAL TEMAS (Stetoskop fantom uzerinde sabit)"),
        (3.0, "[3-5s] KONTROLLU HAFIF TEMAS KAYBI (Hafifce kaldirin)"),
        (5.0, "[5-10s] TEMASI GERI YUKLEYIN (Fantom uzerine sabit koyun)"),
        (10.0, "[10s] KAYIT TAMAMLANDI"),
    ]
    t0 = time.monotonic()
    for target_s, msg in cues:
        dt = target_s - (time.monotonic() - t0)
        if dt > 0:
            time.sleep(dt)
        print(f"  {msg}", flush=True)


def evaluate_contact_loss_wav(wav_path: Path) -> dict[str, Any]:
    sr, xf = load_wav_float(wav_path)
    config_path = REPO_ROOT / "docs/lab/2026-12-08/contact_loss_candidate.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    intervals = contact_loss_intervals(xf, sr, **config["parameters"])
    sos = scipy.signal.butter(4, [20.0, 500.0], btype="bandpass", fs=sr, output="sos")
    xb = scipy.signal.sosfiltfilt(sos, xf)

    def _win_rms(t0: float, t1: float) -> float:
        seg = xb[int(t0 * sr) : int(t1 * sr)]
        return round(float(np.sqrt(np.mean(seg**2))), 6) if len(seg) > 0 else 0.0

    r_norm1 = _win_rms(1.0, 3.0)
    r_loss = _win_rms(3.2, 4.8)
    r_norm2 = _win_rms(5.2, 9.5)
    drop_ratio = round(r_loss / max(min(r_norm1, r_norm2), 1e-9), 4)
    q_loss = assess_signal_quality(xf[int(3.2 * sr) : int(4.8 * sr)].astype(np.float32), sr)
    q_norm = assess_signal_quality(xf[int(1.0 * sr) : int(3.0 * sr)].astype(np.float32), sr)
    return {
        "rms_20_500_normal_1_3s": r_norm1,
        "rms_20_500_loss_3_5s": r_loss,
        "rms_20_500_restored_5_10s": r_norm2,
        "loss_to_contact_rms_ratio": drop_ratio,
        "window_detector_loss_is_silent": bool(q_loss.morphology_evidence["is_silent"]),
        "window_detector_normal_is_silent": bool(q_norm.morphology_evidence["is_silent"]),
        "offline_calibrated_intervals_s": intervals,
        "offline_calibrated_intersects_cue": any(min(end, 5) > max(start, 3) for start, end in intervals),
        "contact_drop_observed": bool(r_loss < 0.7 * min(r_norm1, r_norm2)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True)
    parser.add_argument("--operator", default="Kaan_Ozan_Ege")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "experiments/w11_lab/dec02_contact_loss")
    args = parser.parse_args()

    ref_wav = REPO_ROOT / "data/raw/week6_real_pcg_20261026/circor/40058_AV.wav"
    args.out_dir.mkdir(parents=True, exist_ok=True)
    pb = PlaybackController(ref_wav)

    def _on_start() -> None:
        pb.start()
        threading.Thread(target=_run_countdown, daemon=True).start()

    try:
        res = record_g2_session(
            root=REPO_ROOT,
            port=args.port,
            role="w11_physical_contact_loss",
            target_samples=480000,
            capture_timeout_s=25.0,
            sessions_dir=args.out_dir,
            on_capture_started=_on_start,
        )
    finally:
        pb.stop()

    wpath = Path(res["raw_wav_path"])
    ev = evaluate_contact_loss_wav(wpath)
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "operator": args.operator,
        "port": args.port,
        "session_id": res["session_id"],
        "raw_wav_path": str(wpath),
        "raw_wav_sha256": hashlib.sha256(wpath.read_bytes()).hexdigest(),
        "crc_failures": int(res.get("crc_failures", 0)),
        "in_stream_dropped_samples": int(res.get("in_stream_dropped_samples", 0)),
        "evaluation": ev,
    }
    (args.out_dir / "contact_loss_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
