
"""Recheck local MurmurMIL artifact hashes and TorchScript/weights parity on CPU."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research/ml"))

from ausculta_ml.model import MurmurMIL
import torch


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = ROOT / "research/ml/records/af_murmur_mil_1.0/verification_report.json"
    hashes = json.loads(evidence.read_text(encoding="utf-8"))["files_checked"]
    actual = {}
    for name in ("weights.pt", "murmur_mil_cpu.pt", "manifest.json"):
        with (args.artifact_dir / name).open("rb") as file:
            actual[name] = hashlib.file_digest(file, "sha256").hexdigest()
        if actual[name] != hashes[name]["sha256"]:
            raise ValueError(f"Local artifact hash differs from recorded verification: {name}")

    manifest = json.loads((args.artifact_dir / "manifest.json").read_text(encoding="utf-8"))
    eager = MurmurMIL().eval()
    eager.load_state_dict(torch.load(args.artifact_dir / "weights.pt", map_location="cpu", weights_only=True))
    traced = torch.jit.load(str(args.artifact_dir / "murmur_mil_cpu.pt"), map_location="cpu").eval()
    rate = manifest["sample_rate"]
    bins = torch.fft.rfftfreq(manifest["stft_n_fft"], d=1 / rate)
    count = int(((bins >= manifest["band_low_hz"]) & (bins <= manifest["band_high_hz"])).sum())
    frames = round(manifest["crop_seconds"] * rate / manifest["stft_hop"])
    inputs = torch.randn((2, manifest["max_recordings"], 1, count, frames),
                         generator=torch.Generator().manual_seed(42))
    mask = torch.tensor([[True, True, True, True], [True, False, False, False]])
    with torch.inference_mode():
        baseline = eager(inputs, mask)
        traced(inputs, mask)
        elapsed_ms = []
        for _ in range(5):
            start = time.perf_counter()
            inference = traced(inputs, mask)
            elapsed_ms.append((time.perf_counter() - start) * 1000)
        delta = float((inference - baseline).abs().max())
        altered = inputs.clone()
        altered[1, 1:] += 10.0
        mask_error = abs(float((traced(altered, mask) - inference)[1]))
    passed = delta < 1e-5 and mask_error < 1e-5 and bool(torch.isfinite(inference).all())
    report = {
        "status": "PASS" if passed else "FAIL", "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {"platform": platform.platform(), "torch": torch.__version__},
        "model_id": manifest["model_version"], "task": "MURMUR_RESEARCH_CLASSIFICATION",
        "validated_scope": "CPU artifact parity and masked aggregation on deterministic synthetic tensors",
        "device_uid": None, "simulated": True, "dataset_id": "tensor-fixture-42",
        "artifact_sha256": actual, "input_tensor_shape": list(inputs.shape),
        "max_absolute_eager_trace_delta": delta, "masked_recording_invariance_delta": mask_error,
        "warm_cpu_batch_ms": elapsed_ms, "research_only": True,
    }
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
