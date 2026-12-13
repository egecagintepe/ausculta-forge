# Week 10 · Transducer characterisation and comparison

**Module A · Acquisition Hardware and Characterisation**
Ünal Kaan Öztürk · Updated 13 December 2026

**Final Week 10 report** · [Transducer comparison, v01](W10_A_transducer-comparison_v01.pdf)

## Objective

The [Semester I plan](../../../../official-docs/SDP4_Digital_Stethoscope_Plan_EN.docx) calls for two transducers to be compared on the same phantom under identical conditions. Following discussion with the advisor, implementation and testing of the analogue path were deferred to Semester II because overseas delivery of the Kingstate KECG2740PBJ took longer than expected. The present report establishes the digital baseline. A matched comparison remains pending.

## Inputs and dependencies

The INMP441 was connected to the ESP32-S3 via I²S. The PAM8403 drove the 12 Ω exciter. The analogue comparator will require capsule bias, signal conditioning and an analogue-to-digital converter. The MCP6022 was proposed for conditioning. The [Week 4 procurement record](../../../week-04/submissions/module-a-kaan/W04_A_acquisition-requirements-freeze.md) documents the separate substitution of the INMP441 for the originally proposed PUI digital microphone.

## Work performed

On 25 November, the Module A contribution comprised handling the cured RTV-2 silicone phantom, assembling the suspended support, mounting the exciter, positioning the stethoscope diaphragm and sealing the unused tubing branch. On 2 December, a plastic sleeve coupled the tubing to the microphone. The original loading protocol was retained as a design reference. The use of identical contact loads across sessions has not been verified.

The archived analysis outputs were reviewed through 9 December. The sweep ranges and mean background levels were calculated from the published summaries. Raw audio was not reprocessed for this report.

## Results

| Session | Observation | Interpretation |
|---|---|---|
| 25 November | 10 of 16 reference S1/S2 events were matched in one exploratory playback. | Transmission was observed with the suspended support. |
| 2 December | Stage B event matching was 58.82%. Steady RMS amplitude had a coefficient of variation of 1.59% across ten separate Stage D recordings. | Level repeatability and event recognition were assessed in distinct trials. |
| 9 December | Across three sweeps, the relative level spanned 15.46 dB at 20 Hz and 12.29 dB at 30 Hz. Event matching was 58.8% in the P01 trial. | Low coherence and background activity limit interpretation of the response. |

The individual P01 trials on 2 and 9 December fell below the team's 70% event-matching criterion. The lower cutoff frequency and absolute sensitivity remain undetermined. No matched Kingstate recording was available.

## Evidence

- [Original Week 10 measurement plan](../../../../engineering/hardware/W10_LAB_MEASUREMENT_PLAN_2026-11-25.md), [operator run sheet](../../../../engineering/hardware/LAB_RUN_SHEET_2026-11-25.md) and [phantom fabrication log](../../../../engineering/hardware/PHANTOM_FABRICATION_LOG_2026-11-23.md)
- [25 November assembly and laboratory record](../../../../lab/2026-11-25/LAB_MILESTONE_REPORT.md)
- [2 December hardware report](../../../../lab/2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md) and [alignment audit](../../../../lab/2026-12-02/PCG_ALIGNMENT_AND_ACCEPTANCE_AUDIT.md)
- [9 December laboratory report](../../../../lab/2026-12-09/reports/AUSCULTAFORGE_DEC09_FINAL_REPORT_TR.md), [sweep estimates](../../../../lab/2026-12-09/reports/dec09_comprehensive_dsp_analysis.json) and [background levels](../../../../lab/2026-12-09/reports/w05_w12_noise_50hz_table.csv)
- [Offline analysis method](../../../../../tools/hardware/analyze_dec09_comprehensive_dsp.py)

## Open decisions and risks

The analogue gain, ADC scale and common pressure reference must be established before sensitivity can be compared. Contact force, adapter geometry, leakage, background interference and timing alignment may affect the measured response.

## Handoff

The [Week 11 repeatability record](../../../week-11/submissions/module-a-kaan/W11_A_repeatability-test.md) addresses variation within the digital configuration. For Semester II, ten paired acquisitions are proposed with alternating sensor order, fixed excitation, controlled mounting and a common analysis bandwidth. Matched recordings can then be supplied to Module C for comparative analysis.

This student project evaluates phantom playback. No diagnostic claim is made.
