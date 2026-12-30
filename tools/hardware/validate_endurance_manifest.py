#!/usr/bin/env python3
"""AuscultaForge — Single-Session 30-Min Endurance Manifest Validator & Repeatability Helper (WP6).

Validates a single continuous 30-minute G3 endurance manifest:
- Single session (explicitly rejects 2-session combined manifests).
- 86,400,000 samples (30 min @ 48 kHz), 337,500 frames (256 samples/frame).
- 0 sequence gaps, 0 CRC errors, 0 duplicate frames.
- Clean STOP_ACK (stop_reason == 0, 0 overflow/timeout/disconnect/error counters,
  generated_samples == fully_queued_samples == 86,400,000, dropped_samples == 0).
- firmware_version and timestamp_utc_start (date) required.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Optional, Sequence

import numpy as np
import scipy.signal

EXPECTED_SAMPLES_30MIN = 86_400_000
EXPECTED_FRAMES_30MIN = 337_500


def validate_endurance_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    """Validate a single-session 30-minute endurance manifest dict."""
    errors: list[str] = []

    # Reject combined multi-session manifests explicitly
    if any(
        manifest.get(k) for k in ("combined_sessions", "is_combined", "source_sessions", "sessions", "splice_sample_index")
    ):
        errors.append("REJECTED_COMBINED_MANIFEST: Multi-session combined manifests do not satisfy single-session 30-minute endurance.")

    if manifest.get("status") != "PASSED":
        errors.append(f"Manifest status is {manifest.get('status')!r}, expected 'PASSED'.")

    samples = manifest.get("samples_received")
    frames = manifest.get("frames_received")
    if samples != EXPECTED_SAMPLES_30MIN:
        errors.append(f"samples_received={samples!r}, expected {EXPECTED_SAMPLES_30MIN}.")
    if frames != EXPECTED_FRAMES_30MIN:
        errors.append(f"frames_received={frames!r}, expected {EXPECTED_FRAMES_30MIN}.")

    for zero_field in ("sequence_gaps", "crc_errors", "duplicate_frames"):
        val = manifest.get(zero_field, 0 if zero_field == "duplicate_frames" and "duplicate_frames" not in manifest else None)
        if val != 0:
            errors.append(f"{zero_field}={val!r}, expected 0.")

    stop_ack = manifest.get("stop_ack")
    if not isinstance(stop_ack, dict):
        errors.append("Missing stop_ack dictionary.")
    else:
        for f in ("dma_overflow_events", "ring_overflow_events", "usb_timeout_events", "usb_disconnect_events", "error_code", "stop_reason", "dropped_samples"):
            if stop_ack.get(f) != 0:
                errors.append(f"stop_ack.{f}={stop_ack.get(f)!r}, expected 0.")
        if stop_ack.get("generated_samples") != EXPECTED_SAMPLES_30MIN:
            errors.append(f"stop_ack.generated_samples={stop_ack.get('generated_samples')!r}, expected {EXPECTED_SAMPLES_30MIN}.")
        if stop_ack.get("fully_queued_samples") != EXPECTED_SAMPLES_30MIN:
            errors.append(f"stop_ack.fully_queued_samples={stop_ack.get('fully_queued_samples')!r}, expected {EXPECTED_SAMPLES_30MIN}.")
        if stop_ack.get("audio_frames_queued") != EXPECTED_FRAMES_30MIN:
            errors.append(f"stop_ack.audio_frames_queued={stop_ack.get('audio_frames_queued')!r}, expected {EXPECTED_FRAMES_30MIN}.")

    fw_ver = manifest.get("firmware_version") or (manifest.get("hello") or {}).get("firmware_version")
    if not fw_ver:
        errors.append("Missing required firmware_version.")
    date_field = manifest.get("timestamp_utc_start") or manifest.get("date_utc") or manifest.get("date")
    if not date_field:
        errors.append("Missing required timestamp_utc_start / date.")

    return {
        "valid": len(errors) == 0,
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "expected_samples": EXPECTED_SAMPLES_30MIN,
        "expected_frames": EXPECTED_FRAMES_30MIN,
        "firmware_version": fw_ver,
        "date": date_field,
    }


def compute_repeatability_metrics(
    captures: Sequence[dict[str, Any]],
    *,
    sample_rate_hz: int = 48000,
    startup_exclude_s: float = 0.6,
    band_hz: tuple[float, float] = (20.0, 500.0),
) -> dict[str, Any]:
    """Compute 20-500 Hz RMS mean, sample SD (ddof=1), and % CV across repeats.

    Never silently drops invalid captures; reports them explicitly in ``invalid_captures``.
    Each item in ``captures`` is ``{"id": str, "signal": np.ndarray, "valid": bool (optional)}``.
    """
    sos = scipy.signal.butter(4, [band_hz[0], band_hz[1]], btype="bandpass", fs=sample_rate_hz, output="sos")
    trim_n = max(0, int(round(startup_exclude_s * sample_rate_hz)))
    valid_rms: list[float] = []
    invalid: list[dict[str, Any]] = []
    per_capture: list[dict[str, Any]] = []

    for cap in captures:
        cid = str(cap.get("id", "unknown"))
        arr = np.asarray(cap.get("signal", []), dtype=np.float64)
        flagged_invalid = cap.get("valid") is False
        if flagged_invalid or arr.size <= trim_n + 64 or not np.all(np.isfinite(arr)):
            reason = "EXPLICITLY_INVALID" if flagged_invalid else "TOO_SHORT_OR_NONFINITE"
            invalid.append({"id": cid, "reason": reason})
            per_capture.append({"id": cid, "rms_20_500": None, "status": "INVALID", "reason": reason})
            continue
        seg = arr[trim_n:]
        filt = scipy.signal.sosfiltfilt(sos, seg)
        r = float(np.sqrt(np.mean(filt * filt)))
        if r <= 1e-12:
            invalid.append({"id": cid, "reason": "ZERO_OR_SILENT"})
            per_capture.append({"id": cid, "rms_20_500": round(r, 8), "status": "INVALID", "reason": "ZERO_OR_SILENT"})
            continue
        valid_rms.append(r)
        per_capture.append({"id": cid, "rms_20_500": round(r, 8), "status": "VALID"})

    if len(valid_rms) == 0:
        return {
            "status": "NOT_COMPUTABLE",
            "total_count": len(captures),
            "valid_count": 0,
            "invalid_captures": invalid,
            "per_capture": per_capture,
            "mean_rms": None,
            "sample_sd_rms": None,
            "cv_pct": None,
        }

    mean_v = float(np.mean(valid_rms))
    sd_v = float(np.std(valid_rms, ddof=1)) if len(valid_rms) >= 2 else None
    cv_pct = float(100.0 * sd_v / mean_v) if (sd_v is not None and mean_v > 0) else None
    return {
        "status": "COMPUTED" if len(valid_rms) >= 2 else "INSUFFICIENT_REPEATS",
        "startup_exclude_s": startup_exclude_s,
        "band_hz": list(band_hz),
        "total_count": len(captures),
        "valid_count": len(valid_rms),
        "invalid_captures": invalid,
        "per_capture": per_capture,
        "mean_rms": round(mean_v, 8),
        "sample_sd_rms": round(sd_v, 8) if sd_v is not None else None,
        "cv_pct": round(cv_pct, 4) if cv_pct is not None else None,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a single-session 30-min G3 endurance manifest.")
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args(argv)
    data = json.loads(args.manifest.read_text(encoding="utf-8"))
    res = validate_endurance_manifest(data)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
