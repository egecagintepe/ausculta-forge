# M10 — dual-branch prototype, 2026-12-08

Operator exit 0, 59.5934 s, 133 validation patients, 532 clips, 392 annotated clips, 123 linked groups. Aggregate audit extracted from console, not independent rerun.

| Condition | Raw S1/S2 F1 | DSP | Always learned | QC routed |
|---|---:|---:|---:|---:|
| Unmodified 2 kHz reference | .932787 | .932926 | .930547 | .932788 |
| 0 dB | .722624 | .815239 | .876957 | .876957 |
| 10 dB | .904929 | .918989 | .923228 | .923228 |

QC routes 70/532, 532/532, 531/532 clips respectively. Reference severe advisory 53 clips in 39 bags; not necessarily false positives because reference is not guaranteed clean. Severe conditions not deliberately injected in M10. Reference routed SNR 105.9576 dB is dominated by the finite numerical ceiling for exactly unchanged clips, not physical denoising gain. Report reference RMSE .015231 and routing count instead. 0 dB routed SNR 9.5720 and 10 dB 14.3982. Independent DSP/AST path exactly replayed M9, all seed probability errors 0, AUROC .910884/.859184/.909864. No new independent classification improvement. Maintain original recordings, advisory QC, separate paths. No real-time or physical verification; test locked.
