# EEE495 — Week 5 — First Hardware Bench and Synthetic Tests

**Original reconciliation:** 2026-10-26 against `main` at `106d3e0`. This is a documentation review date, not a test execution date. No tests were rerun for this update.
**Academic Calendar Attribution Note:** Per [`SDP4_WEEK01_06_DRAFT_PROGRESS_REPORT.md`](../SDP4_WEEK01_06_DRAFT_PROGRESS_REPORT.md), the physical 2026-10-26 ESP32-S3 G1 run falls chronologically in **Week 6 (26 Oct – 1 Nov 2026)** ([week-06/README.md](../week-06/README.md)); software synthetic streaming & simulation passed inside Week 5 (19–25 Oct).
**Overall status:** PARTIAL CLOSEOUT.

| Submission folder | Owner | Current boundary |
|---|---|---|
| submissions/module-a-kaan/ | Kaan — Module A | [Final Module A report, v02](submissions/module-a-kaan/W05_A_acoustic-hardware-preparation-report_v02.pdf) · [Bench record](submissions/module-a-kaan/W05_A_breadboard-front-end-bench-test.md). The digital microphone was integrated on 18 November. Twelve background recordings were acquired on 2 and 9 December. |
| submissions/module-b-ozan/ | Ozan — Module B | Owner submission unchanged; historical G1 plan predates the user report below. |
| submissions/module-c-ege/ | Ege — Module C | Historical software verification exists; new CLI G1 and GUI G1 evidence archived with exact source revisions; final-artifact G1 rerun separately pending. |

## Module A update · 13 December 2026

The digital acquisition chain was evaluated with playback silent. The measurements include room noise and mechanical coupling. The original analogue shorted-input test was not performed. The academic disposition of the digital method remains open.

## Evidence as of 26 October 2026

- **Physical ESP32-S3 Native USB G1 CLI: PASS**, independently verified in a new mini PC run on 2026-10-26 at 07:50 UTC using host `106d3e0`, firmware `1.1.0` / protocol `1.0`, COM7 / `303A:4001`. Actual result: 480000 samples, 1875 frames, zero integrity/drop errors, STOP_ACK and port release. Original archive: `experiments/hardware/week6_20261026_sprint/cli-g1/20261026T075048Z_f26df565`. The earlier laptop run is still user-reported and is not the provenance of this new result.
- **New GUI physical G1: PASS at `59d773e`**, independently executed 2026-10-26 08:14 UTC through actual Windows UI, automatic STOP and GUI export. Final `e90785e` state-message fix was rebuilt and GUI HELLO/READY/disconnect passed; full G1 was not repeated after that fix because the two-start limit was exhausted. See [sprint report](../../engineering/release/WEEK6_SPRINT_REPORT.md).
- **Real microphone G2 and acoustic characterisation were pending on 26 October.** Synthetic G1 does not prove microphone input, gain/bandwidth or phantom performance.
- Full Week-5 bench-case closure and Module A/B completion are not inferred from a CLI G1 pass.

See the [Module C evidence and missing-artifact register](submissions/module-c-ege/W05_C_live-display-recording-verification.md) and [decision register](decisions.md).

## Historical plan and prerequisites

- [Module B G1 bring-up plan](submissions/module-b-ozan/W05_B_g1-bringup-plan_v01.md): historical pre-test plan; its current-status limitation is superseded by the new physical CLI evidence above. The owner's file is unchanged.
- Week-4 [embedded requirements](../week-04/submissions/module-b-ozan/W04_B_embedded-requirements-freeze.md), [protocol proposal](../week-04/submissions/module-b-ozan/W04_B_to_C_protocol-proposal_v01.md) and [procurement closeout](../week-04/procurement-closeout.md) remain reference inputs, not new measurement evidence.

Do not fabricate measurements. A software build/simulator cannot prove physical G1. Archive the original run's identity, commands and logs without replacing historical evidence.
