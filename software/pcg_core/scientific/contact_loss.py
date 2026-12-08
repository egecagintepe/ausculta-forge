
"""Candidate detector for short attenuation followed by contact recovery."""

from __future__ import annotations

import numpy as np
from scipy import signal


def contact_loss_intervals(
    samples: np.ndarray, sample_rate: int, *, ratio: float, minimum_s: float,
    window_s: float = 0.1, baseline_s: float = 1.0, minimum_baseline: float = 1e-4,
) -> list[tuple[float, float]]:
    """Compare cardiac-band RMS with a steady interval before and after each dip."""
    x = np.asarray(samples, dtype=np.float64)
    if x.ndim != 1 or not np.isfinite(x).all() or sample_rate <= 1000:
        raise ValueError("Expected finite mono samples at a rate above 1000 Hz.")
    if not 0 < ratio < 1 or min(minimum_s, window_s, baseline_s, minimum_baseline) <= 0:
        raise ValueError("Invalid contact-loss parameters.")
    width = max(1, round(sample_rate * window_s))
    edge = max(1, round(baseline_s / window_s))
    windows = len(x) // width
    if windows <= 2 * edge:
        return []
    sos = signal.butter(4, (20, 500), btype="bandpass", fs=sample_rate, output="sos")
    band = signal.sosfiltfilt(sos, x[:windows * width]).reshape(windows, width)
    rms = np.sqrt(np.mean(band ** 2, axis=1))
    # A quiet file has no established contact. Use a robust level from the flanks
    # of each candidate interval to require both a drop and a subsequent recovery.
    threshold = ratio * max(minimum_baseline, float(np.quantile(rms, 0.75)))
    changes = np.flatnonzero(np.diff(np.r_[False, rms < threshold, False]))
    intervals = []
    for start, end in zip(changes[::2], changes[1::2]):
        duration = (end - start) * width / sample_rate
        if start < edge or end + edge > windows or duration < minimum_s:
            continue
        baseline = min(np.mean(rms[start - edge:start]), np.mean(rms[end:end + edge]))
        if baseline > minimum_baseline and np.mean(rms[start:end]) < ratio * baseline:
            intervals.append((start * width / sample_rate, end * width / sample_rate))
    return intervals
