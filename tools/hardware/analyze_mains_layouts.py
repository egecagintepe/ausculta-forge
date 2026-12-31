#!/usr/bin/env python3
"""AuscultaForge — 50 Hz Mains Interference Layout Analyzer (WP3).

Analyzes raw (notch OFF) recordings for layouts ``R0-T0``, ``R1-T0``, and ``R1-T1``:
- Skips the first 1.0 s startup transient.
- Uses a 4 s Welch window (``nperseg = 4 * sr``, df = 0.25 Hz).
- Compares 48.5-51.5 Hz peak against the median of [42-47.5, 52.5-58] Hz (dB prominence),
  plus 100 Hz (98.5-101.5 vs [92-97.5, 102.5-108]) and 150 Hz harmonics.
- Computes cable effect = ``R1-T0 - R0-T0`` and reference effect = ``R1-T1 - R1-T0``
  using layout medians and repeat ranges; marks ``INCONCLUSIVE`` if ``|diff| < repeat_range``.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Optional

import numpy as np
from scipy.signal import welch
import soundfile as sf

LAYOUT_NAMES = ("R0-T0", "R1-T0", "R1-T1")


def analyze_single_mains_signal(sig: np.ndarray, sr: int, *, skip_s: float = 1.0, window_s: float = 4.0) -> dict[str, Any]:
    """Compute 50/100/150 Hz narrowband prominence over local background (notch OFF)."""
    arr = np.asarray(sig, dtype=np.float64)
    start = int(round(skip_s * sr))
    steady = arr[start:] if arr.size > start + 256 else arr
    if steady.size < int(round(window_s * sr)):
        return {
            "status": "NOT_COMPUTABLE",
            "reason": f"Signal after {skip_s}s skip ({steady.size / max(sr, 1):.2f}s) shorter than {window_s}s Welch window",
            "df_hz": None,
            "prominence_50hz_db": None,
            "prominence_100hz_db": None,
            "prominence_150hz_db": None,
        }

    nperseg = int(round(window_s * sr))
    freqs, psd = welch(steady, fs=sr, window="hann", nperseg=nperseg, noverlap=nperseg // 2)
    df_hz = float(freqs[1] - freqs[0]) if freqs.size > 1 else None

    def _prom_db(center: float) -> Optional[float]:
        pk_mask = (freqs >= center - 1.5) & (freqs <= center + 1.5)
        bg_mask = (
            ((freqs >= center - 8.0) & (freqs <= center - 2.5))
            | ((freqs >= center + 2.5) & (freqs <= center + 8.0))
        )
        if not np.any(pk_mask) or not np.any(bg_mask):
            return None
        pk_val = float(np.max(psd[pk_mask]))
        bg_med = float(np.median(psd[bg_mask]))
        if bg_med <= 1e-30 or pk_val <= 1e-30:
            return None
        return round(float(10.0 * math.log10(pk_val / bg_med)), 3)

    return {
        "status": "COMPUTED",
        "df_hz": round(df_hz, 4) if df_hz is not None else None,
        "nperseg": nperseg,
        "skip_s": skip_s,
        "notch_enabled": False,
        "prominence_50hz_db": _prom_db(50.0),
        "prominence_100hz_db": _prom_db(100.0),
        "prominence_150hz_db": _prom_db(150.0),
    }


def _summarize_layout(entries: list[dict[str, Any]]) -> dict[str, Any]:
    if not entries:
        return {"status": "NOT_EXECUTED", "count": 0, "median_50hz_db": None, "range_50hz_db": None, "repeats": []}
    vals = [e["prominence_50hz_db"] for e in entries if e["status"] == "COMPUTED" and e["prominence_50hz_db"] is not None]
    if not vals:
        return {"status": "NOT_COMPUTABLE", "count": len(entries), "median_50hz_db": None, "range_50hz_db": None, "repeats": entries}
    return {
        "status": "COMPUTED",
        "count": len(vals),
        "median_50hz_db": round(float(np.median(vals)), 3),
        "range_50hz_db": round(float(max(vals) - min(vals)), 3),
        "min_50hz_db": round(float(min(vals)), 3),
        "max_50hz_db": round(float(max(vals)), 3),
        "repeats": entries,
    }


def _compare_pair(a: dict[str, Any], b: dict[str, Any], label: str) -> dict[str, Any]:
    """Compute b - a median difference and mark INCONCLUSIVE if |diff| < combined max repeat range."""
    if a["status"] != "COMPUTED" or b["status"] != "COMPUTED":
        return {"comparison": label, "status": "NOT_EXECUTED", "diff_db": None, "repeat_range_db": None}
    diff = float(b["median_50hz_db"] - a["median_50hz_db"])
    rep_range = float(max(a["range_50hz_db"], b["range_50hz_db"]))
    status = "INCONCLUSIVE" if abs(diff) < rep_range else "RESOLVED"
    return {
        "comparison": label,
        "status": status,
        "diff_db": round(diff, 3),
        "repeat_range_db": round(rep_range, 3),
    }


def analyze_mains_layouts_dir(layouts_dir: Path) -> dict[str, Any]:
    """Analyze ``R0-T0``, ``R1-T0``, and ``R1-T1`` subdirectories containing raw WAV repeats."""
    layouts_dir = Path(layouts_dir)
    layout_results: dict[str, Any] = {}
    for name in LAYOUT_NAMES:
        sub = layouts_dir / name
        wavs = sorted(sub.glob("*.wav")) if sub.is_dir() else []
        entries = []
        for w in wavs:
            data, sr = sf.read(str(w), dtype="float64", always_2d=False)
            if data.ndim > 1:
                data = data.mean(axis=1)
            res = analyze_single_mains_signal(data, int(sr))
            res["file"] = w.name
            entries.append(res)
        layout_results[name] = _summarize_layout(entries)

    return {
        "schema_version": "1.0.0",
        "notch_enabled": False,
        "welch_window_s": 4.0,
        "skip_s": 1.0,
        "layouts": layout_results,
        "effects": {
            "cable_effect_R1T0_minus_R0T0": _compare_pair(layout_results["R0-T0"], layout_results["R1-T0"], "R1-T0 - R0-T0"),
            "reference_effect_R1T1_minus_R1T0": _compare_pair(layout_results["R1-T0"], layout_results["R1-T1"], "R1-T1 - R1-T0"),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze 50 Hz mains interference across R0-T0 / R1-T0 / R1-T1 layouts.")
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    res = analyze_mains_layouts_dir(args.input_dir)
    text = json.dumps(res, indent=2, ensure_ascii=False)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
