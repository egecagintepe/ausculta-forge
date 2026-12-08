# M6 — AST LoRA completed, 2026-12-08

Operator Colab NVIDIA L4, exit 0, session 1427.6113 s. Original Drive audit and signature were retrieved and parsed; their byte counts match the listed metadata. Aggregate operator console log retained. No test scoring.

| Metric | AST frozen | AST LoRA |
|---|---:|---:|
| Mean AUROC | 0.86031746 | 0.88231293 |
| Mean AP | 0.77955561 | 0.82060802 |
| Mean F1 at 0.5 | 0.62923048 | 0.70598736 |
| Mean balanced accuracy at 0.5 | 0.73333333 | 0.78373016 |
| Across-seed AUROC SD | 0.00241313 | 0.00580229 |

All three seed AUROC deltas positive: +0.01768707, +0.02414966, +0.02414966. Mean +0.02199546; linked-group bootstrap 95% CI [-0.00611535,0.05200471], not independent evidence of superiority. 607 train, 133 validation patients, 123 linked validation groups. LoRA 395009 trainable parameters, 24 q/v projections, rank 8 alpha 16. One validation bag checked at zero-adapter initialization: maximum absolute error 0.0 for each seed; not all-bag parity. Eight epochs per arm/seed. Preserve all runs and original evidence. M6 is strongest seed-mean AUROC observed in this development campaign, not a matched cross-experiment superiority test. The 0.90 target was not reached. Do not tune repeatedly to cross an arbitrary AUROC threshold. Next M7: fixed fusion of already saved M4 v3 and M6 LoRA predictions, no retraining.
