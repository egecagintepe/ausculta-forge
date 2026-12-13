# Week 5 · Breadboard integration and background noise

**Module A · Acquisition Hardware and Characterisation**

**Author** Ünal Kaan Öztürk · **Scheduled period** 19–25 October 2026 · **Updated** 13 December 2026

**Current submission** · [Digital acquisition and background noise, v02 (PDF)](W05_A_acoustic-hardware-preparation-report_v02.pdf)

## Objective

The [semester plan, §7](../../../../official-docs/SDP4_Digital_Stethoscope_Plan_TR.docx) specified a breadboard front end and a noise measurement with the analogue input shorted. The selected INMP441 microphone digitises the signal internally and supplies I²S data. The implemented system has no accessible analogue microphone input for that test. Background levels were therefore measured with the microphone connected and playback silent.

## Inputs / Dependencies

- **Acquisition.** The INMP441 was supplied from the nominal 3.3 V rail. The left channel was selected by grounding L/R. GPIO 4, 5 and 6 carried the bit clock, word select and data signals, respectively. The ESP32-S3 acquired 24-bit samples in 32-bit slots at 48 kHz.
- **Playback.** A PAM8403 amplifier drove a 12 Ω exciter coupled to the silicone phantom. The stethoscope diaphragm and tubing formed the acoustic path to the microphone. During background measurements, the amplifier was either unpowered (OFF) or powered with no playback (ON).

## Work Performed

| Date in 2026 | Evidence and scope |
|---|---|
| 19–25 October | Week 5 was allocated to hardware preparation. The inventory, mounting proposals, comparison plan and test checklist were documented in the original report dated 26 October. |
| 26 October | The [team USB test](../../README.md) transferred 480,000 synthetic samples in 1,875 frames without reported integrity or drop errors. This check addressed digital transport. |
| 18 November | Kaan assembled the microphone and breadboard connections. Ozan verified the supply and operated the firmware. Ege supported software development and evidence review. |
| 25 November | Kaan contributed to phantom assembly, chestpiece positioning and tubing seals. The bench photograph is reproduced in Figure 1 of v02. |
| 2 and 9 December | Three recordings per amplifier state were acquired on each date. Module A assessed the effects of the analysis interval, amplifier state and room conditions on the reported levels. |

## Evidence

- [October preparation report, v01](W05_A_acoustic-hardware-preparation-report_v01.pdf), [inventory](W05_A_material-inventory_v01.md), [mechanical design](W05_A_mechanical-design_v01.md) and [test checklist](W05_A_week06-test-readiness_v01.md)
- [18 November integration and wiring](../../../../engineering/release/WEEK9_18NOV2026_PHYSICAL_G2_ACCEPTANCE.md) and [25 November laboratory photographs](../../../week-06/submissions/module-a-kaan/W06_A_first-transducer-lab-update-report_v01.pdf)
- [2 December hardware report](../../../../lab/2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md) and [9 December laboratory report](../../../../lab/2026-12-09/reports/AUSCULTAFORGE_DEC09_FINAL_REPORT_TR.md)
- [Twelve measurement records](../../../../lab/2026-12-09/reports/w05_w12_noise_50hz_table.csv), [analysis script](../../../../../tools/hardware/analyze_dec09_comprehensive_dsp.py) and [archived results](../../../../lab/2026-12-09/reports/dec09_comprehensive_dsp_analysis.json)

## Results

The team’s analysis applied a 20–500 Hz Butterworth band-pass filter in both directions. Root-mean-square (RMS) amplitudes were reported in units of digital full scale (FS). Figure 2 of v02 preserves the complete and shortened estimates for each recording. The table summarises the intervals starting at 1 s. The sample standard deviation uses a denominator of two for each group of three recordings.

| Session | PAM8403 | Interval | Mean RMS (FS) | Sample SD (FS) | 50 Hz prominence (dB) |
|---|---|---|---:|---:|---:|
| 2 December | OFF | 1–10 s | 0.000707 | 0.000127 | 4.34–9.76 |
| 2 December | ON | 1–10 s | 0.000823 | 0.000122 | 13.79–15.39 |
| 9 December | OFF | 1–30 s | 0.006714 | 0.001391 | 6.09–8.68 |
| 9 December | ON | 1–30 s | 0.003006 | 0.000174 | 17.07–20.74 |

On 2 December, one full recording per amplifier state passed the team’s quiet-record check (Q01). The laboratory record associated four failures with start-up transients. Excluding the first second for descriptive analysis left those decisions unchanged.

On 9 December, all six recordings exhibited bursts in the 300–3400 Hz band. Conversation was reported in the laboratory. The mean RMS with the amplifier powered was 3.65 times the corresponding 2 December value. Room conditions preclude attribution of this difference to the amplifier alone.

The 50 Hz peak was more prominent relative to neighbouring frequencies with the amplifier powered on both dates. Its source remains unresolved. The statistics were generated from published measurements and checked against the archived analysis. Private audio files were not reprocessed for this revision.

## Open Decisions / Risks

The original analogue shorted-input measurement was not performed. Formal acceptance of the digital method remains open. The observed background combines acoustic, mechanical and electronic contributions, so intrinsic microphone self-noise cannot be inferred. The occupied-room recordings are unsuitable as a controlled quiet reference.

## Next Week Handoff

The [Week 6 measurement report](../../../week-06/submissions/module-a-kaan/W06_A_first-transducer-lab-update-report_v02.pdf) documents subsequent acquisition tests. A repeat baseline should retain the same mounting and cable layout, alternate amplifier states in a quiet room and preserve complete recordings alongside predefined analysis windows. The [Week 12 interference study](../../../week-12/submissions/module-a-kaan/W12_A_mains-interference-test.md) requires separate comparisons of grounding and cable routing.

This student project uses a phantom for cardiac playback and makes no diagnostic claim.
