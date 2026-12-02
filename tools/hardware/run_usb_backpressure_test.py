#!/usr/bin/env python3
"""Controlled USB host-read backpressure and recovery test harness."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any, Callable, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "software"))

from pcg_app.canonical.engine import CanonicalSessionEngine
from pcg_app.device_runtime import TransportConfig, TransportFactory, TransportType


def run_backpressure_trial(
    port: str,
    stall_ms: float,
    target_samples: int = 48000,
    stall_every_n_frames: int = 10,
    engine_factory: Optional[Callable[[], Any]] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Run one controlled host-read stall trial and record requested vs observed stalls."""
    if engine_factory is None:
        engine = CanonicalSessionEngine(
            transport_factory=TransportFactory(),
            transport_config=TransportConfig(
                transport_type=TransportType.CDC_ACM,
                port=port,
                baudrate=115200,
                timeout_s=0.25,
            ),
            target_samples=target_samples,
            source_mode=0,
            expected_sample_rate_hz=48000,
        )
    else:
        engine = engine_factory()

    frames = 0
    samples = 0
    last_seq = -1
    seq_gaps = 0
    observed_stalls_ms: list[float] = []
    err: Optional[str] = None

    def _on_frame(pkt: Any, blk: Any) -> None:
        nonlocal frames, samples, last_seq, seq_gaps
        seq = int(blk.sequence)
        if last_seq >= 0 and seq != last_seq + 1:
            seq_gaps += max(1, seq - last_seq - 1) if seq > last_seq else 1
        last_seq = seq
        frames += 1
        samples += int(len(blk.samples))
        if stall_ms > 0 and (frames % max(1, stall_every_n_frames) == 0):
            t0 = time.monotonic()
            sleep_fn(stall_ms / 1000.0)
            observed_stalls_ms.append(round((time.monotonic() - t0) * 1000.0, 2))

    t_start = time.monotonic()
    try:
        engine.open_and_hello()
        engine.start_stream(on_frame=_on_frame)
        engine.wait_complete(timeout_s=max(15.0, (target_samples / 48000.0) + 15.0))
    except Exception as exc:
        err = str(exc)
    finally:
        try:
            engine.stop_stream()
        except Exception:
            pass
        try:
            engine.close()
        except Exception:
            pass

    crc_errors = int(getattr(engine, "crc_errors", 0))
    return {
        "requested_stall_ms": float(stall_ms),
        "observed_stall_count": len(observed_stalls_ms),
        "observed_stall_mean_ms": round(sum(observed_stalls_ms) / len(observed_stalls_ms), 2) if observed_stalls_ms else 0.0,
        "observed_stall_max_ms": max(observed_stalls_ms) if observed_stalls_ms else 0.0,
        "target_samples": int(target_samples),
        "samples_received": samples,
        "frames_received": frames,
        "sequence_gaps": seq_gaps,
        "crc_errors": crc_errors,
        "elapsed_s": round(time.monotonic() - t_start, 3),
        "error": err,
        "status": "PASS" if (err is None and samples >= target_samples and seq_gaps == 0 and crc_errors == 0) else "DEGRADED_OR_FAIL",
    }


def run_backpressure_suite(
    port: str,
    stalls_ms: tuple[float, ...] = (0.0, 20.0, 100.0, 500.0),
    target_samples: int = 48000,
    output_json: Optional[Path] = None,
    engine_factory: Optional[Callable[[], Any]] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Run nominal, 20ms, 100ms, 500ms stall suite plus post-stress clean recovery."""
    results = []
    for st_ms in stalls_ms:
        results.append(
            run_backpressure_trial(
                port=port,
                stall_ms=st_ms,
                target_samples=target_samples,
                engine_factory=engine_factory,
                sleep_fn=sleep_fn,
            )
        )
    recovery = run_backpressure_trial(
        port=port,
        stall_ms=0.0,
        target_samples=target_samples,
        engine_factory=engine_factory,
        sleep_fn=sleep_fn,
    )
    recovery["role"] = "post_stress_clean_recovery"
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "port": port,
        "suite": results,
        "recovery": recovery,
        "note": "Host read stalls test host-side backpressure tolerance; device-side ring overflow requires firmware telemetry.",
    }
    if output_json is not None:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Controlled USB host-read backpressure test.")
    parser.add_argument("--port", required=True)
    parser.add_argument("--target-samples", type=int, default=48000)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    rep = run_backpressure_suite(port=args.port, target_samples=args.target_samples, output_json=args.output)
    print(json.dumps(rep, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
