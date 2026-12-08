
"""Fit a contact-loss threshold on development subjects and score held-out subjects."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "software"))

from pcg_core.metrology.w11_suite import load_wav_float, sha256_file
from pcg_core.scientific.contact_loss import contact_loss_intervals
from pcg_core.scientific.signal_quality import assess_signal_quality


def confusion(labels: np.ndarray, predictions: np.ndarray) -> dict:
    tp = int(np.sum(labels & predictions))
    fn = int(np.sum(labels & ~predictions))
    fp = int(np.sum(~labels & predictions))
    tn = int(np.sum(~labels & ~predictions))
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / (tp + fn), false_positive_rate=fp / (tn + fp))


def evaluate(dataset: Path) -> dict:
    cohorts = {"development": [], "held_out": []}
    provenance = {"development": [], "held_out": []}
    observed = set()
    for path in sorted(dataset.glob("*_AV.wav")):
        subject = path.stem.split("_")[0]
        if subject in observed:
            raise ValueError(f"Duplicate subject: {subject}")
        observed.add(subject)
        rate, samples = load_wav_float(path)
        if len(samples) < 8 * rate:
            continue
        x = samples[:8 * rate]
        bucket = int(hashlib.sha256(subject.encode()).hexdigest()[:8], 16) % 4
        cohort = "held_out" if bucket == 0 else "development"
        provenance[cohort].append({"subject": subject, "file": path.name, "sha256": sha256_file(path)})
        cohorts[cohort].append((rate, x, None))
        for duration in (0.5, 0.8, 1.2):
            perturbed = x.copy()
            start = 3.2
            span = slice(round(start * rate), round((start + duration) * rate))
            perturbed[span] *= 0.10
            cohorts[cohort].append((rate, perturbed, (start, start + duration)))

    if not all(cohorts.values()):
        raise ValueError("Both subject-disjoint cohorts need usable recordings.")

    def score(cases: list, params: dict | None) -> dict:
        labels, predictions = [], []
        missed_localizations = 0
        for rate, samples, injected in cases:
            labels.append(injected is not None)
            if params is None:
                predictions.append(bool(assess_signal_quality(samples, rate).morphology_evidence["is_silent"]))
                continue
            intervals = contact_loss_intervals(samples, rate, **params)
            if injected is None:
                predictions.append(bool(intervals))
            else:
                hit = any(min(end, injected[1]) - max(start, injected[0]) >= (injected[1]-injected[0]) / 2
                          for start, end in intervals)
                predictions.append(hit)
                missed_localizations += int(bool(intervals) and not hit)
        result = confusion(np.array(labels), np.array(predictions))
        return {**result, "missed_localizations_with_unmatched_alerts": missed_localizations}

    candidates = []
    for ratio in (0.2, 0.3, 0.4, 0.5):
        for minimum in (0.3, 0.4, 0.5):
            params = {"ratio": ratio, "minimum_s": minimum}
            candidates.append((params, score(cohorts["development"], params)))
    config, dev = max(candidates, key=lambda row: (row[1]["recall"] - row[1]["false_positive_rate"],
                                                  -row[1]["false_positive_rate"]))
    return {
        "scope": "CirCor source recordings with synthetic attenuation. Background files have no injected event.",
        "status": "OFFLINE_CANDIDATE_PHYSICAL_VALIDATION_PENDING",
        "config": config, "provenance": provenance, "development": dev,
        "held_out_baseline": score(cohorts["held_out"], None),
        "held_out_candidate": score(cohorts["held_out"], config),
        "injection": {"attenuation_amplitude_ratio": 0.10, "start_s": 3.2, "durations_s": [0.5, 0.8, 1.2]},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.dataset)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
