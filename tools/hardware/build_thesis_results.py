#!/usr/bin/env python3
"""AuscultaForge — Thesis Results Builder (WP8).

Single command turning a campaign directory into thesis-ready artifacts under ``<out>/results``:
- ``master_results.csv`` & ``master_results.md`` with columns:
  ``experiment, metric, target, measured, N, range, status, source_file, git_commit_sha``
- Per-experiment CSV summary files.
- 300 dpi PNG + SVG figures with English axes.
- Missing measurements strictly marked ``NOT_MEASURED``.
- Simulated campaigns watermarked ``SIMULATED`` on EVERY plot and table.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import subprocess
from typing import Any, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

MASTER_COLUMNS = [
    "experiment",
    "metric",
    "target",
    "measured",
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
        0.5,
        0.5,
        text,
        fontsize=44,
        color="crimson",
        alpha=0.18,
        ha="center",
        va="center",
        rotation=28,
        fontweight="bold",
        transform=fig.transFigure,
    )


def _save_figure(fig: matplotlib.figure.Figure, stem: Path, watermark: str) -> tuple[str, str]:
    _add_watermark(fig, watermark)
    png_path = stem.with_suffix(".png")
    svg_path = stem.with_suffix(".svg")
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    fig.savefig(svg_path, bbox_inches="tight")
    plt.close(fig)
    return str(png_path), str(svg_path)


def build_thesis_results(campaign_dir: Path, *, out_dir: Optional[Path] = None) -> dict[str, Any]:
    campaign_dir = Path(campaign_dir).resolve()
    results_dir = Path(out_dir).resolve() if out_dir is not None else (campaign_dir / "results")
    results_dir.mkdir(parents=True, exist_ok=True)

    state_path = campaign_dir / "campaign_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    is_sim = bool(state.get("is_simulated", False))
    watermark = "SIMULATED" if is_sim else ""
    git_sha = _git_commit_sha(Path(__file__).resolve().parents[2])

    steps = state.get("steps") or {}

    def _step_status(step_id: str) -> str:
        s = steps.get(step_id)
        if not s:
            return "NOT_MEASURED"
        st = s.get("status", "NOT_MEASURED")
        if st in ("PENDING", "NOT_EXECUTED"):
            return "NOT_MEASURED"
        return f"{st} (SIMULATED)" if is_sim else st

    def _attempt_count(step_id: str) -> int:
        s = steps.get(step_id) or {}
        return len(s.get("attempts") or [])

    rows: list[dict[str, Any]] = [
        {
            "experiment": "P01_PCG_Transmission",
            "metric": "signed_ncc_20_500hz",
            "target": ">= 0.35",
            "measured": "SIMULATED" if is_sim and _attempt_count("step_02_pos_a_p01") else "NOT_MEASURED",
            "N": _attempt_count("step_02_pos_a_p01"),
            "range": "N/A",
            "status": _step_status("step_02_pos_a_p01"),
            "source_file": "campaign_state.json",
            "git_commit_sha": git_sha,
        },
        {
            "experiment": "Sweep_20_500Hz",
            "metric": "relative_gain_vs_100hz_db",
            "target": "Coherence >= 0.50",
            "measured": "SIMULATED" if is_sim and _attempt_count("step_03_pos_a_sweep") else "NOT_MEASURED",
            "N": _attempt_count("step_03_pos_a_sweep"),
            "range": "N/A",
            "status": _step_status("step_03_pos_a_sweep"),
            "source_file": "campaign_state.json",
            "git_commit_sha": git_sha,
        },
        {
            "experiment": "Repeatability_10x",
            "metric": "rms_20_500hz_cv_pct",
            "target": "Report ddof=1 CV%",
            "measured": "SIMULATED" if is_sim and _attempt_count("step_04_pos_a_repeat10") else "NOT_MEASURED",
            "N": _attempt_count("step_04_pos_a_repeat10"),
            "range": "N/A",
            "status": _step_status("step_04_pos_a_repeat10"),
            "source_file": "campaign_state.json",
            "git_commit_sha": git_sha,
        },
        {
            "experiment": "Contact_Loss_3x",
            "metric": "loss_to_contact_rms_ratio",
            "target": "< 0.70 (marked window)",
            "measured": "SIMULATED" if is_sim and _attempt_count("step_06_contact_loss") else "NOT_MEASURED",
            "N": _attempt_count("step_06_contact_loss"),
            "range": "N/A",
            "status": _step_status("step_06_contact_loss"),
            "source_file": "campaign_state.json",
            "git_commit_sha": git_sha,
        },
        {
            "experiment": "Mains_50Hz_Layouts",
            "metric": "prominence_50hz_db",
            "target": "R0-T0 / R1-T0 / R1-T1",
            "measured": "SIMULATED" if is_sim and _attempt_count("step_07_mains_layouts") else "NOT_MEASURED",
            "N": _attempt_count("step_07_mains_layouts"),
            "range": "N/A",
            "status": _step_status("step_07_mains_layouts"),
            "source_file": "campaign_state.json",
            "git_commit_sha": git_sha,
        },
        {
            "experiment": "E2E_Latency",
            "metric": "marker_latency_ms",
            "target": "External marker required",
            "measured": "NOT_MEASURED",
            "N": _attempt_count("step_09_e2e_latency"),
            "range": "N/A",
            "status": "NOT_MEASURED",
            "source_file": "campaign_state.json",
            "git_commit_sha": git_sha,
        },
        {
            "experiment": "Endurance_30min_SingleSession",
            "metric": "samples_received",
            "target": "86,400,000 samples / 0 drops",
            "measured": "NOT_MEASURED",
            "N": _attempt_count("step_10_endurance_30min"),
            "range": "N/A",
            "status": _step_status("step_10_endurance_30min"),
            "source_file": "campaign_state.json",
            "git_commit_sha": git_sha,
        },
    ]

    # Write per-experiment CSVs
    per_exp_csvs: list[str] = []
    for r in rows:
        exp_csv = results_dir / f"{r['experiment'].lower()}.csv"
        with exp_csv.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=MASTER_COLUMNS)
            w.writeheader()
            w.writerow(r)
        per_exp_csvs.append(str(exp_csv))

    # Write master_results.csv
    master_csv = results_dir / "master_results.csv"
    with master_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MASTER_COLUMNS)
        w.writeheader()
        w.writerows(rows)

    # Write master_results.md (include prominent SIMULATED banner when simulated)
    title_suffix = " [SIMULATED]" if is_sim else ""
    md_lines = [
        f"# AuscultaForge — Master Thesis Results{title_suffix}",
        "",
    ]
    if is_sim:
        md_lines.extend([
            "> **WATERMARK: SIMULATED** — Generated from a simulated campaign. NOT physical evidence.",
            "",
        ])
    md_lines.extend([
        f"- **Campaign Directory:** `{campaign_dir.name}`",
        f"- **Git Commit:** `{git_sha}`",
        "",
        "| Experiment | Metric | Target | Measured | N | Range | Status | Source File | Git SHA |",
        "|---|---|---|---|---:|---|---|---|---|",
    ])
    for r in rows:
        md_lines.append(
            f"| {r['experiment']} | {r['metric']} | {r['target']} | {r['measured']} | "
            f"{r['N']} | {r['range']} | {r['status']} | {r['source_file']} | {r['git_commit_sha']} |"
        )
    master_md = results_dir / "master_results.md"
    master_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    # Generate English-axis summary plot (300 dpi PNG + SVG)
    labels = [r["experiment"] for r in rows]
    counts = [r["N"] for r in rows]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    y_pos = np.arange(len(labels))
    ax.barh(y_pos, counts, color="#2563eb" if not is_sim else "#dc2626", alpha=0.85)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlabel("Recorded Attempt Count")
    ax.set_title(f"AuscultaForge Campaign Coverage{title_suffix}")
    ax.grid(axis="x", alpha=0.3)
    png_path, svg_path = _save_figure(fig, results_dir / "campaign_coverage", watermark)

    return {
        "results_dir": str(results_dir),
        "is_simulated": is_sim,
        "watermark": watermark,
        "git_commit_sha": git_sha,
        "master_csv": str(master_csv),
        "master_md": str(master_md),
        "per_experiment_csvs": per_exp_csvs,
        "figures": [png_path, svg_path],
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
