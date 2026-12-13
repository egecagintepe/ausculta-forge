# Week 9 · Phantom PCG feasibility

**Module A · Acquisition Hardware and Characterisation**

Ünal Kaan Öztürk · Scheduled period 16–22 November 2026 · Updated 13 December 2026

**Current report** · [Phantom PCG feasibility, v02](W09_A_phantom-pcg-feasibility_v02.pdf)

**Outcome** · Acoustic transmission was observed. The P01 assessment of S1/S2 recovery remains inconclusive.

## Objective

The [first-semester plan, §7](../../../../official-docs/SDP4_Digital_Stethoscope_Plan_EN.docx) requires the first and second heart sounds (S1 and S2) to be recognisable when a known phonocardiogram (PCG) is replayed through the phantom. The [assessment criteria](../../../../official-docs/SDP_Assessment_Criteria_for_Students.docx) require validation against an independently known reference.

## Inputs / Dependencies

Under the revised semester allocation communicated by the advisor, the external analogue microphone front end and its measurements were deferred to Semester II. The Semester I acquisition path uses the INMP441 digital MEMS microphone and ESP32-S3. The PAM8403 drives the phantom exciter. The Week 9 feasibility criterion still applies to the digital system.

The reference PCG was drawn from the CirCor dataset (40058_AV.wav). The physical path included a 12 Ω exciter, silicone phantom, stethoscope diaphragm, tubing and an INMP441 sampled at 48 kHz. Module A covered the microphone assembly, exciter position, support, tubing seal and chestpiece coupling.

## Work Performed

| Date in 2026 | Observation |
|---|---|
| 18 November | Breadboard acquisition in air established that the microphone responded to an acoustic stimulus. The original record is retained below. |
| 25 November | The suspended support assembly transmitted the PCG. Ten of 16 reference events were matched. Two recordings after removal of the plate contained only zeros, leaving the mounting comparison unresolved. |
| 2 December | Two guided tap checks failed. A separate tone test produced increases of 26.85 dB at 120 Hz and 30.70 dB at 240 Hz. The Stage B PCG trial and Stage D repeatability series were assessed separately. |
| 9 December | No packet loss or CRC errors were reported in P01. Reference-event agreement remained below the team criterion. Conversation affected the background recordings. |

## Evidence

- [25 November assembly and playback record](../../../../lab/2026-11-25/LAB_MILESTONE_REPORT.md) and [reference and captured envelopes](../../../../lab/2026-11-25/figures/p01_retest03_waveform_and_alignment.svg)
- [2 December hardware report](../../../../lab/2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md) and [alignment and acceptance audit](../../../../lab/2026-12-02/PCG_ALIGNMENT_AND_ACCEPTANCE_AUDIT.md)
- [9 December laboratory report](../../../../lab/2026-12-09/reports/AUSCULTAFORGE_DEC09_FINAL_REPORT_TR.md) and [recording manifest](../../../../lab/2026-12-09/reports/dec09_evidence_sha256_manifest.csv)
- [Original P01 evaluator](../../../../../tools/hardware/run_phantom_pcg_experiment.py), [offline analysis](../../../../../tools/hardware/analyze_dec09_comprehensive_dsp.py) and [processing results](../../../../lab/2026-12-09/reports/w09_w10_p01_dsp_comparison.csv)
- [Original Week 9 report, v01](W09_A_phantom-pcg-feasibility_v01.pdf) and [Week 11 repeatability record](../../../week-11/submissions/module-a-kaan/W11_A_repeatability-test.md)

## Results

The original trial evaluator compared aligned peaks one to one within 80 ms. The percentages below are the fractions of reference peaks matched. These numerical thresholds are team engineering criteria.

| Measure | Team criterion | 2 December · Stage B | 9 December · P01 |
|---|---:|---:|---:|
| Signed normalised cross-correlation | ≥ 0.35 | 0.02345 | 0.0064 |
| Mean coherence, 20–250 Hz | ≥ 0.40 | 0.3054 | 0.0907 |
| Active-to-quiet ratio, 20–500 Hz | ≥ 12 dB | 12.26 dB | −2.5 dB |
| Matched S1/S2 events | ≥ 70% | 58.82% | 58.8% |

The corresponding trial identifiers are `trial_20261202_102828_b0fbfb` and `trial_20261209_095843_7ccc5f`. The ten separate Stage D captures averaged 76.47% event agreement with an RMS coefficient of variation of 1.59%. This series documents level stability under the tested conditions. The two P01 outcomes remain inconclusive.

## Open Decisions / Risks

The offline analysis reads `match_fraction` while the evaluator returns `matched_fraction`. Default zeros in that export were excluded from the event comparison. The private audio recordings were not independently reprocessed for this update. Room noise, the tube seal and positioning remain potential contributors. Their effects were not isolated.

## Next Week Handoff

Before adding further features, document the present microphone position and repeat the same PCG test with the INMP441 repositioned relative to the tube outlet. Keep the source, seal design, chestpiece load, drive and sample rate fixed. Record matched quiet baselines, coupling checks, photographs and trial identifiers. Compare the two positions using identical windows and criteria, including timing errors and clipping. This controlled comparison remains pending.

## Original breadboard record

The following observations concern the 18 November airborne test. An underside photograph of the acoustic port and a photograph of the multimeter display were unavailable.

### Inputs / Dependencies

- ESP32-S3-WROOM-1 N16R8 development board (provided by Ege).
- INMP441 MEMS microphone breakout board (circular PCB format).
- Breadboard and male-to-male jumper wires.
- Preliminary pin plan: `SCK -> GPIO4`, `WS -> GPIO5`, `SD -> GPIO6`, `L/R -> GND` (Left channel).
- Hand-off lab guide: `docs/handoff/START_HERE_2026-11-18.md`.

### Work Performed

1. **Breadboard Physical Wiring:**
   - Mounted the ESP32-S3 development board on the primary breadboard socket.
   - Positioned the circular INMP441 breakout module with its pin header securely seated.
   - Connected signal lines:
     - `SCK` (Bit Clock) connected to `GPIO4`.
     - `WS` (Word Select / LRCLK) connected to `GPIO5`.
     - `SD` (Serial Data) connected to `GPIO6`.
     - `L/R` (Channel select) tied to `GND` rail (Left channel data selection).
     - `VDD` tied to the ESP32-S3 3.3V rail.
     - `GND` tied to the common ground rail.
2. **Acoustic Transducer Functional Feasibility:**
   - Observed that the microphone picked up acoustic excitation (test tones played into the room).
   - A distinct spectral response difference of 23.2 dB (20–500 Hz) was captured between ambient quiet room noise and active stimulus.
   - Identified that high acoustic volume levels placed near the microphone drove the transducer close to full scale (peak 0.999982 FS).

### Evidence

- **Laboratory Setup Photographs (Local Archive):**
  - `ilkentegrasyonolcumleri/images/lab_photo_esp32_top.jpg` (SHA256: `BD5E0C4AEB4090D257C5D31FC2AF18B79D10FE38F2C64D2A8FA6D5D13D0E0C58`) — ESP32-S3 top view on breadboard with USB-C connected and active power indicator.
  - `ilkentegrasyonolcumleri/images/lab_photo_inmp441_esp32_wiring_top.jpg` (SHA256: `408B16B6C5A11D3ECEE5B23DB0B47D43E4FA964B28F4A454E64C6E2F4679DE83`) — Top-down detail of INMP441 breakout pinout and jumper routing to ESP32-S3.
  - `ilkentegrasyonolcumleri/images/lab_photo_breadboard_angle.jpg` (SHA256: `AEBE1C8B00C7976634E4C54F766D936CD0343FB78624A3D6014798BADB27C2A7`) — Perspective view showing full breadboard integration.
- **Hardware Integration Manifests:**
  - `experiments/hardware/team_2026-11-18/RETURN_EVIDENCE_SUMMARY.json`
  - `experiments/hardware/team_2026-11-18/PHYSICAL_G2_ACCEPTANCE_REPORT.md`

### Results

- **Wiring Feasibility:** **PASSED** — All I²S lines established reliable electrical contact with no loose jumper disconnections during the 40+ seconds of recording.
- **Acoustic Responsiveness:** **PASSED** — INMP441 successfully converted acoustic pressure waves into digital I²S samples.
- **Transducer Dynamic Range:** High volume acoustic stimulus caused ~0.2775% near-clipping (>0.98 FS). The stimulus level and distance should be controlled in subsequent comparisons.

This student project uses a phantom for cardiac playback and makes no diagnostic claim.
