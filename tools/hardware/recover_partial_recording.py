
"""Export complete samples from a stopped, incomplete desktop recording."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "software"))

from pcg_core.recording import recover_partial_audio


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions-dir", type=Path, required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--output", type=Path, required=True, help="Fresh WAV path for the incomplete copy")
    args = parser.parse_args()
    print(json.dumps(recover_partial_audio(args.session_id, args.sessions_dir, args.output), indent=2))


if __name__ == "__main__":
    main()
