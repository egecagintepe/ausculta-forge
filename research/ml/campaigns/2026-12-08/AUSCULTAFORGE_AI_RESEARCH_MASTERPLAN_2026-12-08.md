# AuscultaForge AI Research — Master Research, Compute & Training Plan

**Date:** 2026-12-08  
**Scope:** non-clinical PCG research; first semester real digital INMP441 data, second-semester proposed analog electret/ADC comparator  
**Status:** DESIGN / INVESTIGATION. Not a claim that any future model was trained, experiments passed or clinical validation was obtained.  
**Repository of record:** https://github.com/egecagintepe/ausculta-forge  
**Roles:** Ege = software + firmware implementation and ML training; Kaan = hardware, acoustic phantom and physical measurements; Ozan = Module B technical review and embedded test/defense; advisor = academic scope and approval. Truthful contributions and review required.

## 0. Key decision: unified AI product ≠ one monolithic model

Create **AuscultaForge AI Studio**: a unified, versioned inference and evaluation layer with *specialized* components and shared input contracts.

1. **Quality / artefact assessor:** Is a PCG capture usable? Was there hum, contact loss, rubbing, speech, clipping or out-of-band interference? Report measured and inferred causes separately.
2. **Enhancement / denoising:** Produce an optional *derived* cleaned signal, with constraints on S1/S2 onset, murmur-band fidelity and phase. Never overwrite raw files.
3. **Four-state segmentation and cardiac timing:** Identify S1, systole, S2, diastole and provide event timestamps, intervals, estimated HR and certainty.
4. **Research murmur-pattern model:** Investigate Present/Absent heart murmur pattern using public labeled data, not clinical diagnosis. It must be opt-in and must not silently run on unvalidated phantom/device samples.
5. **Sensor-domain comparison and calibration:** Compare digitally acquired INMP441 and analog electret+op-amp+ADC under matched stimuli, geometry and conditions; quantify when models generalize, fail or need adaptation.
6. **Model orchestrator and explainable reporting:** The desktop app shows raw → DSP → ML variants, measured signal quality and provenance, with independent per-task models and clear uncertainty.

A common representation encoder is a **research experiment**, not an upfront requirement: shared encoders can harm tasks through negative transfer. Maintain task-specific baselines and report ablations.

### Explicit non-goals / boundaries

- Not a licensed medical device, no diagnosis, triage or clinical advice. No human-subject recordings without appropriate authorization and ethics process. No invented physician-ground-truth for a silicone phantom.
- No single model is assumed to denoise, classify, segment and assess quality at expert accuracy merely because it is large or fine-tuned with LoRA.
- Do not call a model trained on CirCor a verified INMP441 model; domain shift must be empirically tested.
- Do not redefine CirCor `murmur Present/Absent/Unknown`, CinC2016 `normal/abnormal`, and synthetic quality labels as equivalent targets.

## 1. Verified project starting position (audit before executing)

Main branch presently contains:

- **Existing model:** `research/ml/ausculta_ml/model.py` defines `MurmurMIL`, an attention-pooled CNN with patient-level multi-instance inputs; `train.py` and Colab notebook exist.
- **Frozen historic run:** `research/ml/records/af_murmur_mil_1.0/` reports an October 2026 T4 Colab training, 874 patient cases with known Present/Absent labels; 610 train / 132 validation / 132 internal held-out test; AUROC 0.87345679, F1 0.57142857, sensitivity 0.75, specificity 0.8056. This is *internal* test data within the publicly released training subset, not external validation.
- `verification_report.json` records verified model weight checksums and a local loaded-artifact check; the `.pt` weights are not automatically guaranteed available in a fresh Colab VM or checkout. Verify actual weights, hash and model card before using results.
- **Existing interfaces:** Tauri 2 + React/TypeScript/Vite + FastAPI, research view, `software/pcg_app/ml/registry.py`, `service.py`, `software/pcg_core/segmentation/`, PCG quality and DSP.
- **Physical evidence:** 23 bounded real 10-second captures, 10-repeat CV 1.59%, PCG formal P01 SNR 12.26 dB but NCC 0.02345 and coherence 0.3054 below acceptance. No validated learned denoiser or analog comparison from these numbers.
- **Prior LoRA experiment:** user reports a previous LoRA test with encouraging results; exact adapter name, training corpus, hyperparameters, weight path and metrics are not present in the verified records. Archive and audit when available; never state its outcomes as verified now.

**Important:** Existing model outcomes should be independently reproduced when assets and frozen split are available, *before* introducing a replacement or claiming improvements. Do not overwrite this experiment folder.

## 2. Literature and model candidates (verified public references)

| Source | Findings and implication | Verification / caution |
| --- | --- | --- |
| PhysioNet CirCor v1.0.3 | Full collection described as 5,272 PCG recordings from 1,568 subjects; the publicly released challenge training portion consists of 3,163 recordings from 942 patients, with labels and 4-state `.tsv` segment annotations. | Check release, provenance and which portion is downloaded. https://physionet.org/content/circor-heart-sound/1.0.3/ and https://physionet.org/content/challenge-2022/1.0.0/ |
| PhysioNet/CinC 2016 | Diverse normal/abnormal recordings; revised signal-quality labels in annotations; includes motion, speech and breathing noise. | Dataset shift and label definition differ from CirCor. https://physionet.org/content/challenge-2016/1.0.0/ |
| PhysioNet EPHNOGRAM | Synchronous ECG/PCG and environmental audio, potentially useful for physiological alignment and noise research. | Optional; our platform currently has no ECG acquisition. https://physionet.org/content/ephnogram/1.0.0/ |
| CardioPHON (2025) | Heart-sound-specific self-supervised pretraining from six datasets and explicit quality assessment. Public implementation at git.lih.lu. | Audit license, available weight files, training split and domain before reuse. https://git.lih.lu/vdespotovic/cardiophon |
| Marocchi et al., mPCG-Wav2Vec (2025) | Wav2Vec 2.0, augmentation and optional LoRA; open MIT-licensed reference implementation. | Concrete LoRA baseline; check pretrained weights/license. https://github.com/MilanMarocchi/wav2vec-heart-sounds |
| 'Exploring Wav2vec 2.0 Model for Heart Sound Analysis' (2024) | Domain-specific self-supervised pretraining evaluated for murmur pattern and S1/S2 segmentation. | Different test splits; cannot copy benchmark scores as own. https://pubmed.ncbi.nlm.nih.gov/40039009/ |
| PCG/ECG foundation models (2024) | Masked-autoencoder pretraining for auscultatory biomarkers and cardiovascular research. | Medical cohort/domain and weights availability need checking. https://pmc.ncbi.nlm.nih.gov/articles/PMC12912441/ |
| Google HeAR | Health-acoustic masked autoencoder available in PyTorch/TensorFlow; primarily trained on respiratory/cough/breath sounds and 2-second clips. | **Not a PCG-native denoiser**; candidate only for feature extraction exploratory benchmark. https://developers.google.com/health-ai-developer-foundations/hear/model-card |
| 2026 PCG systematic review | Demonstrates dataset heterogeneity and patient leakage risks, as well as device/noise domain shift. | Standardized evaluation is more valuable than blindly increasing parameter count. https://www.tandfonline.com/doi/full/10.1080/10255842.2026.2690183 |
| 2026 multitask PCG denoising | Joint denoising/preservation approach, SI-SDR and preserved classification performance. | Reference design only; clinical/physical results do not transfer automatically. https://pubmed.ncbi.nlm.nih.gov/42468560/ |
| Hugging Face PEFT LoRA | Low-rank adaptation with target modules; use compatible attention projections rather than arbitrarily attaching LoRA to an unrelated CNN. | Inspect actual architecture/parameter names first. https://huggingface.co/docs/peft/package_reference/lora |

**Bibliographic action:** Maintain a Zotero/BibTeX library, paper summary cards with dataset/split/test endpoint, publication dates, comparative claims and open-license details. Confirm code/weight availability separately from paper publication.

## 3. Dataset governance, exact labels and physical evidence

### 3.1 Data inventory

- **Primary training:** public CirCor 2022 *training portion*, version 1.0.3. Download only from official PhysioNet or verified official mirror. 942 public training patients and 3,163 recordings; unknown-label handling documented. Patient ID and linked `Additional ID` must stay in one partition. Parse `.tsv` labels correctly: state 1=S1, 2=systole, 3=S2, 4=diastole. Recheck dataset schema.
- **Quality/noise/other:** 2016 PhysioNet updated quality annotations as *their native class definition*. If real noise taxonomy cannot be derived reliably, tag data only as `signal_quality_2016` rather than pretending it has a label for `contact_loss`.
- **Potential paired noise:** EPHNOGRAM ambient channel for exploratory use; verify sample synchronization and permissions.
- **Physical site-specific data:** archived 2026-11-25, 2026-12-02 WAVs, rig state, coupling notes, operator, timestamps and raw checksums. Local archive is not in Git; do not assume it is present on Colab. These physical captures are **bench phantom signals**, not new real human heart disease cases.
- **Next semester analog comparison:** define `sensor_id`, microphone type, preamp gain, ADC resolution and effective sample rate, coupling geometry, recording condition, reference channel and human operator. Never assign disease labels to these phantom captures.

### 3.2 Data directory design

```
AuscultaForge_AI/
  datasets/{circor_v1_0_3,cinc2016,ephnogram,physical_2026}/
  manifests/{download_manifest,licenses,linked_subjects,split_v1}.json
  cache/{spectrograms_4khz,embeddings}
  experiments/<task>/<experiment_id>/{config,environment,metrics,history,figures,checkpoints}/
  releases/<model_id>/<version>/{model,model_card,manifest,checksums}
  reports/{study_design,ablation,paper_figures}
```

Keep raw inputs immutable; log SHA256; freeze the outer split before searching models; never resplit to obtain better scores. Patients and connected IDs, recordings and their crops must all belong to the same split. If new external datasets lack compatible labels, evaluate domain robustness without merging their labels into a fabricated target.

### 3.3 Dataset sizes / calculations

- Public CirCor training: 3,163 recordings from 942 patients (not the 5,272/1,568 figures for the larger collection). Full uncompressed bytes depend on encoding/recording lengths. Plan **10–30 GB of working space as a provisional quota**, with a fresh `du` audit rather than treating this as measured dataset size.
- 5 s at 4,000 Hz = **20,000 samples**; float32 = **80,000 bytes** (~78.1 KiB) per audio window before spectrogram/batch overhead.
- 5 s at 16,000 Hz = **80,000 samples**; float32 = **320,000 bytes** (~312.5 KiB), **4×** the 4-kHz raw representation.
- ESP32 capture 48,000 Hz, 1,800 s = **86,400,000 samples**; 32-bit PCM sample storage **345,600,000 bytes** (~329.6 MiB), excluding WAV, metadata and filesystem overhead. 256 samples/frame = **337,500 frames**. Full wire traffic with 40B header + 4B CRC each frame ≈ **360,450,000 bytes** (~343.75 MiB) excluding USB transaction overhead.
- 4-kHz model processing from 48-kHz acquisition needs correctly designed anti-aliasing polyphase resampling, not sample-dropping.

## 4. Recommended model lineup and training recipes

### M0 — Preserve existing `MurmurMIL` v1 baseline

Frozen and immutable. Verify archived weights and hashes, import inference in a fresh runtime, repeat the existing **internal** evaluation from the identical manifest; record compatibility and data leakage audit. Historical metrics are baseline, not a guarantee.

### M1 — Four-state PCG segmenter (high priority)

**Purpose:** S1/systole/S2/diastole timestamps, heart period and HR estimation. Better foundation for assessing downstream signal preservation.

- Input: 4,000-Hz mono PCG resampled from original sources; normalize only per train-derived rules. Train with 4–8 s overlapping clips, 4-kHz waveform or log-power STFT.
- Baselines: existing Springer LR-HSMM + simpler envelope detector; never claim new model's advantage without comparing them.
- Candidate architecture: light 1D ConvNeXt/TCN/U-Net style feature encoder with temporal output head, 4-state logits at 100 Hz (10 ms) and duration-aware/transition-constrained Viterbi decode. Compare to CNN+BiLSTM or PCG transformer if warranted.
- Training loss: weighted cross-entropy (ignore genuinely unlabeled spans), optionally boundary-aware Dice/Focal terms. No loss defined on missing annotations.
- First-pass exploratory config: 64 or 128 channels, 4 stages, 4–8 s windows, AdamW 1e-3 for new model, batch 16–64 adjusted by VRAM, 30–60 epochs with validation-based early stopping. These are starting hypotheses, not established optima.
- Metrics: S1/S2 event precision/recall/F1 at ±50 ms; 4-state macro-F1, boundary MAE ms, HR MAE BPM, performance by SNR and auscultation site. Report macro and patient bootstrap CI.

### M2 — PCG denoiser with landmark-preservation constraints (high priority)

**Purpose:** improve audible quality and analytic SNR without erasing murmur patterns or shifting S1/S2.

- Candidate: small 1D residual U-Net or complex STFT U-Net predicting a *bounded complex mask*, causal option evaluated separately from offline bidirectional option. A 4 kHz signal contains frequencies below 2 kHz, comfortably covering baseline PCG frequencies.
- Build training pairs with *real high-quality (not necessarily perfectly clean)* PCG segments + independently sourced noise components from training-only sources. Include noise from ambient speech, motion/rubbing, mains hum, white/pink noise, clip distortions and controlled contact loss. **Do not force recovery when information was physically absent due to contact loss or clipping.** Quality gate should abstain/ask for recapture.
- Synthetic noise mixing: choose SNR levels `[-10, -5, 0, 5, 10, 20] dB` as a design grid; record deterministic seeds, gain factors and sources. Never describe these as directly measured acoustic SNR for physical sensors.
- Objective initial formula: `L = λ1*L1(waveform) + λ2*multi_resolution_STFT + λ3*(1-SI-SDR_norm) + λ4*event_onset_preservation`. Do not combine badly scaled terms without measuring gradients, and do not use log-scale SI-SDR as a mathematically unstable loss without epsilon/clamping. Add onset term only with valid segment annotations.
- Compare: raw, Butterworth/known DSP, adaptive or spectral subtraction baseline, ML only, DSP→ML when meaningful. Avoid filtering away true 50–150 Hz heart-sound components merely to remove hum.
- Metrics: ΔSI-SDR, SNR for controlled pairs, multi-resolution spectral distance, waveform correlation and known-state event F1 preservation, group delay, audible A/B and failure cases. Evaluate *unseen noise family* and *unseen patient* groups, otherwise denoiser may memorize noise and audio patterns. Report when enhancing a signal **worsens** a downstream model.

### M3 — Learned quality/artefact model (high priority)

- Label taxonomy: `usable`, `mains_hum`, `motion_rubbing`, `contact_loss`, `clipping`, `speech_or_background`, `unknown`. These labels are **independent multi-label indicators**, not necessarily mutually exclusive classes.
- Separate measured `RMS`, `peak`, `crest`, `CRC`, `sequence gaps` from learned confidence. `CRC` and USB loss are digital quality, not acoustically inferred labels.
- Use TCN/1D-CNN or log-mel CNN, add temporal localization head for short events and abstain category. Train on *real annotated artefacts* when available; use synthetic corruption only as synthetic data with explicit provenance.
- Metrics: per-class PR-AUC, macro-F1, recall at calibrated FPR, contact-loss interval IoU, false alarms on clean held-out data, calibration (ECE/Brier), OOD sensor stress test.
- Prevent false confidence: a missing sensor connection cannot be 'fixed' by ML. Report `NOT_MEASURABLE` when relevant.

### M4 — PCG representation encoder / LoRA research (secondary, compute-dependent)

- Benchmark existing frozen CNN MIL v1, then **CardioPHON** PCG-specific pretrained encoder if weights and license allow. One generic pretrained candidate: `facebook/wav2vec2-base-960h` + PEFT LoRA, as in published heart-sound code. Do not assume Google HeAR respiratory pretraining is superior to PCG-specific representations.
- Try feature extraction + linear probe → small attention head → LoRA rank r=8/16/32 with α≈2r and dropout 0.05–0.1; inspect true module names and adjust feature extractors. Compare matched batch/sequence/patient split against full or partial finetune where feasible.
- GPU/sequence choice: Wav2Vec pretraining generally assumes 16k audio. Resample from 4k with proper antialiasing but note this does **not** add detail. Do not let model's receptive field silently truncate the target waveform.
- Existing task: patient-level murmur-pattern `Present/Absent` with `Unknown` handled explicitly; evaluate patient pooling across multiple sites and ABSTAIN on poor quality/OOD. Keep research-only; do not give diagnostic advice.
- Metrics: AUROC, AUPRC, patient-level F1 and balanced accuracy, confidence intervals, calibration, both label prevalence and confusion counts; **test only after model selection is frozen**. Compare model size, CPU inference speed, latency and power if eventual deployment relevant.
- LoRA is a fine-tuning *mechanism*, not a new healthcare ability or a universal denoiser. Do not promise to recover all heart sounds with an LLM.

### M5 — Cross-transducer domain experiment (next semester)

- Collect **paired and randomized** test signals on digital and analog paths under controlled rig geometry and source amplitude; if simultaneous capture is possible, specify clock synchronization, channel latency and reference; if sequential, quantify time/fixture/coupling confounders.
- Compare raw, DSP, learned enhancement. Perform matched same-stimulus, same-rig and independent remount repeats; correct for gain/ADC bit-depth, bandwidth and noise floor. Report full chain response, NOT isolated mic H1 if electrical reference unavailable.
- Evaluate frozen model from public data on each sensor **without** re-tuning, then controlled adaptation using **train-only** device samples, with a separate held-out physical session and a transparent gap between phantom and human physiology.
- Factorial reporting: `sensor={INMP441,Kingstate_ADC} × processing={raw,DSP,ML,optional DSP+ML} × stimulus/noise={...}`. Each cell has actual N, CI, quality flags, condition ID and raw recording hash.

## 5. Experimental design: make the result scientifically defensible

Pre-register primary hypotheses before using the final test set:

- H1: learned denoising improves held-out **synthetic paired** SI-SDR relative to conservative DSP without worsening S1/S2 event F1 more than a pre-specified tolerance. Proposed non-inferiority margin to discuss with advisor: **2 percentage points** absolute F1, not an established course requirement.
- H2: a learned four-state PCG segmenter improves patient-grouped S1/S2 F1 vs the frozen Springer baseline.
- H3: model quality under sensor transfer changes significantly; paired domain adaptation can reduce the gap without leakage.
- H4: patient-level murmur pattern classification is no worse than existing MurmurMIL baseline under exactly matched held-out evaluation, but this is exploratory until properly confirmed.

Use paired bootstrap by **patient** (not millions of highly correlated audio windows). Separate *model tuning validation* from final outer holdout; randomize by patient and recording campaign / device. Consider repeated seeds `[42, 123, 2026]` after primary experiment and document variability. Use an independent external corpus only when labels map validly, otherwise describe OOD/quality findings, not 'same-task accuracy'.

**Ablation matrix**: no enhancement; DSP; ML enhancement; DSP+ML; noise-specific training off/on; landmark preservation off/on; from-scratch small CNN vs frozen features vs LoRA; sensor-A-only vs both sensors; artificial vs real noise. Not every combination must be trained: pre-register highest-value comparisons and limit to justified experimental groups.

**Statistic:** if comparing median per-subject outcomes, bootstrap confidence intervals and paired tests with multiple comparison control; for repeated measures use grouping or mixed effects. Never claim significance from windows treated as independent people.

## 6. Compute: 400 CU strategy, GPU selection and numerical budgets

**The official Google Colab FAQ states dynamic GPU allocations, unit charges and runtime limits are not guaranteed.** Always record actual accelerator model, available VRAM, start/stop Colab CU balance and measured consumed CU. Check whether `T100` referred to T4 or A100; Colab does not typically present a `T100` GPU identifier. G4 may correspond to an RTX PRO 6000 Blackwell (96 GB) but access is not guaranteed.

GPU memory from official NVIDIA/Google Cloud documents:

- T4: 16 GB VRAM; FP16, limited for large full fine-tuning.
- L4: 24 GB VRAM, useful BF16 audio model adaptation and U-Nets.
- A100: availability/configuration varies, commonly 40 GB / 80 GB; high-throughput fine-tuning.
- RTX PRO 6000 Blackwell: 96 GB VRAM; when G4 available, useful large batch/context but not needed for initial 4-kHz PCG tasks.

**Illustrative community-metered CU rates (November 24–25, 2026; not Google guarantees, and subject to change):** T4 1.15, L4 1.94, A100-40 6.73, G4/RTX PRO 6000 11.20 CU per hour. Link: https://localaipicks.com/colab-gpus. Real-time actual balance / consumption governs.

If entire 400 CU balance were spent on one GPU at these *historic* rates, theoretical compute availability would be:

| GPU | Illustrative CU/h | 400 CU / rate | Hardware usefulness |
| --- | ---: | ---: | --- |
| T4 | 1.15 | 347.8 h | Smoke tests, smaller CNN, small LoRA |
| L4 | 1.94 | 206.2 h | Main training workhorse |
| A100 40GB | 6.73 | 59.4 h | Faster heavy runs; benchmark before deciding |
| G4 RTX PRO 6000 | 11.20 | 35.7 h | Larger trials, only if allocated |

These are **CU-balance conversion calculations, not runtime guarantees or completion estimates**. Session timeout, storage, paid balance, idle policies and GPU assignment still apply. GPU/h values may change. Usage should be measured as `CU_delta / elapsed_hours` in each session and documented rather than guessed.

Recommended **planning allocation** (revisit after first 2–3 benchmark runs; NOT pre-consumed):

| Activity | CU cap |
| --- | ---: |
| Dataset audit + previous model reproducibility + preflight | 25 |
| M1 segmenter + reproducible baselines | 75 |
| M2 denoiser + preservation/ablation | 110 |
| M3 quality detector + calibration | 55 |
| M4 representation & LoRA experiments | 70 |
| Integration/performance/export | 25 |
| **Reserve for unexpected restarts / additional confirmations** | **40** |
| **Total** | **400** |

Begin on CPU for ingestion/indexing; run representative GPU 5–10 minute steps with real batch shapes and capture memory, steps/s and actual CU consumed. Use a small prespecified fraction for hyperparameter search, then scaled runs; do not spend >10% before the dataset/split audit is correct. Prefer L4 for most jobs if the observed cost/performance is favorable. A100/G4 only if the **measured cost per useful epoch** improves and memory/throughput is needed.

**Resource hygiene:** write checkpoint after every epoch and on interrupt; save to Drive using atomic temporary file rename; avoid excessive Drive file I/O on every minibatch; stage caches in VM scratch and synchronize completed artifacts. Record GPU name, CUDA/PyTorch/driver versions, seed, git SHA, dataset manifest, training config hash, model hash and CUDA max allocated memory. Resume must validate exact split/config.

## 7. Losses, signal math and metrics — definitions

- `RMS = sqrt(mean(x^2))`; `dBFS = 20 log10(max(RMS,eps))` for *normalized full-scale waveform*. dBFS is not dB SPL.
- Controlled mixture: `y[n] = x[n] + α v[n]` where `α = RMS(x) / (RMS(v) * 10^(SNR_target/20))`; avoid zero RMS cases; apply headroom policy and record any clipping.
- Physical transfer H1 requires a measured synchronized input reference: `H1(f)=S_yx(f)/S_xx(f)`. An uncalibrated software playback file is NOT an independent electrical input measurement. Compare coherence `|S_xy|^2/(S_xx*S_yy)` only under matching signal/timebase semantics.
- `SI-SDR = 10 log10(||s_target||^2 / ||s_error||^2)` after optimum target projection and mean removal; report **improvement** `SI-SDR_out-SI-SDR_input` for paired controlled mixes and specify implementation. No meaningful ground-truth SI-SDR for a physically unpaired recording.
- S1/S2 event F1 at ±50 ms tolerance: one-to-one event matching, report TP, FP, FN and tolerance; no double counting. Report event-time absolute error and HR separately.
- `AUROC` and `AUPRC` are not classification accuracy; include F1, sensitivity, specificity, calibrated threshold, confusion matrix and prevalence, at patient level.
- Source signal/derived/enhanced hash chain: `raw_sha256`, `resample_method`, `filter coefficients`, `model_sha256`, `model_version`, `processing_time`, `run_id`, `model_input_rate`, `produced_output_rate`, `operating_point`.

## 8. Multi-task / shared encoder research: gated V3, not the first experiment

Only after tasks M1–M3 individually work:

- Research shared encoder `PCGEncoder` with three heads: segmentation (per-frame), quality (time-local+global), optional murmur research classification (patient pooling). Denoiser remains separate initially because reconstructive loss and classification loss may conflict.
- Weights `L = λ_seg L_seg + λ_quality L_quality + λ_murmur L_murmur` computed only on examples with relevant labels, using task-balanced sampling, gradient clipping and monitored gradient conflicts.
- Compare separate specialists, shared frozen encoder with heads, joint fine-tune, LoRA adapters per-task. Use parameter-count/memory and performance ablations. If joint system underperforms one specialist, keep specialists in production.
- Feature extraction may run at 4 kHz with native PCG encoder; generic audio backbones may require 16 kHz, with separate antialiased adapter and profiling.

## 9. Colab implementation plan, notebook contracts

Notebooks and Python modules belong in `research/ml2/` (or a similarly isolated directory chosen by repo audit). Current `research/ml/` frozen results remain immutable. Avoid shared worktree collisions with Antigravity's ongoing firmware/UI changes. Prefer separate git worktree+branch. The starter notebook delivered alongside this plan is **preflight and immutable audit**, not a claim of new training.

Required notebooks / scripts:

1. `00_GPU_DATA_PREFLIGHT.ipynb`: actual GPU model/VRAM/CUDA/CU meter (manual observed rate), repo SHA, dataset official metadata, workdir and Drive artifact path, previous model record checksums.
2. `01_DATA_REGISTRY_AND_SPLITS.ipynb`: licenses and official downloads, subject-linked split manifest, recording/site/label distribution, strict anti-leakage assertions, waveform QC; *no training yet*.
3. `02_SEGMENTER_BASELINES.ipynb`: Springer output benchmark, TCN training, locked split, one-to-one event matching.
4. `03_DENOISER.ipynb`: pairs/noise provenance, classical baseline, ML training, SI-SDR and S1/S2 preservation plots, unseen noise test.
5. `04_QUALITY_MODEL.ipynb`: physical/synthetic label boundary, localized detection, threshold validation, false alarms.
6. `05_LORA_RESEARCH.ipynb`: frozen embedding baseline, CardioPHON if licensed/available, Wav2Vec2 LoRA vs matched classifier, registered parameter counts, weights.
7. `06_CROSS_DOMAIN_&_ABLATIONS.ipynb`: second-semester digital/analog paired test, artifact and robust generalization plots.
8. `07_RELEASE_EVALUATION.ipynb`: locked final test metrics once only, model card, calibration, CPU export parity, release manifest and thesis figures.

Use a strict `ExperimentRecord` schema: `experiment_id`, `task`, `model_family`, `dataset_versions`, `source_hashes`, `subject_splits_hash`, `label_policy`, `processing_config`, `environment`, `seed`, `trainable_params`, `best_val_metric`, `final_test_metric`, `confidence_interval`, `artifact_sha256`, `hardware_domain`, `limitations`. Any missing component blocks publication-level claim.

## 10. Inference integration for AuscultaForge Desktop

Do not block 48-kHz USB packet reception or disk writes while a neural model runs.

- **Acquisition process:** exact raw 48 kHz PCM + sha256 sidecars. No auto-cleaning in recording path.
- **DSP worker:** causal SOS filter and deterministic metrics; physically and digitally measured losses are separate.
- **ML background worker:** separate bounded queue, CPU PyTorch/ONNX (onnxruntime optional), asynchronous jobs and cancel/retry. GPU training is not required for end-user desktop inference.
- **Model registry:** versioned manifests, exact `dataset_domain`, `input_sr`, channel count, scaling and checksum; reject incompatible profiles or corrupted weights.
- **Desktop panes:** RAW, CLASSICAL DSP, ENHANCED ML and SEGMENTATION overlays; S1/S2 timestamps, quality alerts with confidence, research-only murmur panel only on explicitly approved compatible input. Model/corpus/version/tooltips accessible.
- **Export:** immutable WAV raw + derived WAV + plots `.png/.svg`, CSV/JSON metrics, lab run report, reproducibility `config.json`, official academic PDF. App screenshots are presentation evidence, while underlying raw data and provenance are scientific evidence.
- **Safety:** unknown/mismatched sensors show OOD/unsupported, never silently classify; checkbox opt-in for research label task, disclaimers visible, distinguish algorithm inference from calibrated measurement.

## 11. Unit, integration, research and acceptance gates

### Gate D0 — Dataset integrity

Official version and license recorded; all files checksum verified; no patient/Additional-ID overlap; no audio crop leak, no post hoc test relabeling. Required before GPU heavy training.

### Gate M0 — Historical model reproducibility

Frozen config/manifest + artifact hashes verified; model loads in isolated Colab; recorded 132-patient test metrics reproduced when source assets available, or exact reproducibility blocker documented. New training does not edit the old result.

### Gate M1 — Segmentation

Real CirCor annotated subjects; physically meaningful state transitions; test report has macro-F1, event matching, onset time error, variance/CI, incorrect traces and comparison to Springer. A numerical threshold for “PASS” must be pre-registered and approved; avoid making one up after evaluating.

### Gate M2 — Denoising

Unseen patients/noise and paired targets; demonstrate SI-SDR vs DSP plus event preservation / onset error; manually examine worst cases for erased murmurs and artificial echoes. Reject fake 'clean' physical references.

### Gate M3 — Quality detection

Known synthetic vs real artifacts clearly separated; subinterval contact-loss and clipping evaluation; calibrated FPR/recall at independent test settings.

### Gate M4 — LoRA

The old MIL baseline survives; frozen-probe vs LoRA vs partial/full fine-tune comparable; fine-tuning parameters and checkpoint produced; heldout eval not used for early stopping; model license satisfied.

### Gate R — Release and thesis integration

Packaged CPU inference on Windows 10/11, no raw mutations, checksum matching, reproducible signed? **Unsigned is honest**. Tests pass, UI does not claim clinical diagnoses, second-semester sensor integration tested on actual analog captures before claiming hardware-agnostic performance.

## 12. Timeline relative to user's current firmware/UI Antigravity run

**Now, while current agent develops main system:**

- Read this plan and execute `00_GPU_DATA_PREFLIGHT.ipynb`; record GPU allocation, available CU balance/rate and repo SHA.
- Verify v1 artifacts/splits and existing model; assemble bibliography, corpus downloads and licenses; prepare Drive experiment registry.
- **Do not** start simultaneous edits to `software/frontend`, firmware or `software/pcg_app` while other agent is updating them.

**Next 2–5 focused sessions:** model and data preflight → M1 segmenter baseline → M2 paired denoiser dataset/generative baseline. Begin with limited pilot run (max samples/epochs) and inspect outputs/metrics before expensive sweeps.

**Rest of first semester:** complete model/DSP scientific evaluation on public datasets, export a CPU-ready M1/M2 candidate, show recordings in frontend via a separate integration PR after the ongoing PR is merged. Keep existing physical lab work as highest priority. No new phantom lab burden imposed solely for AI experiments.

**Second semester:** physical analog chain; actual matched two-sensor datasets; domain-shift/denoising tests and optional LoRA sensor-specific adaptation; thesis figures, independent repetitions and review.

## 13. Agent execution brief (copy to a new Antigravity chat AFTER current software PR)

> You are the AuscultaForge AI Research Lead. The attached masterplan is the project requirements document. Do not repeat existing `research/ml` v1 training without an audit. First inspect main, verify v1 model/metrics and physical evidence provenance. Create a new isolated `feat/ai-research-v2` worktree/branch (without touching ongoing current firmware/frontend PR). Implement the `research/ml2` data registry, linked-subject splits and tests, frozen baselines, M1 segmentation and M2 denoising pipelines with deterministic configs and Colab notebooks. Add quality model and LoRA experiments only with verified labels and proper pretrained module mapping. Test the full pipeline on small real heldout samples before expensive GPU runs. Save model manifests and model cards. Do not invent physical or clinical data. Do not change original 132-case internal test history or label synthetic noise as patient-ground-truth. Make no unattended Colab CU-spending promises or new hardware operations. The first deliverable is an AUDIT + GO/NO-GO + fully runnable Colab preflight, followed by tested code in small logical commits and a reviewable PR. Attribute Ege as actual code implementer, Kaan hardware contributor and Ozan Module B reviewer/experiment operator. No automatic main merge.

## 14. Full references and official resources

- Colab allocation and timeouts (Google official): https://research.google.com/colaboratory/faq.html
- PhysioNet CirCor v1.0.3: https://physionet.org/content/circor-heart-sound/1.0.3/
- Challenge 2022 data split context: https://physionet.org/content/challenge-2022/1.0.0/
- PhysioNet CinC 2016: https://physionet.org/content/challenge-2016/1.0.0/
- PhysioNet EPHNOGRAM: https://physionet.org/content/ephnogram/1.0.0/
- CardioPHON 2025 paper: https://www.sciencedirect.com/science/article/pii/S1746809425015587
- CardioPHON code: https://git.lih.lu/vdespotovic/cardiophon
- mPCG-Wav2Vec + LoRA: https://github.com/MilanMarocchi/wav2vec-heart-sounds
- Wav2Vec heart sounds research: https://pubmed.ncbi.nlm.nih.gov/40039009/
- Foundation PCG ECG masked encoder research: https://pmc.ncbi.nlm.nih.gov/articles/PMC12912441/
- Google HeAR model card: https://developers.google.com/health-ai-developer-foundations/hear/model-card
- PCG systematic review 2026: https://www.tandfonline.com/doi/full/10.1080/10255842.2026.2690183
- Multi-task denoising 2026: https://pubmed.ncbi.nlm.nih.gov/42468560/
- Hugging Face LoRA: https://huggingface.co/docs/peft/package_reference/lora
- NVIDIA VRAM specs: https://www.nvidia.com/en-gb/data-center/graphics-cards-for-virtualization/
- 2026 illustrative GPU CU metering, **not official pricing**: https://localaipicks.com/colab-gpus

---

**Final design position:** the scientific value comes from verified measurements, sound labels, robust sensor comparisons, honest failure cases, and reproducibility. More parameters or more GPU CU alone do not establish superior results.
