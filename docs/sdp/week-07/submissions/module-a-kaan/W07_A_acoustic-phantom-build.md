# Week 7 · Construction of an acoustic phantom

**Module A · Acquisition Hardware and Characterisation**

**Author** Ünal Kaan Öztürk · **Scheduled period** 2–8 November 2026 · **Updated** 13 December 2026

**Current submission** · [Final report in English, v01 (PDF, 2 pages)](W07_A_acoustic-phantom-build_v01.pdf)

The phantom was assembled and used for playback on 25 November. The test established a transmission path through the assembly. The fidelity of the reproduced waveform and the reproducibility of chestpiece loading remain open questions.

## 1. Objective and chronology

The [semester plan, §7](../../../../official-docs/SDP4_Digital_Stethoscope_Plan_TR.docx) specified a small transducer beneath a compliant layer, with a stethoscope chestpiece on the upper surface.

| Date in 2026 | Work documented |
|---|---|
| 2–8 November | Component specifications were reviewed during the examination recess. Physical assembly was deferred. |
| 18 November | The INMP441 and ESP32-S3 were tested on a breadboard in air. This check preceded phantom construction. |
| 23–25 November | RTV-2 silicone was cast, inspected and incorporated into the suspended support assembly. The first playback trials were recorded. |
| 2 December | Transmission was examined with a replacement amplifier and a plastic sleeve at the microphone connection. |

## 2. Construction and individual contribution

Module A work comprised silicone handling, assembly of the suspended cardboard support, exciter positioning, chestpiece placement and sealing of the Y-tube. The team integrated the power supply, embedded acquisition and recording software. Figures 1–3 in the report document the bench, support, exciter and mechanical arrangement.

- **Drive.** The laptop audio output fed a PAM8403 powered from a separate regulated 5 V, 2 A supply. One channel drove a 30 mm, 12 Ω exciter.
- **Coupling.** The exciter drove the suspended plate beneath the compliant silicone layer. The diaphragm rested on the upper surface. One tubing branch was closed and the other was sealed around the microphone inlet.
- **Acquisition.** The INMP441 was sampled at 48 kHz in the left I²S slot. GPIO 4, 5 and 6 carried bit clock, word select and data, respectively.

The [fabrication log](../../../../engineering/hardware/PHANTOM_FABRICATION_LOG_2026-11-23.md) and [specimen record](../../../../engineering/hardware/specimen_rtv2_20261123.json) specify a 120 mm mould and a target thickness of 10 mm. The [25 November hardware record](../../../../lab/2026-11-25/HARDWARE_AS_BUILT.md) describes the silicone as cured. Final thickness, mass, hardness, plate span and contact force were undocumented.

## 3. Transmission evidence

In [trial `20261125_095717_275ae8`](../../../../lab/2026-11-25/LAB_MILESTONE_REPORT.md), the reference phonocardiogram `40058_AV.wav` was replayed through the supported phantom.

| Measure | Result |
|---|---|
| RMS amplitude, 1–10 s, 20–500 Hz | 0.010761 FS |
| Mean coherence, 20–250 Hz | 0.8820 |
| Signed normalised cross-correlation | 0.1772 |
| Matched S1/S2 events | 10 of 16 (62.5%) |

FS denotes digital full scale. Six reference events were missed and the quiet baseline failed its acceptance check. After the support plate was removed, both recordings contained only zero samples. These trials cannot establish which mounting arrangement provided better transmission.

On 2 December, two tap checks failed. The [subsequent tone trial](../../../../lab/2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md) yielded on/off level differences of +26.85 dB at 120 Hz and +30.70 dB at 240 Hz. These contrasts support transmission at the two test frequencies. They do not establish calibrated acoustic gain.

## 4. Implications for further measurements

The [Week 8 report](../../../week-08/submissions/module-a-kaan/W08_A_phantom-frequency-response_v01.pdf) examines the frequency dependence of the complete chain. For remounting studies, the post-cure thickness, unsupported span, diaphragm position, load and tube seal should be recorded before each run.

This student project uses phantom-only physical testing and makes no diagnostic claim.
