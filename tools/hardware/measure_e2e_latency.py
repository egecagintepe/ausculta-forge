#!/usr/bin/env python3
"""AuscultaForge — E2E Latency Measurement Tool (WP4).

Safety notice (BTL):
    PAM8403 speaker outputs are bridge-tied load (BTL). NEVER connect either PAM8403
    output terminal to a grounded oscilloscope probe or common ground!

Methodology:
- Silence prefix + short low-level calibration tone, repeated N times (default 10).
- Detection threshold calibrated from the silence prefix (mean + k * std).
- Counts false triggers occurring during silence prefixes.
- Records first threshold-crossing frame metadata:
  ``sequence_id``, ``sample_index_start``, ``timestamp_us``, ``perf_counter_ns``.
- Pluggable ``ExternalMarkerProvider`` + manual CSV import
  (columns: ``repeat,marker_latency_ms,marker_uncertainty_ms``).
- Without a common clock or external marker, strictly reports
  ``e2e_latency_status = "NOT_MEASURED"`` and labels software timing
  ``host_observed_lag_ms`` (never claiming physical DAC-to-ADC latency).
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Optional, Protocol, Sequence

import numpy as np

BTL_SAFETY_WARNING = (
    "BTL GUVENLIK UYARISI: PAM8403 hoparlor cikislari BTL (bridge-tied load) yapisindadir. "
    "PAM8403 cikis uclarini ASLA toprakli osiloskop probuna veya GND hattina baglamayin!"
)


class ExternalMarkerProvider(Protocol):
    """Optional external hardware marker source providing synchronized trigger latency."""

    def get_marker(self, repeat_index: int) -> Optional[dict[str, float]]:
        """Return ``{'marker_latency_ms': float, 'marker_uncertainty_ms': float}`` or None."""
        ...


@dataclass(slots=True)
class RepeatLatencyResult:
    repeat: int
    threshold_fs: float
    false_triggers_in_silence: int
    detected: bool
    first_crossing_sequence_id: Optional[int]
    first_crossing_sample_index_start: Optional[int]
    first_crossing_timestamp_us: Optional[int]
    first_crossing_perf_counter_ns: Optional[int]
    host_observed_lag_ms: Optional[float]
    marker_latency_ms: Optional[float] = None
    marker_uncertainty_ms: Optional[float] = None


def import_manual_marker_csv(csv_path: Path) -> dict[int, dict[str, float]]:
    """Load manual oscilloscope/external marker measurements keyed by 1-based repeat."""
    out: dict[int, dict[str, float]] = {}
    with Path(csv_path).open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rep = int(row["repeat"])
            out[rep] = {
                "marker_latency_ms": float(row["marker_latency_ms"]),
                "marker_uncertainty_ms": float(row.get("marker_uncertainty_ms", 0.0) or 0.0),
            }
    return out


def analyze_frame_sequence(
    frames: Sequence[dict[str, Any]],
    *,
    repeat: int,
    stimulus_start_perf_ns: int,
    silence_duration_s: float = 0.5,
    sample_rate_hz: int = 48000,
    sigma_mult: float = 8.0,
    min_threshold_fs: float = 0.005,
    marker: Optional[dict[str, float]] = None,
) -> RepeatLatencyResult:
    """Calibrate threshold from silence prefix, count false triggers, and locate first crossing."""
    silence_end_sample = int(round(silence_duration_s * sample_rate_hz))
    silence_peaks: list[float] = []
    for fr in frames:
        arr = np.abs(np.asarray(fr["samples"], dtype=np.float64))
        if int(fr["sample_index_start"]) < silence_end_sample:
            silence_peaks.append(float(np.max(arr)) if arr.size else 0.0)

    if silence_peaks:
        mu = float(np.mean(silence_peaks))
        sd = float(np.std(silence_peaks, ddof=1)) if len(silence_peaks) >= 2 else 0.0
        threshold = max(min_threshold_fs, mu + sigma_mult * max(sd, 1e-6))
    else:
        threshold = min_threshold_fs

    false_triggers = 0
    first_cross: Optional[dict[str, Any]] = None
    for fr in frames:
        arr = np.abs(np.asarray(fr["samples"], dtype=np.float64))
        peak = float(np.max(arr)) if arr.size else 0.0
        idx_start = int(fr["sample_index_start"])
        if peak >= threshold:
            if idx_start < silence_end_sample:
                false_triggers += 1
            elif first_cross is None:
                first_cross = fr

    if first_cross is None:
        return RepeatLatencyResult(
            repeat=repeat,
            threshold_fs=round(threshold, 6),
            false_triggers_in_silence=false_triggers,
            detected=False,
            first_crossing_sequence_id=None,
            first_crossing_sample_index_start=None,
            first_crossing_timestamp_us=None,
            first_crossing_perf_counter_ns=None,
            host_observed_lag_ms=None,
            marker_latency_ms=marker["marker_latency_ms"] if marker else None,
            marker_uncertainty_ms=marker["marker_uncertainty_ms"] if marker else None,
        )

    host_lag_ms = (int(first_cross["perf_counter_ns"]) - int(stimulus_start_perf_ns)) / 1_000_000.0
    return RepeatLatencyResult(
        repeat=repeat,
        threshold_fs=round(threshold, 6),
        false_triggers_in_silence=false_triggers,
        detected=True,
        first_crossing_sequence_id=int(first_cross["sequence_id"]),
        first_crossing_sample_index_start=int(first_cross["sample_index_start"]),
        first_crossing_timestamp_us=int(first_cross["timestamp_us"]),
        first_crossing_perf_counter_ns=int(first_cross["perf_counter_ns"]),
        host_observed_lag_ms=round(float(host_lag_ms), 3),
        marker_latency_ms=marker["marker_latency_ms"] if marker else None,
        marker_uncertainty_ms=marker["marker_uncertainty_ms"] if marker else None,
    )


def summarize_latency_repeats(
    results: Sequence[RepeatLatencyResult],
    *,
    is_simulated: bool = False,
) -> dict[str, Any]:
    """Summarize repeat results while strictly separating host lag from external marker E2E latency."""
    host_lags = [r.host_observed_lag_ms for r in results if r.detected and r.host_observed_lag_ms is not None]
    marker_lags = [r.marker_latency_ms for r in results if r.marker_latency_ms is not None]
    total_false = sum(r.false_triggers_in_silence for r in results)

    has_marker = len(marker_lags) > 0
    return {
        "schema_version": "1.0.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "is_simulated": is_simulated,
        "watermark": "SIMULATED" if is_simulated else "",
        "btl_safety_warning": BTL_SAFETY_WARNING,
        "repeats_total": len(results),
        "repeats_detected": sum(1 for r in results if r.detected),
        "false_triggers_total": total_false,
        "e2e_latency_status": "MEASURED_WITH_EXTERNAL_MARKER" if has_marker else "NOT_MEASURED",
        "e2e_latency_note": (
            "External synchronized marker provided."
            if has_marker
            else "No common hardware clock or external marker provided; host_observed_lag_ms is software timing ONLY."
        ),
        "host_observed_lag_ms_median": round(float(np.median(host_lags)), 3) if host_lags else None,
        "host_observed_lag_ms_range": round(float(max(host_lags) - min(host_lags)), 3) if len(host_lags) >= 2 else None,
        "marker_latency_ms_median": round(float(np.median(marker_lags)), 3) if marker_lags else None,
        "marker_latency_ms_range": round(float(max(marker_lags) - min(marker_lags)), 3) if len(marker_lags) >= 2 else None,
        "repeats": [asdict(r) for r in results],
    }


def _simulate_repeat_frames(
    repeat: int,
    *,
    sample_rate_hz: int = 48000,
    frame_samples: int = 256,
    silence_duration_s: float = 0.5,
    tone_delay_ms: float = 120.0,
) -> tuple[int, list[dict[str, Any]]]:
    rng = np.random.default_rng(100 + repeat)
    t0_ns = time.perf_counter_ns()
    frames: list[dict[str, Any]] = []
    tone_start_s = silence_duration_s + tone_delay_ms / 1000.0
    total_frames = int(round(1.2 * sample_rate_hz / frame_samples))
    for seq in range(total_frames):
        idx_start = seq * frame_samples
        ts_us = int(round(idx_start * 1_000_000 / sample_rate_hz))
        t = (idx_start + np.arange(frame_samples)) / float(sample_rate_hz)
        noise = rng.normal(0.0, 0.0008, size=frame_samples)
        tone = np.where((t >= tone_start_s) & (t < tone_start_s + 0.15), 0.12 * np.sin(2.0 * np.pi * 120.0 * t), 0.0)
        frames.append({
            "sequence_id": seq,
            "sample_index_start": idx_start,
            "timestamp_us": ts_us,
            "perf_counter_ns": t0_ns + int(round((idx_start / float(sample_rate_hz)) * 1_000_000_000)),
            "samples": noise + tone,
        })
    return t0_ns + int(round(silence_duration_s * 1_000_000_000)), frames


def run_latency_experiment(
    *,
    port: Optional[str],
    out_dir: Path,
    simulate: bool = False,
    repeats: int = 10,
    manual_markers_csv: Optional[Path] = None,
    marker_provider: Optional[ExternalMarkerProvider] = None,
) -> dict[str, Any]:
    """Run latency measurement campaign (or deterministic simulation)."""
    print(f"\n[SAFETY] {BTL_SAFETY_WARNING}\n", flush=True)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manual_map = import_manual_marker_csv(manual_markers_csv) if manual_markers_csv else {}
    results: list[RepeatLatencyResult] = []

    if simulate:
        for rep in range(1, repeats + 1):
            stim_ns, frames = _simulate_repeat_frames(rep, tone_delay_ms=115.0 + rep)
            marker = marker_provider.get_marker(rep) if marker_provider else manual_map.get(rep)
            results.append(analyze_frame_sequence(frames, repeat=rep, stimulus_start_perf_ns=stim_ns, marker=marker))
        summary = summarize_latency_repeats(results, is_simulated=True)
    else:
        raise RuntimeError(
            "Live latency acquisition requires interactive BTL safety attestation and "
            "hardware run via START_LAB_FINAL.ps1; use --simulate for offline verification."
        )

    out_path = out_dir / "e2e_latency_report.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="WP4 E2E latency measurement tool.")
    parser.add_argument("--port", default=None)
    parser.add_argument("--out-dir", type=Path, default=Path("experiments/latency"))
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--manual-markers-csv", type=Path, default=None)
    parser.add_argument("--simulate", action="store_true")
    args = parser.parse_args(argv)
    summary = run_latency_experiment(
        port=args.port,
        out_dir=args.out_dir,
        simulate=args.simulate,
        repeats=args.repeats,
        manual_markers_csv=args.manual_markers_csv,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
