#!/usr/bin/env python3
"""AuscultaForge — Real Thesis Results Builder (WP8 + Item 5).

Reads real step JSON reports and raw WAV recordings from a campaign directory and generates
thesis-ready artifacts under ``<out>/results``:
- ``master_results.csv`` & ``master_results.md`` with columns:
  ``experiment, metric, target, measured, N, range, status, source_file, git_commit_sha``
  where ``N`` is the number of VALID measurements (NOT step attempt count).
- Per-experiment CSV summary files.
- 7 separate 300 dpi PNG + SVG figures with English axes (and ``SIMULATED`` watermark
  whenever ``is_simulated`` is True):
  1. ``fig_p01_waveform``
  2. ``fig_sweep_h1_coherence``
  3. ``fig_repeatability_10x``
  4. ``fig_contact_loss_rms``
  5. ``fig_mains_50hz_spectrum``
  6. ``fig_latency_distribution``
  7. ``campaign_coverage``
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import welch
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT / "software"), str(REPO_ROOT / "tools" / "hardware")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

MASTER_COLUMNS = [
    "experiment",
    "metric",
    "target",
    "measured",
    "target_met",
    "N",
    "range",
    "status",
    "source_file",
    "git_commit_sha",
]


def _git_commit_sha(cwd: Path) -> str:
    try:
        out = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=str(cwd), text=True)
        return out.strip()
    except Exception:
        return "UNKNOWN"


def _add_watermark(fig: matplotlib.figure.Figure, text: str) -> None:
    if not text:
        return
    fig.text(
        0.5, 0.5, text,
        fontsize=42, color="crimson", alpha=0.18,
        ha="center", va="center", rotation=28,
        fontweight="bold", transform=fig.transFigure,
    )


def _save_figure(fig: matplotlib.figure.Figure, stem: Path, watermark: str) -> list[str]:
    _add_watermark(fig, watermark)
    png_path = stem.with_suffix(".png")
    svg_path = stem.with_suffix(".svg")
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    fig.savefig(svg_path, bbox_inches="tight")
    plt.close(fig)
    return [str(png_path), str(svg_path)]


def _latest_attempt_json(steps: dict[str, Any], step_id: str, suffix: str) -> Optional[tuple[Path, dict[str, Any]]]:
    s = steps.get(step_id) or {}
    for att in reversed(s.get("attempts") or []):
        for fp in att.get("files") or []:
            p = Path(fp)
            if p.name.endswith(suffix) and p.is_file():
                try:
                    return p, json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    continue
    return None


def _fmt_med_range(vals: list[float], ndigits: int = 4) -> tuple[Any, str]:
    if not vals:
        return "NOT_MEASURED", "N/A"
    med = round(float(np.median(vals)), ndigits)
    rng = f"[{min(vals):.{ndigits}f}, {max(vals):.{ndigits}f}]" if len(vals) >= 2 else f"[{vals[0]:.{ndigits}f}]"
    return med, rng


def _read_mono(path: Path) -> tuple[np.ndarray, int]:
    arr, sr = sf.read(str(path), dtype="float64", always_2d=False)
    if arr.ndim > 1:
        arr = arr.mean(axis=1)
    return np.asarray(arr, dtype=np.float64), int(sr)


def build_thesis_results(campaign_dir: Path, *, out_dir: Optional[Path] = None) -> dict[str, Any]:
    campaign_dir = Path(campaign_dir).resolve()
    results_dir = Path(out_dir).resolve() if out_dir is not None else (campaign_dir / "results")
    results_dir.mkdir(parents=True, exist_ok=True)

    state_path = campaign_dir / "campaign_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    is_sim = bool(state.get("is_simulated", False))
    watermark = "SIMULATED" if is_sim else ""
    git_sha = _git_commit_sha(REPO_ROOT)
    steps = state.get("steps") or {}
    rows: list[dict[str, Any]] = []
    figures: list[str] = []

    def _add_row(
        exp: str,
        metric: str,
        target: str,
        measured: Any,
        n_valid: int,
        rng: str,
        status: str,
        src: str,
        target_met: str = "INFO",
    ) -> None:
        if measured == "NOT_MEASURED" and target_met == "INFO":
            target_met = "NOT_MEASURED"
        rows.append({
            "experiment": exp,
            "metric": metric,
            "target": target,
            "measured": measured,
            "target_met": target_met,
            "N": n_valid,
            "range": rng,
            "status": f"{status} (SIMULATED)" if (is_sim and status not in ("NOT_MEASURED",)) else status,
            "source_file": src,
            "git_commit_sha": git_sha,
        })

    def _eval_target(vals: list[float], op: str, threshold: float) -> str:
        if not vals:
            return "NOT_MEASURED"
        med = float(np.median(vals))
        if op == ">=":
            return "PASS" if med >= threshold else "FAIL"
        if op == "<=":
            return "PASS" if med <= threshold else "FAIL"
        if op == "<":
            return "PASS" if med < threshold else "FAIL"
        return "INFO"

    # 1. P01 Pos A & Pos B (v1 and v2)
    p01_wave_pair: Optional[tuple[Path, Path, str]] = None
    quality_parent_wavs: list[tuple[str, Path]] = []
    for pos_label, step_id in (("PosA", "step_02_pos_a_p01"), ("PosB", "step_05_pos_b_p01")):
        found = _latest_attempt_json(steps, step_id, "step_summary.json")
        if found is None:
            _add_row(f"P01_{pos_label}", "v2_signed_ncc", ">= 0.35", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json", "NOT_MEASURED")
            _add_row(f"P01_{pos_label}", "v2_steady_level_ratio_db", ">= 12.0 dB", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json", "NOT_MEASURED")
            _add_row(f"P01_{pos_label}", "v2_mean_timing_jitter_ms", "<= 45.0 ms", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json", "NOT_MEASURED")
            continue
        p_path, p_data = found
        trials = p_data.get("p01") or []
        v1_ncc = [float(t["alignment_and_similarity"]["normalized_cross_correlation"]) for t in trials if t.get("alignment_and_similarity") and t["alignment_and_similarity"].get("normalized_cross_correlation") is not None]
        v2_ncc = [float(t["evaluation_v2"]["signed_ncc"]) for t in trials if t.get("evaluation_v2") and t["evaluation_v2"].get("signed_ncc") is not None]
        v2_coh = [float(t["evaluation_v2"]["coherence_20_250"]) for t in trials if t.get("evaluation_v2") and t["evaluation_v2"].get("coherence_20_250") is not None]
        v2_s1s2 = [float(t["evaluation_v2"]["s1_s2_matched_fraction"]) for t in trials if t.get("evaluation_v2") and t["evaluation_v2"].get("s1_s2_matched_fraction") is not None]
        v2_jitter = [float(t["evaluation_v2"]["mean_timing_jitter_ms"]) for t in trials if t.get("evaluation_v2") and t["evaluation_v2"].get("mean_timing_jitter_ms") is not None]
        v2_level = [float(t["evaluation_v2"]["steady_level_ratio_db"]) for t in trials if t.get("evaluation_v2") and t["evaluation_v2"].get("steady_level_ratio_db") is not None]
        v2_lag = [float(t["evaluation_v2"]["lag_ms"]) for t in trials if t.get("evaluation_v2") and t["evaluation_v2"].get("lag_ms") is not None]

        m_v1, r_v1 = _fmt_med_range(v1_ncc, 5)
        m_v2, r_v2 = _fmt_med_range(v2_ncc, 5)
        m_coh, r_coh = _fmt_med_range(v2_coh, 4)
        m_s1, r_s1 = _fmt_med_range(v2_s1s2, 4)
        m_jit, r_jit = _fmt_med_range(v2_jitter, 2)
        m_lvl, r_lvl = _fmt_med_range(v2_level, 2)
        m_lag, r_lag = _fmt_med_range(v2_lag, 2)
        src_rel = str(p_path.name)
        _add_row(f"P01_{pos_label}", "v1_ncc", ">= 0.35", m_v1, len(v1_ncc), r_v1, "MEASURED" if v1_ncc else "NOT_MEASURED", src_rel, _eval_target(v1_ncc, ">=", 0.35))
        _add_row(f"P01_{pos_label}", "v2_signed_ncc", ">= 0.35", m_v2, len(v2_ncc), r_v2, "MEASURED" if v2_ncc else "NOT_MEASURED", src_rel, _eval_target(v2_ncc, ">=", 0.35))
        _add_row(f"P01_{pos_label}", "v2_coherence_20_250", ">= 0.40", m_coh, len(v2_coh), r_coh, "MEASURED" if v2_coh else "NOT_MEASURED", src_rel, _eval_target(v2_coh, ">=", 0.40))
        _add_row(f"P01_{pos_label}", "v2_s1_s2_matched_fraction", ">= 0.70", m_s1, len(v2_s1s2), r_s1, "MEASURED" if v2_s1s2 else "NOT_MEASURED", src_rel, _eval_target(v2_s1s2, ">=", 0.70))
        _add_row(f"P01_{pos_label}", "v2_mean_timing_jitter_ms", "<= 45.0 ms", m_jit, len(v2_jitter), r_jit, "MEASURED" if v2_jitter else "NOT_MEASURED", src_rel, _eval_target(v2_jitter, "<=", 45.0))
        _add_row(f"P01_{pos_label}", "v2_steady_level_ratio_db", ">= 12.0 dB", m_lvl, len(v2_level), r_lvl, "MEASURED" if v2_level else "NOT_MEASURED", src_rel, _eval_target(v2_level, ">=", 12.0))
        _add_row(f"P01_{pos_label}", "v2_lag_ms", "Report causal lag", m_lag, len(v2_lag), r_lag, "MEASURED" if v2_lag else "NOT_MEASURED", src_rel, "INFO" if v2_lag else "NOT_MEASURED")

        for t in trials:
            cw = (t.get("capture") or {}).get("raw_wav_path")
            if cw and Path(cw).is_file():
                quality_parent_wavs.append((f"{pos_label}_{t.get('trial_id', len(quality_parent_wavs))}", Path(cw)))

        if pos_label == "PosA" and trials:
            t0 = trials[0]
            sw = (t0.get("stimulus") or {}).get("stimulus_wav_path")
            cw = (t0.get("capture") or {}).get("raw_wav_path")
            if sw and cw and Path(sw).is_file() and Path(cw).is_file():
                p01_wave_pair = (Path(sw), Path(cw), t0.get("trial_id", "P01_PosA"))

    # Fig 1: P01 waveform
    fig, axes = plt.subplots(2, 1, figsize=(9, 4.8), sharex=True)
    if p01_wave_pair is not None:
        sw, cw, tid = p01_wave_pair
        xr, sr_r = _read_mono(sw)
        xc, sr_c = _read_mono(cw)
        tr = np.arange(len(xr)) / sr_r
        tc = np.arange(len(xc)) / sr_c
        axes[0].plot(tr, xr, linewidth=0.6, color="#0f766e")
        axes[1].plot(tc, xc, linewidth=0.6, color="#1d4ed8")
        axes[0].set_title(f"P01 Reference vs Captured Waveform ({tid})")
    else:
        axes[0].text(0.5, 0.5, "NOT_MEASURED", ha="center", va="center", transform=axes[0].transAxes, fontsize=14)
        axes[0].set_title("P01 Reference vs Captured Waveform")
    axes[0].set_ylabel("Ref (FS)")
    axes[1].set_ylabel("Cap (FS)")
    axes[1].set_xlabel("Time (s)")
    for ax in axes:
        ax.grid(alpha=0.25)
    figures.extend(_save_figure(fig, results_dir / "fig_p01_waveform", watermark))

    # 2. Sweep H1 & Coherence
    sw_found = _latest_attempt_json(steps, "step_03_pos_a_sweep", "sweeps_3x.json")
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True)
    if sw_found is not None:
        sw_path, sw_data = sw_found
        sweeps = sw_data.get("sweeps") or []
        cohs = [float(s["mean_coherence_20_500"]) for s in sweeps if s.get("mean_coherence_20_500") is not None]
        m_coh, r_coh = _fmt_med_range(cohs, 4)
        _add_row("Sweep_20_500Hz", "mean_coherence_20_500", ">= 0.50", m_coh, len(cohs), r_coh, "MEASURED" if cohs else "NOT_MEASURED", sw_path.name, _eval_target(cohs, ">=", 0.50))
        f_pts_list = []
        for s in sweeps:
            h1 = s.get("h1_transfer") or {}
            fp = h1.get("freq_points") or {}
            if fp:
                f_pts_list.append(fp)
        if f_pts_list:
            freqs_x = sorted(int(k) for k in f_pts_list[0].keys())
            med_db, med_c = [], []
            for fx in freqs_x:
                vals_db = [float(d[str(fx)]["rel_db_vs_100hz_h1"]) for d in f_pts_list if d.get(str(fx), {}).get("rel_db_vs_100hz_h1") is not None]
                vals_c = [float(d[str(fx)]["coherence"]) for d in f_pts_list if d.get(str(fx), {}).get("coherence") is not None]
                med_db.append(np.median(vals_db) if vals_db else np.nan)
                med_c.append(np.median(vals_c) if vals_c else np.nan)
            axes[0].plot(freqs_x, med_db, marker="o", color="#1d4ed8", label="Median H1 (rel. 100 Hz)")
            axes[1].plot(freqs_x, med_c, marker="s", color="#059669", label="Median Coherence")
            axes[0].legend(loc="best")
            axes[1].legend(loc="best")
        else:
            axes[0].text(0.5, 0.5, "NO H1 POINTS", ha="center", va="center", transform=axes[0].transAxes)
    else:
        _add_row("Sweep_20_500Hz", "mean_coherence_20_500", ">= 0.50", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json")
        axes[0].text(0.5, 0.5, "NOT_MEASURED", ha="center", va="center", transform=axes[0].transAxes, fontsize=14)
    axes[1].axhline(0.5, linestyle="--", color="#dc2626", linewidth=1.0, label="Coherence 0.50")
    axes[0].set_ylabel("Relative Gain vs 100 Hz (dB)")
    axes[1].set_ylabel("Coherence")
    axes[1].set_xlabel("Frequency (Hz)")
    axes[0].set_title("20-500 Hz Sweep Frequency Response (Relative to 100 Hz) & Coherence")
    for ax in axes:
        ax.grid(alpha=0.25)
    figures.extend(_save_figure(fig, results_dir / "fig_sweep_h1_coherence", watermark))

    # 3. Repeatability 10x
    rep_found = _latest_attempt_json(steps, "step_04_pos_a_repeat10", "repeat10_summary.json")
    fig, ax = plt.subplots(figsize=(9, 4.2))
    if rep_found is not None:
        rep_path, rep_data = rep_found
        rm = rep_data.get("repeatability_metrics") or {}
        n_val = int(rm.get("valid_count", 0))
        _add_row("Repeatability_10x", "rms_20_500hz_mean", "Report mean", rm.get("mean_rms", "NOT_MEASURED"), n_val, "N/A", rm.get("status", "NOT_MEASURED"), rep_path.name)
        _add_row("Repeatability_10x", "rms_20_500hz_sd_ddof1", "Report ddof=1 SD", rm.get("sample_sd_rms", "NOT_MEASURED"), n_val, "N/A", rm.get("status", "NOT_MEASURED"), rep_path.name)
        _add_row("Repeatability_10x", "rms_20_500hz_cv_pct", "Report % CV", rm.get("cv_pct", "NOT_MEASURED"), n_val, "N/A", rm.get("status", "NOT_MEASURED"), rep_path.name)
        pc = [c["rms_20_500"] for c in (rm.get("per_capture") or []) if c.get("status") == "VALID" and c.get("rms_20_500") is not None]
        if pc:
            xs = np.arange(1, len(pc) + 1)
            ax.bar(xs, pc, color="#2563eb", alpha=0.8)
            if rm.get("mean_rms") is not None:
                ax.axhline(rm["mean_rms"], color="#111827", linestyle="--", label=f"Mean={rm['mean_rms']:.5f} (CV={rm.get('cv_pct')}%)")
                ax.legend(loc="best")
        else:
            ax.text(0.5, 0.5, "NOT_MEASURED", ha="center", va="center", transform=ax.transAxes, fontsize=14)
    else:
        _add_row("Repeatability_10x", "rms_20_500hz_cv_pct", "Report % CV", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json")
        ax.text(0.5, 0.5, "NOT_MEASURED", ha="center", va="center", transform=ax.transAxes, fontsize=14)
    ax.set_xlabel("Repeat Index")
    ax.set_ylabel("20-500 Hz RMS (FS)")
    ax.set_title("10-Repeat Stability (0.6 s Startup Excluded)")
    ax.grid(axis="y", alpha=0.25)
    figures.extend(_save_figure(fig, results_dir / "fig_repeatability_10x", watermark))

    # 4. Contact loss 3x
    cl_found = _latest_attempt_json(steps, "step_06_contact_loss", "contact_loss_3x_report.json")
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    if cl_found is not None:
        cl_path, cl_data = cl_found
        evals = [t.get("evaluation") or {} for t in (cl_data.get("trials") or [])]
        valid_ev = [e for e in evals if e.get("status") == "EVALUATED" and e.get("loss_to_contact_rms_ratio") is not None]
        ratios = [float(e["loss_to_contact_rms_ratio"]) for e in valid_ev]
        m_rat, r_rat = _fmt_med_range(ratios, 4)
        _add_row("Contact_Loss_3x", "loss_to_contact_rms_ratio", "< 0.70 (marked window)", m_rat, len(valid_ev), r_rat, "EVALUATED" if valid_ev else "INCONCLUSIVE", cl_path.name, _eval_target(ratios, "<", 0.70))
        if valid_ev:
            xs = np.arange(len(valid_ev))
            w = 0.25
            ax.bar(xs - w, [e["pre_rms_20_500"] for e in valid_ev], width=w, label="Pre-Contact")
            ax.bar(xs, [e["during_rms_20_500"] for e in valid_ev], width=w, label="During Lift")
            ax.bar(xs + w, [e["post_rms_20_500"] for e in valid_ev], width=w, label="Restored")
            ax.set_xticks(xs)
            ax.set_xticklabels([f"T{i+1}" for i in xs])
            ax.legend(loc="best")
        else:
            ax.text(0.5, 0.5, "INCONCLUSIVE (UNMARKED)", ha="center", va="center", transform=ax.transAxes, fontsize=13)
    else:
        _add_row("Contact_Loss_3x", "loss_to_contact_rms_ratio", "< 0.70 (marked window)", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json")
        ax.text(0.5, 0.5, "NOT_MEASURED", ha="center", va="center", transform=ax.transAxes, fontsize=14)
    ax.set_ylabel("20-500 Hz RMS (FS)")
    ax.set_title("Contact-Loss Pre / During / Post RMS (Operator-Marked Windows)")
    ax.grid(axis="y", alpha=0.25)
    figures.extend(_save_figure(fig, results_dir / "fig_contact_loss_rms", watermark))

    # 5. 50 Hz mains layouts
    mains_found = _latest_attempt_json(steps, "step_07_mains_layouts", "mains_layouts_capture.json")
    fig, ax = plt.subplots(figsize=(9, 4.4))
    if mains_found is not None:
        m_path, m_data = mains_found
        analysis = m_data.get("analysis") or {}
        layouts = analysis.get("layouts") or {}
        plotted = False
        for lname in ("R0-T0", "R1-T0", "R1-T1"):
            linfo = layouts.get(lname) or {}
            cnt = int(linfo.get("count", 0))
            med_db = linfo.get("median_50hz_db")
            rng_db = f"range={linfo.get('range_50hz_db')} dB" if linfo.get("range_50hz_db") is not None else "N/A"
            _add_row(f"Mains_50Hz_{lname}", "prominence_50hz_db", "Notch OFF, 4s Welch", med_db if med_db is not None else "NOT_MEASURED", cnt, rng_db, linfo.get("status", "NOT_EXECUTED"), m_path.name)
            ldir = m_path.parent / lname
            if ldir.is_dir():
                wavs = sorted(ldir.glob("*.wav"))
                if wavs:
                    arr, sr = _read_mono(wavs[0])
                    nperseg = min(len(arr), int(4 * sr))
                    if nperseg >= 256:
                        f_p, psd = welch(arr, fs=sr, nperseg=nperseg)
                        mask = (f_p >= 35.0) & (f_p <= 65.0)
                        if np.any(mask):
                            ax.semilogy(f_p[mask], np.maximum(psd[mask], 1e-20), label=lname)
                            plotted = True
        if plotted:
            ax.axvline(50.0, linestyle="--", color="#dc2626", linewidth=0.9, label="50 Hz")
            ax.legend(loc="best")
        else:
            ax.text(0.5, 0.5, "NOT_MEASURED", ha="center", va="center", transform=ax.transAxes, fontsize=14)
    else:
        _add_row("Mains_50Hz_Layouts", "prominence_50hz_db", "R0-T0 / R1-T0 / R1-T1", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json")
        ax.text(0.5, 0.5, "NOT_MEASURED", ha="center", va="center", transform=ax.transAxes, fontsize=14)
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("PSD (FS^2/Hz)")
    ax.set_title("50 Hz Mains Interference Spectrum by Cable Layout (Notch OFF)")
    ax.grid(alpha=0.25)
    figures.extend(_save_figure(fig, results_dir / "fig_mains_50hz_spectrum", watermark))

    # 6. Quality detection (auto-generate quality_detection.json from campaign WAVs if absent)
    q_path = campaign_dir / "quality_detection.json"
    if not q_path.is_file() and quality_parent_wavs:
        from evaluate_quality_detection import evaluate_digital_and_physical

        parents_payload = []
        for pid, wpath in quality_parent_wavs:
            sig, sr = _read_mono(wpath)
            parents_payload.append({"parent_id": pid, "sample_rate_hz": sr, "signal": sig})
        qd_res = evaluate_digital_and_physical(parents_payload)
        q_path.write_text(json.dumps(qd_res, indent=2, ensure_ascii=False), encoding="utf-8")

    if q_path.is_file():
        qd = json.loads(q_path.read_text(encoding="utf-8"))
        test_tbl = ((qd.get("digital_injected") or {}).get("test_split")) or {}
        for cls, info in test_tbl.items():
            n_tot = int(info.get("TP", 0)) + int(info.get("FN", 0)) + int(info.get("FP", 0)) + int(info.get("TN", 0))
            _add_row("Quality_Detection_Digital", f"{cls}_recall", "Report recall", info.get("recall", "NOT_COMPUTABLE"), n_tot, f"FPR={info.get('fpr')}", "EVALUATED", q_path.name, "INFO")
    else:
        _add_row("Quality_Detection_Digital", "per_class_recall_fpr", "Parent-split eval", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "quality_detection.json", "NOT_MEASURED")

    # 7. WS voltage
    ws_found = _latest_attempt_json(steps, "step_08_ws_voltage_manual", "ws_voltage_manual.json")
    if ws_found is not None:
        wp, wd = ws_found
        is_m = wd.get("status") == "MEASURED"
        _add_row("WS_Voltage_Oscilloscope", "vmin_vmax_v", "0-3.3 V logic", f"{wd.get('ws_v_min')} / {wd.get('ws_v_max')}" if is_m else "NOT_MEASURED", 1 if is_m else 0, "N/A", wd.get("status", "NOT_MEASURED"), wp.name, "INFO" if is_m else "NOT_MEASURED")
    else:
        _add_row("WS_Voltage_Oscilloscope", "vmin_vmax_v", "0-3.3 V logic", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json", "NOT_MEASURED")

    # 8. E2E Latency
    lat_found = _latest_attempt_json(steps, "step_09_e2e_latency", "e2e_latency_report.json")
    fig, ax = plt.subplots(figsize=(8.5, 4.0))
    if lat_found is not None:
        lp, ld = lat_found
        has_ext = ld.get("e2e_latency_status") == "MEASURED_WITH_EXTERNAL_MARKER"
        m_ext = ld.get("marker_latency_ms_median")
        _add_row("E2E_Latency", "marker_latency_ms", "External marker required", m_ext if has_ext else "NOT_MEASURED", int(ld.get("repeats_detected", 0)) if has_ext else 0, f"range={ld.get('marker_latency_ms_range')}" if has_ext else "N/A", ld.get("e2e_latency_status", "NOT_MEASURED"), lp.name, "PASS" if has_ext else "NOT_MEASURED")
        _add_row("E2E_Latency", "host_observed_lag_ms", "Software timing only", ld.get("host_observed_lag_ms_median", "NOT_MEASURED"), int(ld.get("repeats_detected", 0)), f"range={ld.get('host_observed_lag_ms_range')}" if ld.get("host_observed_lag_ms_range") is not None else "N/A", "HOST_LAG_ONLY", lp.name, "INFO")
        hlags = [float(r["host_observed_lag_ms"]) for r in (ld.get("repeats") or []) if r.get("host_observed_lag_ms") is not None]
        if hlags:
            ax.hist(hlags, bins=min(10, max(3, len(hlags))), color="#7c3aed", alpha=0.8, edgecolor="white")
            ax.set_xlabel("Host-Observed Lag (ms, software timing only)")
        else:
            ax.text(0.5, 0.5, "NOT_MEASURED", ha="center", va="center", transform=ax.transAxes, fontsize=14)
    else:
        _add_row("E2E_Latency", "marker_latency_ms", "External marker required", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json", "NOT_MEASURED")
        ax.text(0.5, 0.5, "NOT_MEASURED", ha="center", va="center", transform=ax.transAxes, fontsize=14)
    ax.set_ylabel("Repeat Count")
    ax.set_title("Latency Repeat Distribution")
    ax.grid(axis="y", alpha=0.25)
    figures.extend(_save_figure(fig, results_dir / "fig_latency_distribution", watermark))

    # 9. Endurance 30 min — strictly validated by validate_endurance_manifest (never trust raw 'PASSED')
    end_found = _latest_attempt_json(steps, "step_10_endurance_30min", "endurance_manifest.json")
    if end_found is not None:
        from validate_endurance_manifest import validate_endurance_manifest

        ep, ed = end_found
        val = validate_endurance_manifest(ed)
        is_valid = bool(val["valid"])
        err_summary = f"gaps={ed.get('sequence_gaps')}, crc={ed.get('crc_errors')}"
        if not is_valid and val["errors"]:
            err_summary = f"{err_summary}; {val['errors'][0]}"
        _add_row(
            "Endurance_30min_SingleSession",
            "samples_received",
            "86,400,000 samples / 0 drops",
            ed.get("samples_received", "NOT_MEASURED"),
            1 if is_valid else 0,
            err_summary,
            "PASS" if is_valid else "FAIL",
            ep.name,
            "PASS" if is_valid else "FAIL",
        )
    else:
        _add_row("Endurance_30min_SingleSession", "samples_received", "86,400,000 samples / 0 drops", "NOT_MEASURED", 0, "N/A", "NOT_MEASURED", "campaign_state.json", "NOT_MEASURED")

    # Write per-experiment CSVs
    per_exp_csvs: list[str] = []
    by_exp: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_exp.setdefault(r["experiment"], []).append(r)
    for exp_name, exp_rows in by_exp.items():
        exp_csv = results_dir / f"{exp_name.lower()}.csv"
        with exp_csv.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=MASTER_COLUMNS)
            w.writeheader()
            w.writerows(exp_rows)
        per_exp_csvs.append(str(exp_csv))

    master_csv = results_dir / "master_results.csv"
    with master_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MASTER_COLUMNS)
        w.writeheader()
        w.writerows(rows)

    title_suffix = " [SIMULATED]" if is_sim else ""
    md_lines = [f"# AuscultaForge — Master Thesis Results{title_suffix}", ""]
    if is_sim:
        md_lines.extend(["> **WATERMARK: SIMULATED** — Generated from a simulated campaign. NOT physical evidence.", ""])
    md_lines.extend([
        f"- **Campaign Directory:** `{campaign_dir.name}`",
        f"- **Git Commit:** `{git_sha}`",
        "",
        "| Experiment | Metric | Target | Measured | Target Met | N | Range | Status | Source File | Git SHA |",
        "|---|---|---|---|---|---:|---|---|---|---|",
    ])
    for r in rows:
        md_lines.append(
            f"| {r['experiment']} | {r['metric']} | {r['target']} | {r['measured']} | {r['target_met']} | "
            f"{r['N']} | {r['range']} | {r['status']} | {r['source_file']} | {r['git_commit_sha']} |"
        )
    master_md = results_dir / "master_results.md"
    master_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    # Summary coverage bar chart (valid N per row group)
    cov_labels = list(by_exp.keys())
    cov_counts = [max(int(r["N"]) for r in rs) for rs in by_exp.values()]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    y_pos = np.arange(len(cov_labels))
    ax.barh(y_pos, cov_counts, color="#2563eb" if not is_sim else "#dc2626", alpha=0.85)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(cov_labels)
    ax.invert_yaxis()
    ax.set_xlabel("Valid Measurement Count (N)")
    ax.set_title(f"AuscultaForge Valid Measurement Coverage{title_suffix}")
    ax.grid(axis="x", alpha=0.3)
    figures.extend(_save_figure(fig, results_dir / "campaign_coverage", watermark))

    return {
        "results_dir": str(results_dir),
        "is_simulated": is_sim,
        "watermark": watermark,
        "git_commit_sha": git_sha,
        "master_csv": str(master_csv),
        "master_md": str(master_md),
        "per_experiment_csvs": per_exp_csvs,
        "figures": figures,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build thesis-ready CSV/PNG/SVG results from a campaign directory.")
    parser.add_argument("--campaign-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    summary = build_thesis_results(args.campaign_dir, out_dir=args.out_dir)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
