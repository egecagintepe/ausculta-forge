#!/usr/bin/env python3
"""Comprehensive longitudinal DSP, 50 Hz, sweep, and P01 filter optimization analysis (Nov 25, Dec 2, Dec 9)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import scipy.signal

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "software") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "software"))

from pcg_core.metrology.w11_suite import load_wav_float
from tools.hardware.run_phantom_pcg_experiment import (
    compute_coherence_pcg_band,
    compute_shannon_envelope,
    verify_s1_s2_morphological_correspondence,
)

REPORT_DIR = REPO_ROOT / "docs/lab/2026-12-09/reports"
FIG_DIR = REPORT_DIR / "figures"


def _band_rms(x: np.ndarray, sr: int, lo: float, hi: float) -> float:
    sos = scipy.signal.butter(4, [lo, hi], btype="bandpass", fs=sr, output="sos")
    y = scipy.signal.sosfiltfilt(sos, x)
    return float(np.sqrt(np.mean(y**2)))


def _spectral_subtraction(x: np.ndarray, sr: int, nfft: int = 256, quantile: float = 0.2, strength: float = 2.0, floor: float = 0.1) -> np.ndarray:
    """Match MODEL_CONTRACT.json dsp_config spectral_subtraction at 2 kHz or native rate."""
    # Downsample to 2000 Hz for spectral subtraction if sr != 2000, or run with scaled nfft
    hop = max(nfft // 4, 1)
    f, t, Zxx = scipy.signal.stft(x, fs=sr, nperseg=nfft, noverlap=nfft - hop)
    mag = np.abs(Zxx)
    phase = np.angle(Zxx)
    noise_est = np.quantile(mag, quantile, axis=1, keepdims=True)
    clean_mag = np.maximum(mag - strength * noise_est, floor * mag)
    _, y = scipy.signal.istft(clean_mag * np.exp(1j * phase), fs=sr, nperseg=nfft, noverlap=nfft - hop)
    if len(y) >= len(x):
        return y[: len(x)]
    return np.pad(y, (0, len(x) - len(y)))


def _analyze_50hz_and_noise(wav_path: Path, label: str, skip_s: float = 1.0) -> dict[str, Any]:
    sr, x = load_wav_float(wav_path)
    xs = x[int(skip_s * sr) :] if len(x) > int((skip_s + 1.0) * sr) else x
    rms_full_20_500 = _band_rms(x, sr, 20.0, 500.0)
    rms_steady_20_500 = _band_rms(xs, sr, 20.0, 500.0)
    rms_steady_speech = _band_rms(xs, sr, 300.0, 3400.0)

    freqs, psd = scipy.signal.welch(xs, fs=sr, nperseg=min(len(xs), sr * 4))

    def _tone_prominence_db(f0: float) -> tuple[float, float]:
        idx = int(np.argmin(np.abs(freqs - f0)))
        win_tone = (freqs >= f0 - 1.5) & (freqs <= f0 + 1.5)
        win_nb = ((freqs >= f0 - 8.0) & (freqs <= f0 - 2.5)) | ((freqs >= f0 + 2.5) & (freqs <= f0 + 8.0))
        p_tone = float(np.max(psd[win_tone])) if np.any(win_tone) else float(psd[idx])
        p_nb = float(np.median(psd[win_nb])) if np.any(win_nb) else 1e-18
        prom_db = 10.0 * np.log10(max(p_tone, 1e-18) / max(p_nb, 1e-18))
        return float(10.0 * np.log10(max(p_tone, 1e-18))), float(prom_db)

    p50, prom50 = _tone_prominence_db(50.0)
    p100, prom100 = _tone_prominence_db(100.0)
    p150, prom150 = _tone_prominence_db(150.0)
    return {
        "label": label,
        "wav_path": str(wav_path.relative_to(REPO_ROOT)),
        "duration_s": round(len(x) / sr, 3),
        "rms_full_20_500": round(rms_full_20_500, 6),
        "rms_steady_20_500": round(rms_steady_20_500, 6),
        "rms_steady_300_3400": round(rms_steady_speech, 6),
        "psd_50hz_db": round(p50, 2),
        "prominence_50hz_db": round(prom50, 2),
        "prominence_100hz_db": round(prom100, 2),
        "prominence_150hz_db": round(prom150, 2),
    }


def _analyze_sweep_transfer(cap_wav: Path, ref_wav: Path, label: str) -> dict[str, Any]:
    sr, cap = load_wav_float(cap_wav)
    sr_r, ref_raw = load_wav_float(ref_wav)
    if sr_r != sr:
        ref = scipy.signal.resample_poly(ref_raw, sr, sr_r)
    else:
        ref = ref_raw

    # Estimate playback-to-capture lag using 20-500 Hz bandpassed steady window (excluding <1.0s startup transient)
    sos_bp = scipy.signal.butter(4, [20.0, 500.0], btype="bandpass", fs=sr, output="sos")
    cap_bp = scipy.signal.sosfiltfilt(sos_bp, cap)
    ref_bp = scipy.signal.sosfiltfilt(sos_bp, ref)
    align = _estimate_alignment(ref_bp, cap_bp, sr, startup_mask_s=1.0)
    lag = int(align["lag_samples"])

    # Use identical aligned analysis window corresponding to active chirp [1.0s, 8.5s] in reference
    ref_start = int(1.0 * sr)
    ref_end = min(int(8.5 * sr), len(ref))
    cap_start = ref_start + lag
    cap_end = ref_end + lag
    if cap_start < int(1.0 * sr):
        shift = int(1.0 * sr) - cap_start
        cap_start += shift
        ref_start += shift
    if cap_end > len(cap):
        shift = cap_end - len(cap)
        cap_end -= shift
        ref_end -= shift
    if ref_end <= ref_start + sr:
        # Fallback if lag pushes window out of bounds
        n_fb = min(len(cap) - sr, len(ref) - sr)
        r = ref[sr : sr + n_fb]
        c = cap[sr : sr + n_fb]
        aligned_window_s = [1.0, round(1.0 + n_fb / sr, 3)]
    else:
        r = ref[ref_start:ref_end]
        c = cap[cap_start:cap_end]
        aligned_window_s = [round(cap_start / sr, 3), round(cap_end / sr, 3)]

    nperseg = min(16384, max(1024, len(r) // 4))
    freqs, Pxy = scipy.signal.csd(r, c, fs=sr, nperseg=nperseg)
    _, Pxx = scipy.signal.welch(r, fs=sr, nperseg=nperseg)
    _, Pyy = scipy.signal.welch(c, fs=sr, nperseg=nperseg)
    coh = np.abs(Pxy) ** 2 / (np.maximum(Pxx * Pyy, 1e-18))
    H_proxy = np.sqrt(np.maximum(Pyy, 1e-18) / np.maximum(Pxx, 1e-18))
    H1_mag = np.abs(Pxy) / np.maximum(Pxx, 1e-18)

    # Mask bins with insufficient reference spectral excitation (< 0.1% of peak in-band Pxx)
    band = (freqs >= 20.0) & (freqs <= 500.0)
    pxx_band_max = float(np.max(Pxx[band])) if np.any(band) else 1.0
    pxx_thresh = max(1e-3 * pxx_band_max, 1e-18)
    reliable = band & (Pxx >= pxx_thresh)
    h1_reliable = reliable & (coh >= 0.5)

    # Normalize both estimators to 100 Hz (reliable bin)
    idx100 = int(np.argmin(np.abs(freqs - 100.0)))
    h100_proxy = float(H_proxy[idx100])
    h100_h1 = float(H1_mag[idx100])
    H_proxy_db = 20.0 * np.log10(np.maximum(H_proxy, 1e-12) / max(h100_proxy, 1e-12))
    H1_db = 20.0 * np.log10(np.maximum(H1_mag, 1e-12) / max(h100_h1, 1e-12))

    eval_freqs = [20, 30, 50, 75, 100, 120, 150, 200, 250, 300, 400, 500]
    points = {}
    unreliable_eval_freqs = []
    for f0 in eval_freqs:
        mask = (freqs >= f0 - 3.0) & (freqs <= f0 + 3.0)
        rel_mask = mask & reliable
        if np.any(rel_mask):
            coh_med = float(np.median(coh[rel_mask]))
            points[str(f0)] = {
                "rel_db_vs_100hz_h1": round(float(np.median(H1_db[rel_mask])), 2),
                "rel_db_vs_100hz_psd_ratio_proxy": round(float(np.median(H_proxy_db[rel_mask])), 2),
                "coherence": round(coh_med, 4),
                "low_coherence": bool(coh_med < 0.5),
                "unreliable": False,
            }
        else:
            unreliable_eval_freqs.append(f0)
            coh_med = float(np.median(coh[mask])) if np.any(mask) else None
            points[str(f0)] = {
                "rel_db_vs_100hz_h1": None,
                "rel_db_vs_100hz_psd_ratio_proxy": None,
                "coherence": round(coh_med, 4) if coh_med is not None else None,
                "low_coherence": True,
                "unreliable": True,
                "reason": "insufficient_reference_psd_excitation",
            }

    # Peak and -3 dB notes MUST use H1 over bins that are both well-excited AND coherence >= 0.5
    fb = freqs[h1_reliable]
    hb = H1_db[h1_reliable]
    if len(fb) > 0:
        peak_db = float(np.max(hb))
        peak_f = float(fb[int(np.argmax(hb))])
        below_3db = fb[hb < (peak_db - 3.0)]
        cutoff_note = (
            f"H1 peak at {peak_f:.1f} Hz ({peak_db:+.2f} dB vs 100 Hz) over {int(np.sum(h1_reliable))}/{int(np.sum(band))} "
            f"well-excited & coh>=0.5 bins; {len(below_3db)}/{len(fb)} qualifying bins are >3 dB below H1 peak "
            "(relative end-to-end without electrical H1(f) reference)"
        )
    else:
        peak_db = None
        peak_f = None
        cutoff_note = (
            f"No bins in 20-500 Hz satisfied both Pxx>=thresh and coherence>=0.5 "
            f"(well-excited={int(np.sum(reliable))}/{int(np.sum(band))}, max_coh={float(np.max(coh[reliable])) if np.any(reliable) else 0.0:.4f}); "
            "H1 peak and -3 dB cutoff cannot be reliably determined."
        )
    return {
        "label": label,
        "reference_label": "Relative to 100 Hz",
        "alignment_delay_ms": round(float(align["delay_ms"]), 2),
        "aligned_capture_window_s": aligned_window_s,
        "pxx_excitation_threshold": pxx_thresh,
        "reliable_bins_count": int(np.sum(reliable)),
        "h1_high_coh_bins_count": int(np.sum(h1_reliable)),
        "total_band_bins_count": int(np.sum(band)),
        "unreliable_eval_freqs_hz": unreliable_eval_freqs,
        "peak_freq_hz": round(peak_f, 2) if peak_f is not None else None,
        "peak_rel_100hz_db_h1": round(peak_db, 2) if peak_db is not None else None,
        "mean_coherence_20_500": round(float(np.mean(coh[band])), 4),
        "minus_3db_cutoff_note": cutoff_note,
        "freq_points": points,
    }


def _apply_filter_variant(x: np.ndarray, sr: int, variant: str) -> np.ndarray:
    if variant == "raw":
        return x.copy()
    if variant == "bp_20_500":
        sos = scipy.signal.butter(4, [20.0, 500.0], btype="bandpass", fs=sr, output="sos")
        return scipy.signal.sosfiltfilt(sos, x)
    if variant == "bp_25_400":
        sos = scipy.signal.butter(4, [25.0, 400.0], btype="bandpass", fs=sr, output="sos")
        return scipy.signal.sosfiltfilt(sos, x)
    if variant == "bp_20_250":
        sos = scipy.signal.butter(4, [20.0, 250.0], btype="bandpass", fs=sr, output="sos")
        return scipy.signal.sosfiltfilt(sos, x)
    if variant == "bp_20_500_notch50":
        sos = scipy.signal.butter(4, [20.0, 500.0], btype="bandpass", fs=sr, output="sos")
        y = scipy.signal.sosfiltfilt(sos, x)
        for f0 in (50.0, 100.0, 150.0):
            b, a = scipy.signal.iirnotch(f0, 30.0, fs=sr)
            y = scipy.signal.filtfilt(b, a, y)
        return y
    if variant == "bp_notch_spectral":
        sos = scipy.signal.butter(4, [20.0, 500.0], btype="bandpass", fs=sr, output="sos")
        y = scipy.signal.sosfiltfilt(sos, x)
        for f0 in (50.0, 100.0, 150.0):
            b, a = scipy.signal.iirnotch(f0, 30.0, fs=sr)
            y = scipy.signal.filtfilt(b, a, y)
        # Scale nfft proportionally to sample rate (256 @ 2 kHz -> 6144 @ 48 kHz)
        nfft = max(256, int(round(256 * (sr / 2000.0))))
        return _spectral_subtraction(y, sr, nfft=nfft, quantile=0.2, strength=2.0, floor=0.1)
    raise ValueError(variant)


def _estimate_alignment(ref: np.ndarray, cap: np.ndarray, sr: int, startup_mask_s: float = 0.6) -> dict[str, Any]:
    mask_n = int(startup_mask_s * sr)
    r = ref[mask_n:] if len(ref) > mask_n else ref
    c = cap[mask_n:] if len(cap) > mask_n else cap
    # Downsample to 2000 Hz for fast, exact NCC lag search in [-2s, +2s]
    decim = max(sr // 2000, 1)
    r2 = scipy.signal.resample_poly(r, 1, decim)
    c2 = scipy.signal.resample_poly(c, 1, decim)
    r2 = (r2 - np.mean(r2)) / max(np.std(r2), 1e-9)
    c2 = (c2 - np.mean(c2)) / max(np.std(c2), 1e-9)
    max_lag2 = min(2 * 2000, len(r2) // 3)
    corr = scipy.signal.correlate(c2, r2, mode="full") / len(r2)
    lags = scipy.signal.correlation_lags(len(c2), len(r2), mode="full")
    valid = (lags >= -max_lag2) & (lags <= max_lag2)
    c_sub = corr[valid]
    l_sub = lags[valid]
    idx_abs = int(np.argmax(np.abs(c_sub)))
    lag_samples = int(l_sub[idx_abs] * decim)
    signed_ncc = float(c_sub[idx_abs])
    # Envelope NCC
    er, _ = compute_shannon_envelope(r, sr)
    ec, _ = compute_shannon_envelope(c, sr)
    er_n = (er - np.mean(er)) / max(np.std(er), 1e-9)
    ec_n = (ec - np.mean(ec)) / max(np.std(ec), 1e-9)
    env_corr = scipy.signal.correlate(ec_n, er_n, mode="full") / max(len(er_n), 1)
    env_ncc = float(np.max(env_corr))
    return {
        "lag_samples": lag_samples,
        "delay_ms": (lag_samples / sr) * 1000.0,
        "signed_ncc": signed_ncc,
        "abs_ncc": abs(signed_ncc),
        "envelope_ncc": env_ncc,
    }


def _evaluate_p01_variants(cap_wav: Path, ref_wav: Path, quiet_wav: Path, trial_label: str) -> list[dict[str, Any]]:
    sr, cap = load_wav_float(cap_wav)
    sr_r, ref_raw = load_wav_float(ref_wav)
    sr_q, quiet = load_wav_float(quiet_wav)
    if sr_r != sr:
        ref = scipy.signal.resample_poly(ref_raw, sr, sr_r)
    else:
        ref = ref_raw
    n = min(len(cap), len(ref))
    cap = cap[:n]
    ref = ref[:n]

    sos_ref_bp = scipy.signal.butter(4, [20.0, 500.0], btype="bandpass", fs=sr, output="sos")
    ref_bp_full = scipy.signal.sosfiltfilt(sos_ref_bp, ref)

    variants = ["raw", "bp_20_500", "bp_25_400", "bp_20_250", "bp_20_500_notch50", "bp_notch_spectral"]
    rows = []
    for var in variants:
        proc = _apply_filter_variant(cap, sr, var)
        quiet_proc = _apply_filter_variant(quiet[:n], sr_q, var)
        rms_sig_full = _band_rms(proc, sr, 20.0, 500.0)
        rms_noi_full = _band_rms(quiet_proc, sr, 20.0, 500.0)
        snr_full_db = 20.0 * np.log10(max(rms_sig_full, 1e-12) / max(rms_noi_full, 1e-12))

        rms_sig_st = _band_rms(proc[sr:], sr, 20.0, 500.0)
        rms_noi_st = _band_rms(quiet_proc[sr:], sr, 20.0, 500.0)
        snr_steady_db = 20.0 * np.log10(max(rms_sig_st, 1e-12) / max(rms_noi_st, 1e-12))

        align = _estimate_alignment(ref_bp_full, proc, sr, startup_mask_s=0.6)
        lag = int(align["lag_samples"])
        if lag >= 0:
            r_al = ref_bp_full[: n - lag]
            p_al = proc[lag:]
        else:
            r_al = ref_bp_full[-lag:]
            p_al = proc[: n + lag]
        r_st = r_al[sr:] if len(r_al) > 2 * sr else r_al
        p_st = p_al[sr:] if len(p_al) > 2 * sr else p_al
        r_n = (r_st - np.mean(r_st)) / max(np.std(r_st), 1e-9)
        p_n = (p_st - np.mean(p_st)) / max(np.std(p_st), 1e-9)
        rmse = float(np.sqrt(np.mean((r_n - p_n) ** 2)))
        coh_val = compute_coherence_pcg_band(r_st, p_st, sr)
        _, _, s1s2_meta = verify_s1_s2_morphological_correspondence(r_st, p_st, sr, delay_ms=0.0)
        rows.append({
            "trial": trial_label,
            "filter_variant": var,
            "snr_full_db": round(float(snr_full_db), 2),
            "snr_steady_db": round(float(snr_steady_db), 2),
            "lag_ms": round(float(align["delay_ms"]), 2),
            "signed_ncc": round(float(align["signed_ncc"]), 4),
            "abs_ncc": round(float(align["abs_ncc"]), 4),
            "envelope_ncc": round(float(align["envelope_ncc"]), 4),
            "coherence_20_250": round(float(coh_val), 4),
            "s1s2_match_pct": round(float(s1s2_meta["matched_fraction"]) * 100.0, 1),
            "s1s2_matched_peaks": int(s1s2_meta["matched_peak_count"]),
            "s1s2_ref_peaks": int(s1s2_meta["ref_peak_count"]),
            "norm_rmse": round(rmse, 4),
        })
    return rows


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 50 Hz & Noise Floor across Dec 2 and Dec 9
    noise_files: list[tuple[Path, str]] = []
    dec2 = REPO_ROOT / "experiments/w11_lab/dec02_final_campaign"
    for p in sorted((dec2 / "stage_a_quiet_off").glob("**/raw.wav")):
        noise_files.append((p, f"Dec02_OFF_{p.parent.name}"))
    for p in sorted((dec2 / "stage_a_quiet_on").glob("**/raw.wav")):
        noise_files.append((p, f"Dec02_ON_{p.parent.name}"))
    dec9 = REPO_ROOT / "experiments/sessions/dec09_physical_campaign"
    for i in (1, 2, 3):
        p_off = dec9 / f"q01_off_{i}/endurance_raw.wav"
        if p_off.exists():
            noise_files.append((p_off, f"Dec09_OFF_{i}"))
        p_on = dec9 / f"q01_on_{i}/endurance_raw.wav"
        if p_on.exists():
            noise_files.append((p_on, f"Dec09_ON_{i}"))

    noise_rows = [_analyze_50hz_and_noise(p, lbl) for p, lbl in noise_files]

    # 2. Sweep Transfer Function across Dec 2 (3 campaign repeats + 1 earlier exploratory) and Dec 9 (3 repeats)
    sweep_rows = []
    dec2_ref = dec2 / "stage_c_sweeps/bounded_chirp_20_500hz_10s.wav"
    if dec2_ref.exists():
        campaign_ids = ["session_20261202_102909_4f6e94ca", "session_20261202_102922_35891405", "session_20261202_102934_4389a4d9"]
        camp_idx = 0
        for p in sorted((dec2 / "stage_c_sweeps").glob("session_*/raw.wav")):
            sid = p.parent.name
            if sid in campaign_ids:
                camp_idx += 1
                lbl = f"Dec02_Sweep_{camp_idx}"
            else:
                lbl = f"Dec02_Sweep_Exploratory_{sid.split('_')[1]}"
            sweep_rows.append(_analyze_sweep_transfer(p, dec2_ref, lbl))
    dec9_ref = dec9 / "sweeps_3x/bounded_chirp_20_500hz_10s.wav"
    if dec9_ref.exists():
        for idx, p in enumerate(sorted((dec9 / "sweeps_3x").glob("session_*/raw.wav")), 1):
            sweep_rows.append(_analyze_sweep_transfer(p, dec9_ref, f"Dec09_Sweep_{idx}"))

    # 3. P01 Filter Optimization across Nov 25, Dec 2, and Dec 9
    ref_circor = REPO_ROOT / "data/raw/week6_real_pcg_20261026/circor/40058_AV.wav"
    dec2_quiet = sorted((dec2 / "stage_a_quiet_on").glob("**/raw.wav"))[0]
    dec9_quiet = dec9 / "q01_on_1/endurance_raw.wav"

    def _find_trial_wavs(trial_dir: Path) -> tuple[Path | None, Path]:
        hits = sorted(trial_dir.glob("**/raw.wav"))
        cap = hits[0] if hits else (trial_dir / "captured_signal.wav" if (trial_dir / "captured_signal.wav").exists() else None)
        stim = trial_dir / "stimulus_pcg_48000hz.wav"
        return cap, (stim if stim.exists() else ref_circor)

    nov25_quiet = REPO_ROOT / "experiments/phantom/quiet_baselines/session_20261125_093843_959d7eb0/raw.wav"
    p01_candidates: list[tuple[Path, Path, Path, str]] = []
    for trial_dir, q_w, lbl in [
        (REPO_ROOT / "experiments/phantom/trial_20261125_095717_275ae8", dec2_quiet, "Nov25_Cardboard_P01"),
        (REPO_ROOT / "experiments/phantom/trial_20261125_095717_275ae8", nov25_quiet, "Nov25_Cardboard_P01_SameDayQuiet"),
        (REPO_ROOT / "experiments/phantom/trial_20261202_101416_1bcb7c", dec2_quiet, "Dec02_Silicone_PCG_V2"),
        (dec2 / "stage_d_10repeat/trial_20261202_102124_17e2da", dec2_quiet, "Dec02_StageD_Repeat1"),
    ]:
        if trial_dir.exists() and q_w.exists():
            w, r_w = _find_trial_wavs(trial_dir)
            if w is not None:
                p01_candidates.append((w, r_w, q_w, lbl))
    for td in sorted((dec2 / "stage_d_10repeat").glob("trial_*"))[:1]:
        if not any(lbl == "Dec02_StageD_Repeat1" for _, _, _, lbl in p01_candidates):
            w, r_w = _find_trial_wavs(td)
            if w is not None:
                p01_candidates.append((w, r_w, dec2_quiet, "Dec02_StageD_Repeat1"))
    for td in sorted((dec9 / "p01_real").glob("trial_*"))[:1]:
        w, r_w = _find_trial_wavs(td)
        if w is not None:
            p01_candidates.append((w, r_w, dec9_quiet, "Dec09_Silicone_P01"))

    dsp_rows = []
    for cap_w, r_w, q_w, lbl in p01_candidates:
        dsp_rows.extend(_evaluate_p01_variants(cap_w, r_w, q_w, lbl))

    out_json = {
        "noise_and_50hz": noise_rows,
        "sweeps": sweep_rows,
        "p01_dsp_variants": dsp_rows,
    }
    (REPORT_DIR / "dec09_comprehensive_dsp_analysis.json").write_text(json.dumps(out_json, indent=2), encoding="utf-8")

    # Write CSVs
    if noise_rows:
        with (REPORT_DIR / "w05_w12_noise_50hz_table.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(noise_rows[0].keys()))
            w.writeheader()
            w.writerows(noise_rows)
    if dsp_rows:
        with (REPORT_DIR / "w09_w10_p01_dsp_comparison.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(dsp_rows[0].keys()))
            w.writeheader()
            w.writerows(dsp_rows)

    print(f"DSP analysis complete: {len(noise_rows)} noise runs, {len(sweep_rows)} sweeps, {len(dsp_rows)} P01 DSP variants.")


if __name__ == "__main__":
    main()
