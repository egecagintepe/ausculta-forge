
"""Build the portable G3 core and gate clean endurance, fault telemetry and recovery."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[4]
CANDIDATE = Path(__file__).resolve().parents[1]
C_CORE = ROOT / "tools/protocol_lab/c"


def clean(result: dict, samples: int) -> bool:
    return (
        result["completed"] == result["stop_ack"] == 1
        and result["samples_received"] == result["ack_generated"] == result["ack_queued"] == samples
        and result["audio_frames"] == samples // 256
        and (result["min_ts_step_us"], result["max_ts_step_us"]) == (5333, 5334)
        and all(result[k] == 0 for k in (
            "crc_bad", "seq_gap_events", "seq_dups", "index_discontinuities", "ts_regressions", "payload_errors",
            "ack_dropped", "ack_stop_reason", "ack_error_code", "transport_faults", "status_regressions",
        ))
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        sim = Path(work) / "g3_sim.exe"
        subprocess.run(
            [args.cc, "-O2", "-Wall", "-Wextra", "-Werror",
             "-I", str(CANDIDATE / "components/g1/include"), "-I", str(C_CORE / "include"),
             str(CANDIDATE / "tests/g3_endurance_sim.c"), str(CANDIDATE / "components/g1/g1.c"),
             str(CANDIDATE / "components/g1/acquisition.c"), str(C_CORE / "src/packet_framing.c"),
             "-o", str(sim)], check=True,
        )
        cases = {
            "nominal_1800": [],
            "short_stall": ["--target", "480000", "--stall-period-s", "1", "--stall-ms", "20"],
            "overload": ["--target", "480000", "--stall-period-s", "1", "--stall-ms", "500", "--recover"],
            "dma_fault": ["--target", "480000", "--mic-fault-block", "20", "--recover"],
            "usb_fault": ["--target", "480000", "--usb-fault-s", "1", "--recover"],
            "missing_stop": ["--target", "48000", "--no-stop", "--recover"],
        }
        reports = {name: json.loads(subprocess.check_output([str(sim), *options], text=True))
                   for name, options in cases.items()}
    checks = {
        "nominal_1800": clean(reports["nominal_1800"]["session"], 86400000),
        "short_stall": clean(reports["short_stall"]["session"], 480000)
        and reports["short_stall"]["session"]["stalls"] > 0,
        "overload": reports["overload"]["session"]["index_missing"] > 0
        and reports["overload"]["session"]["flag_discontinuity_frames"] > 0,
        "dma_fault": reports["dma_fault"]["session"]["errors_rx"] > 0,
        "usb_fault": reports["usb_fault"]["session"]["transport_faults"] == 1,
        "missing_stop": reports["missing_stop"]["session"]["timed_out"] == 1,
    }
    for case in ("overload", "dma_fault", "usb_fault", "missing_stop"):
        checks[case + "_recovery"] = clean(reports[case]["recovery"], 512000)
    passed = all(checks.values())
    with args.output.open("x", encoding="utf-8") as file:
        json.dump({"status": "PASS" if passed else "FAIL", "scope": "virtual-time model",
                   "checks": checks, "reports": reports}, file, indent=2)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
