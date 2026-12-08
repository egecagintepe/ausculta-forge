# Operator-provided Colab output (aggregate only)

1. **AuscultaForge_AI_07_LoRA_Stability.py**(text/x-python) - 15799 bytes, last modified: 08.12.2026 - 100% done

```
Saving AuscultaForge_AI_07_LoRA_Stability.py to AuscultaForge_AI_07_LoRA_Stability.py
M4 patient bags: {'train': 607, 'val': 133} base revision: 0b5b8e868dd84f03fd87d01f9c4ff0f080fecfe8 GPU: NVIDIA L4
Warning: You are sending unauthenticated requests to the HF Hub. Please set a HF_TOKEN to enable higher rate limits and faster downloads.

Loading weights:   0%|          | 0/211 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 211/211 [00:00<00:00, 17326.41it/s]
[transformers] Wav2Vec2Model LOAD REPORT from: facebook/wav2vec2-base
Key                          | Status     |  | 
-----------------------------+------------+--+-
project_hid.weight           | UNEXPECTED |  | 
quantizer.weight_proj.bias   | UNEXPECTED |  | 
project_q.weight             | UNEXPECTED |  | 
quantizer.weight_proj.weight | UNEXPECTED |  | 
quantizer.codevectors        | UNEXPECTED |  | 
project_hid.bias             | UNEXPECTED |  | 
project_q.bias               | UNEXPECTED |  | 

Notes:
- UNEXPECTED:	can be ignored when loading from different task/architecture; not ok if you expect identical arch.
seed 51 frozen trainable 100097 targets 0
51 frozen epoch 1: loss 1.0398, AUROC 0.7291, AP 0.5716, positive@0.5 11/133
51 frozen epoch 2: loss 1.2658, AUROC 0.7692, AP 0.6278, positive@0.5 7/133
51 frozen epoch 3: loss 1.1701, AUROC 0.7787, AP 0.6442, positive@0.5 7/133
51 frozen epoch 4: loss 1.3826, AUROC 0.7821, AP 0.6692, positive@0.5 22/133
51 frozen epoch 5: loss 1.3276, AUROC 0.7818, AP 0.6695, positive@0.5 22/133
51 frozen epoch 6: loss 1.4064, AUROC 0.7888, AP 0.6759, positive@0.5 18/133
51 frozen epoch 7: loss 1.2784, AUROC 0.7939, AP 0.6847, positive@0.5 25/133
51 frozen epoch 8: loss 1.2740, AUROC 0.8133, AP 0.6932, positive@0.5 15/133
51 frozen epoch 9: loss 1.3161, AUROC 0.8165, AP 0.7025, positive@0.5 13/133
51 frozen epoch 10: loss 1.2849, AUROC 0.8168, AP 0.7026, positive@0.5 15/133
51 frozen epoch 11: loss 1.1218, AUROC 0.8158, AP 0.7023, positive@0.5 15/133
51 frozen epoch 12: loss 1.1840, AUROC 0.8128, AP 0.6999, positive@0.5 22/133

Loading weights:   0%|          | 0/211 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 211/211 [00:00<00:00, 12496.97it/s]
[transformers] Wav2Vec2Model LOAD REPORT from: facebook/wav2vec2-base
Key                          | Status     |  | 
-----------------------------+------------+--+-
project_hid.weight           | UNEXPECTED |  | 
quantizer.weight_proj.bias   | UNEXPECTED |  | 
project_q.weight             | UNEXPECTED |  | 
quantizer.weight_proj.weight | UNEXPECTED |  | 
quantizer.codevectors        | UNEXPECTED |  | 
project_hid.bias             | UNEXPECTED |  | 
project_q.bias               | UNEXPECTED |  | 

Notes:
- UNEXPECTED:	can be ignored when loading from different task/architecture; not ok if you expect identical arch.
seed 51 lora trainable 395009 targets 24
51 lora epoch 1: loss 1.0424, AUROC 0.7359, AP 0.5743, positive@0.5 11/133
51 lora epoch 2: loss 1.3154, AUROC 0.7315, AP 0.5725, positive@0.5 6/133
51 lora epoch 3: loss 1.1997, AUROC 0.7973, AP 0.6305, positive@0.5 6/133
51 lora epoch 4: loss 1.4020, AUROC 0.7776, AP 0.6678, positive@0.5 22/133
51 lora epoch 5: loss 1.3747, AUROC 0.8236, AP 0.7179, positive@0.5 18/133
51 lora epoch 6: loss 1.3826, AUROC 0.8332, AP 0.7318, positive@0.5 17/133
51 lora epoch 7: loss 1.3399, AUROC 0.8303, AP 0.7242, positive@0.5 19/133
51 lora epoch 8: loss 1.2460, AUROC 0.7968, AP 0.7346, positive@0.5 15/133
51 lora epoch 9: loss 1.2998, AUROC 0.8019, AP 0.7242, positive@0.5 15/133
51 lora epoch 10: loss 1.2295, AUROC 0.8107, AP 0.7288, positive@0.5 16/133
51 lora epoch 11: loss 1.1074, AUROC 0.8054, AP 0.7298, positive@0.5 16/133

Loading weights:   0%|          | 0/211 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 211/211 [00:00<00:00, 14397.71it/s]
[transformers] Wav2Vec2Model LOAD REPORT from: facebook/wav2vec2-base
Key                          | Status     |  | 
-----------------------------+------------+--+-
project_hid.weight           | UNEXPECTED |  | 
quantizer.weight_proj.bias   | UNEXPECTED |  | 
project_q.weight             | UNEXPECTED |  | 
quantizer.weight_proj.weight | UNEXPECTED |  | 
quantizer.codevectors        | UNEXPECTED |  | 
project_hid.bias             | UNEXPECTED |  | 
project_q.bias               | UNEXPECTED |  | 

Notes:
- UNEXPECTED:	can be ignored when loading from different task/architecture; not ok if you expect identical arch.
seed 73 frozen trainable 100097 targets 0
73 frozen epoch 1: loss 1.1300, AUROC 0.7102, AP 0.5459, positive@0.5 56/133
73 frozen epoch 2: loss 1.1242, AUROC 0.7451, AP 0.6143, positive@0.5 18/133
73 frozen epoch 3: loss 1.2788, AUROC 0.7679, AP 0.6457, positive@0.5 30/133
73 frozen epoch 4: loss 1.2952, AUROC 0.7835, AP 0.6670, positive@0.5 21/133
73 frozen epoch 5: loss 1.1979, AUROC 0.7859, AP 0.6787, positive@0.5 27/133
73 frozen epoch 6: loss 1.1565, AUROC 0.8019, AP 0.6897, positive@0.5 15/133
73 frozen epoch 7: loss 1.2801, AUROC 0.7998, AP 0.6899, positive@0.5 28/133
73 frozen epoch 8: loss 1.1437, AUROC 0.8153, AP 0.6992, positive@0.5 15/133
73 frozen epoch 9: loss 1.1520, AUROC 0.8173, AP 0.7001, positive@0.5 14/133
73 frozen epoch 10: loss 1.1916, AUROC 0.8167, AP 0.7006, positive@0.5 15/133
73 frozen epoch 11: loss 1.2732, AUROC 0.8165, AP 0.7031, positive@0.5 19/133
73 frozen epoch 12: loss 1.1204, AUROC 0.8170, AP 0.7030, positive@0.5 18/133

Loading weights:   0%|          | 0/211 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 211/211 [00:00<00:00, 11690.40it/s]
[transformers] Wav2Vec2Model LOAD REPORT from: facebook/wav2vec2-base
Key                          | Status     |  | 
-----------------------------+------------+--+-
project_hid.weight           | UNEXPECTED |  | 
quantizer.weight_proj.bias   | UNEXPECTED |  | 
project_q.weight             | UNEXPECTED |  | 
quantizer.weight_proj.weight | UNEXPECTED |  | 
quantizer.codevectors        | UNEXPECTED |  | 
project_hid.bias             | UNEXPECTED |  | 
project_q.bias               | UNEXPECTED |  | 

Notes:
- UNEXPECTED:	can be ignored when loading from different task/architecture; not ok if you expect identical arch.
seed 73 lora trainable 395009 targets 24
73 lora epoch 1: loss 1.1328, AUROC 0.7122, AP 0.5493, positive@0.5 55/133
73 lora epoch 2: loss 1.1824, AUROC 0.7505, AP 0.6143, positive@0.5 18/133
73 lora epoch 3: loss 1.3431, AUROC 0.7811, AP 0.6139, positive@0.5 18/133
73 lora epoch 4: loss 1.3474, AUROC 0.8010, AP 0.6827, positive@0.5 19/133
73 lora epoch 5: loss 1.1938, AUROC 0.8372, AP 0.6737, positive@0.5 17/133
73 lora epoch 6: loss 1.2384, AUROC 0.8626, AP 0.7308, positive@0.5 14/133
73 lora epoch 7: loss 1.3368, AUROC 0.8434, AP 0.7137, positive@0.5 26/133
73 lora epoch 8: loss 1.1091, AUROC 0.8233, AP 0.6988, positive@0.5 11/133
73 lora epoch 9: loss 1.1953, AUROC 0.8413, AP 0.7144, positive@0.5 14/133
73 lora epoch 10: loss 1.1607, AUROC 0.8485, AP 0.7314, positive@0.5 18/133
73 lora epoch 11: loss 1.2025, AUROC 0.8476, AP 0.7312, positive@0.5 21/133

Loading weights:   0%|          | 0/211 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 211/211 [00:00<00:00, 15230.49it/s]
[transformers] Wav2Vec2Model LOAD REPORT from: facebook/wav2vec2-base
Key                          | Status     |  | 
-----------------------------+------------+--+-
project_hid.weight           | UNEXPECTED |  | 
quantizer.weight_proj.bias   | UNEXPECTED |  | 
project_q.weight             | UNEXPECTED |  | 
quantizer.weight_proj.weight | UNEXPECTED |  | 
quantizer.codevectors        | UNEXPECTED |  | 
project_hid.bias             | UNEXPECTED |  | 
project_q.bias               | UNEXPECTED |  | 

Notes:
- UNEXPECTED:	can be ignored when loading from different task/architecture; not ok if you expect identical arch.
seed 97 frozen trainable 100097 targets 0
97 frozen epoch 1: loss 1.0408, AUROC 0.7384, AP 0.5948, positive@0.5 25/133
97 frozen epoch 2: loss 1.3857, AUROC 0.7597, AP 0.6208, positive@0.5 13/133
97 frozen epoch 3: loss 1.3071, AUROC 0.7724, AP 0.6508, positive@0.5 33/133
97 frozen epoch 4: loss 1.3235, AUROC 0.7816, AP 0.6744, positive@0.5 31/133
97 frozen epoch 5: loss 1.1610, AUROC 0.7971, AP 0.6848, positive@0.5 12/133
97 frozen epoch 6: loss 1.3357, AUROC 0.7991, AP 0.6854, positive@0.5 14/133
97 frozen epoch 7: loss 1.3089, AUROC 0.8056, AP 0.6941, positive@0.5 18/133
97 frozen epoch 8: loss 1.1478, AUROC 0.8078, AP 0.6957, positive@0.5 16/133
97 frozen epoch 9: loss 1.1411, AUROC 0.8111, AP 0.6992, positive@0.5 14/133
97 frozen epoch 10: loss 1.2113, AUROC 0.8121, AP 0.7009, positive@0.5 18/133
97 frozen epoch 11: loss 1.1604, AUROC 0.8145, AP 0.7018, positive@0.5 19/133
97 frozen epoch 12: loss 1.2201, AUROC 0.8197, AP 0.7092, positive@0.5 13/133

Loading weights:   0%|          | 0/211 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 211/211 [00:00<00:00, 12397.71it/s]
[transformers] Wav2Vec2Model LOAD REPORT from: facebook/wav2vec2-base
Key                          | Status     |  | 
-----------------------------+------------+--+-
project_hid.weight           | UNEXPECTED |  | 
quantizer.weight_proj.bias   | UNEXPECTED |  | 
project_q.weight             | UNEXPECTED |  | 
quantizer.weight_proj.weight | UNEXPECTED |  | 
quantizer.codevectors        | UNEXPECTED |  | 
project_hid.bias             | UNEXPECTED |  | 
project_q.bias               | UNEXPECTED |  | 

Notes:
- UNEXPECTED:	can be ignored when loading from different task/architecture; not ok if you expect identical arch.
seed 97 lora trainable 395009 targets 24
97 lora epoch 1: loss 1.0424, AUROC 0.7354, AP 0.5948, positive@0.5 22/133
97 lora epoch 2: loss 1.4119, AUROC 0.7675, AP 0.6362, positive@0.5 12/133
97 lora epoch 3: loss 1.3165, AUROC 0.7585, AP 0.6076, positive@0.5 21/133
97 lora epoch 4: loss 1.3940, AUROC 0.7760, AP 0.6721, positive@0.5 26/133
97 lora epoch 5: loss 1.1719, AUROC 0.8206, AP 0.7005, positive@0.5 10/133
97 lora epoch 6: loss 1.3519, AUROC 0.8391, AP 0.7258, positive@0.5 13/133
97 lora epoch 7: loss 1.3066, AUROC 0.8531, AP 0.7473, positive@0.5 14/133
97 lora epoch 8: loss 1.2010, AUROC 0.8619, AP 0.7517, positive@0.5 17/133
97 lora epoch 9: loss 1.1549, AUROC 0.8621, AP 0.7520, positive@0.5 14/133
97 lora epoch 10: loss 1.2271, AUROC 0.8583, AP 0.7574, positive@0.5 16/133
97 lora epoch 11: loss 1.1885, AUROC 0.8568, AP 0.7548, positive@0.5 16/133
97 lora epoch 12: loss 1.2081, AUROC 0.8577, AP 0.7592, positive@0.5 15/133

=== FINAL M4 STABILITY AUDIT ===
{
  "status": "M4_STABILITY_VALIDATION_COMPLETE",
  "research_only": true,
  "test_evaluated": false,
  "train_patients": 607,
  "validation_patients": 133,
  "validation_linked_groups": 123,
  "summary": {
    "frozen": {
      "auroc": {
        "mean": 0.8179705215419503,
        "sd_across_seeds": 0.0015431584567819632,
        "per_seed": [
          0.8168367346938775,
          0.8173469387755102,
          0.8197278911564627
        ]
      },
      "average_precision": {
        "mean": 0.7039611818388348,
        "sd_across_seeds": 0.004664732445069639,
        "per_seed": [
          0.7025757734194679,
          0.7001460915303812,
          0.7091616805666552
        ]
      },
      "balanced_accuracy_at_0_5": {
        "mean": 0.7047619047619048,
        "sd_across_seeds": 0.0047619047619048005,
        "per_seed": [
          0.7,
          0.7047619047619047,
          0.7095238095238096
        ]
      },
      "f1_at_0_5": {
        "mean": 0.5716446533236096,
        "sd_across_seeds": 0.013614445528408124,
        "per_seed": [
          0.5581395348837209,
          0.5714285714285714,
          0.5853658536585366
        ]
      }
    },
    "lora": {
      "auroc": {
        "mean": 0.8526077097505668,
        "sd_across_seeds": 0.01684131502781311,
        "per_seed": [
          0.8331632653061224,
          0.8625850340136054,
          0.8620748299319727
        ]
      },
      "average_precision": {
        "mean": 0.7382123269047872,
        "sd_across_seeds": 0.011968682954361922,
        "per_seed": [
          0.7318198724448324,
          0.7307971561992859,
          0.7520199520702436
        ]
      },
      "balanced_accuracy_at_0_5": {
        "mean": 0.7150793650793652,
        "sd_across_seeds": 0.028826572418514315,
        "per_seed": [
          0.7357142857142858,
          0.6821428571428572,
          0.7273809523809525
        ]
      },
      "f1_at_0_5": {
        "mean": 0.5883597883597883,
        "sd_across_seeds": 0.05592469952052406,
        "per_seed": [
          0.6222222222222222,
          0.5238095238095238,
          0.6190476190476191
        ]
      }
    }
  },
  "paired_auroc_delta_per_seed": [
    0.01632653061224487,
    0.04523809523809519,
    0.04234693877550999
  ],
  "paired_auroc_delta_mean": 0.034637188208616686,
  "paired_linked_group_bootstrap_95pct_ci": [
    0.006630291005291007,
    0.06911160213243553
  ],
  "bootstrap_valid_replicates": 1000,
  "gpu": "NVIDIA L4",
  "session_seconds": 910.0204692259999,
  "signature": {
    "config": {
      "seeds": [
        51,
        73,
        97
      ],
      "epochs": 12,
      "batch_patients": 4,
      "clips_per_patient": 4,
      "clip_seconds": 4,
      "fs": 16000,
      "rank": 8,
      "alpha": 16,
      "head_lr": 0.0003,
      "lora_lr": 5e-05,
      "max_session_seconds": 2400,
      "patience": 5,
      "min_delta": 0.0001,
      "warmup_fraction": 0.1,
      "minimum_lr_fraction": 0.1,
      "grad_clip": 1.0,
      "weight_decay": 0.001
    },
    "base": "facebook/wav2vec2-base",
    "base_revision": "0b5b8e868dd84f03fd87d01f9c4ff0f080fecfe8",
    "split_sha256": "ae205909261cc49a19f484d3a9617548629537d1765121a128e6358cf89ea475",
    "index_sha256": "5d892db427b7be721398ad37b0edc07a75c91d8adcbc820d4bc17cb131771ed5",
    "archive_sha256": "2a845d84fe29d3929140b38f3cd16c762a3bb113f30cb7cea52a3249a572c381",
    "transformers": "5.24.1",
    "torch": "2.14.1+cu130"
  },
  "training_source_sha256": "c3966a44491caf61ddcf1cc34c6fb53ca4d0cbb16eae9d808d9a2e5b1ec20216",
  "limitations": [
    "Validation-only comparison; selection bias remains",
    "Four deterministic 4s clips per patient; not complete recordings",
    "Speech pretrained; no physical or clinical validation",
    "Same validation used for epoch selection and analysis; test locked",
    "Development follow-up motivated by v2 seed instability; not confirmatory. Compare paired arms within v3; do not select only the best seed."
  ]
}
Saved: /content/drive/MyDrive/AuscultaForge_AI/runs/heartresearch_wav2vec2_lora_stability_v3

Exit code: 0
```
