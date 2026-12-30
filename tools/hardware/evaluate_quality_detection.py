#!/usr/bin/env python3
"""Non-destructive quality detection evaluation (WP5).

Generates derived artifact copies (clipping, 3-6 s attenuation, 50 Hz hum) from clean
parent recordings, splits calibration/test strictly by PARENT RECORDING (never leaking
same-session repeats across splits), and reports per-class TP/FN/FP/TN, recall, and FPR
(``NOT_COMPUTABLE`` when denominator is 0). Separates ``digital_injected`` and ``physical``
tables and preserves ``docs/lab/2026-12-08/contact_loss_offline_evaluation.json`` untouched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Optional

import numpy as np
from scipy.signal import welch

REPO_ROOT = Path(__file__).resolve().parents[2]
PRESERVED_OFFLINE_EVAL_PATH = REPO_ROOT / "docs/lab/2026-12-08/contact_loss_offline_evaluation.json"


def _safe_rate(num: int, den: int) -> Any:
    if den <= 0:
        return "NOT_COMPUTABLE"
    return round(float(num / den), 4)


def detect_artifact_flags(sig: np.ndarray, sr: int) -> dict[str, Any]:
    """Evaluate clipping, 3-6 s / mid attenuation, and 50 Hz hum with >=1 Hz PSD resolution."""
    arr = np.asarray(sig, dtype=np.float64)
    near_clip_pct = float(100.0 * np.sum(np.abs(arr) >= 0.98) / max(1, len(arr)))
    w = max(1, sr // 2)
    win_rms = [float(np.sqrt(np.mean(arr[k : k + w] ** 2))) for k in range(0, len(arr) - w + 1, w)]
    min_to_med = (min(win_rms) / max(float(np.median(win_rms)), 1e-12)) if win_rms else 1.0

    # Ensure frequency resolution <= 1.0 Hz when signal length allows
    nperseg = min(len(arr), max(256, int(round(sr))))
    if len(arr) >= 64:
        freqs, psd = welch(arr, fs=sr, nperseg=nperseg)
        hum_band = (freqs >= 48.0) & (freqs <= 52.0)
        tot_band = (freqs >= 20.0) & (freqs <= 500.0)
        tot_sum = float(np.sum(psd[tot_band]))
        if np.any(hum_band) and tot_sum > 1e-18:
            hum_ratio = float(np.sum(psd[hum_band]) / tot_sum)
            hum_computable = True
        else:
            hum_ratio = 0.0
            hum_computable = False
    else:
        hum_ratio = 0.0
        hum_computable = False

    return {
        "clipping": near_clip_pct >= 0.05,
        "attenuation": min_to_med < 0.25,
        "hum_50hz": bool(hum_computable and hum_ratio >= 0.20),
        "hum_50hz_computable": hum_computable,
        "near_clip_pct": round(near_clip_pct, 4),
        "min_to_median_rms": round(min_to_med, 4),
        "hum_50hz_ratio": round(hum_ratio, 4) if hum_computable else None,
    }


def make_derived_artifacts(
    parent_sig: np.ndarray,
    sr: int,
    *,
    attenuation_factor: float = 0.10,
    hum_amp: float = 0.12,
    clip_gain: float = 4.0,
) -> dict[str, Optional[np.ndarray]]:
    """Build non-destructive derived copies; exclude clipping copy if parent is already clipped."""
    arr = np.asarray(parent_sig, dtype=np.float64)
    already_clipped = float(100.0 * np.sum(np.abs(arr) >= 0.98) / max(1, len(arr))) >= 0.05

    clipped_copy = None if already_clipped else np.clip(arr * clip_gain, -1.0, 1.0)

    atten_copy = arr.copy()
    i0 = min(len(atten_copy), int(round(3.0 * sr)))
    i1 = min(len(atten_copy), int(round(6.0 * sr)))
    if i1 <= i0:
        i0, i1 = len(atten_copy) // 3, (2 * len(atten_copy)) // 3
    atten_copy[i0:i1] *= attenuation_factor

    t = np.arange(len(arr), dtype=np.float64) / float(sr)
    hum_copy = np.clip(arr + hum_amp * np.sin(2.0 * np.pi * 50.0 * t), -1.0, 1.0)

    return {
        "clean": arr.copy(),
        "clipping": clipped_copy,
        "attenuation": atten_copy,
        "hum_50hz": hum_copy,
    }


def _confusion_table(records: list[dict[str, Any]], cls: str) -> dict[str, Any]:
    tp = fn = fp = tn = 0
    for rec in records:
        y_true = bool(rec["truth"] == cls)
        y_pred = bool(rec["pred"][cls])
        if y_true and y_pred:
            tp += 1
        elif y_true and not y_pred:
            fn += 1
        elif not y_true and y_pred:
            fp += 1
        else:
            tn += 1
    return {
        "TP": tp,
        "FN": fn,
        "FP": fp,
        "TN": tn,
        "recall": _safe_rate(tp, tp + fn),
        "fpr": _safe_rate(fp, fp + tn),
    }


def evaluate_digital_and_physical(
    parents: list[dict[str, Any]],
    *,
    physical_records: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Evaluate quality detection split strictly by ``parent_id``."""
    unique_parents = sorted({p["parent_id"] for p in parents})
    # Deterministic parent-level split: first half calibration, second half test
    split_idx = max(1, len(unique_parents) // 2) if len(unique_parents) > 1 else 0
    cal_ids = set(unique_parents[:split_idx])
    test_ids = set(unique_parents[split_idx:]) if len(unique_parents) > 1 else set(unique_parents)

    eval_rows: list[dict[str, Any]] = []
    excluded_clipping_parents: list[str] = []

    for p in parents:
        pid = p["parent_id"]
        split = "test" if pid in test_ids else "calibration"
        sr = int(p["sample_rate_hz"])
        variants = make_derived_artifacts(np.asarray(p["signal"], dtype=np.float64), sr)
        if variants["clipping"] is None:
            excluded_clipping_parents.append(pid)
        for label, sig in variants.items():
            if sig is None:
                continue
            eval_rows.append({
                "parent_id": pid,
                "split": split,
                "source_type": "digital_injected",
                "truth": label,
                "independent_parent_note": p.get("independence_note", ""),
                "pred": detect_artifact_flags(sig, sr),
            })

    test_rows = [r for r in eval_rows if r["split"] == "test"]
    cal_rows = [r for r in eval_rows if r["split"] == "calibration"]
    classes = ("clipping", "attenuation", "hum_50hz")

    digital_tables = {
        "calibration_split": {c: _confusion_table(cal_rows, c) for c in classes},
        "test_split": {c: _confusion_table(test_rows, c) for c in classes},
        "excluded_already_clipped_parents": excluded_clipping_parents,
        "independence_warning": (
            "Dec 2 Stage D 10x repeats share one physical session/setup and MUST NOT be split "
            "as independent parent recordings."
        ),
    }

    phys_rows = physical_records or []
    physical_table = {
        "source_type": "physical",
        "record_count": len(phys_rows),
        "per_class": {c: _confusion_table(phys_rows, c) for c in classes} if phys_rows else {
            c: {"TP": 0, "FN": 0, "FP": 0, "TN": 0, "recall": "NOT_COMPUTABLE", "fpr": "NOT_COMPUTABLE"}
            for c in classes
        },
    }

    preserved_ref: dict[str, Any] = {"path": str(PRESERVED_OFFLINE_EVAL_PATH), "exists": PRESERVED_OFFLINE_EVAL_PATH.is_file()}
    if PRESERVED_OFFLINE_EVAL_PATH.is_file():
        preserved_ref["sha256"] = hashlib.sha256(PRESERVED_OFFLINE_EVAL_PATH.read_bytes()).hexdigest()

    return {
        "schema_version": "1.0.0",
        "calibration_parent_ids": sorted(cal_ids),
        "test_parent_ids": sorted(test_ids),
        "digital_injected": digital_tables,
        "physical": physical_table,
        "preserved_offline_contact_loss_eval": preserved_ref,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="WP5 non-destructive quality detection evaluator.")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "docs/review/quality_detection_wp5.json")
    args = parser.parse_args()
    # Offline smoke with empty physical table if run standalone without parent WAV args
    res = evaluate_digital_and_physical([])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
