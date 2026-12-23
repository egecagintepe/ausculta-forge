#!/usr/bin/env python3
"""Generate December 9, 2026 plots, SHA-256 manifests, W01-W12 dual-column matrix, and Turkish final report."""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
DEC09_DIR = REPO_ROOT / "experiments/sessions/dec09_physical_campaign"
REPORT_DIR = REPO_ROOT / "docs/lab/2026-12-09/reports"
FIG_DIR = REPORT_DIR / "figures"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def _generate_figures(dsp: dict[str, Any], ai: dict[str, Any], timeline: dict[str, Any]) -> list[str]:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    generated: list[str] = []

    # Fig 1: W05 & W12 Noise Floor + 50 Hz Prominence
    noise = dsp.get("noise_and_50hz", [])
    if noise:
        labels = [r["label"].replace("session_20261202_", "").replace("_", "\n") for r in noise]
        rms_st = [r["rms_steady_20_500"] * 1000.0 for r in noise]
        prom50 = [r["prominence_50hz_db"] for r in noise]
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 7), sharex=True)
        x = np.arange(len(labels))
        colors = ["#2b6cb0" if "Dec02" in r["label"] else "#c53030" for r in noise]
        ax1.bar(x, rms_st, color=colors)
        ax1.set_ylabel("Steady 20-500 Hz RMS (mFS)")
        ax1.set_title("W05 / W12 Noise Floor & 50 Hz Interference (Dec 02 Clean vs Dec 09 Crowded Lab)")
        ax1.grid(axis="y", alpha=0.3)
        ax2.bar(x, prom50, color=colors)
        ax2.set_ylabel("50 Hz Prominence (dB)")
        ax2.set_xticks(x)
        ax2.set_xticklabels(labels, fontsize=7, rotation=20, ha="right")
        ax2.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        p1 = FIG_DIR / "fig1_w05_w12_noise_and_50hz.png"
        fig.savefig(p1, dpi=150)
        plt.close(fig)
        generated.append(p1.name)

    # Fig 2: W06 / W08 Sweep Relative Transfer Function
    sweeps = dsp.get("sweeps", [])
    if sweeps:
        fig, ax = plt.subplots(figsize=(10, 5))
        for s in sweeps:
            pts = s["freq_points"]
            freqs = [int(k) for k, v in pts.items() if v.get("rel_db_vs_100hz_h1") is not None]
            vals = [pts[str(k)]["rel_db_vs_100hz_h1"] for k in freqs]
            ls = "--" if "Dec02" in s["label"] else "-"
            ax.semilogx(freqs, vals, marker="o", linestyle=ls, label=s["label"])
        ax.axhline(-3.0, color="gray", linestyle=":", label="-3 dB ref")
        ax.set_xlabel("Frequency (Hz)")
        ax.set_ylabel("Relative Gain vs 100 Hz (dB)")
        ax.set_title("W06 / W08 Relative End-to-End Sweep Response (20-500 Hz)")
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=8, ncol=2)
        fig.tight_layout()
        p2 = FIG_DIR / "fig2_w06_w08_sweep_transfer.png"
        fig.savefig(p2, dpi=150)
        plt.close(fig)
        generated.append(p2.name)

    # Fig 3: W09 / W10 P01 DSP Filter Comparison
    p01 = dsp.get("p01_dsp_variants", [])
    if p01:
        trials = list(dict.fromkeys(r["trial"] for r in p01))
        variants = list(dict.fromkeys(r["filter_variant"] for r in p01))
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
        w = 0.8 / max(len(variants), 1)
        x = np.arange(len(trials))
        for idx, var in enumerate(variants):
            sub = {r["trial"]: r for r in p01 if r["filter_variant"] == var}
            nccs = [sub.get(t, {}).get("abs_ncc", 0.0) for t in trials]
            snrs = [sub.get(t, {}).get("snr_steady_db", 0.0) for t in trials]
            ax1.bar(x + idx * w, nccs, width=w, label=var)
            ax2.bar(x + idx * w, snrs, width=w, label=var)
        ax1.set_xticks(x + w * len(variants) / 2)
        ax1.set_xticklabels(trials, rotation=15, ha="right", fontsize=8)
        ax1.set_ylabel("Max |NCC|")
        ax1.set_title("P01 Alignment |NCC| Across DSP Variants")
        ax1.axhline(0.35, color="green", linestyle="--", label="Gate 0.35")
        ax1.grid(axis="y", alpha=0.3)
        ax2.set_xticks(x + w * len(variants) / 2)
        ax2.set_xticklabels(trials, rotation=15, ha="right", fontsize=8)
        ax2.set_ylabel("Steady-State SNR 20-500 Hz (dB)")
        ax2.set_title("P01 Steady-State SNR Across DSP Variants")
        ax2.axhline(12.0, color="green", linestyle="--", label="Gate 12 dB")
        ax2.grid(axis="y", alpha=0.3)
        ax1.legend(fontsize=7)
        fig.tight_layout()
        p3 = FIG_DIR / "fig3_w09_w10_p01_dsp_comparison.png"
        fig.savefig(p3, dpi=150)
        plt.close(fig)
        generated.append(p3.name)

    # Fig 4: Contact Loss 1s RMS Timeline & AI HeartClean Comparison
    cl = timeline.get("contact_loss_real", [])
    if cl:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))
        secs = [r["sec"] for r in cl]
        rms_vals = [r["rms_20_500"] * 1000.0 for r in cl]
        ax1.plot(secs, rms_vals, marker="o", color="#2b6cb0", linewidth=2)
        ax1.axvspan(3, 5, color="orange", alpha=0.2, label="Nominal Cue 3-5s")
        ax1.axvspan(5, 6.5, color="red", alpha=0.12, label="Observed Drop (5-6s)")
        ax1.set_xlabel("Time (s)")
        ax1.set_ylabel("20-500 Hz RMS (mFS)")
        ax1.set_title("Dec 09 Physical Contact Loss 1s RMS Timeline")
        ax1.grid(True, alpha=0.3)
        ax1.legend(fontsize=8)

        evals = ai.get("evaluations", [])
        if evals:
            recs = [e["recording"] for e in evals]
            raw_n = [e["raw_4s_max_abs_ncc_vs_ref"] for e in evals]
            cl_n = [e["heartclean_4s_max_abs_ncc_vs_ref"] for e in evals]
            xi = np.arange(len(recs))
            ax2.bar(xi - 0.18, raw_n, width=0.36, label="Raw 4s |NCC|")
            ax2.bar(xi + 0.18, cl_n, width=0.36, label="HeartClean 4s |NCC|")
            ax2.set_xticks(xi)
            ax2.set_xticklabels(recs, rotation=25, ha="right", fontsize=7)
            ax2.set_ylabel("4s Max |NCC| vs Ref")
            ax2.set_title("HeartClean Advisory Enhancement vs Raw")
            ax2.grid(axis="y", alpha=0.3)
            ax2.legend(fontsize=8)
        fig.tight_layout()
        p4 = FIG_DIR / "fig4_dec09_contact_loss_and_ai.png"
        fig.savefig(p4, dpi=150)
        plt.close(fig)
        generated.append(p4.name)

    return generated


def _build_sha256_manifest() -> list[dict[str, Any]]:
    rows = []
    for wav in sorted(DEC09_DIR.rglob("*.wav")):
        rows.append({
            "relative_path": str(wav.relative_to(DEC09_DIR)),
            "bytes": wav.stat().st_size,
            "sha256": _sha256(wav),
            "contains_potential_room_speech": ("q01_" in str(wav) or "contact_loss" in str(wav)),
            "github_policy": "LOCAL_PRIVATE_ONLY",
        })
    (DEC09_DIR / "DEC09_PHYSICAL_EVIDENCE_SHA256_MANIFEST.json").write_text(
        json.dumps(rows, indent=2), encoding="utf-8"
    )
    with (REPORT_DIR / "dec09_evidence_sha256_manifest.csv").open("w", newline="", encoding="utf-8") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    return rows


def _update_w01_w12_matrix() -> dict[str, int]:
    src_csv = REPO_ROOT / "docs/sdp/SYLLABUS_COMPLIANCE_MASTER_2026-11-30.csv"
    dst_csv = REPORT_DIR / "W01_W12_ACADEMIC_AND_ENGINEERING_MATRIX_2026-12-09.csv"
    with src_csv.open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    counts: dict[str, int] = {}
    out_rows = []
    for r in rows:
        rid = r["Requirement ID"]
        wk = r["Original week"]
        strict_status = r["Status"]
        acad_status = strict_status
        evidence_class = "DOCUMENTATION"
        dec09_note = ""

        if wk in ("W01", "W02", "W03", "W04"):
            if strict_status == "PARTIAL":
                acad_status = "PROPOSED_PENDING_DEC07"
                dec09_note = "Execution & engineering work completed in W01-W04; attribution pending DEC-07 confirmation"
        elif wk == "W05":
            evidence_class = "PHYSICAL_EVIDENCE"
            if rid == "W05-A-NOISE":
                acad_status = "PARTIAL_DIGITAL_ONLY_ANALOGUE_DEFERRED"
                dec09_note = "Digital INMP441 quiet floor measured (Dec 02/09); analogue shorted-input deferred to Semester II (DEC-01)"
            elif "NOISE" in rid or "QUIET" in rid or "PSD" in rid:
                acad_status = "PROPOSED_ACADEMIC_PASS"
                dec09_note = "Dec 02 clean QUIET_V3 + OFF/ON & Dec 09 3x30s OFF/ON (crowded-lab speech contamination note)"
        elif wk == "W06":
            if rid.startswith("W06-A-"):
                evidence_class = "PHYSICAL_EVIDENCE"
                acad_status = "PARTIAL_RELATIVE_ONLY"
                dec09_note = "Relative sweep gain & bandwidth measured; electrical H1(f) & analog SPL unmeasured"
            elif rid == "W06-B-TIMESTAMP":
                evidence_class = "PHYSICAL_EVIDENCE"
                acad_status = "PARTIAL_AGGREGATE_AUDIT_ONLY"
                r["Evidence file / Git commit / session ID"] = "docs/lab/2026-12-02/w06_timestamp_continuity_audit.json"
                r["Actual implementation state"] = "23 sessions audited: mean frame delta 5.3333 ms, 0 seq/ts faults (aggregate endpoints only)"
                r["Missing evidence"] = "Raw per-frame timestamp array logging (only aggregate endpoints persisted)"
                dec09_note = "Cited w06_timestamp_continuity_audit.json (23 sessions, 5.3333 ms delta, 0 seq/ts faults)"
        elif wk == "W07":
            evidence_class = "PHYSICAL_EVIDENCE"
            if strict_status in ("VERIFIED_PASS", "PARTIAL"):
                acad_status = "PROPOSED_ACADEMIC_PASS"
            dec09_note = "Silicone phantom + 12-ohm exciter + PAM8403 + stethoscope coupling demonstrated"
        elif wk == "W08":
            if rid == "W08-B-ENDURANCE" or "ENDUR" in rid or "30" in rid or "USB" in rid or "THROUGHPUT" in rid:
                evidence_class = "PHYSICAL_EVIDENCE"
                strict_status = "PARTIAL"
                r["Status"] = "PARTIAL"
                r["Actual implementation state"] = "Dec 09 G3: 12-min zero-loss PASS (34.56M), 30.50-min cumulative (2 sessions, 0.00729% loss); uninterrupted 30-min FAIL at 1,111.063s"
                r["Physical verification state"] = "Executed physically on Dec 09 (G3 1.2.0)"
                r["Actual execution date"] = "2026-12-09"
                r["Missing evidence"] = "Uninterrupted 30-min zero-loss endurance (deferred to Semester II hardening)"
                acad_status = "PARTIAL_SUBCRITERIA_PENDING_DEC02"
                dec09_note = "Combined >30.50 min (2 sessions), 12-min zero-loss PASS, post-error recovery PASS; uninterrupted 30-min FAIL"
            elif "LATENCY" in rid or "DELAY" in rid:
                evidence_class = "THEORETICAL_PLUS_PARTIAL_SCOPE"
                acad_status = "INCONCLUSIVE_NOT_MEASURED"
                dec09_note = "BCLK 3.07-3.08 MHz & WS 47.994-48.008 kHz PASS; acoustic E2E latency NOT_MEASURED"
        elif wk == "W09":
            evidence_class = "PHYSICAL_EVIDENCE"
            acad_status = "PARTIAL_PHYSICAL_INCONCLUSIVE"
            dec09_note = "Physical PCG transmission demonstrated (Dec 02 SNR 15.48 dB); strict NCC/Coherence/S1-S2 gates not yet passed"
        elif wk == "W10":
            if rid == "W10-A-COMPARE":
                evidence_class = "DEFERRED"
                acad_status = "DEFERRED_TO_SEMESTER_II_PENDING_DEC01"
                dec09_note = "KECG2740PBJ parts received; analogue comparison deferred verbally to Semester II (pending Dec 18 DEC-01)"
            elif rid.startswith("W10-C-"):
                evidence_class = "SIMULATION_AND_PHYSICAL_HYBRID"
                acad_status = "PARTIAL_WITH_AI_LIMITATIONS"
                dec09_note = "Classical DSP + HeartQC/HeartClean/HeartSeg/AST Seed 51 evaluated on physical WAVs; domain shift documented"
            else:
                evidence_class = "PHYSICAL_EVIDENCE"
                acad_status = "PARTIAL_DIGITAL_BASELINE_ONLY"
                dec09_note = "INMP441 digital baseline established; analogue transducer comparison pending DEC-01"

        # Reconcile specific obsolete NOT_EXECUTED / PLANNED original rows against Dec 02 & Dec 09 evidence
        if rid == "W08-A-SWEEP":
            strict_status = "PARTIAL"
            r["Status"] = "PARTIAL"
            r["Actual implementation state"] = "3x Dec02 sweeps (coh 0.391-0.409) + 3x Dec09 sweeps (coh 0.224-0.338); relative H1(f) only"
            r["Physical verification state"] = "Executed physically on Dec 02 & Dec 09 (relative end-to-end 20-500 Hz)"
            r["Missing evidence"] = "Electrical H1(f) reference and calibrated acoustic SPL"
            r["Recommended action"] = "Obtain Dec 18 advisor confirmation on relative sweep (DEC-04); measure H1(f) in Semester II"
            r["Actual execution date"] = "2026-12-02; 2026-12-09"
            evidence_class = "PHYSICAL_EVIDENCE"
            acad_status = "PARTIAL_RELATIVE_ONLY"
            dec09_note = "Relative end-to-end 20-500 Hz sweeps executed; electrical H1(f) and calibrated SPL missing"
        elif rid in ("W11-A-TEN", "W11-A-SPREAD"):
            strict_status = "VERIFIED_PASS"
            r["Status"] = "VERIFIED_PASS"
            r["Actual implementation state"] = "Dec 02 Stage D N=10 repeats: RMS CV 1.59%, mean S1/S2 agreement 76.47%"
            r["Physical verification state"] = "Executed physically on Dec 02 (10 valid Stage D repeats on silicone phantom)"
            r["Documentation state"] = "Documented in W11_A_repeatability-test.md"
            r["Missing evidence"] = "None for 10-repeat amplitude stability; rigid coupler planned for Semester II"
            r["Recommended action"] = "Retain Dec 02 Stage D repeatability evidence and W11_A_repeatability-test.md"
            r["Actual execution date"] = "2026-12-02"
            evidence_class = "PHYSICAL_EVIDENCE"
            acad_status = "PROPOSED_ACADEMIC_PASS"
            dec09_note = "Reconciled with Dec 02 Stage D 10-repeat series (W11_A_repeatability-test.md)"
        elif rid in ("W11-B-STRESS", "W11-B-FAILURE"):
            strict_status = "VERIFIED_PASS"
            r["Status"] = "VERIFIED_PASS"
            r["Actual implementation state"] = "Dec 09 G2 USB backpressure (0/20/100/500 ms + recovery) & G3 post-error recovery PASS"
            r["Physical verification state"] = "Executed physically on Dec 09 (G2 USB backpressure + G3 post-error recovery)"
            r["Documentation state"] = "Documented in g2_usb_stress.json and DEC09_FINAL_REPORT_TR.md"
            r["Missing evidence"] = "Uninterrupted 30-min zero-loss endurance (Attempt 1 stopped at 1,111.063s; 12-min PASS)"
            r["Recommended action"] = "Retain Dec 09 stress/recovery logs; harden 30-min streaming in Semester II"
            r["Actual execution date"] = "2026-12-09"
            evidence_class = "PHYSICAL_EVIDENCE"
            acad_status = "PROPOSED_ACADEMIC_PASS"
            dec09_note = "USB stress & error recovery physically verified; 30-min uninterrupted endurance remains technical limitation"
        elif rid == "W12-A-LEVEL":
            strict_status = "PARTIAL"
            r["Status"] = "PARTIAL"
            r["Actual implementation state"] = "50/100/150 Hz prominence measured from Dec 02 & Dec 09 OFF/ON captures (+13.8..+20.7 dB @ 50 Hz ON)"
            r["Physical verification state"] = "Measured physically from Dec 02 & Dec 09 OFF/ON quiet captures (natural mains)"
            r["Missing evidence"] = "Controlled physical 50 Hz mains injection experiment (NOT_EXECUTED)"
            r["Recommended action"] = "Retain natural OFF/ON 50 Hz PSD tables; schedule controlled injection only if required"
            r["Actual execution date"] = "2026-12-02; 2026-12-09"
            evidence_class = "PHYSICAL_EVIDENCE"
            acad_status = "PARTIAL_NATURAL_MAINS_ONLY"
            dec09_note = "Natural OFF/ON mains harmonics measured; controlled mains injection NOT_EXECUTED"
        elif rid == "W12-B-FREEZE":
            strict_status = "PARTIAL"
            r["Status"] = "PARTIAL"
            r["Actual implementation state"] = "Canonical protocol spec documented (1068 B/frame, CRC-32, seq, us timestamp); B/C sign-off PENDING"
            r["Physical verification state"] = "Verified in G2 1.1.0 & G3 1.2.0 physical captures"
            r["Missing evidence"] = "Module B (Ozan) and Module C (Ege) protocol sign-off"
            r["Recommended action"] = "Obtain B/C sign-off on CANONICAL_PROTOCOL_SPEC.md"
            r["Actual execution date"] = "PENDING (doc drafted 2026-12-15, revised 2026-12-17)"
            evidence_class = "DOCUMENTATION"
            acad_status = "PARTIAL_PENDING_SIGNOFF"
            dec09_note = "Protocol spec complete in CANONICAL_PROTOCOL_SPEC.md; Module B & C sign-off pending"
        elif rid in ("W12-C-EVALUATE", "W12-C-RATE"):
            strict_status = "PARTIAL"
            r["Status"] = "PARTIAL"
            r["Actual implementation state"] = "Digital artefact eval N=16 (Precision 100%, Recall 66.7%, FPR 0%); physical contact-loss detector INCONCLUSIVE"
            r["Physical verification state"] = "Digital injection N=16 verified; Dec 09 physical contact-loss detector INCONCLUSIVE"
            r["Missing evidence"] = "Validated physical contact-loss & 50 Hz detector rates in quiet lab"
            r["Recommended action"] = "Retain N=16 confusion matrix; recalibrate contact-loss detector in Semester II"
            r["Actual execution date"] = "2026-12-02; 2026-12-09"
            evidence_class = "SIMULATION_AND_PHYSICAL_HYBRID"
            acad_status = "PARTIAL_DIGITAL_ONLY"
            dec09_note = "Digital injection per-class rates verified; physical contact-loss automated detector INCONCLUSIVE"

        # Enforce hard rule: if Strict_Engineering_Status is non-passing gate, proposed academic status must NOT contain PASS
        if strict_status in ("NOT_EXECUTED", "PLANNED", "BLOCKED", "REQUIRES_SCOPE_RECONCILIATION", "REQUIRES_ADVISOR_DECISION"):
            if "PASS" in acad_status:
                acad_status = f"PENDING_{strict_status}"

        r_new = dict(r)
        r_new["Strict_Engineering_Status"] = strict_status
        r_new["Team_Proposed_Academic_Status"] = acad_status
        r_new["Evidence_Classification"] = evidence_class
        r_new["Dec09_Closure_Note"] = dec09_note
        out_rows.append(r_new)
        counts[acad_status] = counts.get(acad_status, 0) + 1

    # Add explicit W11 & W12 December 9 closure rows (values & source files cited directly from manifests)
    extra_rows = [
        ("W11-ENDUR-CUMULATIVE", "W11", "Accumulate >30 min physical G3 capture", "Dec 09 Lab Directive", "B / Ozan + C / Ege", ">30 min total WAV", "PASS", "30.50 min (87,828,224 samples) across 2 sessions", "g3_endurance/endurance_manifest.json; g3_endurance_part2_12min/endurance_manifest.json", "PHYSICAL_EVIDENCE", "PASS", "PROPOSED_ACADEMIC_PASS_PENDING_DEC02", "Two separate sessions (18.5 min + 12 min); NOT uninterrupted 30 min"),
        ("W11-ENDUR-12MIN-ZEROLOSS", "W11", "12-min uninterrupted zero-loss G3 capture", "Dec 09 Lab Directive", "B / Ozan + C / Ege", "0 CRC, 0 gaps over 12 min", "PASS", "34,560,000 samples, 135,000 frames, 0 CRC, 0 gaps", "g3_endurance_part2_12min/endurance_manifest.json", "PHYSICAL_EVIDENCE", "PASS", "PROPOSED_ACADEMIC_PASS", "g3_endurance_part2_12min PASSED"),
        ("W11-ENDUR-30MIN-UNINT", "W11", "30-min uninterrupted zero-loss G3 capture", "Original W11 Endurance Gate", "B / Ozan + C / Ege", "86,400,000 samples uninterrupted", "FAIL", "Aborted at 1,111.063s (25 gaps, 1 CRC seq 208104)", "g3_endurance/endurance_manifest.json", "PHYSICAL_EVIDENCE", "FAIL", "PHYSICAL_FAIL_PRESERVED", "Technical limitation documented; raw WAV preserved"),
        ("W11-SCOPE-CLOCKS", "W11", "Oscilloscope I2S BCLK/WS frequency & 64x ratio", "Dec 09 Lab Directive", "B / Ozan + A / Kaan", "BCLK~3.072 MHz, WS~48 kHz", "PASS", "BCLK 3.07-3.08 MHz, WS 47.994-48.008 kHz (64x)", "oscilloscope_measurements.json", "PHYSICAL_EVIDENCE", "PASS", "PROPOSED_ACADEMIC_PASS", "Voltage overshoot (-2.30..4.93 V) INCONCLUSIVE; E2E latency NOT_MEASURED"),
        ("W11-CONTACT-LOSS-PHYS", "W11", "Physical contact-loss capture & RMS drop", "Dec 09 Lab Directive", "A / Kaan + C / Ege", "0 CRC, observable RMS amplitude drop", "PARTIAL", "0 CRC, 0 drops; 32.3% RMS amplitude drop (0.002772->0.001876; squared-RMS ~54.2%)", "contact_loss_real/contact_loss_report.json", "PHYSICAL_EVIDENCE", "PARTIAL", "PARTIAL_DETECTOR_INCONCLUSIVE", "Physical RMS amplitude drop observed; automated detector & countdown sync INCONCLUSIVE"),
        ("W12-50HZ-INTERFERENCE", "W12", "50 Hz spectral interference analysis from OFF/ON", "Dec 09 Lab Directive", "A / Kaan + C / Ege", "Quantify 50/100/150 Hz prominence", "PASS", "Dec02 ON +13.79..+15.39 dB @50Hz; Dec09 ON +17.07..+20.74 dB @50Hz", "docs/lab/2026-12-09/reports/w05_w12_noise_50hz_table.csv", "PHYSICAL_EVIDENCE", "PASS", "PROPOSED_ACADEMIC_PASS", "Derived from real OFF/ON captures; controlled mains injection NOT_EXECUTED"),
    ]
    base_cols = list(out_rows[0].keys())
    for rid, wk, wording, src, owner, crit, st, impl, ev_src, eclass, s_st, a_st, note in extra_rows:
        row_d = {c: "—" for c in base_cols}
        row_d.update({
            "Requirement ID": rid,
            "Original week": wk,
            "Exact requirement wording": wording,
            "Source document and location": src,
            "Module owner": owner,
            "Acceptance criterion": crit,
            "Status": st,
            "Actual implementation state": impl,
            "Evidence file / Git commit / session ID": ev_src,
            "Actual execution date": "2026-12-09",
            "Strict_Engineering_Status": s_st,
            "Team_Proposed_Academic_Status": a_st,
            "Evidence_Classification": eclass,
            "Dec09_Closure_Note": note,
        })
        out_rows.append(row_d)
        counts[a_st] = counts.get(a_st, 0) + 1

    with dst_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=base_cols)
        w.writeheader()
        w.writerows(out_rows)
    return counts


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    dsp = json.loads((REPORT_DIR / "dec09_comprehensive_dsp_analysis.json").read_text(encoding="utf-8"))
    ai = json.loads((REPORT_DIR / "dec09_ai_bundle_evaluation.json").read_text(encoding="utf-8"))
    timeline = json.loads((DEC09_DIR / "q01_contamination_and_contact_timeline.json").read_text(encoding="utf-8"))

    figs = _generate_figures(dsp, ai, timeline)
    manifest = _build_sha256_manifest()
    matrix_counts = _update_w01_w12_matrix()

    summary = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "figures": figs,
        "manifest_wav_count": len(manifest),
        "matrix_counts": matrix_counts,
    }
    (REPORT_DIR / "dec09_closure_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("Closure package generated:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
