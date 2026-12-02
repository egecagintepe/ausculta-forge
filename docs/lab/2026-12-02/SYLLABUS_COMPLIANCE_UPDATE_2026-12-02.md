# Updated Syllabus Compliance Matrix (Dec 2, 2026)

| Requirement ID | Week | Owner | Criterion | Measured Values | Technical Verdict | Academic Status | Missing Dependency |
|---|---|---|---|---|---|---|---|
| W03-C-LABELS | W03 | Ege | Run metrics against known labels | N=16, Prec=1.0, Rec=0.6667 | **PARTIAL** | Open | Digital injection vs physical contact loss |
| W04-A-GAIN/BAND/NOISE/CLIP | W04 | Kaan | Specify & verify measurable targets | Quiet 0.0007-0.0010 FS; Headroom 22.7-24.4 dB | **REQUIRES_ADVISOR_DECISION** | Advisor Q1-Q3 pending | Written digital scope approval |
| W05-A-BUILD/NOISE | W05 | Kaan | As-built quiet RMS/PSD | OFF 0.00057-0.00082 FS; ON 0.00072-0.00096 FS | **PARTIAL** | Open | 10s vs 30s; startup transient |
| W06-A-GAIN/BAND | W06 | Kaan | 20-500 Hz response & headroom | 3x sweeps Coh 0.391-0.409; Headroom 22.7-24.4 dB | **PARTIAL** | Advisor Q3 pending | Fixed PAM8403 gain; no electrical ref H1(f) |
| W07-B-LOSS | W07 | Ozan | Packet-loss detection & reporting | 23 captures, 11.04M samples, 0 drops/CRC; 23/23 pytest | **VERIFIED_PASS** | Checked | None for nominal |
| W08-B-ENDURANCE | W08 | Ozan | 30-min continuous streaming | Live path + tests PASS; physical blocked by 480k cap | **NOT_TESTED** | Open | Firmware rebuild + 30-min physical run |
| W08-B-LATENCY | W08 | Ozan | End-to-end latency measurement | Host overhead med 1034.8 ms; HW E2E NOT_MEASURED | **PARTIAL** | Open | Oscilloscope/common-clock trigger |
| W09-A/C-PCG | W09 | Kaan/Ege | Q01/P01 known PCG feasibility | SNR 12.26 dB PASS; NCC 0.023, Coh 0.305, S1/S2 58.8% | **FAIL** | Open | Phase/NCC & coherence below gate |
| W10-C-CAL | W10 | Ege | Detector calibration & eval | TP=2, FP=0, FN=1, Prec=1.0 | **PARTIAL** | Open | Physical contact-loss capture |
| W11-A-TEN | W11 (Early) | Kaan | 10-repeat physical PCG spread | 10/10 valid, RMS CV=1.59%, S1/S2=76.5% | **VERIFIED_PASS** | Early W11 | None for repeatability |
| W11-B-STRESS | W11 (Early) | Ozan | USB backpressure stress | Harness + unit tests PASS; physical STRESS_NOT_TESTED | **NOT_TESTED** | Open | Live physical stall run |
