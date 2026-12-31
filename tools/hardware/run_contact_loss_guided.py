#!/usr/bin/env python3
"""Guided 10s physical contact-loss recording (3 trials) with non-blocking keypress marks."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import threading
import time
from typing import Any, Callable, Optional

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


def _run_countdown(t0: float, duration_s: float = 10.0) -> None:
    """Emit a 1-second ticking Turkish countdown anchored to START_ACK monotonic t0."""
    for sec in range(0, int(duration_s) + 1):
        dt = float(sec) - (time.monotonic() - t0)
        if dt > 0:
            time.sleep(dt)
        if sec == 0:
            cue = "NORMAL TEMAS (Stetoskop fantom uzerinde sabit)"
        elif sec == 3:
            cue = "KONTROLLU HAFIF TEMAS KAYBI (Hafifce kaldirin — ENTER ile 'lift' isaretle)"
        elif sec == 5:
            cue = "TEMASI GERI YUKLEYIN (Fantom uzerine koyun — ENTER ile 'restore' isaretle)"
        elif sec == int(duration_s):
            cue = "KAYIT TAMAMLANDI"
        else:
            cue = ""
        line = f"  [{sec:02d}s] {cue}" if cue else f"  [{sec:02d}s]"
        print(line, flush=True)


def _default_nonblocking_key_poll() -> Optional[str]:
    """Non-blocking single-key poll on Windows (msvcrt); never blocks stdin in tests/non-TTY."""
    try:
        if sys.platform == "win32":
            import msvcrt

            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\r", "\n", " "):
                    return ch
        return None
    except Exception:
        return None


def _capture_operator_marks(
    t0: float,
    stop_event: threading.Event,
    marks: dict[str, Optional[float]],
    *,
    key_poll_fn: Optional[Callable[[], Optional[str]]] = None,
    poll_interval_s: float = 0.02,
) -> None:
    """Poll non-blockingly for 'lift' and 'restore' marks; exit cleanly on stop_event.

    Unlike a blocking ``input()`` thread, unanswered trials NEVER swallow a subsequent
    prompt's ENTER keypress.
    """
    poll = key_poll_fn or _default_nonblocking_key_poll
    while not stop_event.is_set() and marks["restore_s"] is None:
        key = poll()
        if key is not None:
            rel_s = round(time.monotonic() - t0, 4)
            if marks["lift_s"] is None:
                marks["lift_s"] = rel_s
                print(f"  [MARK] lift = {rel_s:.3f}s", flush=True)
            elif marks["restore_s"] is None:
                marks["restore_s"] = rel_s
                print(f"  [MARK] restore = {rel_s:.3f}s", flush=True)
                break
        stop_event.wait(timeout=poll_interval_s)


def evaluate_contact_loss_wav(
    wav_path: Path,
    *,
    lift_s: Optional[float] = None,
    restore_s: Optional[float] = None,
) -> dict[str, Any]:
    """Evaluate pre/during/post contact-loss RMS from operator-marked monotonic timestamps.

    If either ``lift_s`` or ``restore_s`` is missing/invalid, marks evaluation ``INCONCLUSIVE``.
    """
    sr, xf = load_wav_float(wav_path)
    dur_s = len(xf) / float(sr) if sr > 0 else 0.0
    config_path = REPO_ROOT / "docs/lab/2026-12-08/contact_loss_candidate.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    intervals = contact_loss_intervals(xf, sr, **config["parameters"])
    sos = scipy.signal.butter(4, [20.0, 500.0], btype="bandpass", fs=sr, output="sos")
    xb = scipy.signal.sosfiltfilt(sos, xf) if len(xf) > 32 else xf

    def _win_rms(t0: float, t1: float) -> float:
        i0 = max(0, int(round(t0 * sr)))
        i1 = min(len(xb), int(round(t1 * sr)))
        seg = xb[i0:i1]
        return round(float(np.sqrt(np.mean(seg ** 2))), 6) if len(seg) > 0 else 0.0

    marks_valid = (
        lift_s is not None
        and restore_s is not None
        and 0.2 <= lift_s < restore_s <= max(0.3, dur_s - 0.2)
    )
    if not marks_valid:
        return {
            "status": "INCONCLUSIVE",
            "reason": "UNMARKED_OR_INVALID_OPERATOR_TIMESTAMPS",
            "lift_s": lift_s,
            "restore_s": restore_s,
            "pre_rms_20_500": None,
            "during_rms_20_500": None,
            "post_rms_20_500": None,
            "loss_to_contact_rms_ratio": None,
            "offline_calibrated_intervals_s": intervals,
            "contact_drop_observed": None,
        }

    assert lift_s is not None and restore_s is not None
    pre_rms = _win_rms(0.6, max(0.7, lift_s - 0.1))
    during_rms = _win_rms(lift_s + 0.1, max(lift_s + 0.15, restore_s - 0.1))
    post_rms = _win_rms(restore_s + 0.1, max(restore_s + 0.2, dur_s - 0.2))
    denom = max(min(pre_rms, post_rms), 1e-9)
    drop_ratio = round(during_rms / denom, 4)

    q_loss = assess_signal_quality(xf[int(lift_s * sr) : int(restore_s * sr)].astype(np.float32), sr)
    q_norm = assess_signal_quality(xf[int(0.6 * sr) : int(lift_s * sr)].astype(np.float32), sr)
    return {
        "status": "EVALUATED",
        "lift_s": lift_s,
        "restore_s": restore_s,
        "pre_rms_20_500": pre_rms,
        "during_rms_20_500": during_rms,
        "post_rms_20_500": post_rms,
        "loss_to_contact_rms_ratio": drop_ratio,
        "window_detector_loss_is_silent": bool(q_loss.morphology_evidence["is_silent"]),
        "window_detector_normal_is_silent": bool(q_norm.morphology_evidence["is_silent"]),
        "offline_calibrated_intervals_s": intervals,
        "offline_calibrated_intersects_mark": any(min(end, restore_s) > max(start, lift_s) for start, end in intervals),
        "contact_drop_observed": bool(during_rms < 0.7 * denom),
    }


def run_contact_loss_trials(
    *,
    port: str,
    operator: str,
    out_dir: Path,
    trials: int = 3,
    input_fn: Callable[[str], str] = input,
    non_interactive: bool = False,
    reference_wav_path: Optional[Path] = None,
    playback_factory: Callable[[Path], Any] = PlaybackController,
    record_fn: Callable[..., dict[str, Any]] = record_g2_session,
    key_poll_fn: Optional[Callable[[], Optional[str]]] = None,
) -> dict[str, Any]:
    """Run ``trials`` guided 10s contact-loss recordings with readiness prompt & non-blocking marks."""
    ref_wav = Path(reference_wav_path) if reference_wav_path is not None else (REPO_ROOT / "data/raw/week6_real_pcg_20261026/circor/40058_AV.wav")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    trial_reports: list[dict[str, Any]] = []

    for idx in range(1, trials + 1):
        print(f"\n=== Temas Kaybi Deneyi {idx}/{trials} (0-3s temas, 3-5s kaldir, 5-10s geri koy) ===", flush=True)
        if not non_interactive:
            input_fn(f"  Deney {idx}/{trials} icin hazir misiniz? Baslatmak icin ENTER...")
        trial_dir = out_dir / f"trial_{idx:02d}"
        trial_dir.mkdir(parents=True, exist_ok=True)
        pb = playback_factory(ref_wav)
        marks: dict[str, Optional[float]] = {"lift_s": None, "restore_s": None}
        stop_marks = threading.Event()
        start_clock: dict[str, Optional[float]] = {"t0": None}
        mark_thread_ref: list[threading.Thread] = []

        def _on_start() -> None:
            t0 = time.monotonic()
            start_clock["t0"] = t0
            pb.start()
            if not non_interactive:
                threading.Thread(target=_run_countdown, args=(t0, 10.0), daemon=True).start()
            mt = threading.Thread(
                target=_capture_operator_marks,
                args=(t0, stop_marks, marks),
                kwargs={"key_poll_fn": key_poll_fn},
                daemon=True,
            )
            mt.start()
            mark_thread_ref.append(mt)

        try:
            res = record_fn(
                root=REPO_ROOT,
                port=port,
                role=f"w11_physical_contact_loss_{idx:02d}",
                target_samples=480000,
                capture_timeout_s=25.0,
                sessions_dir=trial_dir,
                on_capture_started=_on_start,
            )
        finally:
            stop_marks.set()
            for mt in mark_thread_ref:
                mt.join(timeout=1.0)
            pb.stop()

        wpath = Path(res["raw_wav_path"])
        ev = evaluate_contact_loss_wav(wpath, lift_s=marks["lift_s"], restore_s=marks["restore_s"])
        rep = {
            "trial": idx,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "operator": operator,
            "port": port,
            "session_id": res["session_id"],
            "raw_wav_path": str(wpath),
            "raw_wav_sha256": hashlib.sha256(wpath.read_bytes()).hexdigest(),
            "crc_failures": int(res.get("crc_failures", 0)),
            "in_stream_dropped_samples": int(res.get("in_stream_dropped_samples", 0)),
            "start_ack_monotonic_s": start_clock["t0"],
            "operator_marks_monotonic_rel_s": marks,
            "evaluation": ev,
        }
        (trial_dir / "contact_loss_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
        trial_reports.append(rep)

    summary = {
        "schema_version": "2.1.0",
        "trials_requested": trials,
        "trials_completed": len(trial_reports),
        "protocol": "0-3s contact / 3-5s lift / 5-10s restore (START_ACK monotonic clock, non-blocking key capture)",
        "trials": trial_reports,
    }
    (out_dir / "contact_loss_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True)
    parser.add_argument("--operator", default="Kaan_Ozan_Ege")
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "experiments/w11_lab/dec02_contact_loss")
    args = parser.parse_args()

    summary = run_contact_loss_trials(
        port=args.port,
        operator=args.operator,
        out_dir=args.out_dir,
        trials=args.trials,
        non_interactive=args.non_interactive,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
