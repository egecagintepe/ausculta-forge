# W11 Module A: Repeatability Test

| Field | Record |
|---|---|
| Week | 11 · Repeatability and stress testing |
| Owner | Ünal Kaan Öztürk · Module A |
| Measurement dates | 2 December 2026 (Stage D, early execution during Week 10) and 9 December 2026 (follow-up) |
| Submission | 13 December 2026 |
| Status | **VERIFIED_PASS** for repeatability in the tested configuration. Raw P01 feasibility remains **INCONCLUSIVE**. |

## Objective

The same phantom phonocardiogram (PCG) was recorded ten times to quantify the variation in steady 20–500 Hz root-mean-square (RMS) amplitude. Agreement with the source waveform was assessed separately.

## Inputs / Dependencies

The reference recording `40058_AV.wav` was played through a fixed-gain PAM8403 amplifier and a 12 Ω exciter coupled to a silicone phantom. The stethoscope chestpiece and tubing were coupled to an INMP441 microphone using an experimental sleeve. The ESP32-S3 captured the signal at 48 kHz. On 2 December the amplifier supply was nominally 5 V and the Windows master output was set to 100%.

## Work Performed

Module A covered the phantom assembly, chestpiece positioning, acoustic coupling and interpretation of the repeated measurements. The Stage D series was acquired on 2 December. The 9 December session provided additional observations of background noise, swept response, PCG reproduction and contact loss. The embedded acquisition checks and host-side analyses are documented in the accompanying team report.

## Evidence

- [Illustrated team report](W11_A_experimental-results-and-laboratory-measurements_v01.pdf) — laboratory setup and oscilloscope photographs on pp. 1, 3–4, background measurements on p. 5, sweep and repeatability results on p. 6, PCG and contact observations on p. 7, and the Module A schedule on p. 11.
- [2 December hardware record and archive identifier](https://github.com/egecagintepe/ausculta-forge/blob/007180fd8ded20a684563d712c3dfeeb7a672556/docs/lab/2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md) and [analysis of the Stage B and D captures](https://github.com/egecagintepe/ausculta-forge/blob/007180fd8ded20a684563d712c3dfeeb7a672556/docs/lab/2026-12-02/PCG_ALIGNMENT_AND_ACCEPTANCE_AUDIT.md).
- [Acquisition and statistical calculations](https://github.com/egecagintepe/ausculta-forge/blob/007180fd8ded20a684563d712c3dfeeb7a672556/tools/hardware/run_dec02_final_campaign.py). Stage D results below were taken from the published campaign summary.
- [9 December laboratory record](https://github.com/egecagintepe/ausculta-forge/blob/007180fd8ded20a684563d712c3dfeeb7a672556/docs/lab/2026-12-09/reports/AUSCULTAFORGE_DEC09_FINAL_REPORT_TR.md) and [background and harmonic measurements](https://github.com/egecagintepe/ausculta-forge/blob/007180fd8ded20a684563d712c3dfeeb7a672556/docs/lab/2026-12-09/reports/w05_w12_noise_50hz_table.csv).

## Results

| Stage D measure, 2 December | Reported result |
|---|---:|
| Valid acquisitions | 10/10 |
| Mean steady 20–500 Hz RMS | 0.002635 FS |
| Sample standard deviation | 0.000042 FS |
| Coefficient of variation | 1.59% |
| Approximate 95% confidence interval for mean RMS | 0.002635 ± 0.000026 FS |
| Mean SNR | 11.704 dB |
| Mean S1/S2 event agreement | 76.47% |
| Mean signed normalized cross-correlation | 0.014283 |
| Mean coherence | 0.29274 |

FS denotes digital full scale. The campaign script reports the coefficient of variation as 100 times the sample standard deviation divided by the mean. The reported confidence interval uses a normal approximation with half-width 1.96 × SD / √10.

The low spread in RMS supports repeatable signal levels under the tested conditions. All ten Stage D recordings reached at least 70% event agreement, although mean signed correlation and coherence remained low. The separate raw P01 trial on 9 December yielded 58.8% event agreement against the team's 70% threshold. The different series address distinct questions about level stability and waveform fidelity.

## Open Decisions / Risks

Independent remounting between the ten captures was undocumented. Reproducibility after repositioning the chestpiece remains open. Room noise affected the 9 December background measurements, and the timing of the contact intervention was uncertain. Detector performance remains inconclusive.

## Next Week Handoff

For Week 12, retain the measured 50 Hz and harmonic levels as baseline observations. Compare cable routing and grounding under controlled conditions while keeping the playback level, phantom geometry and contact load fixed. Record the configuration and session identifier for each trial.

This student project uses phantom-only physical testing and makes no diagnostic claim.

## Early W11 Execution Addendum (Executed 2026-12-02 during Academic W10)
- **Status:** `VERIFIED_PASS` (Repeatability dataset; separate from P01 official morphology gate)
- **Evidence:** `docs/lab/2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md` (`Stage D`: `10/10` valid 48 kHz captures, steady `20–500 Hz RMS` mean `0.002635`, SD `0.000042`, `CV = 1.59%`, 95% CI `±0.000026`, `S1/S2` mean `76.47%`).
