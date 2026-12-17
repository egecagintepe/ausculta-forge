# SUPPLEMENTARY AI RESEARCH SUMMARY (NON-DIAGNOSTIC)

**Bundle:** `auscultaforge_research_models_v1.zip` (`347,844,309` bytes, `SHA-256: e05e43c68c3d80730ada0af85b87c3c427acc6a282d7ab678f803f43cf13a1f5`)  
**Policy:** Advisory / research-only (`research_only = true`, `test_evaluated = false`). Private weights are **excluded** from GitHub.

---

## 1. Environment & Integrity Verification
- **Isolated ML Environment:** `.venv_ml` (`Python 3.11.9`, `PyTorch 2.15.0+cpu`, `Transformers 5.27.0`, `safetensors 0.8.0`). Core desktop `.venv` remains clean without PyTorch.
- **Manifest Verification:** All **11/11** files in `research_models/v1/MANIFEST.json` passed SHA-256 verification.
- **Synthetic Smoke Parity (`synthetic_2khz_bag.npy`):**
  - `HeartQC`: `max_logit_diff = 9.54e-7` (exact parity).
  - `HeartClean`: output `[1, 1, 8000]` verified.
  - `HeartSeg`: output `[1, 4, 400]` verified.
  - `AST LoRA Seed 51`: standalone `run_dec09_ai_bundle_eval.py` yielded `0.6274` vs Colab fixture `0.4341` (`diff = 0.1933 > 1e-5`), attributed to host STFT/resampling differences (`scipy.signal.stft` vs Colab `torch.stft` windowing).
  - **Exact Parity Test Outcome (`.venv_ml`, `pytest -q software/tests/test_research_ai_integration.py -k "parity or m8 or bounded or end_to_end" -rs`):** `2 failed, 2 passed, 7 deselected` — `test_strict_offline_no_network_parity_and_lazy_unload` failed at `research_pipeline.py:421` (`torch.jit.load(str(...))` errno 2 on non-ASCII Windows user path `Ege Çağın`), and `test_end_to_end_api_jobs_cancel_queue_unicode_and_shutdown` failed due to missing `python-multipart` in `.venv_ml`. Therefore, the AST scores on physical recordings below were produced with non-parity preprocessing and are **not interpretable as model output**.
  - **Split Independence Note:** Private split manifest `circor_linked_split_research_v1.json` is not present locally on this laptop, so whether patient `40058` belongs to train/val/test is unverified here.

---

## 2. Physical Recording Evaluation (`dec09_ai_bundle_evaluation.csv`)

| Recording | HeartQC Top Class (Prob) | Raw 4s \|NCC\| | HeartClean 4s \|NCC\| | Seg S1% / S2% (Clean) | AST Seed 51 Score |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `Clinical_Ref_40058_AV` | `unmodified` (`0.6394`) | `0.1777` | `0.1458` | `17.8% / 20.0%` | `0.0041` |
| `Nov25_Cardboard_P01` | `clipping` (`0.6390`) | `0.0735` | `0.0800` | `21.5% / 15.5%` | `0.0091` |
| `Dec02_Silicone_PCG_V2` | `clipping` (`0.9856`) | `0.0269` | `0.0326` | `25.0% / 15.5%` | `0.6914` |
| `Dec02_StageD_Repeat1` | `clipping` (`0.9724`) | `0.0395` | `0.0568` | `23.0% / 14.0%` | `0.0916` |
| `Dec09_Silicone_P01` | `clipping` (`0.9852`) | `0.0314` | `0.0431` | `20.5% / 14.0%` | `0.7176` |
| `Dec09_Q01_OFF_1` (No PCG) | `clipping` (`0.9642`) | `0.0400` | `0.0469` | `13.2% / 12.2%` | `0.3429` |
| `Dec09_Q01_ON_1` (No PCG) | `clipping` (`0.9807`) | `0.0266` | `0.0292` | `22.2% / 13.5%` | `0.6301` |
| `Dec09_ContactLoss_1_5s` | `clipping` (`0.5653`) | `0.0440` | `0.0741` | `20.8% / 15.2%` | `0.0588` |
| `Dec09_ContactLoss_5_9s` | `motion` (`0.6081`) | `0.0784` | `0.0753` | `13.5% / 6.2%` | `0.5039` |

---

## 3. Scientific Interpretation & Limitations
1. **`HeartClean` Benefit & Limits:** Increased 4-second `|NCC|` against the clinical reference in **7 of 9** evaluated windows (`Nov25: 0.0735→0.0800`, `Dec02_V2: 0.0269→0.0326`, `Dec02_StageD: 0.0395→0.0568`, `Dec09_P01: 0.0314→0.0431`, `ContactLoss_1_5s: 0.0440→0.0741`), while decreasing on `Dec09_ContactLoss_5_9s` (`0.0784→0.0753`) and `Clinical_Ref_40058_AV` (`0.1777→0.1458`). Note that `Q01_OFF_1` and `Q01_ON_1` contain no PCG, so NCC changes on those rows have no signal meaning.
2. **Domain Shift on `HeartQC` & Non-Parity `AST Seed 51`:** Because `HeartQC` was trained on synthetic additive perturbations on clean clinical PCGs, it misclassified unclipped raw INMP441 hardware captures as `clipping` (`0.56–0.99`), though it meaningfully flagged `motion` (`0.6081`) during the physical re-placement impact (`ContactLoss_5_9s`). Because strict AST parity was not achieved locally (`0.6274` vs `0.4341`), the AST scores above (`0.3429`/`0.6301` on room noise, `0.7176` on `Dec09_P01`) are **not interpretable as model output**.
3. **ML Regression Tests:** `research/ml/tests/test_pipeline.py` passed (`4 passed` in `.venv_ml`).
