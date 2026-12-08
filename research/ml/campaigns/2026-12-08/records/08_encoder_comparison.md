# M5 — completed frozen encoder comparison

2026-12-08; operator Colab L4. Original audit, signature, and repair record retrieved from private Drive, JSON parsed and byte counts matched. Test remains locked.

| Metric (three seeds, validation mean) | Wav2Vec2 | AST |
|---|---:|---:|
| AUROC | 0.8154195011 | 0.8665532880 |
| Average precision | 0.7040484828 | 0.7865745988 |
| Balanced accuracy at 0.5 | 0.6952380952 | 0.7333333333 |
| F1 at 0.5 | 0.5454545455 | 0.6272809395 |
| AUROC SD across seeds | 0.0034070248 | 0.0017119806 |

Paired AST minus Wav2Vec2 AUROC differences [0.05340136,0.05034014,0.04965986]; mean +0.05113379. Group bootstrap 95% CI [-0.02928670,0.13743323], includes zero. Not a confirmed superiority claim. AST 86,187,264 and Wav2Vec2 94,371,712 base parameters; classifier 100,097 trainable in each arm. First AST attempt failed on input_features; repaired input_values and resumed existing verified Wav2Vec2 caches. AST repair session 65.596 s, not total M5 time. Different pretraining, preprocessing and pooling; overlap with public data not audited. Preserve all seeds. Next: M6 controlled paired AST LoRA pilot, not independent confirmation.
