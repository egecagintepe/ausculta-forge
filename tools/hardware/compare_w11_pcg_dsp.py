
"""Compare frozen DSP candidates against paired playback and captured WAVs."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "software")]

from pcg_core.metrology.w11_suite import bandpass_filter, load_wav_float, sha256_file
from pcg_core.segmentation.validation.matching import match_events_one_to_one
from tools.hardware.run_phantom_pcg_experiment import compute_shannon_envelope

FS = 4000
FFT = 1024
BAND = (20, 500)


def read(path: Path) -> np.ndarray:
    rate, x = load_wav_float(path)
    factor = math.gcd(rate, FS)
    samples = signal.resample_poly(x, FS // factor, rate // factor)
    if len(samples) < 4 * FS or not np.isfinite(samples).all():
        raise ValueError(f"Expected at least 4 seconds of finite samples in {path}")
    return samples


def align(ref: np.ndarray, cap: np.ndarray) -> tuple[np.ndarray, np.ndarray, int, int]:
    # One lag per capture for all variants, with a fixed delay range and startup mask.
    r, y = (bandpass_filter(v, FS, *BAND) for v in (ref, cap))
    search = FS
    offset = search + FS // 2
    length = min(len(r) - offset, len(y) - offset - search, 4 * FS)
    if length <= FS:
        raise ValueError("Insufficient overlap for the fixed alignment window.")
    template = r[offset:offset + length]
    search_region = y[offset - search:offset + length + search]
    dots = signal.correlate(search_region, template, mode="valid")
    energy = signal.fftconvolve(search_region ** 2, np.ones(length), mode="valid")
    ncc = dots / np.sqrt(np.maximum(energy * np.dot(template, template), 1e-30))
    if np.max(np.abs(ncc)) < 0.01:
        raise ValueError("Alignment correlation is indeterminate.")
    peak = int(np.argmax(np.abs(ncc)))
    lag = peak - search
    start = max(FS // 2, FS // 2 - lag)
    stop = min(len(ref), len(cap) - lag) - FS // 4
    return ref[start:stop], cap[start + lag:stop + lag], lag, start


def spectral_floor(x: np.ndarray, quantile: float) -> np.ndarray:
    _, _, z = signal.stft(bandpass_filter(x, FS, *BAND), FS, nperseg=FFT)
    return np.quantile(np.abs(z) ** 2, quantile, axis=1)


def transform(x: np.ndarray, floor: np.ndarray | None, correction: np.ndarray,
              method: str) -> np.ndarray:
    if method == "raw":
        return x
    band = bandpass_filter(x, FS, *BAND)
    if method == "bandpass":
        return band
    _, _, z = signal.stft(band, FS, nperseg=FFT)
    if method == "relative_compensation":
        z *= correction[:, None]
    else:
        power = np.abs(z) ** 2
        assert floor is not None
        z *= np.sqrt(np.maximum(1 - floor[:, None] / np.maximum(power, 1e-20), 0.05))
    return signal.istft(z, FS, nperseg=FFT)[1][:len(x)]


def metrics(ref: np.ndarray, cap: np.ndarray, quiet: np.ndarray | None, annotations: dict | None) -> dict:
    r = ref - np.mean(ref)
    y = cap - np.mean(cap)
    dot = float(r @ y)
    norm = float(np.linalg.norm(r) * np.linalg.norm(y))
    gain = dot / max(float(r @ r), 1e-20)
    fit = gain * r
    ser = 10 * np.log10(max(np.mean(fit ** 2), 1e-20) / max(np.mean((fit - y) ** 2), 1e-20))
    f, pxy = signal.csd(r, y, FS, nperseg=FFT)
    f, cxy = signal.coherence(r, y, FS, nperseg=FFT)
    select = (f >= BAND[0]) & (f <= BAND[1]) & np.isfinite(cxy)
    noise = None if quiet is None else float(np.mean(bandpass_filter(quiet, FS, *BAND) ** 2))
    total = float(np.mean(bandpass_filter(y, FS, *BAND) ** 2))
    snr = float(10 * np.log10((total - noise) / noise)) if noise and total > noise else None
    _, ref_detector = compute_shannon_envelope(ref, FS)
    _, cap_detector = compute_shannon_envelope(cap, FS)
    labels = sorted((t, label) for label, times in (annotations or {}).items() for t in times)
    source = [t for t, _ in labels] if annotations is not None else [p["time_s"] for p in ref_detector]
    candidates = [p["time_s"] for p in cap_detector]
    matches, extra, missed = match_events_one_to_one(candidates, source, 0.08)
    return {
        "signed_ncc": dot / norm if norm else None, "polarity": int(np.sign(dot)),
        "reference_fit_ser_db": float(ser), "quiet_baseline_snr_db_20_500": snr,
        "coherence_20_500": float(np.mean(cxy[select])) if np.any(select) else None,
        "cross_phase_rad": [[float(a), float(b)] for a, b in zip(f[select], np.angle(pxy[select]))],
        "events": {
            "reference_basis": "annotated_reference" if annotations is not None else "reference_envelope_peaks",
            "matched": len(matches), "extra": len(extra), "missed": len(missed),
            "precision": len(matches) / len(candidates) if candidates else None,
            "recall": len(matches) / len(source) if source else None,
            "mean_absolute_timing_error_ms": float(np.mean([abs(dt) for _, _, dt in matches]) * 1000)
            if matches else None,
            "annotated_onset_coverage": {
                label: {"annotated": len(times), "matched": sum(labels[j][1] == label for _, j, _ in matches)}
                for label, times in (annotations or {}).items()
            },
        },
    }


def evaluate(manifest: Path) -> dict:
    spec = json.loads(manifest.read_text(encoding="utf-8"))
    pairs = []
    capture_hashes = set()
    quiet_hashes = {"development": set(), "held_out": set()}
    groups = {"development": set(), "held_out": set()}

    def verified(entry: dict) -> Path:
        path = manifest.parent / entry["path"]
        if sha256_file(path) != entry["sha256"].lower():
            raise ValueError(f"SHA-256 mismatch: {path}")
        return path

    for row in spec["pairs"]:
        group = row["split"]
        other = "held_out" if group == "development" else "development"
        capture_hash = row["capture"]["sha256"].lower()
        if capture_hash in capture_hashes or row["group"] in groups[other]:
            raise ValueError("Repeated capture or acquisition group shared across partitions.")
        capture_hashes.add(capture_hash)
        groups[group].add(row["group"])
        ref, cap, lag, offset = align(read(verified(row["reference"])), read(verified(row["capture"])))
        quiet = None
        if row.get("quiet"):
            quiet_hash = row["quiet"]["sha256"].lower()
            if quiet_hash in quiet_hashes[other]:
                raise ValueError("A quiet capture is shared across partitions.")
            quiet_hashes[group].add(quiet_hash)
            quiet = read(verified(row["quiet"]))
        annotations = row.get("reference_onsets_s")
        if annotations is not None:
            annotations = {label: [t - offset / FS for t in annotations.get(label, [])
                                   if 0 <= t - offset / FS < len(ref) / FS] for label in ("S1", "S2")}
        pairs.append((row, ref, cap, quiet, lag, annotations))
    if not all(groups.values()):
        raise ValueError("Provide separate development and held-out acquisition groups.")

    ratios, quiet_profiles = [], []
    for row, ref, cap, quiet, *_ in pairs:
        if row["split"] == "development":
            if quiet is not None:
                quiet_profiles.append(spectral_floor(quiet, 0.50))
            f, px = signal.welch(ref, FS, nperseg=FFT)
            _, py = signal.welch(cap, FS, nperseg=FFT)
            ratio = np.sqrt((px / max(np.sum(px), 1e-20) + 1e-5) / (py / max(np.sum(py), 1e-20) + 1e-5))
            ratios.append(np.where((f >= BAND[0]) & (f <= BAND[1]), np.clip(ratio, 0.25, 4), 1))
    correction = np.median(ratios, axis=0)
    stationary_floor = np.median(quiet_profiles, axis=0) if quiet_profiles else None
    output = []
    for row, ref, cap, quiet, lag, annotations in pairs:
        if row["split"] != "held_out":
            continue
        variants = ("raw", "bandpass", "spectral_self_floor", "stationary_quiet_floor", "relative_compensation")
        results = {}
        self_floor = spectral_floor(cap, 0.10)
        for variant in variants:
            if stationary_floor is None and variant == "stationary_quiet_floor":
                continue
            floor = self_floor if variant == "spectral_self_floor" else stationary_floor
            y = transform(cap, floor, correction, variant)
            q = transform(quiet, floor, correction, variant) if quiet is not None else None
            results[variant] = metrics(ref, y, q, annotations)
        output.append({"capture": row["capture"], "group": row["group"],
                       "alignment_lag_ms": lag * 1000 / FS, "results": results})
    return {"scope": spec["scope"], "manifest_sha256": sha256_file(manifest),
            "evaluation_rate_hz": FS, "development_groups": sorted(groups["development"]),
            "held_out": output, "relative_compensation_gains": correction.tolist()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = evaluate(args.manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(results, file, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
