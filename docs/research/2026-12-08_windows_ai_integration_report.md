# M11B Offline Research AI — Windows Integration Report (2026-12-08)

Branch: `feature/ai-research-bundle-v1-integration` (based on `d8ce7c5`, PR #42 head). Handoff: PR #43 `research/ml/campaigns/2026-12-08/protocols/16_ANTIGRAVITY_AI_INTEGRATION_HANDOFF.md` @ `0936c3c`.

> **Scope:** optional, non-clinical, development-only research feature. Feature flag **OFF by default**. No retraining, no test-set access, no firmware change, no merge/push.

## 1. Verdict

| Gate | Result |
|---|---|
| Bundle import offline with hash verification | **PASS** |
| Synthetic fixture parity (AST ≤ 1e-5) | **PASS** (Δ = 3.755e-06) |
| AI/regression unit tests | **PASS** (11/11 new; 68 passed / 2 skipped on targeted re-run) |
| Full backend suite in worktree | **PARTIAL** — 648 passed, 13 skipped, 10 failed (environmental, see §6) |
| Frontend lint / test / build | **PASS** |
| No private weights/data tracked | **PASS** |
| Windows timing + cleanup measured | **PASS**, with one finding (RSS not returned to OS after AST unload) |
| Virtual sustained acquisition under AST load | **PASS** (0 dropped display frames) — virtual only |
| Physical / independent test / clinical validation | **NOT VERIFIED** (out of scope; separate gates) |
| License redistribution review | **NOT DONE** — bundle stays private |

**Decision:** **GO** for the optional research feature on this feature branch (disabled by default, cannot affect the lab path unless an operator explicitly enables it). **NO-GO** for merging into the 9 December lab release before human review; overall handoff acceptance is **PARTIAL** because of the open items in §7.

## 2. Architecture & dataflow

```mermaid
flowchart TD
  ZIP["Private ZIP (outside repo)"] --> IMP["bundle_importer: size+SHA-256, path/symlink guard, 12-file set, manifest+contract"]
  IMP --> BDL["C:/Dev/AuscultaForge_Artifacts/bundles/<version>"]
  UI["ResearchLabView → ResearchDualBranchPanel"] -->|"REST /api/research/ai/*"| API["FastAPI (app.py)"]
  API --> RUN["ResearchAIJobRunner: flag OFF default, 1 worker, bounded queue, cancel, temp WAVs"]
  RUN --> RT["ResearchAIBundleRuntime (offline, lazy)"]
  BDL --> RT
  WAV["Original WAV / session raw.wav (read-only)"] --> RT
  RT --> A1["Branch A: 4 s windows @2 kHz → HeartQC"]
  A1 -->|"class 1–5"| A2["HeartClean"]
  A1 -->|"class 0 / 6–7"| A3["Bypass (no rejection)"]
  A2 --> A4["HeartSeg @1 kHz → 100 Hz S1/sys/S2/dia"]
  A3 --> A4
  RT --> B1["Branch B (optional): raw 2 kHz clips → M8 spectral subtraction → ×8 → 16 kHz → DC/std → AST extractor [1,4,1024,128]"]
  B1 --> B2["AST seed 51 encoder (merged) → mean pooler → head → sigmoid"]
```

Key properties:
- Original WAVs are never modified; normalisation only on model-input copies; processed waveform is rescaled to the raw window scale for display and served as a separate temporary WAV.
- Branch B never consumes HeartClean output or QC routing (as M10).
- Short (< 4 s), silent and non-finite inputs are rejected explicitly; no zero-padding, no fabricated scores.
- AST clip selection: ≥ 4 recordings → M6 offset formula (`recipe_matches_m6_validation=true`); otherwise a documented desktop recipe tagged `false` with the notice that M6 metrics do not validate it.
- `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `local_files_only=True`, `trust_remote_code=False`.
- AST is lazy-loaded only for AST jobs and unloadable via `POST /api/research/ai/unload`.

Files: `software/pcg_app/ml/{bundle_importer,research_pipeline,job_runner}.py`, edits in `registry.py`, `service.py`, `__init__.py`, `app.py`; frontend `ResearchDualBranchPanel.tsx`, `researchAiLabels.ts`, `ResearchLabView.tsx`, `types.ts`, `bridgeClient.ts`.

## 3. Provenance

| Item | Value |
|---|---|
| ZIP bytes / SHA-256 | 347,844,309 / `e05e43c68c3d80730ada0af85b87c3c427acc6a282d7ab678f803f43cf13a1f5` (verified locally) |
| MANIFEST.json SHA-256 | `14d69d4b4400fd786d4f5392a574f18728f46823b156db1b622416133b096bfd` (verified) |
| ast_encoder/model.safetensors | `acca27a0c07f4a3e4cc769085d13812aae5acc109597e6bed6d5cced3db68398` |
| ast_head.safetensors | `028e4a9a31c31e9d7ed73922e36d65d7980ce17b850ae2d5596307544623e085` |
| heartqc_cpu.pt (M3) | `1123e8c2a29e0ff2e6a11654c15923b99482927a9e84f7f5b0a51752e822a795` |
| heartclean_cpu.pt (M2) | `cf1320e3596b8994abaaf9890be56c0642bc9d510b88f1633afc23e30d5d0fb4` |
| heartseg_tcn_cpu.pt (M1) | `aac59025048e729ae42ede5b3e8fac77fe27f2be9948ec9c365ca6bd50e48115` |
| AST base / revision | `MIT/ast-finetuned-audioset-10-10-0.4593` @ `f826b80d28226b62986cc218e5cec390b1096902`, seed 51 single model |

All 12 files verified by size and SHA-256 against the manifest. Weights live only under `C:\Dev\AuscultaForge_Artifacts\bundles\`; `.gitignore` additionally blocks `*.safetensors` and `research/ml/bundles/`.

**License:** redistribution review (AST base model licence, CirCor ODC-By attribution, derived weights) has **not** been performed. Keep the bundle private.

## 4. Environment (actually installed)

Windows 10.0.26300, Intel family 6 model 151, 20 logical CPUs, Python 3.11.9 (isolated worktree `.venv`).
`torch 2.14.1+cpu`, `transformers 5.24.1`, `safetensors 0.8.0`, `numpy 2.4.6`, `scipy 1.17.1`, `soundfile 0.14.0`, `psutil 7.2.2`. Full pin list: `software/requirements-research-ai-windows-cpu.txt`. The Colab export used `torch 2.14.1+cu130`; the Windows CPU wheel differs.

## 5. Numerical parity (synthetic fixture, 2 threads)

| Quantity | Expected (M11B) | Observed (Windows CPU) | Abs diff |
|---|---|---|---|
| AST score | 0.4340876340866089 | 0.43409138917922974 | **3.755e-06** (tol 1e-5) |
| HeartQC logits (8) | archived | max diff | 1.431e-06 |
| HeartClean shape | [1,1,8000] | [1,1,8000] | — |
| HeartSeg shape | [1,4,400] | [1,4,400] | — |
| All finite | — | true | — |

This is numerical parity on a synthetic fixture only; it says nothing about model quality.

## 6. Tests

| Suite | Command | Result |
|---|---|---|
| New AI integration | `pytest software/tests/test_research_ai_integration.py -v` | 11/11 PASS — tampered zip size/hash, traversal, symlink, unexpected file, tampered manifest, tampered extracted file, short/silent/NaN, Unicode path, missing bundle + core endpoints, flag-off 403, offline parity with `socket.create_connection` blocked, DSP determinism, API jobs, short-WAV failure, cancel, audio RIFF, lifespan temp cleanup, bounded queue 429 |
| Targeted regression (after final edit) | `pytest test_research_ai_integration.py test_ml_research_service.py test_morning_release.py test_app.py` | 68 passed, 2 skipped (CirCor data absent) |
| Full backend (clean worktree) | `pytest software/tests -q` | 648 passed, 13 skipped, **10 failed** (before ref WAV copy) |
| W11 + First-contact verification (with ref WAV `40058_AV.wav`) | `pytest test_w11_lab_suite.py test_w11_live_orchestration.py test_first_contact.py -v` | **61 passed, 1 failed** (all 9 W11 tests PASS; only `test_portable_validate_release_on_g1_rollback_backup` fails due to hardcoded `ausculta-forge/` path in manifest) |
| Frontend | `npm run lint && npm test && npm run build` | PASS (incl. `research_ai_ui_contract.test.ts`) |

The 10 full-suite failures were verified to be strictly environmental in the worktree checkout and touch no file changed here:
- `test_w11_lab_suite.py` (2) and `test_w11_live_orchestration.py` (7) — all **9/9 PASSED** once the gitignored reference WAV (`data/raw/week6_real_pcg_20261026/circor/40058_AV.wav`) was placed in the worktree's gitignored `data/raw/` directory (`61 passed, 1 failed` across those 3 files).
- `test_first_contact.py::test_portable_validate_release_on_g1_rollback_backup` — `firmware/g1_rollback_backup/firmware_build_manifest.json` hardcodes `C:\Dev\Antigravity\bitirme\ausculta-forge\firmware\g1_rollback_backup`; it passes in the primary checkout and fails only when `workflow.ROOT` points to a separate worktree directory.

The full suite ran before one late change (bundle verification cache, §8); the targeted suites above were re-run afterwards.

## 7. Windows performance (`scripts/benchmark_research_ai_windows.py`)

Raw data: [2026-12-08_windows_ai_benchmark_results.json](2026-12-08_windows_ai_benchmark_results.json). Small models n=15, Branch A n=10, AST n=5 (small n; treat p95 as indicative).

Cold load: small models 658 ms; AST encoder+head 6,041 ms.

| p50 / p95 ms | 1 thread | 2 threads | 4 threads |
|---|---|---|---|
| HeartQC (4 s) | 3.9 / 5.8 | 1.3 / 1.6 | 1.6 / 1.9 |
| HeartClean (4 s) | 43.6 / 60.5 | 14.3 / 16.5 | 19.7 / 23.1 |
| HeartSeg (4 s) | 8.7 / 14.7 | 3.5 / 6.0 | 4.8 / 6.3 |
| M8 DSP (4 s) | 3.0 / 5.0 | 1.8 / 2.6 | 2.5 / 3.2 |
| Branch A, 4-clip bag | 70.9 / 185.7 | 37.8 / 51.9 | 33.0 / 36.3 |
| AST DSP+extractor | 376 / 1,695 | 136 / 236 | 215 / 240 |
| AST forward, 4 clips | 50,914 / 175,473 | 10,943 / 11,888 | 7,395 / 8,404 |
| Full dual branch | 38,649 / 77,523 | 10,651 / 11,312 | 7,958 / 8,198 |

The 1-thread AST numbers have extreme variance (33–175 s); likely system contention during that phase. They are reported as measured, not cleaned. Default is 2 threads.

Memory (process RSS, MiB): baseline 273.9 → small models 284.6 → AST loaded+forward 854.8 → **after AST unload 900.8**. Unloading drops Python references but the allocator did not return memory to Windows in this measurement. "Frees ~345 MB" is therefore **not** demonstrated at the OS level.

Sustained virtual acquisition (`synthetic_dev` source + WebSocket client, background synthetic job with AST at 2 threads, 12.8 s): 181 display frames produced, **0 dropped**; `/api/status` p50 5.6 ms, p95 11.5 ms, max 309.7 ms (n=212). Virtual fixture only — no USB/physical claim.

## 8. UI evidence

Screenshots from the running app (headless Chrome against the worktree backend + Vite):

- `screenshots/01_research_ai_flag_off_default.png` — flag OFF, bundle "SHA-256 VERIFIED OFFLINE", 4 models AVAILABLE, run disabled.
- `screenshots/02_research_ai_dual_branch_results.png` — synthetic job COMPLETED, synthetic badge, raw vs processed tracks with S1/S2 bands, separate audio players.
- `screenshots/03_research_ai_ast_and_qc_table.png` — per-window QC advisory (all `unmodified` → bypass), AST score 0.434091 with non-clinical / single-seed / "not 91%" labels and recipe disclosure.

Fix found during UI verification: the status endpoint re-hashed the 345 MB encoder on every poll, which made the panel slow to show "verified". `verify_installed_bundle` now caches by (size, mtime) for status queries; runtime model loading still forces a full re-hash (`force_rehash=True`).

Not visually verified: the HTML audio players display `0:00 / 0:00` in the headless screenshot; the WAV endpoints are verified to return RIFF data by test, but in-browser playback was not exercised.

## 9. Technical debt, limitations & open items

### Recorded Technical Debt
- **TD-AI-001 (AST Unload OS Memory Retention):** `ResearchAIBundleRuntime.unload_ast()` drops Python/PyTorch references and runs `gc.collect()`, preventing memory growth on reload, but Windows/PyTorch CPU allocator keeps the ~600 MiB working set pages (`854.8 → 900.8 MiB` RSS) instead of returning them to the OS. **Planned future resolution (deferred; no large architectural change now):** isolate AST inference in a dedicated spawnable/terminable worker subprocess so OS RSS is deterministically reclaimed on unload.

### Limitations / Open Items

1. TD-AI-001: RSS not reclaimed by OS after AST unload (see above & §7).
2. 1-thread timing variance; AST n=5.
3. Worktree environment verification complete: 9/9 W11 failures resolved with gitignored `40058_AV.wav`; 1 remaining failure is hardcoded main-checkout path in `firmware/g1_rollback_backup/firmware_build_manifest.json`.
4. License review pending; bundle must remain private.
5. Single seed 51 ≠ M10 three-seed ensemble; no AUROC claim for this package.
6. No physical sensor, phantom, independent test or clinical validation. Domain transfer to the ESP32-S3/INMP441 path is uncharacterised.
7. QC labels are trained on simulated single-label corruptions; advisory only.
8. HeartSeg decoding is raw argmax per frame (no duration constraint); rapid state flicker noted in M1 remains possible.
9. Packaged desktop build (PyInstaller/Tauri) does not yet bundle torch/transformers; feature only runs from a Python env with `requirements-research-ai-windows-cpu.txt`.

## 10. Reproduce

```powershell
cd c:\Dev\Antigravity\bitirme\ausculta-forge-ai-integration
.\.venv\Scripts\python.exe -m pip install -r software\requirements-research-ai-windows-cpu.txt
.\.venv\Scripts\python.exe -c "from pcg_app.ml.bundle_importer import import_verified_bundle; print(import_verified_bundle(r'C:\Dev\AuscultaForge_Artifacts\auscultaforge_research_models_v1.zip').bundle_dir)"
.\.venv\Scripts\python.exe -m pytest software\tests\test_research_ai_integration.py -v
.\.venv\Scripts\python.exe scripts\benchmark_research_ai_windows.py
```

Enable at runtime from the UI, or set `AUSCULTAFORGE_ENABLE_RESEARCH_AI=1`.
