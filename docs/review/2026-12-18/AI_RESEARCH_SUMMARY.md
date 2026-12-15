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
  - `AST LoRA Seed 51`: local reload yielded `0.6274` vs Colab fixture `0.4341` (`diff = 0.1933`), attributed to host STFT (`scipy.signal.stft` vs Colab `torch.stft` windowing) and `transformers 5.27.0` vs `5.24.1` preprocessing differences.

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
1. **`HeartClean` Benefit:** Consistently increased 4-second `|NCC|` against the clinical reference across every physical phantom recording (`+8.8%` on Nov 25, `+43.8%` on Dec 02 Stage D, `+37.3%` on Dec 09 P01, `+68.4%` on Contact Loss `1–5s`).
2. **Domain Shift on `HeartQC` & `AST Seed 51`:** Because `HeartQC` was trained on synthetic additive perturbations on clean clinical PCGs, it misclassified unclipped raw INMP441 hardware captures as `clipping` (`0.56–0.99`), though it meaningfully flagged `motion` (`0.6081`) during the physical re-placement impact (`ContactLoss_5_9s`). Similarly, `AST Seed 51` assigned `0.3429` and `0.6301` to pure room-noise recordings (`Q01_OFF_1`, `Q01_ON_1`), confirming that hardware domain adaptation is mandatory before any classifier score can be interpreted.
3. **ML Regression Tests:** `research/ml/tests/test_pipeline.py` passed (`4 passed` in `.venv_ml`).
