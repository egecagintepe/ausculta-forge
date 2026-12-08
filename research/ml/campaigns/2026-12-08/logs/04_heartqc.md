# Operator-provided Colab output (aggregate only)

1. **AuscultaForge_AI_04_HeartQC.py**(text/x-python) - 10097 bytes, last modified: 08.12.2026 - 100% done

```
Saving AuscultaForge_AI_04_HeartQC.py to AuscultaForge_AI_04_HeartQC.py
GPU NVIDIA L4 training recordings 2096 validation examples 3744
epoch 1 loss 1.3964 macro F1 0.7857
epoch 2 loss 0.5045 macro F1 0.8866
epoch 3 loss 0.3181 macro F1 0.8543
epoch 4 loss 0.2663 macro F1 0.9156
epoch 5 loss 0.248 macro F1 0.93
epoch 6 loss 0.2026 macro F1 0.9301
epoch 7 loss 0.1946 macro F1 0.9352
epoch 8 loss 0.1645 macro F1 0.9382

```

```
/usr/local/lib/python3.13/dist-packages/torch/jit/_trace.py:1006: FutureWarning: `torch.jit.trace` is deprecated. Please switch to `torch.compile` or `torch.export`.
  warnings.warn(
/usr/local/lib/python3.13/dist-packages/torch/jit/_trace.py:1145: FutureWarning: `torch.jit.trace_method` is deprecated. Please switch to `torch.compile` or `torch.export`.
  warnings.warn(

```

```
=== FINAL M3 PILOT AUDIT ===
{
  "status": "M3_SIMULATED_QC_PILOT_COMPLETE",
  "research_only": true,
  "model": "QCNet-v1",
  "classes": [
    "unmodified",
    "white",
    "colored",
    "hum",
    "motion",
    "mixed",
    "contact_loss",
    "clipping"
  ],
  "parameters": 108680,
  "train_records": 2096,
  "validation_records": 468,
  "validation_examples": 3744,
  "linked_validation_groups": 130,
  "test_evaluated": false,
  "best_epoch": 8,
  "completed_epochs": 8,
  "stop_reason": "epoch_limit",
  "validation": {
    "macro_f1": 0.9381993239227643,
    "accuracy": 0.9385683760683761,
    "per_class": {
      "unmodified": {
        "precision": 0.8962962962962963,
        "recall": 0.7756410256410257,
        "f1-score": 0.8316151202749141,
        "support": 468.0
      },
      "white": {
        "precision": 0.8391224862888482,
        "recall": 0.9807692307692307,
        "f1-score": 0.9044334975369458,
        "support": 468.0
      },
      "colored": {
        "precision": 0.9691629955947136,
        "recall": 0.9401709401709402,
        "f1-score": 0.9544468546637744,
        "support": 468.0
      },
      "hum": {
        "precision": 0.9912472647702407,
        "recall": 0.967948717948718,
        "f1-score": 0.9794594594594594,
        "support": 468.0
      },
      "motion": {
        "precision": 0.9846153846153847,
        "recall": 0.9572649572649573,
        "f1-score": 0.9707475622968581,
        "support": 468.0
      },
      "mixed": {
        "precision": 0.9819004524886877,
        "recall": 0.9273504273504274,
        "f1-score": 0.9538461538461539,
        "support": 468.0
      },
      "contact_loss": {
        "precision": 0.896551724137931,
        "recall": 1.0,
        "f1-score": 0.9454545454545454,
        "support": 468.0
      },
      "clipping": {
        "precision": 0.9718614718614719,
        "recall": 0.9594017094017094,
        "f1-score": 0.9655913978494624,
        "support": 468.0
      }
    },
    "confusion_matrix": [
      [
        363,
        40,
        7,
        1,
        4,
        1,
        50,
        2
      ],
      [
        8,
        459,
        0,
        0,
        0,
        0,
        0,
        1
      ],
      [
        8,
        16,
        440,
        0,
        1,
        0,
        0,
        3
      ],
      [
        5,
        2,
        1,
        453,
        0,
        6,
        0,
        1
      ],
      [
        4,
        8,
        1,
        0,
        448,
        1,
        1,
        5
      ],
      [
        13,
        12,
        3,
        3,
        2,
        434,
        0,
        1
      ],
      [
        0,
        0,
        0,
        0,
        0,
        0,
        468,
        0
      ],
      [
        4,
        10,
        2,
        0,
        0,
        0,
        3,
        449
      ]
    ]
  },
  "gpu": "NVIDIA L4",
  "session_seconds": 45.21447563000004,
  "cpu_export_sha256": "1123e8c2a29e0ff2e6a11654c15923b99482927a9e84f7f5b0a51752e822a795",
  "split_sha256": "ae205909261cc49a19f484d3a9617548629537d1765121a128e6358cf89ea475",
  "index_sha256": "5d892db427b7be721398ad37b0edc07a75c91d8adcbc820d4bc17cb131771ed5",
  "limitations": [
    "Synthetic single-label corruption classification only; real recordings may have multiple simultaneous artefacts.",
    "Unmodified CirCor is not guaranteed clean; no clinical or physical validation.",
    "Contact loss/clipping simulated; model flags whole 4-second clips, not exact onset.",
    "Validation only; test remains locked.",
    "Not suitable for automatic rejection or waveform reconstruction."
  ]
}
Saved: /content/drive/MyDrive/AuscultaForge_AI/runs/heartqc_sim_pilot_v1

```
