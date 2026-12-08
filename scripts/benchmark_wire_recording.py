
"""Benchmark a full virtual Profile B stream through the desktop recorder."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "software")]

from pcg_core.experiment import get_git_commit_sha
from pcg_core.models import SampleBlock
from pcg_core.recording import SessionRecorder, verify_session_integrity
from tools.hardware.run_endurance_session import capture_wire_session


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    recorder = SessionRecorder(args.out)
    session_id = recorder.start(source="profile_b_virtual_wire", acquisition_mode="simulation")
    started = datetime.now(timezone.utc).isoformat()
    rss = []
    try:
        from psutil import Process
        monitor = Process()
    except ImportError:
        monitor = None

    def append(packet) -> None:
        recorder.record_block(SampleBlock(
            sequence=packet.sequence_id, timestamp_s=packet.timestamp_us / 1e6,
            sample_rate_hz=packet.sample_rate_hz, samples=packet.normalized_samples,
            source="profile_b_virtual_wire",
        ))
        if monitor is not None and packet.sequence_id % 18750 == 0:
            rss.append({"nominal_capture_s": packet.sample_index_start / 48000,
                        "rss_bytes": monitor.memory_info().rss})

    wall = time.perf_counter()
    cpu = time.process_time()
    capture = capture_wire_session("SIMULATED", 86400000, on_packet=append)
    wave_report = None
    if recorder.total_samples:
        recorder.stop(termination_reason="completed" if capture["status"] == "PASSED" else "stream_interrupted")
        wave_report = verify_session_integrity(session_id, args.out)
    passed = capture["status"] == "PASSED" and wave_report and wave_report["status"] == "verified"
    report = {
        "status": "PASS" if passed else "FAIL", "timestamp_utc": started, "git_sha": get_git_commit_sha(),
        "environment": {"os": platform.platform(), "python": platform.python_version()},
        "source_type": "SIMULATED_PROFILE_B", "dataset_id": "canonical-loopback-ramp",
        "device_uid": None, "simulated": True, "wall_s": time.perf_counter() - wall,
        "cpu_s": time.process_time() - cpu, "wire": capture, "wav_integrity": wave_report, "rss": rss,
    }
    (args.out / "wire_benchmark.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "rss"}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
