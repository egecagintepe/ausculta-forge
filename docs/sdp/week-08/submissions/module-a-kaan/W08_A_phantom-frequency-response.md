# Week 8 · Frequency response of the phantom system

**Module A · Acquisition Hardware and Characterisation**

**Author** Ünal Kaan Öztürk · **Scheduled period** 9–15 November 2026 · **Updated** 13 December 2026

**Current submission** · [Final report in English, v01 (PDF, 3 pages)](W08_A_phantom-frequency-response_v01.pdf)

The assembled phantom was tested with swept excitation from 20 to 500 Hz on 2 and 9 December. Relative levels were obtained for the complete playback and acquisition chain. The available data do not establish a calibrated transfer function, phase response or lower −3 dB cutoff.

## 1. Objective and timing

The [semester plan, §7](../../../../official-docs/SDP4_Digital_Stethoscope_Plan_TR.docx) called for a swept measurement of the complete chain on the phantom. The task was deferred during the examination recess because assembly was incomplete. The 18 November airborne microphone test preceded the [25 November phantom build](../../../week-07/submissions/module-a-kaan/W07_A_acoustic-phantom-build_v01.pdf). The 23.2 dB stimulus-to-quiet power difference observed in air was excluded from this frequency-response assessment.

## 2. Experimental procedure and individual contribution

Module A work covered the physical playback path, chestpiece coupling and assessment of variation across runs. The team's scripts were used for acquisition and spectral analysis. Ege Çağın Tepe's earlier software metrology work provided the basis for automated evaluation. The physical results below were taken from the dated laboratory records.

A laptop audio output drove the PAM8403 and 12 Ω exciter. Vibration passed through the silicone, chestpiece and tubing to the INMP441. The ESP32-S3 sampled the digital microphone at 48 kHz. The reported levels include the effects of playback, mounting and acoustic coupling.

### 2 December · Active sweep analysis

The [campaign script](../../../../../tools/hardware/run_dec02_final_campaign.py) generated a 10 s stimulus with 1 s of silence, a 7.5 s logarithmic sweep and 1.5 s of trailing silence. Following delay estimation by cross-correlation, the recorded power in four bands was expressed relative to the 90–110 Hz band.

The [Stage C report](../../../../lab/2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md) documents three sweeps, mean coherence values of 0.391, 0.409 and 0.3957, and a repeat spread below 1.6 dB. Four entries appear in the later batch analysis. The three values above follow the original session report. No subset of the later entries was selected.

### 9 December · Relative spectral levels

The [offline analysis](../../../../../tools/hardware/analyze_dec09_comprehensive_dsp.py) estimated Welch spectra using 16,384-sample segments. The square root of the captured-to-reference spectral power ratio was normalised to the bin nearest 100 Hz and expressed in decibels. Each reported level is the median within ±3 Hz of the stated frequency. Figure 2 and Table 2 in the PDF show all twelve frequencies.

| Centre frequency | Run 1 | Run 2 | Run 3 | Maximum minus minimum |
|---|---:|---:|---:|---:|
| 20 Hz | −2.71 dB | +9.72 dB | −5.74 dB | 15.46 dB |
| 30 Hz | −13.84 dB | −1.91 dB | −14.20 dB | 12.29 dB |
| 50 Hz | +1.66 dB | +1.63 dB | +1.20 dB | 0.46 dB |

Source data are available in the [DSP results](../../../../lab/2026-12-09/reports/dec09_comprehensive_dsp_analysis.json). The [SHA-256 manifest](../../../../lab/2026-12-09/reports/dec09_evidence_sha256_manifest.csv) identifies the three recordings under `sweeps_3x`. The private WAV files were not reprocessed for this report.

## 3. Interpretation and limits

The first second of each capture was omitted from the offline calculation while the reference began at time zero. Unequal time origins can affect coherence for a swept signal. The offline mean coherence values were 0.0057, 0.0031 and 0.0020. Comparisons with the delay-aligned 2 December results or the [capture-time estimates](../../../week-11/submissions/module-a-kaan/W11_A_experimental-results-and-laboratory-measurements_v01.pdf) require a common analysis procedure.

The large spread at 20 and 30 Hz limits the precision of the low-frequency estimate. The [background measurements](../../../../lab/2026-12-09/reports/AUSCULTAFORGE_DEC09_FINAL_REPORT_TR.md) also showed a prominent 50 Hz component with the amplifier powered. Its contribution to the recorded sweep remains uncertain. No separate 60 Hz estimate was available.

## 4. Further work

A repeat measurement should document chestpiece load and position, verify the tube seal and include quiet recordings before and after excitation. A synchronised drive reference and matched analysis windows would improve the magnitude and phase estimates. Microphone sensitivity would require an independent acoustic calibration.

This student project uses phantom-only physical testing and makes no diagnostic claim.
