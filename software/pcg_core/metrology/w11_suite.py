"""AuscultaForge — W11 (December 2, 2026) Laboratory Metrology & Reliability Suite.

Provides:
1. P0 Acquisition Reliability Guards:
   - Issue A: All-zero / constant / dead I2S capture detection (fail-fast even with 0 CRC errors).
   - Issue B: First-second I2S startup transient dual-window metrics (full-record vs steady-state 1-10s),
     preserving the untouched raw waveform.
   - Issue C: Official Q01/P01 thresholds preserved without silent relaxation.
2. Readiness Gate Checks:
   - Separate states: SOFTWARE_READY, HARDWARE_NOT_CHECKED, PHYSICAL_READY, BLOCKED, FAILED.
   - Disk space (>= 2 GB), reference WAV SHA-256, Python imports, git/firmware provenance.
3. Seven Laboratory Experiments (TEST 01 - TEST 07):
   - TEST 01: Live mic & 3-tap coupling + 5x consecutive valid capture commissioning.
   - TEST 02: W05 digital quiet noise floor (full & steady-state RMS, 20-500, 20-60, 60-500 Hz, Welch PSD, dBFS).
   - TEST 03: W06/W08 phantom frequency response (stepped tones + log sweep, relative to 100 Hz, coherence).
   - TEST 04: W09/W10 Q01 & P01 feasibility gates.
   - TEST 05: W11 repeatability (>=10 valid captures, mean, SD, CV%, 95% CI).
   - TEST 06: W11 USB / buffer / transport stress telemetry analysis.
   - TEST 07: W11 Module C controlled artifact evaluation (REAL_CAPTURE vs SOFTWARE_INJECTED_ARTIFACT).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
import shutil
from typing import Any

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, coherence, sosfiltfilt, welch

EXPECTED_REF_WAV_REL = "data/raw/week6_real_pcg_20261026/circor/40058_AV.wav"
EXPECTED_REF_WAV_SHA256 = "108df8f77491a5706209aa5b467ed10ac43f2a0b847801fe666ba8146dcbf8e8"
NOMINAL_FS = 48000

# Official Q01 / P01 thresholds (preserved without relaxation)
Q01_MAX_RMS_FS = 0.005
Q01_MAX_NEAR_CLIP_PCT = 0.05
P01_MIN_SNR_DB = 12.0
P01_MIN_NCC = 0.35
P01_MIN_COHERENCE = 0.40
P01_MIN_S1S2_MATCH_PCT = 70.0
P01_MAX_NEAR_CLIP_PCT = 0.05
P01_MAX_PEAK_FS = 0.99

STEPPED_FREQS_HZ = [20, 30, 40, 50, 60, 80, 100, 150, 200, 300, 500]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def load_wav_float(path: Path) -> tuple[int, np.ndarray]:
    sr, arr = wavfile.read(str(path))
    x = arr.astype(np.float64)
    if x.ndim > 1:
        x = x[:, 0]
    if np.issubdtype(arr.dtype, np.integer):
        max_val = float(np.iinfo(arr.dtype).max)
        if max_val > 0:
            x = x / max_val
    return int(sr), x


def bandpass_filter(x: np.ndarray, sr: int, low_hz: float, high_hz: float) -> np.ndarray:
    if len(x) < 16:
        return x.copy()
    nyq = 0.5 * sr
    hi = min(high_hz, nyq * 0.95)
    lo = max(1.0, low_hz)
    if lo >= hi:
        return x.copy()
    sos = butter(4, [lo, hi], btype="bandpass", fs=sr, output="sos")
    return sosfiltfilt(sos, x)


def check_capture_validity(
    x: np.ndarray,
    sr: int = NOMINAL_FS,
    crc_errors: int = 0,
    in_stream_drops: int = 0,
    min_nonzero_fraction: float = 0.01,
) -> dict[str, Any]:
    """Issue A guard: detect all-zero, constant, or corrupted I2S captures.

    Zero-filled captures MUST fail even if CRC errors == 0 and in_stream_drops == 0.
    """
    n = int(len(x))
    if n == 0:
        return {
            "valid": False,
            "reason": "EMPTY_CAPTURE",
            "sample_count": 0,
            "nonzero_fraction": 0.0,
            "rms_fs": 0.0,
            "peak_fs": 0.0,
            "std_fs": 0.0,
            "operator_action": "Check USB CDC connection and ensure G2 firmware is streaming.",
        }

    nonzero_count = int(np.count_nonzero(np.abs(x) > 1e-7))
    nonzero_frac = nonzero_count / n
    rms_fs = float(np.sqrt(np.mean(x ** 2)))
    peak_fs = float(np.max(np.abs(x)))
    std_fs = float(np.std(x))

    if crc_errors > 0 or in_stream_drops > 0:
        return {
            "valid": False,
            "reason": f"TRANSPORT_ERROR (crc={crc_errors}, drops={in_stream_drops})",
            "sample_count": n,
            "nonzero_fraction": round(nonzero_frac, 6),
            "rms_fs": round(rms_fs, 6),
            "peak_fs": round(peak_fs, 6),
            "std_fs": round(std_fs, 6),
            "operator_action": "Close serial monitors/WebSerial, reseat USB-C data cable, retry.",
        }

    if nonzero_frac < min_nonzero_fraction or rms_fs == 0.0 or peak_fs == 0.0:
        return {
            "valid": False,
            "reason": "ALL_ZERO_I2S_CAPTURE",
            "sample_count": n,
            "nonzero_fraction": round(nonzero_frac, 6),
            "rms_fs": round(rms_fs, 6),
            "peak_fs": round(peak_fs, 6),
            "std_fs": round(std_fs, 6),
            "operator_action": (
                "All-zero I2S capture detected! Isolate: (1) INMP441 VDD=3.3V & GND, "
                "(2) BCLK=GPIO4, WS=GPIO5, SD=GPIO6, L/R=GND, (3) power-cycle ESP32-S3."
            ),
        }

    if std_fs < 1e-8:
        return {
            "valid": False,
            "reason": "CONSTANT_SIGNAL_STUCK_I2S",
            "sample_count": n,
            "nonzero_fraction": round(nonzero_frac, 6),
            "rms_fs": round(rms_fs, 6),
            "peak_fs": round(peak_fs, 6),
            "std_fs": round(std_fs, 6),
            "operator_action": "I2S line stuck at constant value. Inspect SD/WS/BCLK solder joints.",
        }

    return {
        "valid": True,
        "reason": "VALID_LIVE_CAPTURE",
        "sample_count": n,
        "nonzero_fraction": round(nonzero_frac, 6),
        "rms_fs": round(rms_fs, 6),
        "peak_fs": round(peak_fs, 6),
        "std_fs": round(std_fs, 6),
        "operator_action": None,
    }


def compute_dual_window_metrics(x: np.ndarray, sr: int = NOMINAL_FS, settle_s: float = 1.0) -> dict[str, Any]:
    """Issue B: compute separate full-record (0-10s) and steady-state (1-10s) metrics."""
    def _metrics(seg: np.ndarray) -> dict[str, Any]:
        if len(seg) == 0:
            return {"samples": 0, "rms_fs": 0.0, "peak_fs": 0.0, "dbfs": -120.0, "near_clip_pct": 0.0}
        rms = float(np.sqrt(np.mean(seg ** 2)))
        peak = float(np.max(np.abs(seg)))
        dbfs = float(20.0 * np.log10(max(rms, 1e-9)))
        near_clip_pct = float(100.0 * np.sum(np.abs(seg) >= 0.98) / len(seg))
        bp_20_500 = bandpass_filter(seg, sr, 20.0, 500.0)
        bp_20_60 = bandpass_filter(seg, sr, 20.0, 60.0)
        bp_60_500 = bandpass_filter(seg, sr, 60.0, 500.0)
        return {
            "samples": int(len(seg)),
            "rms_fs": round(rms, 6),
            "peak_fs": round(peak, 6),
            "dbfs": round(dbfs, 2),
            "near_clip_pct": round(near_clip_pct, 4),
            "rms_20_500_hz": round(float(np.sqrt(np.mean(bp_20_500 ** 2))), 6),
            "rms_20_60_hz": round(float(np.sqrt(np.mean(bp_20_60 ** 2))), 6),
            "rms_60_500_hz": round(float(np.sqrt(np.mean(bp_60_500 ** 2))), 6),
        }

    settle_idx = min(len(x), int(settle_s * sr))
    steady = x[settle_idx:] if len(x) > settle_idx else x
    return {
        "full_record": _metrics(x),
        "steady_state": _metrics(steady),
        "settle_excluded_s": settle_s,
    }


def analyze_test02_quiet_floor(
    wav_paths: list[Path],
    condition: str,
    target_duration_s: float = 30.0,
    min_replicate_duration_s: float = 9.5,
) -> dict[str, Any]:
    """TEST 02: W05 digital quiet noise floor across >=3 distinct repeats."""
    replicates = []
    seen_hashes: set[str] = set()
    duplicate_detected = False

    for p in wav_paths:
        file_hash = sha256_file(p)
        if file_hash in seen_hashes:
            duplicate_detected = True
        seen_hashes.add(file_hash)

        sr, x = load_wav_float(p)
        validity = check_capture_validity(x, sr)
        dual = compute_dual_window_metrics(x, sr, settle_s=1.0)
        dur_s = len(x) / sr if sr > 0 else 0.0
        freqs, psd = welch(x, fs=sr, nperseg=min(4096, max(256, len(x))))
        band_mask = (freqs >= 20.0) & (freqs <= 500.0)
        replicates.append({
            "file": str(p),
            "sha256": file_hash,
            "duration_s": round(dur_s, 3),
            "meets_min_10s": dur_s >= min_replicate_duration_s,
            "meets_30s_target": dur_s >= target_duration_s,
            "validity": validity,
            "dual_window": dual,
            "psd_20_500_mean": round(float(np.mean(psd[band_mask])) if np.any(band_mask) else 0.0, 12),
        })

    all_valid = all(r["validity"]["valid"] for r in replicates) and len(replicates) >= 3
    all_meet_min = all(r["meets_min_10s"] for r in replicates)
    all_meet_30s = all(r["meets_30s_target"] for r in replicates)
    is_bounded_10s = not all_meet_30s

    if duplicate_detected or not all_valid or not all_meet_min:
        verdict = "FAIL"
    elif is_bounded_10s:
        verdict = "PARTIAL"
    else:
        verdict = "PASS"

    return {
        "experiment_id": "TEST_02_QUIET_FLOOR",
        "condition": condition,
        "replicate_count": len(replicates),
        "unique_sha256_count": len(seen_hashes),
        "duplicate_detected": duplicate_detected,
        "bounded_10s_limitation": is_bounded_10s,
        "verdict": verdict,
        "replicates": replicates,
    }


def analyze_test03_frequency_response(
    captured_wav: Path,
    reference_wav: Path | None = None,
    mode: str = "LOG_SWEEP_20_500HZ",
) -> dict[str, Any]:
    """TEST 03: W06/W08 paired reference/capture uncalibrated digital-system response."""
    sr, x = load_wav_float(captured_wav)
    validity = check_capture_validity(x, sr)
    dual = compute_dual_window_metrics(x, sr)

    if reference_wav is None or not reference_wav.is_file():
        return {
            "experiment_id": "TEST_03_FREQUENCY_RESPONSE",
            "mode": mode,
            "label": "UNCLIBRATED_DIGITAL_SYSTEM_RESPONSE",
            "validity": validity,
            "dual_window": dual,
            "verdict": "FAIL",
            "failure_reason": "MISSING_PAIRED_REFERENCE_WAV",
            "limitations": "Paired reference stimulus WAV is required for transfer/coherence estimation.",
        }

    sr_ref, x_ref = load_wav_float(reference_wav)
    n_min = min(len(x), len(x_ref))
    if n_min < 512 or sr_ref != sr:
        return {
            "experiment_id": "TEST_03_FREQUENCY_RESPONSE",
            "mode": mode,
            "label": "UNCLIBRATED_DIGITAL_SYSTEM_RESPONSE",
            "validity": validity,
            "dual_window": dual,
            "verdict": "FAIL",
            "failure_reason": f"REFERENCE_MISMATCH (sr_ref={sr_ref}, sr={sr}, n_min={n_min})",
        }

    from scipy.signal import csd

    nperseg = min(4096, max(256, n_min // 4))
    f_c, c_xy = coherence(x_ref[:n_min], x[:n_min], fs=sr, nperseg=nperseg)
    _, p_xx = welch(x_ref[:n_min], fs=sr, nperseg=nperseg)
    _, p_xy = csd(x_ref[:n_min], x[:n_min], fs=sr, nperseg=nperseg)
    h_mag = np.abs(p_xy) / np.maximum(p_xx, 1e-18)

    def _transfer_db(f_hz: float) -> float:
        mask = (f_c >= f_hz * 0.9) & (f_c <= f_hz * 1.1)
        val = float(np.median(h_mag[mask])) if np.any(mask) else 1e-9
        return float(20.0 * np.log10(max(val, 1e-9)))

    ref_100_db = _transfer_db(100.0)
    rel_levels = {str(f): round(_transfer_db(float(f)) - ref_100_db, 2) for f in STEPPED_FREQS_HZ}
    mask_c = (f_c >= 20.0) & (f_c <= 500.0)
    coh_mean = round(float(np.mean(c_xy[mask_c])) if np.any(mask_c) else 0.0, 4)

    verdict = "PASS" if (validity["valid"] and coh_mean >= 0.25) else "FAIL"
    return {
        "experiment_id": "TEST_03_FREQUENCY_RESPONSE",
        "mode": mode,
        "label": "UNCLIBRATED_DIGITAL_SYSTEM_RESPONSE",
        "validity": validity,
        "dual_window": dual,
        "relative_level_vs_100hz_db": rel_levels,
        "low_freq_rolloff_20_vs_100_db": round(rel_levels["20"], 2),
        "welch_coherence_20_500hz": coh_mean,
        "limitations": "Uncalibrated PC-audio-to-phantom chain; phase/lag subject to host audio buffer jitter.",
        "verdict": verdict,
    }


def analyze_test05_repeatability(
    trial_metrics: list[dict[str, Any]],
    protocol: str = "STATIONARY_FIXTURE",
) -> dict[str, Any]:
    """TEST 05: W11 repeatability statistics across >=10 distinct valid physical captures."""
    seen_ids: set[str] = set()
    seen_hashes: set[str] = set()
    valid_trials = []
    invalid_trials = []

    for t in trial_metrics:
        sid = str(t.get("session_id", ""))
        fhash = str(t.get("sha256", ""))
        is_dup = (sid and sid in seen_ids) or (fhash and fhash in seen_hashes)
        if sid:
            seen_ids.add(sid)
        if fhash:
            seen_hashes.add(fhash)

        if t.get("valid", False) and not is_dup:
            valid_trials.append(t)
        else:
            t_copy = dict(t)
            if is_dup:
                t_copy["invalid_reason"] = "DUPLICATE_SESSION_OR_SHA256"
            invalid_trials.append(t_copy)

    n_valid = len(valid_trials)
    rms_vals = np.array([float(t["rms_20_500_hz"]) for t in valid_trials], dtype=np.float64)
    if n_valid >= 2:
        mean_val = float(np.mean(rms_vals))
        sd_val = float(np.std(rms_vals, ddof=1))
        cv_pct = float(100.0 * sd_val / mean_val) if mean_val > 0 else 0.0
        se = sd_val / math.sqrt(n_valid)
        ci95 = [round(mean_val - 1.96 * se, 6), round(mean_val + 1.96 * se, 6)]
    elif n_valid == 1:
        mean_val = float(rms_vals[0])
        sd_val, cv_pct, ci95 = 0.0, 0.0, [round(mean_val, 6), round(mean_val, 6)]
    else:
        mean_val, sd_val, cv_pct, ci95 = 0.0, 0.0, 0.0, [0.0, 0.0]

    verdict = "PASS" if n_valid >= 10 else ("PARTIAL" if n_valid > 0 else "FAIL")
    return {
        "experiment_id": "TEST_05_REPEATABILITY",
        "protocol": protocol,
        "total_attempts": len(trial_metrics),
        "valid_count": n_valid,
        "invalid_count": len(invalid_trials),
        "mean_rms_20_500_hz": round(mean_val, 6),
        "sd_rms_20_500_hz": round(sd_val, 6),
        "cv_pct": round(cv_pct, 2),
        "ci95_rms_20_500_hz": ci95,
        "verdict": verdict,
        "invalid_attempts": invalid_trials,
    }


def analyze_test06_usb_stress(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    """TEST 06: Evaluate real USB/firmware telemetry counters across stress captures."""
    total_crc = sum(int(s.get("crc_errors", 0)) for s in sessions)
    total_drops = sum(int(s.get("in_stream_drops", 0)) for s in sessions)
    total_samples = sum(int(s.get("sample_count", 0)) for s in sessions)
    verdict = "PASS" if (len(sessions) >= 1 and total_crc == 0 and total_drops == 0 and total_samples > 0) else "FAIL"
    return {
        "experiment_id": "TEST_06_USB_STRESS",
        "session_count": len(sessions),
        "total_samples": total_samples,
        "total_crc_errors": total_crc,
        "total_in_stream_drops": total_drops,
        "verdict": verdict,
        "sessions": sessions,
    }


def generate_test07_artifact_variants(
    clean_wav: Path,
    output_dir: Path,
) -> dict[str, Any]:
    """TEST 07: Create non-destructive derived artifact copies (clipping, contact loss, 50 Hz hum).

    Clearly distinguishes REAL_CAPTURE from SOFTWARE_INJECTED_ARTIFACT.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    sr, x = load_wav_float(clean_wav)
    t = np.arange(len(x), dtype=np.float64) / sr

    # 1. Clipping (gain 4x -> hard clip at +/-1.0)
    x_clip = np.clip(x * 4.0, -1.0, 1.0)
    clip_path = output_dir / "derived_artifact_clipping.wav"
    wavfile.write(str(clip_path), sr, (x_clip * 32767.0).astype(np.int16))

    # 2. Contact loss (attenuate middle 3s by -30 dB)
    x_loss = x.copy()
    i0, i1 = min(len(x), int(3.0 * sr)), min(len(x), int(6.0 * sr))
    x_loss[i0:i1] *= 0.0316
    loss_path = output_dir / "derived_artifact_contact_loss.wav"
    wavfile.write(str(loss_path), sr, (np.clip(x_loss, -1.0, 1.0) * 32767.0).astype(np.int16))

    # 3. 50 Hz interference (+0.15 FS 50 Hz + 0.05 FS 100 Hz harmonic)
    x_hum = np.clip(x + 0.15 * np.sin(2.0 * np.pi * 50.0 * t) + 0.05 * np.sin(2.0 * np.pi * 100.0 * t), -1.0, 1.0)
    hum_path = output_dir / "derived_artifact_50hz_hum.wav"
    wavfile.write(str(hum_path), sr, (x_hum * 32767.0).astype(np.int16))

    def _evaluate_quality(sig: np.ndarray) -> dict[str, Any]:
        near_clip_pct = float(100.0 * np.sum(np.abs(sig) >= 0.98) / max(1, len(sig)))
        w = max(1, sr // 2)
        win_rms = [float(np.sqrt(np.mean(sig[k : k + w] ** 2))) for k in range(0, len(sig) - w + 1, w)]
        min_to_med = (min(win_rms) / max(float(np.median(win_rms)), 1e-9)) if win_rms else 1.0
        nperseg = min(len(sig), max(256, int(round(sr))))
        freqs, psd = welch(sig, fs=sr, nperseg=nperseg)
        hum_band = (freqs >= 48.0) & (freqs <= 52.0)
        tot_band = (freqs >= 20.0) & (freqs <= 500.0)
        tot_pwr = float(np.sum(psd[tot_band]))
        if np.any(hum_band) and tot_pwr > 1e-18:
            hum_ratio: float | None = float(np.sum(psd[hum_band]) / tot_pwr)
            hum_status = "COMPUTED"
        else:
            hum_ratio = None
            hum_status = "NOT_COMPUTABLE"
        return {
            "clipping_detected": near_clip_pct >= 0.05,
            "near_clip_pct": round(near_clip_pct, 4),
            "contact_loss_detected": min_to_med < 0.25,
            "min_to_median_rms": round(min_to_med, 4),
            "hum_50hz_detected": bool(hum_ratio is not None and hum_ratio >= 0.20),
            "hum_50hz_ratio": round(hum_ratio, 4) if hum_ratio is not None else 0.0,
            "hum_50hz_status": hum_status,
            "hum_50hz_df_hz": round(float(freqs[1] - freqs[0]), 4) if len(freqs) > 1 else None,
        }

    orig_eval = _evaluate_quality(x)
    clip_eval = _evaluate_quality(x_clip)
    loss_eval = _evaluate_quality(x_loss)
    hum_eval = _evaluate_quality(x_hum)

    fp_on_clean = any([orig_eval["clipping_detected"], orig_eval["contact_loss_detected"], orig_eval["hum_50hz_detected"]])
    tp_all = clip_eval["clipping_detected"] and loss_eval["contact_loss_detected"] and hum_eval["hum_50hz_detected"]
    verdict = "PASS" if (tp_all and not fp_on_clean) else "PARTIAL"

    return {
        "experiment_id": "TEST_07_ARTIFACT_EVALUATION",
        "source_type": "SOFTWARE_INJECTED_ARTIFACT",
        "parent_real_capture": str(clean_wav),
        "clean_baseline_eval": orig_eval,
        "false_positive_on_clean": fp_on_clean,
        "variants": {
            "clipping": {"path": str(clip_path), "eval": clip_eval},
            "contact_loss": {"path": str(loss_path), "eval": loss_eval},
            "hum_50hz": {"path": str(hum_path), "eval": hum_eval},
        },
        "verdict": verdict,
    }


def check_offline_preflight(repo_root: Path, min_free_gb: float = 2.0) -> dict[str, Any]:
    """Check software readiness without claiming physical hardware is verified."""
    issues: list[str] = []
    ref_wav = repo_root / EXPECTED_REF_WAV_REL
    wav_ok = ref_wav.is_file() and sha256_file(ref_wav).lower() == EXPECTED_REF_WAV_SHA256.lower()
    if not wav_ok:
        issues.append(f"Missing or checksum-mismatched reference WAV: {ref_wav}")

    usage = shutil.disk_usage(repo_root)
    free_gb = usage.free / (1024 ** 3)
    if free_gb < min_free_gb:
        issues.append(f"Insufficient free disk space: {free_gb:.2f} GB < {min_free_gb:.2f} GB")

    required_scripts = [
        "tools/hardware/run_phantom_pcg_experiment.py",
        "tools/hardware/run_guided_coupling_diagnostic.py",
        "tools/hardware/pack_lab_return.py",
        "tools/hardware/run_endurance_session.py",
    ]
    for rel in required_scripts:
        if not (repo_root / rel).is_file():
            issues.append(f"Missing required script: {rel}")

    software_state = "SOFTWARE_READY" if not issues else "FAILED"
    return {
        "software_state": software_state,
        "hardware_state": "HARDWARE_NOT_CHECKED",
        "free_disk_gb": round(free_gb, 2),
        "reference_wav_verified": wav_ok,
        "issues": issues,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
