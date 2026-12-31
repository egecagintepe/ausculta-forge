# AuscultaForge — Semester I Software Closeout Report

**Date:** 2026-12-30  
**Branch:** `feature/semester-1-final` (off `main @ a6d830e`)  
**Draft PR:** https://github.com/egecagintepe/ausculta-forge/pull/53 *(NOT merged)*  
**Firmware Status:** **FROZEN** — `G3` (`1.2.0`) final, `G2` (`1.1.0`) rollback (`git diff main -- firmware/` is empty).

---

## 1. PR #53 Review Fixes Checklist (Items 1–16)

| # | Konu | Durum | Commit | Kanıt |
|---:|---|---|---|---|
| 1 | `run_single_sweep` + Step 4 ayrımı | **bitti** | `ae90ac0`, `b3c1175` | `run_dec02_final_campaign.py::run_single_sweep` (`_generate_bounded_chirp` + H1/koherens); `step_03` ve `step_04` ayrı dallar; `test_full_live_path_10_steps_and_known_answers` PASS |
| 2 | Canlı E2E gecikme + CSV güncelleme | **bitti** | `ae90ac0` | `measure_e2e_latency.py` canlı `CanonicalSessionEngine` akışı, BTL onayı, 10 tekrar, `update_latency_report_with_markers` / `--update-report`; harici marker yoksa `NOT_MEASURED` |
| 3 | Pilot polarite kalibrasyonu & Steps 2/4/5 bağlantısı | **bitti** | `b3c1175` | Step 1 `calibrate_polarity_pilot` → `polarity_pilot.json` → Steps 2, 4, 5'e `polarity_pilot_path`; kalibre olmazsa `t` tekrar / `1` +1 / `q` durdur seçeneği kaydediliyor |
| 4 | v2 polarite duyarlı gecikme araması + 15 kayıt yeniden skorlama | **bitti** | `4a9ce7b` | `compute_causal_ncc_alignment_v2` varsayılan `argmax(applied_polarity * ncc)` (`search_abs_peak=False`), teşhis alanı `diagnostic_abs_peak_*`, pilotta `search_abs_peak=True`; `test_p01_eval_v2.py` **7 passed**; 15/15 yeniden skor farkı §3'te |
| 5 | `build_thesis_results.py` gerçek veri & 7 ayrı grafik | **bitti** | `bfcaa1e` | Gerçek JSON/WAV okuma (P01 A/B v1+v2, Sweep H1+coh, Repeatability `ddof=1`/`% CV`, Contact loss, 50 Hz, Quality, WS, Latency, Endurance; `N` = geçerli ölçüm); 7× 300 dpi PNG + SVG; örnek tablo §5'te |
| 6 | Dolu klasörde silme koruması & `--step` ekleme | **bitti** | `b3c1175` | `--resume`/`--step` olmadan mevcut `campaign_state.json` üzerine yazma `FileExistsError` ile reddedilir; `--step` diğer adımları korur; `test_step_preserves_prior_steps_and_refuses_overwrite` PASS |
| 7 | `--resume` (`PASSED` + başarısız ön kontrol) | **bitti** | `b3c1175` | `COMPLETED_STATUSES` içinde `PASSED` var; önceki `preflight.passed == False` ise `--resume` ön kontrolü tekrar çalıştırır; `test_resume_skips_passed_and_reruns_failed_preflight` PASS |
| 8 | Doğru kampanya/adım durumları (`COMPLETED_WITH_FAILURES`) | **bitti** | `b3c1175` | Herhangi bir `FAILED` adım → `COMPLETED_WITH_FAILURES`, çıkış kodu `1`, kalan/başarısız adımlar yazılır; boş WS → `NOT_MEASURED`; markersız gecikme → `HOST_LAG_ONLY_E2E_NOT_MEASURED`; atlanan 50 Hz → `PARTIAL_SKIPPED_LAYOUTS` |
| 9 | Temas kaybı hazırlık istemi & bloklamayan tuş okuma | **bitti** | `ae90ac0` | Her deneme öncesi `"hazır misiniz?"`, Windows'ta `msvcrt` bloklamayan okuma + `stop_event` ile temiz çıkış; `test_contact_loss_without_enter_never_blocks_and_is_inconclusive` PASS |
| 10 | Adım başına Türkçe yönerge & operatör metadata | **bitti** | `b3c1175` | Her adımda rol rehberi; Step 5 öncesi `"Basligi 10 mm kaydirin, baglanti ve ses duzeyine dokunmayin"`; `position_label`, `actual_shift_mm`, `coupling_type`, `windows_volume_pct`, `power_supply`, `notes` kaydediliyor |
| 11 | Sessiz kayıt seçimi + drift uyarısı + 10 tekrara bağlama | **bitti** | `b3c1175` | `select_valid_quiet_baseline` veri bütünlüğü geçerli ilk kaydı (`crc==0`, `drops==0`, non-silent) seçer; 3 ön + 1 son 20–500 Hz RMS ve `post_vs_pre_diff_db` (`|diff| > 3 dB` uyarı); Step 4'e bağlandı |
| 12 | `test_wp7_final_campaign.py` temiz klon + CI | **bitti** (yerel) / **CI beklemede** | `9d660c0` | Test kendi geçici referans WAV'ını üretiyor (`40058_AV.wav` bağımlılığı kaldırıldı); önceki GitHub Actions run (`52819912172`) 20+ dk `QUEUED` kaldı (bkz. §6) |
| 13 | Canlı yol E2E testi (yalnız alt katman sahte) | **bitti** | `9d660c0` | `test_full_live_path_10_steps_and_known_answers` (`simulate=False`, gerçek `StreamingProtocolDecoder`, gerçek WAV/SHA-256, `step_executor` sahtelenmedi). **Gerçek 2 bug yakalandı ve düzeltildi:** (a) `preflight` `target_samples=144000` (256'nın katı değildi → `144128`), (b) `finalize_campaign_bundle` stdlib `wave.open` float32 WAV'da `wave.Error: unknown format: 3` veriyordu → `soundfile.info` |
| 14 | Bilinen cevap testi | **bitti** | `9d660c0` | Polarite `-1` kalibre edildi, `lag_ms=150.0` (tam), `v2_signed_ncc=1.0`, `N=3`, tekrarlanabilirlik `CV=10.5406%` (teorik `10.5409%`), 50 Hz `R1-T0 - R0-T0 = +32.025 dB` (teorik `+32.04 dB`) |
| 15 | Ayrı uç durum testleri | **bitti** | `9d660c0` | Kesilme+`--resume`, `--step` koruma, ENTER'sız temas kaybı, `FAILED` adım → `COMPLETED_WITH_FAILURES` |
| 16 | Arayüz (`DEMO_RUNBOOK.md §1B` 8 adım + ekran görüntüleri) | **kısmi (WP9 `KISMİ`)** | `ffeb32a` | `@google/genai` temizlendi, `lint + 10 tsx suite + vite build` PASS; FastAPI `:8000` ve Vite `:3000` başlatıldı ancak `browser` aracı Chrome remote debugging açık olmadığı için (`ENOENT: ...\Google\Chrome\User Data\DevToolsActivePort`) bağlanamadı; ekran görüntüsü alınamadı |

---

## 2. Work Package History (WP1–WP11)

- **WP1 (`3fb01eb`):** Duplicate packet rejection & 32-bit wraparound (`B-OPEN-01`) — `20 passed`.
- **WP2 (`348cb4b` → `4a9ce7b`):** P01 v2 evaluation + polarity-aware lag search + `15/15` rescore — `7 passed`.
- **WP3 (`0a2a155`):** `48–52 Hz` spectral resolution fixes + `analyze_mains_layouts.py` — `3 passed`.
- **WP4 (`2bf8eaa` → `ae90ac0`):** BTL-safe E2E latency (live + simulated + `--update-report`) — `3 passed`.
- **WP5 (`5a06073` → `ae90ac0`):** `START_ACK` non-blocking contact loss (3×) + parent-split quality eval — `2 passed`.
- **WP6 (`3c72b98`):** Single-session 30-min endurance validator + `ddof=1` repeatability + non-blocking writer — `19 passed`.
- **WP7 (`775682d` → `b3c1175`):** Unified `START_LAB_FINAL.ps1` + `run_final_lab_campaign.py` — `3 passed` + full 10-step live-path E2E.
- **WP8 (`5be1497` → `bfcaa1e`):** `build_thesis_results.py` real data extraction + 7 figures — `1 passed`.
- **WP9 (`ffeb32a`):** **`KISMİ`** — unused `@google/genai` removed & frontend checks green; Chrome DevTools GUI walkthrough blocked (see Item 16).
- **WP10 (`2d24752`):** `inference.py` binary open, `python-multipart`, ADRs `0005/0006/0013`, RTM `W07-B-LOSS`/`W10-C-CAL`, `680 ms` softened — `.venv_ml` `15 passed`.
- **WP11 (`a89d95a` → `9d660c0`):** `README.md`, `docs/PROJECT_CONTEXT.md`, `LAB_DAY_GUIDE_TR.md`, 5 `START_HERE*.md` redirects, expanded CI workflow.

---

## 3. Item 4 — P01 v2 Rescore Diff (Before vs After Polarity-Aware Lag Search)

Switching `compute_causal_ncc_alignment_v2` from `argmax(abs(ncc))` to `argmax(applied_polarity * ncc)` (with default `applied_polarity = +1`) shifted every inverted-polarity trial by a half-period (`~1.4–2.85 ms`), confirming why dedicated pilot polarity calibration is required:

```text
Nov25_Cardboard_P01: lag 143.167->141.75 | s_ncc -0.62481->0.43407 | diag=-0.62481@143.167 | env 0.80507->0.77702 | coh 0.636->0.5985 | s1s2 0.7059->0.7059
Dec02_Phantom_P01_V1: lag 333.021->329.854 | s_ncc -0.32944->0.20171 | diag=-0.32944@333.021 | env 0.62713->0.60855 | coh 0.274->0.2278 | s1s2 0.8824->0.8824
Dec02_Phantom_P01_V2: lag 953.312->956.229 | s_ncc -0.19195->0.13756 | diag=-0.19195@953.312 | env 0.33295->0.30976 | coh 0.1245->0.1224 | s1s2 0.625->0.625
Dec02_StageB_P01: lag 671.667->674.438 | s_ncc -0.33137->0.31206 | diag=-0.33137@671.667 | env 0.66028->0.62581 | coh 0.3186->0.3054 | s1s2 0.5882->0.5882
Dec02_StageD_R01: lag 125.854->128.688 | s_ncc -0.31514->0.31111 | diag=-0.31514@125.854 | env 0.65486->0.61776 | coh 0.2955->0.2773 | s1s2 0.7059->0.7059
Dec02_StageD_R02: lag 142.104->144.958 | s_ncc -0.3264->0.3186 | diag=-0.3264@142.104 | env 0.66351->0.63147 | coh 0.2959->0.3024 | s1s2 0.7647->0.7647
Dec02_StageD_R03: lag 139.396->142.229 | s_ncc -0.33265->0.31183 | diag=-0.33265@139.396 | env 0.6716->0.637 | coh 0.2902->0.2811 | s1s2 0.7647->0.7647
Dec02_StageD_R04: lag 143.646->146.479 | s_ncc -0.32888->0.31055 | diag=-0.32888@143.646 | env 0.66988->0.63443 | coh 0.2929->0.2963 | s1s2 0.7647->0.7647
Dec02_StageD_R05: lag 125.917->128.75 | s_ncc -0.32767->0.31979 | diag=-0.32767@125.917 | env 0.67161->0.63932 | coh 0.3057->0.2888 | s1s2 0.7059->0.7059
Dec02_StageD_R06: lag 129.188->132.0 | s_ncc -0.32674->0.31987 | diag=-0.32674@129.188 | env 0.66777->0.63302 | coh 0.2956->0.2906 | s1s2 0.8235->0.8235
Dec02_StageD_R07: lag 125.438->128.271 | s_ncc -0.32936->0.31694 | diag=-0.32936@125.438 | env 0.67604->0.6363 | coh 0.3059->0.2857 | s1s2 0.8235->0.8235
Dec02_StageD_R08: lag 123.708->126.542 | s_ncc -0.33185->0.31401 | diag=-0.33185@123.708 | env 0.67257->0.63623 | coh 0.307->0.299 | s1s2 0.7647->0.7647
Dec02_StageD_R09: lag 158.979->161.812 | s_ncc -0.3259->0.31235 | diag=-0.3259@158.979 | env 0.67014->0.63051 | coh 0.3005->0.281 | s1s2 0.7647->0.7647
Dec02_StageD_R10: lag 138.25->141.062 | s_ncc -0.33006->0.31042 | diag=-0.33006@138.25 | env 0.6691->0.62958 | coh 0.3022->0.2849 | s1s2 0.7647->0.7647
Dec09_P01_Real: lag 162.729->162.729 | s_ncc 0.15737->0.15737 | diag=0.15737@162.729 | env 0.4201->0.4201 | coh 0.0803->0.0803 | s1s2 0.5882->0.5882
```

---

## 4. Verification Results & Live-Path E2E Output

- **Full `.venv` pytest (`--ignore=research/ml/tests/test_pipeline.py`):** **`705 passed, 8 skipped, 2 warnings, 0 failed`** (`210.81 s`)
- **Firmware diff (`git diff main -- firmware/`):** empty (zero edits)

```text
============================= test session starts =============================
platform win32 -- Python 3.11.9, pytest-9.2.0, pluggy-1.7.0
collecting ... collected 9 items

software/tests/test_wp7_final_campaign.py::test_simulate_full_campaign_and_bundle_reopen PASSED [ 11%]
software/tests/test_wp7_final_campaign.py::test_interrupt_and_resume_preserves_completed_steps PASSED [ 22%]
software/tests/test_wp7_final_campaign.py::test_failed_attempt_is_preserved_with_new_id_and_marks_completed_with_failures PASSED [ 33%]
software/tests/test_wp8_thesis_results.py::test_build_thesis_results_simulated_watermark_and_missing_not_measured PASSED [ 44%]
software/tests/test_live_campaign_e2e.py::test_full_live_path_10_steps_and_known_answers PASSED [ 55%]
software/tests/test_live_campaign_e2e.py::test_step_preserves_prior_steps_and_refuses_overwrite PASSED [ 66%]
software/tests/test_live_campaign_e2e.py::test_resume_skips_passed_and_reruns_failed_preflight PASSED [ 77%]
software/tests/test_live_campaign_e2e.py::test_contact_loss_without_enter_never_blocks_and_is_inconclusive PASSED [ 88%]
software/tests/test_live_campaign_e2e.py::test_failed_step_sets_completed_with_failures_and_nonzero_exit PASSED [100%]

======================== 9 passed in 67.12s (0:01:07) =========================
```

---

## 5. Sample Generated `master_results.md` (From Live-Path Known-Answer Test)

| Experiment | Metric | Target | Measured | N | Range | Status | Source File | Git SHA |
|---|---|---|---|---:|---|---|---|---|
| P01_PosA | v1_ncc | >= 0.35 | 0.83335 | 3 | [0.83335, 0.83335] | MEASURED | step_summary.json | ae90ac0 |
| P01_PosA | v2_signed_ncc | >= 0.35 | 1.0 | 3 | [1.00000, 1.00000] | MEASURED | step_summary.json | ae90ac0 |
| P01_PosA | v2_coherence_20_250 | >= 0.40 | 0.9975 | 3 | [0.9975, 0.9975] | MEASURED | step_summary.json | ae90ac0 |
| P01_PosA | v2_s1_s2_matched_fraction | >= 0.70 | 1.0 | 3 | [1.0000, 1.0000] | MEASURED | step_summary.json | ae90ac0 |
| P01_PosA | v2_lag_ms | Report causal lag | 150.0 | 3 | [150.00, 150.00] | MEASURED | step_summary.json | ae90ac0 |
| P01_PosB | v1_ncc | >= 0.35 | 0.83335 | 3 | [0.83335, 0.83335] | MEASURED | step_summary.json | ae90ac0 |
| P01_PosB | v2_signed_ncc | >= 0.35 | 1.0 | 3 | [1.00000, 1.00000] | MEASURED | step_summary.json | ae90ac0 |
| P01_PosB | v2_coherence_20_250 | >= 0.40 | 0.9975 | 3 | [0.9975, 0.9975] | MEASURED | step_summary.json | ae90ac0 |
| P01_PosB | v2_s1_s2_matched_fraction | >= 0.70 | 1.0 | 3 | [1.0000, 1.0000] | MEASURED | step_summary.json | ae90ac0 |
| P01_PosB | v2_lag_ms | Report causal lag | 150.0 | 3 | [150.00, 150.00] | MEASURED | step_summary.json | ae90ac0 |
| Sweep_20_500Hz | mean_coherence_20_500 | >= 0.50 | 0.9576 | 3 | [0.9576, 0.9576] | MEASURED | sweeps_3x.json | ae90ac0 |
| Repeatability_10x | rms_20_500hz_mean | Report mean | 0.06038016 | 10 | N/A | COMPUTED | repeat10_summary.json | ae90ac0 |
| Repeatability_10x | rms_20_500hz_sd_ddof1 | Report ddof=1 SD | 0.00636444 | 10 | N/A | COMPUTED | repeat10_summary.json | ae90ac0 |
| Repeatability_10x | rms_20_500hz_cv_pct | Report % CV | 10.5406 | 10 | N/A | COMPUTED | repeat10_summary.json | ae90ac0 |
| Contact_Loss_3x | loss_to_contact_rms_ratio | < 0.70 (marked window) | NOT_MEASURED | 0 | N/A | INCONCLUSIVE | contact_loss_3x_report.json | ae90ac0 |
| Mains_50Hz_R0-T0 | prominence_50hz_db | Notch OFF, 4s Welch | 47.463 | 3 | range=0.0 dB | COMPUTED | mains_layouts_capture.json | ae90ac0 |
| Mains_50Hz_R1-T0 | prominence_50hz_db | Notch OFF, 4s Welch | 79.488 | 3 | range=0.0 dB | COMPUTED | mains_layouts_capture.json | ae90ac0 |
| Mains_50Hz_R1-T1 | prominence_50hz_db | Notch OFF, 4s Welch | 47.463 | 3 | range=0.0 dB | COMPUTED | mains_layouts_capture.json | ae90ac0 |
| Quality_Detection_Digital | per_class_recall_fpr | Parent-split eval | NOT_MEASURED | 0 | N/A | NOT_MEASURED | quality_detection.json | ae90ac0 |
| WS_Voltage_Oscilloscope | vmin_vmax_v | 0-3.3 V logic | NOT_MEASURED | 0 | N/A | NOT_MEASURED | ws_voltage_manual.json | ae90ac0 |
| E2E_Latency | marker_latency_ms | External marker required | NOT_MEASURED | 0 | N/A | NOT_MEASURED | e2e_latency_report.json | ae90ac0 |
| E2E_Latency | host_observed_lag_ms | Software timing only | -473.903 | 10 | range=5.478 | HOST_LAG_ONLY | e2e_latency_report.json | ae90ac0 |
| Endurance_30min_SingleSession | samples_received | 86,400,000 samples / 0 drops | 12032 | 1 | gaps=0, crc=0 | PASSED | endurance_manifest.json | ae90ac0 |

*(Note: `host_observed_lag_ms` is negative in the fast fake-engine test because frames streamed faster than real-time; it is strictly labeled `HOST_LAG_ONLY` while `marker_latency_ms` stays `NOT_MEASURED`.)*

---

## 6. Pending Items, Advisor Question & Uncertainties

- **Single-session 30-min `G3 1.2.0` endurance manifest:** **Ozan'dan bekleniyor** (only the Dec 9 `1,111.063 s` run with 25 gaps and 1 CRC exists locally).
- **WP9 / Item 16 GUI Walkthrough (`DEMO_RUNBOOK.md §1B`):** **`KISMİ`** — Chrome remote debugging (`chrome://inspect/#remote-debugging`, `DevToolsActivePort`) is not enabled on this machine.
- **GitHub Actions CI:** Previous run `52819912172` stayed `QUEUED` with 0 steps started for 20+ minutes (same runner-queue behavior seen on PR #52). Status of the newly pushed run is tracked in PR #53.
- **`cargo` / Rust toolchain:** Not installed locally; Tauri Rust code untouched.
- **Advisor Question:** Should `config/p01_eval_v2.json` (`20–500 Hz`, `0.6 s` trim, `[0, 1200] ms` causal window, pilot-calibrated fixed polarity, v1 thresholds preserved) be adopted as the official P01 rule?
- **Merged Branches:** `58` remote branches already merged into `main` (none deleted). Tag recommendation after merge: `v1.0.0-sem1-software-closeout`.
