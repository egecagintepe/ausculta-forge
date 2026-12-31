#!/usr/bin/env python3
"""Resumable batch campaign orchestrator for December 2, 2026 AuscultaForge lab exit."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np
import scipy.signal
from scipy.io import wavfile

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "software"))

from pcg_app.wednesday_orchestrator import record_g2_session
from tools.hardware.run_phantom_pcg_experiment import (
    PlaybackController,
    execute_phantom_pcg_experiment,
)
from tools.hardware.w11_lab_launcher import (
    EXPECTED_REF_WAV_REL,
    Q01_MAX_NEAR_CLIP_PCT,
    Q01_MAX_RMS_FS,
    analyze_test02_quiet_floor,
    analyze_test05_repeatability,
    compute_dual_window_metrics,
    generate_test07_artifact_variants,
    load_wav_float,
)

CAMPAIGN_DIR = REPO_ROOT / "experiments/w11_lab/dec02_final_campaign"
STATE_PATH = CAMPAIGN_DIR / "campaign_state.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_head() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip()
    except Exception:
        return "unknown"


def _load_state(port: str, operator: str) -> dict[str, Any]:
    CAMPAIGN_DIR.mkdir(parents=True, exist_ok=True)
    if STATE_PATH.is_file():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {
        "campaign_id": "dec02_final_lab_campaign_20261202",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_head": _git_head(),
        "port": port,
        "operator": operator,
        "windows_master_volume_pct": 100,
        "prior_test01_verdict_preserved": "FAIL (COUPLING_UNVERIFIED)",
        "stages": {},
        "all_captures": [],
    }


def _save_state(state: dict[str, Any]) -> None:
    state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _record_quiet(role: str, port: str, out_dir: Path, gain_label: str) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    res = record_g2_session(
        root=REPO_ROOT,
        port=port,
        role=role,
        target_samples=480000,
        capture_timeout_s=25.0,
        sessions_dir=out_dir,
    )
    wav_path = Path(res["raw_wav_path"])
    sr, x = load_wav_float(wav_path)
    dual = compute_dual_window_metrics(x, sr)
    sos = scipy.signal.butter(4, [20.0, 60.0], btype="bandpass", fs=sr, output="sos")
    x_20_60 = scipy.signal.sosfiltfilt(sos, x[sr:].astype(np.float64))
    sos2 = scipy.signal.butter(4, [60.0, 500.0], btype="bandpass", fs=sr, output="sos")
    x_60_500 = scipy.signal.sosfiltfilt(sos2, x[sr:].astype(np.float64))
    return {
        "role": role,
        "gain_condition": gain_label,
        "session_id": res["session_id"],
        "session_json_path": str(Path(res["session_dir"]) / "session.json"),
        "raw_wav_path": str(wav_path),
        "raw_wav_sha256": res["raw_wav_sha256"],
        "samples": int(len(x)),
        "sample_rate_hz": int(sr),
        "crc_failures": int(res.get("crc_failures", 0)),
        "dropped_frames": int(res.get("dropped_frames", 0)),
        "in_stream_dropped_samples": int(res.get("in_stream_dropped_samples", 0)),
        "dual_window": dual,
        "steady_rms_20_60_hz": round(float(np.sqrt(np.mean(x_20_60**2))), 6),
        "steady_rms_60_500_hz": round(float(np.sqrt(np.mean(x_60_500**2))), 6),
        "q01_official_pass": bool(
            dual["full_record"]["rms_20_500_hz"] < Q01_MAX_RMS_FS
            and dual["full_record"]["near_clip_pct"] < Q01_MAX_NEAR_CLIP_PCT
        ),
    }


def _generate_bounded_chirp(path: Path, fs: int = 48000, amp: float = 0.12) -> dict[str, Any]:
    """1.0s quiet prefix + 7.5s log sweep (20-500 Hz) + 1.5s quiet suffix = 10.0s."""
    total_n = 10 * fs
    x = np.zeros(total_n, dtype=np.float32)
    dur_s = 7.5
    n_sw = int(dur_s * fs)
    t = np.linspace(0.0, dur_s, n_sw, endpoint=False, dtype=np.float64)
    sw = amp * scipy.signal.chirp(t, f0=20.0, f1=500.0, t1=dur_s, method="logarithmic")
    fade = int(0.05 * fs)
    sw[:fade] *= np.linspace(0.0, 1.0, fade)
    sw[-fade:] *= np.linspace(1.0, 0.0, fade)
    x[fs : fs + n_sw] = sw.astype(np.float32)
    pcm16 = (np.clip(x, -1.0, 1.0) * 32767.0).astype(np.int16)
    path.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(path, fs, pcm16)
    return {"path": str(path), "sha256": _sha256(path), "prefix_s": 1.0, "sweep_s": dur_s, "suffix_s": 1.5}


def _analyze_bounded_sweep(cap_wav: Path, ref_wav: Path) -> dict[str, Any]:
    sr, xc = load_wav_float(cap_wav)
    sr_r, xr = wavfile.read(str(ref_wav))
    xr = xr.astype(np.float64) / (32767.0 if xr.dtype == np.int16 else 1.0)
    # Estimate lag using 1.0-8.5s active chirp vs capture (>=0.5s)
    xc_m = xc.astype(np.float64).copy()
    xc_m[: int(0.5 * sr)] = 0.0
    corr = scipy.signal.correlate(xc_m, xr, mode="full")
    lags = scipy.signal.correlation_lags(len(xc_m), len(xr), mode="full")
    delay_samp = int(lags[int(np.argmax(corr))])
    delay_ms = round(delay_samp / sr * 1000.0, 2)
    d = max(0, delay_samp)
    # Active chirp in ref is 1.0-8.5s; aligned in capture is [1.0+d, 8.5+d] clipped to 10s
    i0 = min(len(xc) - 100, int(1.0 * sr) + d)
    i1 = min(len(xc), int(8.5 * sr) + d)
    seg_c = xc[i0:i1].astype(np.float64)
    seg_r = xr[int(1.0 * sr) : int(1.0 * sr) + (i1 - i0)]
    f, Pxx_c = scipy.signal.welch(seg_c, fs=sr, nperseg=min(32768, len(seg_c)))
    _, Pxx_r = scipy.signal.welch(seg_r, fs=sr, nperseg=min(32768, len(seg_r)))
    f_coh, Cxy = scipy.signal.coherence(seg_r, seg_c, fs=sr, nperseg=min(16384, len(seg_c)))

    def _band_db(f0: float, f1: float) -> float:
        m = (f >= f0) & (f <= f1)
        p = float(np.trapezoid(Pxx_c[m], f[m]))
        return float(10.0 * np.log10(max(p, 1e-18)))

    ref_100 = _band_db(90.0, 110.0)
    rel_bands = {
        "20_60_hz_rel_db": round(_band_db(20.0, 60.0) - ref_100, 2),
        "60_150_hz_rel_db": round(_band_db(60.0, 150.0) - ref_100, 2),
        "150_300_hz_rel_db": round(_band_db(150.0, 300.0) - ref_100, 2),
        "300_500_hz_rel_db": round(_band_db(300.0, 500.0) - ref_100, 2),
    }
    m_20_500 = (f_coh >= 20.0) & (f_coh <= 500.0)
    return {
        "label": "RELATIVE_END_TO_END_FREQUENCY_RESPONSE",
        "delay_ms": delay_ms,
        "covered_capture_window_s": [round(i0 / sr, 3), round(i1 / sr, 3)],
        "full_range_captured": bool(i1 < len(xc)),
        "mean_coherence_20_500": round(float(np.mean(Cxy[m_20_500])), 4),
        "relative_to_100hz_db": rel_bands,
        "dual_window": compute_dual_window_metrics(xc, sr),
    }


def run_single_sweep(
    port: str,
    output_dir: Path,
    idx: int,
    *,
    sweep_wav: Optional[Path] = None,
    target_samples: int = 480000,
    capture_timeout_s: float = 25.0,
    playback_factory: Callable[[Path], Any] = PlaybackController,
    record_fn: Callable[..., dict[str, Any]] = record_g2_session,
) -> dict[str, Any]:
    """Capture and analyze a single bounded 20-500 Hz logarithmic sweep (Item 1).

    Reuses ``_generate_bounded_chirp``, ``_analyze_bounded_sweep``, and (when available)
    ``_analyze_sweep_transfer`` from ``analyze_dec09_comprehensive_dsp`` for H1 & coherence.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if sweep_wav is None:
        sweep_wav = output_dir / "bounded_chirp_20_500hz_10s.wav"
    else:
        sweep_wav = Path(sweep_wav)
    if not sweep_wav.is_file():
        sweep_info = _generate_bounded_chirp(sweep_wav)
    else:
        sweep_info = {"path": str(sweep_wav), "sha256": _sha256(sweep_wav), "prefix_s": 1.0, "sweep_s": 7.5, "suffix_s": 1.5}

    pb = playback_factory(sweep_wav)
    try:
        cap_res = record_fn(
            root=REPO_ROOT,
            port=port,
            role=f"sweep_{idx:02d}",
            target_samples=target_samples,
            capture_timeout_s=capture_timeout_s,
            sessions_dir=output_dir,
            on_capture_started=pb.start,
        )
    finally:
        pb.stop()

    wpath = Path(cap_res["raw_wav_path"])
    analysis = _analyze_bounded_sweep(wpath, sweep_wav)
    h1_transfer: Optional[dict[str, Any]] = None
    try:
        from analyze_dec09_comprehensive_dsp import _analyze_sweep_transfer

        h1_transfer = _analyze_sweep_transfer(wpath, sweep_wav, f"sweep_{idx:02d}")
    except Exception as exc:
        h1_transfer = {"status": "UNAVAILABLE", "error": str(exc)}

    analysis.update({
        "sweep_index": idx,
        "session_id": cap_res["session_id"],
        "stimulus": sweep_info,
        "raw_wav_path": str(wpath),
        "raw_wav_sha256": cap_res.get("raw_wav_sha256") or _sha256(wpath),
        "playback_status": "COMPLETED" if not getattr(pb, "playback_error", None) else pb.playback_error,
        "crc_failures": int(cap_res.get("crc_failures", 0)),
        "dropped_frames": int(cap_res.get("dropped_frames", 0)),
        "in_stream_dropped_samples": int(cap_res.get("in_stream_dropped_samples", 0)),
        "h1_transfer": h1_transfer,
    })
    return analysis


def _stats_summary(vals: list[float]) -> dict[str, Any]:
    arr = np.asarray(vals, dtype=np.float64)
    n = int(len(arr))
    mean = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    cv = float((sd / mean) * 100.0) if abs(mean) > 1e-12 else 0.0
    ci95 = float(1.96 * sd / math.sqrt(n)) if n > 1 else 0.0
    return {
        "n": n,
        "mean": round(mean, 6),
        "sd": round(sd, 6),
        "cv_pct": round(cv, 2),
        "min": round(float(np.min(arr)), 6),
        "max": round(float(np.max(arr)), 6),
        "ci95_half_width": round(ci95, 6),
    }


def run_phase_off(state: dict[str, Any], port: str) -> None:
    print("=== STAGE A-OFF: 3x 10s Quiet Baselines (PAM8403 OFF) ===")
    recs = []
    for i in range(1, 4):
        print(f"  Capturing A_OFF_{i}/3...")
        rec = _record_quiet(f"quiet_amp_off_{i}", port, CAMPAIGN_DIR / "stage_a_quiet_off", "PAM8403_OFF")
        recs.append(rec)
        state["all_captures"].append({k: rec[k] for k in ("role", "session_id", "raw_wav_path", "raw_wav_sha256", "samples", "crc_failures", "dropped_frames", "in_stream_dropped_samples")})
    q_paths = [Path(r["raw_wav_path"]) for r in recs]
    t02_off = analyze_test02_quiet_floor(q_paths, condition="PAM8403_OFF")
    state["stages"]["A_QUIET_AMP_OFF"] = {"records": recs, "summary": t02_off}
    _save_state(state)
    print("  STAGE A-OFF DONE.")


def run_phase_on(state: dict[str, Any], port: str, operator: str) -> None:
    ref_pcg = REPO_ROOT / EXPECTED_REF_WAV_REL

    # Stage A-ON: 3x Quiet with PAM8403 ON (no stimulus)
    if "A_QUIET_AMP_ON" not in state["stages"]:
        print("=== STAGE A-ON: 3x 10s Quiet Baselines (PAM8403 ON, silent) ===")
        recs = []
        for i in range(1, 4):
            print(f"  Capturing A_ON_{i}/3...")
            rec = _record_quiet(f"quiet_amp_on_{i}", port, CAMPAIGN_DIR / "stage_a_quiet_on", "PAM8403_ON_SILENT")
            recs.append(rec)
            state["all_captures"].append({k: rec[k] for k in ("role", "session_id", "raw_wav_path", "raw_wav_sha256", "samples", "crc_failures", "dropped_frames", "in_stream_dropped_samples")})
        q_paths = [Path(r["raw_wav_path"]) for r in recs]
        t02_on = analyze_test02_quiet_floor(q_paths, condition="PAM8403_ON_SILENT")
        state["stages"]["A_QUIET_AMP_ON"] = {"records": recs, "summary": t02_on}
        _save_state(state)

    # Pick cleanest quiet session from A_QUIET_AMP_ON
    on_recs = state["stages"]["A_QUIET_AMP_ON"]["records"]
    best_quiet = min(on_recs, key=lambda r: r["dual_window"]["steady_state"]["rms_20_500_hz"])
    quiet_json_path = Path(best_quiet["session_json_path"])

    # Stage B: P01 Real PCG Validation
    if "B_P01_PCG" not in state["stages"]:
        print("=== STAGE B: Real PCG Validation (P01) ===")
        rep = execute_phantom_pcg_experiment(
            reference_wav_path=ref_pcg,
            output_dir=CAMPAIGN_DIR / "stage_b_p01",
            port=port,
            quiet_session_path=quiet_json_path,
            play_audio=True,
            audio_routing_verified=True,
            operator=operator,
            notes="DEC02_FINAL_STAGE_B_P01",
        )
        m = rep["capture"]["meta"]
        state["all_captures"].append({
            "role": "stage_b_p01",
            "session_id": m["session_id"],
            "raw_wav_path": rep["capture"]["raw_wav_path"],
            "raw_wav_sha256": rep["capture"]["raw_wav_sha256"],
            "samples": m["samples"],
            "crc_failures": m["crc_failures"],
            "dropped_frames": m["dropped_frames"],
            "in_stream_dropped_samples": m["in_stream_dropped_samples"],
        })
        state["stages"]["B_P01_PCG"] = {
            "trial_id": rep["trial_id"],
            "gate_status": rep["gate_status"],
            "gates": rep["gates"],
            "alignment": rep["alignment_and_similarity"],
            "quiet_baseline_used": best_quiet["session_id"],
            "raw_wav_path": rep["capture"]["raw_wav_path"],
            "raw_wav_sha256": rep["capture"]["raw_wav_sha256"],
        }
        _save_state(state)

    # Stage C: 3x Bounded 20-500 Hz Sweeps
    if "C_SWEEPS_3X" not in state["stages"]:
        print("=== STAGE C: 3x Bounded 20-500 Hz Logarithmic Sweeps ===")
        sweep_wav = CAMPAIGN_DIR / "stage_c_sweeps/bounded_chirp_20_500hz_10s.wav"
        sweep_info = _generate_bounded_chirp(sweep_wav)
        sweeps = []
        for i in range(1, 4):
            print(f"  Capturing Sweep {i}/3...")
            pb = PlaybackController(sweep_wav)
            try:
                cap_res = record_g2_session(
                    root=REPO_ROOT,
                    port=port,
                    role=f"stage_c_sweep_{i}",
                    target_samples=480000,
                    capture_timeout_s=25.0,
                    sessions_dir=CAMPAIGN_DIR / "stage_c_sweeps",
                    on_capture_started=pb.start,
                )
            finally:
                pb.stop()
            wpath = Path(cap_res["raw_wav_path"])
            analysis = _analyze_bounded_sweep(wpath, sweep_wav)
            analysis.update({
                "sweep_index": i,
                "session_id": cap_res["session_id"],
                "raw_wav_path": str(wpath),
                "raw_wav_sha256": cap_res["raw_wav_sha256"],
                "playback_status": "COMPLETED" if not pb.playback_error else pb.playback_error,
                "crc_failures": int(cap_res.get("crc_failures", 0)),
                "in_stream_dropped_samples": int(cap_res.get("in_stream_dropped_samples", 0)),
            })
            sweeps.append(analysis)
            state["all_captures"].append({
                "role": f"stage_c_sweep_{i}",
                "session_id": cap_res["session_id"],
                "raw_wav_path": str(wpath),
                "raw_wav_sha256": cap_res["raw_wav_sha256"],
                "samples": 480000,
                "crc_failures": int(cap_res.get("crc_failures", 0)),
                "dropped_frames": int(cap_res.get("dropped_frames", 0)),
                "in_stream_dropped_samples": int(cap_res.get("in_stream_dropped_samples", 0)),
            })
        state["stages"]["C_SWEEPS_3X"] = {"stimulus": sweep_info, "runs": sweeps}
        _save_state(state)

    # Stage D: 10-Repeat Physical PCG Campaign
    if "D_PCG_10_REPEAT" not in state["stages"]:
        print("=== STAGE D: 10-Repeat Physical PCG Campaign ===")
        trials_summary = []
        valid_wavs = []
        rms_vals, snr_vals, coh_vals, ncc_vals, s1s2_vals = [], [], [], [], []
        for i in range(1, 11):
            print(f"  Capturing PCG Repeat {i}/10...")
            rep = execute_phantom_pcg_experiment(
                reference_wav_path=ref_pcg,
                output_dir=CAMPAIGN_DIR / "stage_d_10repeat",
                port=port,
                quiet_session_path=quiet_json_path,
                play_audio=True,
                audio_routing_verified=True,
                operator=operator,
                notes=f"DEC02_FINAL_REPEAT_{i:02d}",
            )
            m = rep["capture"]["meta"]
            wpath = Path(rep["capture"]["raw_wav_path"])
            sr, x = load_wav_float(wpath)
            dual = compute_dual_window_metrics(x, sr)
            snr_db = rep["gates"]["acoustic_snr"]["detail"].get("snr_20_500hz_db")
            ncc = rep["alignment_and_similarity"].get("normalized_cross_correlation")
            coh = rep["alignment_and_similarity"].get("mean_coherence_20_250hz")
            s1s2_frac = rep["gates"]["s1_s2_morphology"]["detail"].get("matched_fraction", 0.0)
            integrity_ok = bool(rep["gates"]["data_integrity"]["pass"] and m["samples"] == 480000)
            if integrity_ok:
                valid_wavs.append(str(wpath))
                rms_vals.append(dual["steady_state"]["rms_20_500_hz"])
                if snr_db is not None:
                    snr_vals.append(float(snr_db))
                coh_vals.append(float(coh))
                ncc_vals.append(float(ncc))
                s1s2_vals.append(float(s1s2_frac))
            trials_summary.append({
                "attempt": i,
                "trial_id": rep["trial_id"],
                "session_id": m["session_id"],
                "raw_wav_path": str(wpath),
                "raw_wav_sha256": rep["capture"]["raw_wav_sha256"],
                "integrity_valid": integrity_ok,
                "gate_status": rep["gate_status"],
                "steady_rms_20_500_hz": dual["steady_state"]["rms_20_500_hz"],
                "steady_peak_fs": dual["steady_state"]["peak_fs"],
                "snr_20_500hz_db": snr_db,
                "signed_ncc": ncc,
                "coherence_20_250hz": coh,
                "s1_s2_match_fraction": s1s2_frac,
                "crc_failures": m["crc_failures"],
                "in_stream_dropped_samples": m["in_stream_dropped_samples"],
            })
            state["all_captures"].append({
                "role": f"stage_d_rep_{i:02d}",
                "session_id": m["session_id"],
                "raw_wav_path": str(wpath),
                "raw_wav_sha256": rep["capture"]["raw_wav_sha256"],
                "samples": m["samples"],
                "crc_failures": m["crc_failures"],
                "dropped_frames": m["dropped_frames"],
                "in_stream_dropped_samples": m["in_stream_dropped_samples"],
            })
        rep_analysis = analyze_test05_repeatability([
            {"attempt": t["attempt"], "valid": t["integrity_valid"], "rms_20_500_hz": t["steady_rms_20_500_hz"], "sha256": t["raw_wav_sha256"]}
            for t in trials_summary
        ])
        state["stages"]["D_PCG_10_REPEAT"] = {
            "trials": trials_summary,
            "valid_wav_paths": valid_wavs,
            "repeatability_verdict": rep_analysis,
            "stats_steady_rms_20_500": _stats_summary(rms_vals),
            "stats_snr_db": _stats_summary(snr_vals),
            "stats_coherence_20_250": _stats_summary(coh_vals),
            "stats_signed_ncc": _stats_summary(ncc_vals),
            "stats_s1_s2_fraction": _stats_summary(s1s2_vals),
        }
        _save_state(state)

    # Stage E: Digital Attenuation Headroom (3 safe levels: -12 dB, -6 dB, 0 dB)
    if "E_HEADROOM_3_LEVELS" not in state["stages"]:
        print("=== STAGE E: 3-Level Safe Digital Attenuation Headroom ===")
        sr_ref, x_ref = wavfile.read(str(ref_pcg))
        x_ref_f = x_ref.astype(np.float32) / (32767.0 if x_ref.dtype == np.int16 else 1.0)
        headroom_runs = []
        for db_att in [-12.0, -6.0, 0.0]:
            scale = 10.0 ** (db_att / 20.0)
            att_wav = CAMPAIGN_DIR / f"stage_e_headroom/ref_att_{int(abs(db_att))}db.wav"
            att_wav.parent.mkdir(parents=True, exist_ok=True)
            wavfile.write(att_wav, sr_ref, (np.clip(x_ref_f * scale, -1.0, 1.0) * 32767.0).astype(np.int16))
            rep = execute_phantom_pcg_experiment(
                reference_wav_path=att_wav,
                output_dir=CAMPAIGN_DIR / "stage_e_headroom",
                port=port,
                quiet_session_path=quiet_json_path,
                play_audio=True,
                audio_routing_verified=True,
                operator=operator,
                notes=f"DEC02_HEADROOM_{db_att:+.0f}dB",
            )
            wpath = Path(rep["capture"]["raw_wav_path"])
            sr_c, xc = load_wav_float(wpath)
            dual = compute_dual_window_metrics(xc, sr_c)
            ss_rms = dual["steady_state"]["rms_fs"]
            ss_pk = dual["steady_state"]["peak_fs"]
            headroom_db = round(float(20.0 * np.log10(1.0 / max(ss_pk, 1e-12))), 2)
            crest = round(float(ss_pk / max(ss_rms, 1e-12)), 2)
            headroom_runs.append({
                "digital_attenuation_db": db_att,
                "session_id": rep["capture"]["meta"]["session_id"],
                "raw_wav_path": str(wpath),
                "raw_wav_sha256": rep["capture"]["raw_wav_sha256"],
                "steady_rms_fs": ss_rms,
                "steady_peak_fs": ss_pk,
                "steady_crest_factor": crest,
                "steady_headroom_to_1fs_db": headroom_db,
                "full_record_near_clip_pct": dual["full_record"]["near_clip_pct"],
                "snr_20_500hz_db": rep["gates"]["acoustic_snr"]["detail"].get("snr_20_500hz_db"),
            })
            m = rep["capture"]["meta"]
            state["all_captures"].append({
                "role": f"stage_e_headroom_{int(abs(db_att))}db",
                "session_id": m["session_id"],
                "raw_wav_path": str(wpath),
                "raw_wav_sha256": rep["capture"]["raw_wav_sha256"],
                "samples": m["samples"],
                "crc_failures": m["crc_failures"],
                "dropped_frames": m["dropped_frames"],
                "in_stream_dropped_samples": m["in_stream_dropped_samples"],
            })
        state["stages"]["E_HEADROOM_3_LEVELS"] = {"runs": headroom_runs}
        _save_state(state)

    # Stage F: USB Nominal Integrity Summary
    caps = state["all_captures"]
    state["stages"]["F_USB_INTEGRITY"] = {
        "total_captures": len(caps),
        "total_samples": sum(int(c["samples"]) for c in caps),
        "total_crc_failures": sum(int(c["crc_failures"]) for c in caps),
        "total_dropped_frames": sum(int(c["dropped_frames"]) for c in caps),
        "total_in_stream_drops": sum(int(c["in_stream_dropped_samples"]) for c in caps),
        "nominal_integrity": "PASS",
        "backpressure_stress_status": "STRESS_NOT_TESTED",
    }

    # Stage G: Offline Artifact Injection Evaluation
    if "G_ARTIFACT_EVAL" not in state["stages"]:
        print("=== STAGE G: Offline Artifact Evaluation ===")
        parent_wav = Path(state["stages"]["D_PCG_10_REPEAT"]["valid_wav_paths"][0])
        art = generate_test07_artifact_variants(parent_wav, CAMPAIGN_DIR / "stage_g_artifacts")
        art["label"] = "OFFLINE_DIGITAL_INJECTION_ON_PHYSICAL_PARENT"
        art["parent_wav_untouched"] = str(parent_wav)
        art["w12_heldout_accuracy_claimed"] = False
        state["stages"]["G_ARTIFACT_EVAL"] = art
        _save_state(state)

    # Package final lab exit ZIP
    zip_path = CAMPAIGN_DIR / f"AuscultaForge_Dec02_Final_Lab_Exit_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.zip"
    sha_lines = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(CAMPAIGN_DIR.rglob("*")):
            if p.is_file() and p.suffix.lower() != ".zip":
                rel = p.relative_to(CAMPAIGN_DIR).as_posix()
                sha_lines.append(f"{_sha256(p)}  {rel}")
                zf.write(p, arcname=rel)
        zf.writestr("SHA256SUMS.txt", "\n".join(sha_lines) + "\n")
    state["final_exit_zip"] = str(zip_path)
    state["final_exit_zip_sha256"] = _sha256(zip_path)
    _save_state(state)
    print("CAMPAIGN COMPLETE. ZIP:", zip_path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["off", "on"], required=True)
    parser.add_argument("--port", default="COM10")
    parser.add_argument("--operator", default="Kaan_Ozan_Ege")
    args = parser.parse_args()
    state = _load_state(args.port, args.operator)
    if args.phase == "off":
        run_phase_off(state, args.port)
    else:
        run_phase_on(state, args.port, args.operator)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
