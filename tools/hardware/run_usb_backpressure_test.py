
"""Pause canonical transport reads and verify a clean post-stress session."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time
from typing import Any, Callable

if __package__:
    from .run_endurance_session import FRAME_SAMPLES, capture_wire_session
else:
    from run_endurance_session import FRAME_SAMPLES, capture_wire_session


def run_backpressure_trial(
    port: str,
    stall_ms: float,
    target_samples: int = 48000,
    stall_every_n_frames: int = 10,
    engine_factory: Callable[..., Any] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    if not math.isfinite(stall_ms) or stall_ms < 0 or target_samples <= 0 or stall_every_n_frames <= 0:
        raise ValueError("Use a finite nonnegative stall, positive target and positive frame interval.")
    requested_samples = target_samples
    target_samples = math.ceil(target_samples / FRAME_SAMPLES) * FRAME_SAMPLES
    frames = samples = count = 0
    elapsed_total_ms = max_ms = 0.0
    stall_pending = False

    def on_packet(packet: Any) -> None:
        nonlocal frames, samples, stall_pending
        frames += 1
        samples += packet.sample_count
        stall_pending |= bool(stall_ms and frames % stall_every_n_frames == 0 and samples < target_samples)

    def before_read() -> None:
        nonlocal stall_pending, count, elapsed_total_ms, max_ms
        if not stall_pending or samples >= target_samples:
            return
        stall_pending = False
        start = time.monotonic()
        sleep_fn(stall_ms / 1000)
        observed = (time.monotonic() - start) * 1000
        count += 1
        elapsed_total_ms += observed
        max_ms = max(max_ms, observed)

    result = capture_wire_session(
        port, target_samples, on_packet=on_packet, before_read=before_read,
        strict_clock=False, engine_factory=engine_factory,
    )
    passed = result["status"] == "PASSED" and (not stall_ms or count > 0)
    return {
        **result, "requested_stall_ms": stall_ms, "observed_stall_count": count,
        "observed_stall_mean_ms": round(elapsed_total_ms / count, 2) if count else 0.0,
        "observed_stall_max_ms": round(max_ms, 2),
        "requested_samples": requested_samples, "target_samples": target_samples,
        "status": "PASS" if passed else "DEGRADED_OR_FAIL",
    }


def run_backpressure_suite(
    port: str,
    stalls_ms: tuple[float, ...] = (0.0, 20.0, 100.0, 500.0),
    target_samples: int = 48000,
    output_json: Path | None = None,
    engine_factory: Callable[..., Any] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    if output_json is not None and output_json.exists():
        raise FileExistsError(f"Choose a fresh report path: {output_json}")
    trials = []
    for stall in stalls_ms:
        trial = run_backpressure_trial(port, stall, target_samples, engine_factory=engine_factory, sleep_fn=sleep_fn)
        trials.append(trial)
        if trial["interrupted"]:
            break
    recovery = None
    if not any(trial["interrupted"] for trial in trials):
        recovery = run_backpressure_trial(port, 0, target_samples, engine_factory=engine_factory, sleep_fn=sleep_fn)
        recovery["role"] = "post_stress_clean_recovery"
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(), "port": port,
        "suite": trials, "recovery": recovery,
        "status": "PASS" if recovery and recovery["status"] == "PASS"
        and all(trial["status"] == "PASS" for trial in trials) else "FAIL",
        "scope": "Host transport read stalls. OS USB buffering may absorb a stall.",
    }
    if output_json is not None:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        with output_json.open("x", encoding="utf-8") as file:
            json.dump(report, file, indent=2)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="Explicit serial port or SIMULATED for offline wire testing")
    parser.add_argument("--target-samples", type=int, default=48000)
    parser.add_argument("--output", dest="output_json", type=Path, required=True)
    report = run_backpressure_suite(**vars(parser.parse_args()))
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
