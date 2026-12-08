# Research diary — M11B Windows desktop integration, 8 December 2026

Follows the AI campaign diary in PR #43 (`research/ml/campaigns/2026-12-08/RESEARCH_DIARY.md`). That archive was not modified. Development-only; no training, no test-set access, no firmware change.

## Setup
Isolated git worktree `ausculta-forge-ai-integration` on `feature/ai-research-bundle-v1-integration` from `d8ce7c5`, because the main checkout holds uncommitted Wednesday-lab work from another agent. Separate Python 3.11.9 venv. Windows CPU wheel `torch 2.14.1+cpu` and `transformers 5.24.1` installed without issue (Colab used `+cu130`).

## Import
Operator ZIP present at `C:\Dev\AuscultaForge_Artifacts\`. Size and SHA-256 matched the handoff before extraction. Extracted outside the repo; all 12 files matched the manifest; manifest SHA matched.

## Preprocessing
Re-implemented from the archived M10 / M11B scripts line by line: `normalize` (mean/std, ε 1e-6, float32), M8 spectral subtraction (nfft 256, 75 % overlap, quantile 0.2, strength 2.0, floor 0.1), `resample_poly(·, 8, 1)` then normalise, local `ASTFeatureExtractor`, mean pooler across 4 clips, exact head architecture loaded `strict=True`. HeartSeg input = `normalize(resample_poly(routed, 1, 2))`, as in the M11B fixture check.

## Parity
Synthetic AST score 0.43409139 vs archived 0.43408763 → |Δ| 3.755e-06 ≤ 1e-5. QC logits max |Δ| 1.43e-06. No tolerance was changed.

## Issues met
- ESM test used `__dirname` → replaced with `fileURLToPath`.
- First headless screenshot was blank (captured before mount); script now waits for verified bundle state.
- Status endpoint re-hashed 345 MB on every poll → status uses a (size, mtime) cache; model loading still re-hashes fully.
- 10 backend tests fail only in the fresh worktree (hardcoded main-checkout path in rollback manifest; missing gitignored CirCor WAV). Not changed; recorded.

## Measurements
2-thread AST forward ≈ 10.9 s p50 per 4-clip bag (Colab Xeon M11: 6.1 s). 4 threads 7.4 s. Branch A ≈ 38 ms per 16 s bag at 2 threads. Virtual acquisition with a concurrent AST job: 0 dropped display frames. RSS stayed ~900 MiB after AST unload — memory not returned to the OS.

## Interpretation
The bundle reproduces numerically on Windows CPU. That is an engineering result, not a performance claim. Seed 51 is a single model; prior ensemble AUROC does not transfer to it. Everything here is synthetic or virtual.

## Next (separate from integration)
License review before any redistribution. Investigate memory return after unload (subprocess isolation for AST is the clean option). Same-split Springer LR-HSMM and lightweight murmur comparator, pre-registered endpoints and group bootstrap before unlocking test. Physical phantom repeats with the real sensor as a separate gate.
