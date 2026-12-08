
"""Benchmark the desktop float-WAV recorder with a deterministic 48 kHz virtual source."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "software"))

from pcg_core.experiment import get_git_commit_sha
from pcg_core.models import SampleBlock
from pcg_core.recording import SessionRecorder, verify_session_integrity


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        from psutil import Process
        proc = Process()
    except ImportError:
        proc = None

    recorder = SessionRecorder(args.out)
    sample_rate = 48000
    frames = 337500
    pcm = ((np.arange(256, dtype=np.float32) - 128) / 8388608).astype(np.float32)
    started = datetime.now(timezone.utc).isoformat()
    rss_history = []
    sid = recorder.start(source="desktop_virtual_soak", acquisition_mode="simulation")
    wall = time.perf_counter()
    cpu = time.process_time()
    for frame in range(frames):
        recorder.record_block(SampleBlock(
            sequence=frame, timestamp_s=frame * 256 / sample_rate, sample_rate_hz=sample_rate,
            samples=pcm, source="desktop_virtual_soak",
        ))
        if proc is not None and frame % 18750 == 0:
            rss_history.append({"nominal_capture_s": frame * 256 / sample_rate, "rss_bytes": proc.memory_info().rss})
    meta = recorder.stop()
    elapsed = time.perf_counter() - wall
    verification = verify_session_integrity(sid, args.out)
    passed = verification["status"] == "verified" and meta.total_samples == 86400000 and meta.stream_quality["is_healthy"]
    wav_bytes = (args.out / sid / "raw.wav").stat().st_size
    report = {
        "status": "PASS" if passed else "FAIL", "timestamp_utc": started, "git_sha": get_git_commit_sha(),
        "environment": {"os": platform.platform(), "python": platform.python_version(), "numpy": np.__version__},
        "source_type": "SIMULATED_SAMPLE_BLOCKS", "dataset_id": "signed-24bit-scaled-ramp",
        "device_uid": None, "simulated": True, "frames": frames, "samples": meta.total_samples,
        "duration_nominal_s": meta.duration_s, "wall_s": elapsed, "cpu_s": time.process_time() - cpu,
        "wav_bytes": wav_bytes, "bytes_per_second_including_finalization": wav_bytes / elapsed,
        "rss": rss_history, "integrity": verification, "stream_quality": meta.stream_quality,
        "wire_crc_scope": "Use the separately recorded Profile B wire and G3 C-core verification.",
    }
    (args.out / "benchmark.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "rss"}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
