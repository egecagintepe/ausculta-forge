# M9 murmur classifier preservation probe — 2026-12-08

Exit 0; 210.2824 s; 133 validation patients, 123 linked groups. All three M6 original predictions replayed exactly (maximum probability error 0). Aggregate audit extracted from operator log; original Drive JSON not independently retrieved in this commit.

| Condition | Ensemble AUROC |
|---|---:|
| Original 4 kHz | 0.8833333 |
| 2 kHz reference | 0.8948980 |
| 2 kHz reference + DSP | 0.9108844 |
| 2 kHz reference + HeartClean | 0.8792517 |
| 0 dB noisy / DSP / HeartClean | 0.8414966 / 0.8591837 / 0.8690476 |
| 10 dB noisy / DSP / HeartClean | 0.9078231 / 0.9098639 / 0.8897959 |

Primary 0 dB learned minus DSP +0.00986395, group bootstrap CI [-0.04676626,0.06808221]. At 10 dB difference -0.02006803, CI [-0.08348302,0.03624184]. Fixed threshold 0.5: 10 dB DSP TN/FP/FN/TP 95/10/3/25 vs learned 104/1/12/16; 9 positives flipped to negative and none vice versa. All contrasts inconclusive for AUROC superiority. Higher waveform SNR need not improve murmur-label discrimination. Do not infer actual clinical murmur erasure. M9 motivates separate research classification and waveform-display paths; no automatic rejection, no test unlock.
