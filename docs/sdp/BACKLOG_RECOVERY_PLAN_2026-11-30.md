# AusCultaForge EEE495 backlog recovery plan

**30 November 2026 · W11–W14 · A/Kaan, B/Ozan, C/Ege**

Recover the W05/W06 digital analogues and W08 measurements on the existing INMP441 chain. The team reports prior professor approval of that single-chain scope. Request a written record mapping it to the original requirements. Kingstate plus MCP6022 is an optional EEE496 extension.

Use the [master matrix](SYLLABUS_COMPLIANCE_MASTER_2026-11-30.md) for row-level status and the [lab readiness document](W11_LAB_READINESS_2026-12-02.md) for procedures. The weeks below are targets. Update the evidence dates and outcomes after each actual run.

| Week | Kaan · Module A | Ozan · Module B | Ege · Module C | Exit evidence |
| --- | --- | --- | --- | --- |
| W11, 2 December morning | Stabilize and document fixture. Measure quiet floor and headroom. Run ten repeats. Capture a referenced sweep if ready. | Verify G2 baseline and raw per-frame timing. Run controlled buffer stress. Set up trigger-based latency if synchronized reference is available. Prepare later endurance build/logger without flashing. | Archive raw captures/metrics. Run Q01/P01 if approved window is feasible, otherwise retain diagnostic data. Exercise three labelled artefact cases and one real G1 recording if an approved route is available. | Ten valid repeats with reported spread, baseline/stress/recovery evidence, dated digital W05/W06 evidence, and a named next step for each deferred measurement. |
| W12 | Complete digital sweep/headroom/quiet retests and 50 Hz routing/reference experiment as needed. | Finish synchronized latency and one real ≥30-minute continuous run after approved build/logger validation. Freeze the audited protocol with Ege. | Complete physical threshold calibration and independent detector validation. Generate script-produced comparison tables. | Raw and derived evidence, approved acquisition window or documented exception, reconciled protocol version and validation table. |
| W13 | Write hardware chapter and reported uncertainty. | Write embedded chapter with protocol spec and USB/latency outcomes. | Write software/evaluation chapter and reproduce report tables from evidence. | Documented end-to-end baseline and first characterisation, with outcomes and unresolved limits presented explicitly. |
| W14 | Verify fixture and explain trade-offs. | Pin the firmware, USB configuration and recovery procedure. | Assemble interim report and prepare demo/rehearsal evidence with all owners. | Integrated interim report, named software/firmware/configuration baseline, and dated design-review rehearsal including all three modules. |

## Exact open measurement and closure work

- **Kaan** owns W04-A-GAIN/BAND/NOISE/CLIP target review, W08-A-SWEEP, W09-A-FEASIBILITY/REMEDIATE, W11-A-TEN/SPREAD, W12-A-LEVEL/GROUND/ROUTE and W13 hardware chapter/results, including matched SNR. For W05/W06, produce the digital as-built, quiet RMS/PSD, referenced response and digital headroom. Six original rows across W04/W05/W06/W10 await scope reconciliation. Their original acceptance criteria stay visible in the matrix.
- **Ozan** owns W05-B-BOARD/SYNTH/NOLOSS submission reconciliation and W06-B-REAL-INPUT/TIMESTAMP. Link the two 18 November G1 runs and four G2 runs to the respective submissions while preserving original dates and operators. Confirm frame deltas, W07 loss detection, W08-B-LATENCY/ENDURANCE, W09-B-TIMESTAMP/CLIP, W10-B-CONTROLS applicability, W11-B-STRESS/FAILURE and W12-B-FREEZE/SPEC. Own the W13 embedded chapter/spec.
- **Ege** owns W03-C-LABELS, W05-C-B-STREAM raw physical G1 display/record verification, W08-C-RECORD on a qualified run, W10-C-CAL, W11-C-CLIP/CONTACT/HUM, W12-C-EVALUATE/RATE and W13 software/evaluation chapter and tables. Retain the W09 exploratory source comparison as dated exploratory evidence and regenerate formal P01 metrics when an accepted capture is available.
- **Team** closes W01 confirmations, W03 equipment-notification evidence, W04 installs/selection/order/freeze and procurement records, W05/W09 academic gate disposition, W13 baseline/characterisation and report rules, individual contribution evidence, and W14 report and rehearsal. Every other open academic row, including evidence needed and owner, is listed individually in the [master matrix](SYLLABUS_COMPLIANCE_MASTER_2026-11-30.md).

## December 2 and follow-up bench access

**Complete in one morning if baseline is healthy.** As-built inspection and coupling check, matched quiet captures, clipped-sample and headroom measurements, ten-repeat campaign, bounded timestamp and USB stress testing, and three scripted labelled playback variants or an explicitly reported software-only integration result. Collect a sweep with a measured electrical reference if the reference input is ready. Confirm the agreed Q01 window before declaring a formal result.

**Reserve a W12 follow-up slot.** Finish any sweep or latency work needing synchronized bench instrumentation, a qualified Q01/P01 retest needing changes, an uninterrupted ≥30-minute run after a working live logger and continuous firmware are ready, and the 50 Hz configuration matrix or physical detector captures that did not fit on December 2. The current live endurance path is a stub. Ozan and Ege must verify actual timebase, sample continuity, counter semantics, and streaming disk writes before promising lab closure.

## Evidence handoff

At the end of each run, record the actual operator, fixture and build identifiers, UTC timestamp, session ID, verdict and cause. Keep raw material, sidecars, scripts and checksums together in the team archive. Index the result under its original week using an addendum with the actual execution date. Use the revised matrix for closure only after the result and any required instructor or owner acknowledgement are recorded.
