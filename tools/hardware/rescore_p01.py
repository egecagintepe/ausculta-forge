"""Rescore preserved physical P01 trials under both v1 (preserved) and proposed v2 evaluation.

Never modifies any original raw WAV, session JSON, or official trial report.
Writes docs/review/p01_v1_v2_rescore.csv and docs/review/p01_v1_v2_rescore.json.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any, Optional

import numpy as np
import scipy.signal
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT / "software"), str(REPO_ROOT / "tools" / "hardware")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from run_phantom_pcg_experiment import evaluate_p01_v2  # noqa: E402


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_mono(path: Path, target_sr: int = 48000) -> tuple[np.ndarray, int]:
    data, sr = sf.read(str(path), dtype="float64", always_2d=False)
    if data.ndim > 1:
        data = data.mean(axis=1)
    if int(sr) != target_sr:
        gcd = math.gcd(int(sr), target_sr)
        data = scipy.signal.resample_poly(data, target_sr // gcd, int(sr) // gcd)
        sr = target_sr
    return np.asarray(data, dtype=np.float64), int(sr)


def _find_trial_specs(root: Path) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = [
        {
            "label": "Nov25_Cardboard_P01",
            "date": "2026-11-25",
            "group": "Nov25",
            "trial_dir": root / "experiments/phantom/trial_20261125_095717_275ae8",
            "quiet_wav": root / "experiments/phantom/quiet_baselines/session_20261125_093843_959d7eb0/raw.wav",
            "quiet_note": "same_day_quiet_session_20261125_093843_959d7eb0",
        },
        {
            "label": "Dec02_Phantom_P01_V1",
            "date": "2026-12-02",
            "group": "Dec02_Pilot",
            "trial_dir": root / "experiments/phantom/trial_20261202_100032_8f89f3",
            "quiet_wav": root / "experiments/w11_lab/dec02_final_campaign/stage_a_quiet_on/session_20261202_102751_0c5e85aa/raw.wav",
            "quiet_note": "dec02_stage_a_quiet_on_proxy",
        },
        {
            "label": "Dec02_Phantom_P01_V2",
            "date": "2026-12-02",
            "group": "Dec02_Pilot",
            "trial_dir": root / "experiments/phantom/trial_20261202_101416_1bcb7c",
            "quiet_wav": root / "experiments/w11_lab/dec02_final_campaign/stage_a_quiet_on/session_20261202_102751_0c5e85aa/raw.wav",
            "quiet_note": "dec02_stage_a_quiet_on_proxy",
        },
        {
            "label": "Dec02_StageB_P01",
            "date": "2026-12-02",
            "group": "Dec02_StageB",
            "trial_dir": root / "experiments/w11_lab/dec02_final_campaign/stage_b_p01/trial_20261202_102828_b0fbfb",
            "quiet_wav": root / "experiments/w11_lab/dec02_final_campaign/stage_a_quiet_on/session_20261202_102751_0c5e85aa/raw.wav",
            "quiet_note": "same_campaign_stage_a_quiet_on",
        },
    ]

    stage_d = root / "experiments/w11_lab/dec02_final_campaign/stage_d_10repeat"
    if stage_d.is_dir():
        for i, td in enumerate(sorted(p for p in stage_d.glob("trial_*") if p.is_dir()), start=1):
            specs.append({
                "label": f"Dec02_StageD_R{i:02d}",
                "date": "2026-12-02",
                "group": "Dec02_StageD_10repeat",
                "trial_dir": td,
                "quiet_wav": root / "experiments/w11_lab/dec02_final_campaign/stage_a_quiet_on/session_20261202_102751_0c5e85aa/raw.wav",
                "quiet_note": "same_campaign_stage_a_quiet_on",
            })

    specs.append({
        "label": "Dec09_P01_Real",
        "date": "2026-12-09",
        "group": "Dec09",
        "trial_dir": root / "experiments/sessions/dec09_physical_campaign/p01_real/trial_20261209_095843_7ccc5f",
        "quiet_wav": root / "experiments/sessions/dec09_physical_campaign/q01_on_1/raw.wav",
        "quiet_note": "dec09_q01_on_not_present_or_contaminated",
    })
    return specs


def _locate_raw_and_stim(trial_dir: Path) -> tuple[Optional[Path], Optional[Path], Optional[dict[str, Any]]]:
    report_path = trial_dir / "phantom_pcg_experiment_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else None
    stim = trial_dir / "stimulus_pcg_48000hz.wav"
    stim_path = stim if stim.is_file() else None
    raw_candidates = sorted(trial_dir.glob("session_*/raw.wav"))
    raw_path = raw_candidates[0] if raw_candidates else None
    return raw_path, stim_path, report


def run_rescore(root: Path = REPO_ROOT, out_dir: Optional[Path] = None) -> dict[str, Any]:
    out_dir = out_dir or (root / "docs" / "review")
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []

    for spec in _find_trial_specs(root):
        trial_dir: Path = spec["trial_dir"]
        raw_path, stim_path, v1_rep = _locate_raw_and_stim(trial_dir)
        base_row: dict[str, Any] = {
            "label": spec["label"],
            "date": spec["date"],
            "group": spec["group"],
            "trial_id": (v1_rep or {}).get("trial_id", trial_dir.name),
            "status": "OK",
            "sha256_verified": None,
            "raw_wav_relpath": str(raw_path.relative_to(root)) if raw_path else "MISSING",
            "v1_gate_status": (v1_rep or {}).get("gate_status", "NO_V1_REPORT"),
            "v1_ncc": ((v1_rep or {}).get("alignment_and_similarity") or {}).get("normalized_cross_correlation"),
            "v1_coherence_20_250": ((v1_rep or {}).get("alignment_and_similarity") or {}).get("mean_coherence_20_250hz"),
            "v1_s1_s2_matched_fraction": ((((v1_rep or {}).get("gates") or {}).get("s1_s2_morphology") or {}).get("detail") or {}).get("matched_fraction"),
            "v1_snr_db": ((((v1_rep or {}).get("gates") or {}).get("acoustic_snr") or {}).get("detail") or {}).get("snr_db"),
            "v2_config_sha256": None,
            "v2_polarity_tag": "DEFAULT_PLUS_1",
            "v2_applied_polarity": 1,
            "v2_lag_ms": None,
            "v2_signed_ncc": None,
            "v2_abs_ncc": None,
            "v2_diag_abs_peak_lag_ms": None,
            "v2_diag_abs_peak_ncc": None,
            "v2_envelope_ncc": None,
            "v2_coherence_20_250": None,
            "v2_s1_s2_matched_fraction": None,
            "v2_mean_timing_jitter_ms": None,
            "v2_steady_level_ratio_db": None,
            "v2_full_file_peak_fs": None,
            "v2_full_file_clipped_samples": None,
            "v2_overall_signal_pass": None,
            "post_hoc_inverted_signed_ncc": None,
            "post_hoc_inverted_tag": "",
            "quiet_note": spec["quiet_note"],
        }

        if raw_path is None or stim_path is None:
            base_row["status"] = "RAW_NOT_FOUND"
            rows.append(base_row)
            continue

        expected_sha = ((v1_rep or {}).get("capture") or {}).get("raw_wav_sha256")
        actual_sha = _sha256_file(raw_path)
        base_row["sha256_verified"] = (actual_sha.lower() == expected_sha.lower()) if expected_sha else None
        base_row["raw_wav_sha256"] = actual_sha

        ref, sr = _read_mono(stim_path, 48000)
        cap, _ = _read_mono(raw_path, 48000)
        quiet_path: Path = spec["quiet_wav"]
        quiet = None
        if quiet_path and quiet_path.is_file():
            quiet, _ = _read_mono(quiet_path, 48000)
        else:
            base_row["quiet_note"] = f"{spec['quiet_note']}_MISSING"

        res_v2 = evaluate_p01_v2(ref, cap, sr, quiet=quiet)
        base_row.update({
            "v2_config_sha256": res_v2["config_sha256"],
            "v2_applied_polarity": res_v2["applied_polarity"],
            "v2_lag_ms": res_v2["lag_ms"],
            "v2_signed_ncc": res_v2["signed_ncc"],
            "v2_abs_ncc": res_v2["abs_ncc"],
            "v2_diag_abs_peak_lag_ms": res_v2["diagnostic_abs_peak_lag_ms"],
            "v2_diag_abs_peak_ncc": res_v2["diagnostic_abs_peak_ncc"],
            "v2_envelope_ncc": res_v2["envelope_ncc"],
            "v2_coherence_20_250": res_v2["coherence_20_250"],
            "v2_s1_s2_matched_fraction": res_v2["s1_s2_matched_fraction"],
            "v2_mean_timing_jitter_ms": res_v2["mean_timing_jitter_ms"],
            "v2_steady_level_ratio_db": res_v2["steady_level_ratio_db"],
            "v2_full_file_peak_fs": res_v2["full_file_peak_fs"],
            "v2_full_file_clipped_samples": res_v2["full_file_clipping"]["clipped_samples_count"],
            "v2_overall_signal_pass": res_v2["gates_v2"]["overall_signal_pass"],
        })

        # Never silently flip polarity; tag any inverted diagnostic peak strictly POST_HOC.
        diag_ncc = float(res_v2["diagnostic_abs_peak_ncc"])
        if diag_ncc < 0 and abs(diag_ncc) >= 0.20:
            base_row["post_hoc_inverted_signed_ncc"] = round(-diag_ncc, 5)
            base_row["post_hoc_inverted_tag"] = "POST_HOC"

        rows.append(base_row)

    csv_path = out_dir / "p01_v1_v2_rescore.csv"
    json_path = out_dir / "p01_v1_v2_rescore.json"
    fieldnames = list(rows[0].keys()) if rows else []
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "schema_version": "2.0.0",
        "evaluation_status": "PROPOSED_PENDING_ADVISOR",
        "total_trials": len(rows),
        "rescored_ok": sum(1 for r in rows if r["status"] == "OK"),
        "raw_not_found": sum(1 for r in rows if r["status"] == "RAW_NOT_FOUND"),
        "note": "Official v1 verdicts remain unchanged. Inverted-polarity diagnostics without a dedicated pilot are tagged POST_HOC.",
        "rows": rows,
    }
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_rescore()
    print(f"Rescored {res['rescored_ok']}/{res['total_trials']} trials (missing={res['raw_not_found']}).")
