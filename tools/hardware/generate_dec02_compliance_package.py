#!/usr/bin/env python3
"""Generate honest W01-W10 + early W11 compliance reports and final ZIP archive."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[2]
CAMPAIGN_DIR = REPO_ROOT / "experiments/w11_lab/dec02_final_campaign"
REPORTS_DIR = CAMPAIGN_DIR / "reports"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    st = json.loads((CAMPAIGN_DIR / "campaign_state.json").read_text(encoding="utf-8"))
    audit = json.loads((CAMPAIGN_DIR / "dec02_w10_and_latency_audit.json").read_text(encoding="utf-8"))

    d_st = st["stages"]["D_PCG_10_REPEAT"]
    f_st = st["stages"]["F_USB_INTEGRITY"]
    w10 = audit["w10_detector_eval"]["counts"]
    lat = audit["latency_summary"]

    # A. EEE495_W01_W10_FINAL_COMPLIANCE_REPORT.md
    (REPORTS_DIR / "EEE495_W01_W10_FINAL_COMPLIANCE_REPORT.md").write_text(
        f"""# AuscultaForge — EEE495 W01–W10 Final Compliance Report (Dec 2, 2026)

- **Academic Week:** W10 (with early W11 10-repeat repeatability campaign completed)
- **Operators:** Kaan, Ozan, Ege
- **Git Base:** `{st.get('git_head', 'unknown')}`
- **Documented Audio Condition:** Windows master output **100%**, PAM8403 hardware gain **FIXED / NOT ADJUSTABLE**, DC Supply nominal **5 V**

## Summary of Genuine Physical & Software Evidence
- **23 Campaign Captures:** `{f_st['total_samples']:,}` samples (`48 kHz`), `0` CRC failures, `0` dropped frames, `0` in-stream drops (`PASS`).
- **Quiet Floor (3x PAM8403 OFF + 3x PAM8403 ON, steady 1–10s 20–500 Hz):** OFF `0.000568–0.000816 FS`, ON `0.000722–0.000959 FS` (`PARTIAL` for official Q01 due to `0–0.5s` I2S startup transient and 10s vs 30s duration).
- **120/240 Hz Physical Transmission (`trial_20261202_100504_afccf5`):** `120 Hz +26.85 dB`, `240 Hz +30.70 dB`, `Coherence 0.6234`, `NCC 0.36483` (`PHYSICAL_TRANSMISSION_VERIFIED`).
- **Real PCG Validation (`trial_20261202_102828_b0fbfb`):** `SNR = 12.26 dB (PASS)`, `NCC = 0.02345 (FAIL)`, `Coherence = 0.3054 (FAIL)`, `S1/S2 = 58.82% (INCONCLUSIVE)` -> Official `PHYSICAL_GATE_INCONCLUSIVE`.
- **Frequency Response (3x Bounded 20–500 Hz Sweeps):** `full_range_captured = True`, Coherence `0.391–0.409` (`PARTIAL`, `RELATIVE_END_TO_END_FREQUENCY_RESPONSE`).
- **Early W11 10-Repeat PCG (`Stage D`):** `10/10` valid captures, steady RMS `CV = {d_st['stats_steady_rms_20_500']['cv_pct']}%`, S1/S2 mean `{d_st['stats_s1_s2_fraction']['mean']*100:.2f}%` (`PASS` repeatability).
- **W10 Quality Detector (`N={w10['N']}`):** `TP={w10['TP']}`, `FP={w10['FP']}`, `FN={w10['FN']}`, `TN={w10['TN']}`, Precision `{w10['precision']}`, Recall `{w10['recall']}`, FPR `{w10['fpr']}` (`PARTIAL`: offline digital injection on physical parent; `contact_loss` sub-interval missed).
- **30-Min Endurance & USB Stress:** Host-side `run_endurance_session.py` live path and `run_usb_backpressure_test.py` (`0/20/100/500 ms` stalls) implemented and unit-tested (`23/23` pytest PASS); physical execution **`NOT_TESTED`** (frozen G2 firmware caps `G1_TARGET_SAMPLES = 480000U` = 10s).
- **Hardware E2E Latency:** **`NOT_MEASURED`** (no oscilloscope/common-clock trigger).
""",
        encoding="utf-8",
    )

    # B. DEC02_PHYSICAL_EVIDENCE_RECONCILIATION.md
    (REPORTS_DIR / "DEC02_PHYSICAL_EVIDENCE_RECONCILIATION.md").write_text(
        f"""# December 2 Physical Evidence Reconciliation

- **Prior Trials Preserved Untouched:** `trial_20261202_100032_8f89f3` (PCG_V1), `trial_20261202_100504_afccf5` (120/240 Hz), `trial_20261202_101416_1bcb7c` (PCG_V2), `session_20261202_101716_41ac594b` (QUIET_V3), `w11_live_20261202_095030` (TEST 01 FAIL).
- **Operator Correction:** `OPERATOR_CORRECTION_20261202_WINDOWS_100PCT.json` (Windows output was 100% throughout; PAM8403 gain fixed; DC supply nominal 5 V).
- **Final Campaign (`dec02_final_campaign`):** `23` captures, `{f_st['total_samples']:,}` samples, `0` CRC failures, `0` dropped frames, `0` in-stream drops.
""",
        encoding="utf-8",
    )

    # C. PCG_ALIGNMENT_AND_ACCEPTANCE_AUDIT.md
    (REPORTS_DIR / "PCG_ALIGNMENT_AND_ACCEPTANCE_AUDIT.md").write_text(
        f"""# PCG Alignment and Acceptance Audit

- **Startup Transient Fix (`software/pcg_core/phantom.py`):** Added `startup_mask_s=0.5` for physical 10s captures during lag estimation (`estimate_phantom_alignment`) without modifying raw WAVs, thresholds, or signed correlation polarity.
- **Stage B P01 (`trial_20261202_102828_b0fbfb`):** `SNR = 12.26 dB (PASS)`, `NCC = 0.02345 (FAIL < 0.35)`, `Coherence = 0.3054 (FAIL < 0.40)`, `S1/S2 = 58.82% (INCONCLUSIVE < 70%)`, `Near-Clipping = 0.0015% (FAIL, 0–0.5s startup transient)`.
- **Stage D 10-Repeat Summary:** `SNR` mean `{d_st['stats_snr_db']['mean']} dB` (SD `{d_st['stats_snr_db']['sd']}`), `S1/S2` mean `{d_st['stats_s1_s2_fraction']['mean']*100:.2f}%` (all 10 >= 70%), `Coherence` mean `{d_st['stats_coherence_20_250']['mean']}`, `Signed NCC` mean `{d_st['stats_signed_ncc']['mean']}`, steady RMS `CV = {d_st['stats_steady_rms_20_500']['cv_pct']}%`.
- **Why Signed NCC & Coherence Remain Below Gate:** Acoustic phase shift / polarity inversion across the experimental plastic-bag sleeve + chestpiece cavity (`~3 ms` half-cycle ambiguity) and fixed exciter drive level.
""",
        encoding="utf-8",
    )

    # D. ENDURANCE_AND_USB_STRESS_VALIDATION.md
    (REPORTS_DIR / "ENDURANCE_AND_USB_STRESS_VALIDATION.md").write_text(
        """# Endurance and USB Backpressure Validation

- **30-Minute Endurance (`tools/hardware/run_endurance_session.py`):** Implemented live `CanonicalSessionEngine` + `O(1)` `IncrementalWavWriter` disk-backed streaming, sequence/CRC/drift tracking, and `KeyboardInterrupt` partial preservation. Unit-tested with mocked transport (`PASS`).
- **Firmware Blocker for Physical 30-Min Run:** Frozen G2 firmware `firmware/components/g1/include/g1.h` line 6 enforces `#define G1_TARGET_SAMPLES 480000U` (`10.0 s` max), and `g1.c` line 88 rejects `req.target_samples > G1_TARGET_SAMPLES` with `G1_ERR_CONFIG`. Physical 30-min status: **`NOT_TESTED`**.
- **USB Backpressure Harness (`tools/hardware/run_usb_backpressure_test.py`):** Implemented `0 / 20 / 100 / 500 ms` host-read stall suite + post-stress recovery. Unit-tested (`PASS`). Physical stress execution: **`STRESS_NOT_TESTED`**.
- **Nominal Physical USB Integrity:** `23` captures, `11,040,000` samples, `0` CRC errors, `0` dropped frames (`PASS`).
""",
        encoding="utf-8",
    )

    # E. LATENCY_MEASUREMENT_REPORT.md
    ov = lat["host_session_overhead_ms"]
    (REPORTS_DIR / "LATENCY_MEASUREMENT_REPORT.md").write_text(
        f"""# Latency Measurement Report

- **Host Session Control + Drain Overhead (`N={lat['session_count']}` captures):** Median `{ov['median']} ms`, p95 `{ov['p95']} ms`, Max `{ov['max']} ms`, Min `{ov['min']} ms`.
- **Software Playback + Acoustic Cross-Correlation Lag (Stage C Sweeps):** `{lat['stage_c_sweep_delays_ms']}` ms (non-deterministic Windows `winsound` buffering + acoustic path; NOT absolute hardware E2E latency).
- **Physical Hardware E2E Latency (Shared-Clock / Oscilloscope):** **`NOT_MEASURED`** (instrument unavailable; grounded scope clip must NOT be connected to PAM8403 BTL speaker outputs).
""",
        encoding="utf-8",
    )

    # F. W10_QUALITY_DETECTOR_EVALUATION.md
    (REPORTS_DIR / "W10_QUALITY_DETECTOR_EVALUATION.md").write_text(
        f"""# W10 Quality & Artifact Detector Evaluation

- **Dataset (`N={w10['N']}`):** `10` steady-state Stage D physical PCG captures + `3` steady-state Stage A-ON quiet captures + `3` Stage G offline digital artifact injections (`50hz_hum`, `clipping`, `contact_loss`) on untouched physical parent.
- **Metrics:** `TP={w10['TP']}`, `FP={w10['FP']}`, `FN={w10['FN']}`, `TN={w10['TN']}`, Precision `{w10['precision']}`, Recall `{w10['recall']}`, FPR `{w10['fpr']}`.
- **Findings:** `50hz_hum` and `clipping` detected (`TP`); sub-interval `contact_loss` missed (`FN`) by whole-record `is_silent` check. Digital injection is explicitly separated from real physical playback (`PARTIAL`).
""",
        encoding="utf-8",
    )

    # G. Updated Syllabus Compliance Matrix CSV & MD
    matrix_rows = [
        ["W03-C-LABELS", "W03", "Ege", "Run metrics against known labels", "W10/Stage G eval", f"N={w10['N']}, Prec={w10['precision']}, Rec={w10['recall']}", "PARTIAL", "Open", "Digital injection vs physical contact loss"],
        ["W04-A-GAIN/BAND/NOISE/CLIP", "W04", "Kaan", "Specify & verify measurable targets", "Stages A, C, E", "Quiet 0.0007-0.0010 FS; Headroom 22.7-24.4 dB", "REQUIRES_ADVISOR_DECISION", "Advisor Q1-Q3 pending", "Written digital scope approval"],
        ["W05-A-BUILD/NOISE", "W05", "Kaan", "As-built quiet RMS/PSD", "Stage A-OFF/ON", "OFF 0.00057-0.00082 FS; ON 0.00072-0.00096 FS", "PARTIAL", "Open", "10s vs 30s; startup transient"],
        ["W06-A-GAIN/BAND", "W06", "Kaan", "20-500 Hz response & headroom", "Stages C, E", "3x sweeps Coh 0.391-0.409; Headroom 22.7-24.4 dB", "PARTIAL", "Advisor Q3 pending", "Fixed PAM8403 gain; no electrical ref H1(f)"],
        ["W07-B-LOSS", "W07", "Ozan", "Packet-loss detection & reporting", "Stage F + tests", "23 captures, 11.04M samples, 0 drops/CRC; 23/23 pytest", "VERIFIED_PASS", "Checked", "None for nominal"],
        ["W08-B-ENDURANCE", "W08", "Ozan", "30-min continuous streaming", "run_endurance_session.py", "Live path + tests PASS; physical blocked by 480k cap", "NOT_TESTED", "Open", "Firmware rebuild + 30-min physical run"],
        ["W08-B-LATENCY", "W08", "Ozan", "End-to-end latency measurement", "LATENCY_MEASUREMENT_REPORT", "Host overhead med 1034.8 ms; HW E2E NOT_MEASURED", "PARTIAL", "Open", "Oscilloscope/common-clock trigger"],
        ["W09-A/C-PCG", "W09", "Kaan/Ege", "Q01/P01 known PCG feasibility", "Stage B P01", "SNR 12.26 dB PASS; NCC 0.023, Coh 0.305, S1/S2 58.8%", "FAIL", "Open", "Phase/NCC & coherence below gate"],
        ["W10-C-CAL", "W10", "Ege", "Detector calibration & eval", "W10_QUALITY_DETECTOR_EVALUATION", f"TP={w10['TP']}, FP={w10['FP']}, FN={w10['FN']}, Prec={w10['precision']}", "PARTIAL", "Open", "Physical contact-loss capture"],
        ["W11-A-TEN", "W11 (Early)", "Kaan", "10-repeat physical PCG spread", "Stage D (10 trials)", f"10/10 valid, RMS CV={d_st['stats_steady_rms_20_500']['cv_pct']}%, S1/S2={d_st['stats_s1_s2_fraction']['mean']*100:.1f}%", "VERIFIED_PASS", "Early W11", "None for repeatability"],
        ["W11-B-STRESS", "W11 (Early)", "Ozan", "USB backpressure stress", "run_usb_backpressure_test.py", "Harness + unit tests PASS; physical STRESS_NOT_TESTED", "NOT_TESTED", "Open", "Live physical stall run"],
    ]
    csv_path = REPORTS_DIR / "SYLLABUS_COMPLIANCE_UPDATE_2026-12-02.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fp:
        w = csv.writer(fp)
        w.writerow(["Requirement_ID", "Week", "Owner", "Acceptance_Criterion", "Evidence", "Measured_Values", "Technical_Verdict", "Academic_Status", "Missing_Dependency"])
        w.writerows(matrix_rows)

    md_lines = [
        "# Updated Syllabus Compliance Matrix (Dec 2, 2026)",
        "",
        "| Requirement ID | Week | Owner | Criterion | Measured Values | Technical Verdict | Academic Status | Missing Dependency |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in matrix_rows:
        md_lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[5]} | **{r[6]}** | {r[7]} | {r[8]} |")
    (REPORTS_DIR / "SYLLABUS_COMPLIANCE_UPDATE_2026-12-02.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    # I. Complete Final ZIP Archive
    zip_path = CAMPAIGN_DIR / f"AuscultaForge_Dec02_Complete_W01_W10_Package_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.zip"
    sha_lines = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(CAMPAIGN_DIR.rglob("*")):
            if p.is_file() and p.suffix.lower() != ".zip":
                rel = p.relative_to(CAMPAIGN_DIR).as_posix()
                sha_lines.append(f"{_sha256(p)}  {rel}")
                zf.write(p, arcname=rel)
        zf.writestr("SHA256SUMS.txt", "\n".join(sha_lines) + "\n")

    print("REPORTS_DIR:", REPORTS_DIR)
    print("FINAL_ZIP:", zip_path)
    print("FINAL_ZIP_SHA256:", _sha256(zip_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
