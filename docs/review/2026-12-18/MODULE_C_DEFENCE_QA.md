# MODULE C DEFENCE Q&A — EGE (SOFTWARE, DSP, PROTOCOL & EVALUATION)

1. **Q: What did you fix on December 15 in the offline S1/S2 and sweep analysis?**  
   **A:** Two bugs: (1) `analyze_dec09_comprehensive_dsp.py` read `s1s2_meta.get("match_fraction", 0.0)` instead of `"matched_fraction"` and passed an unfiltered reference, zeroing out S1/S2 matches; fixing both recovered `62.5%` (`10/16`) on Nov 25 (`93.8%` w/ `bp_20_250`), `75.0%` (`12/16`) on Dec 02 Stage D, and `56.2%–62.5%` on Dec 09 P01. (2) `_analyze_sweep_transfer` previously computed CSD/coherence on unaligned `[1s:]` windows (`coh ~ 0.001`); adding lag alignment over `[1.0s, 8.5s]` restored `0.383–0.409` (Dec 02) and `0.224–0.338` (Dec 09), verified by `test_s1_s2_and_sweep_analysis.py`.

2. **Q: Why did `CanonicalSessionEngine` reject `G3 1.2.0` initially, and how was it fixed?**  
   **A:** `SUPPORTED_FIRMWARE_VERSIONS` in `software/pcg_app/canonical/session.py` only listed `((1, 0, 0), (1, 1, 0))`. Adding `(1, 2, 0)` enabled `G3 1.2.0` `HELLO` and `>30 min` capture compatibility, covered by `test_g3_firmware_compat.py`.

3. **Q: How does the DSP pipeline handle the `0.5–0.6 s` I²S startup transient without hiding raw evidence?**  
   **A:** Raw `24-bit` WAVs are never trimmed or altered (`SHA-256` preserved). Alignment and steady-state metrics apply a documented `0.6 s` / `1.0 s` analysis mask, while dual-window reporting explicitly outputs **both** `full_record` and `steady_state` metrics.

4. **Q: Explain the `test_missing_bundle_and_feature_flag_off_preserve_core_app` failure and fix.**  
   **A:** In `.venv` (which intentionally excludes `torch` to keep the desktop app lightweight), `ResearchModelRegistry` returns `ModelStatus.DEPENDENCY_MISSING` when `torch` is absent, whereas the test hardcoded `ModelStatus.MISSING_ARTIFACT`. Updating the test to check `DEPENDENCY_MISSING` when `torch`/`transformers` are absent and `MISSING_ARTIFACT` when present verifies graceful fallback in both environments.

5. **Q: Why did `HeartQC` and `AST LoRA Seed 51` fail on noisy December 9 captures, and what is `HeartClean`'s role?**  
   **A:** `HeartClean` increased 4-second `|NCC|` on 7 of 9 evaluated windows (decreasing on `Dec09_ContactLoss_5_9s`: `0.0784→0.0753` and `Clinical_Ref_40058_AV`: `0.1777→0.1458`; Q01 OFF/ON rows contain no PCG). However, `HeartQC` (trained on synthetic clean-PCG perturbations) mislabeled unclipped INMP441 audio as `clipping`, and local `AST Seed 51` failed strict parity (`0.6274` vs `0.4341` on synthetic fixture; `test_strict_offline_no_network_parity_and_lazy_unload` failed on Windows non-ASCII path `fopen`), so AST scores on physical recordings are not interpretable as model output. Per `MODEL_CONTRACT.json`, AI models are strictly advisory/research-only.

6. **Q: Why did the December 9 Contact Loss countdown appear almost simultaneously to operators?**  
   **A:** Launching `run_contact_loss_guided.py` via `Start-Process powershell` incurred `~2–3 s` Python/SciPy startup overhead, and `_run_countdown()` printed only 4 discrete lines (`0, 3, 5, 10 s`) in a daemon thread without a live ticking timer, shifting operator response to `~4–6 s` (`INCONCLUSIVE` detector alignment).
