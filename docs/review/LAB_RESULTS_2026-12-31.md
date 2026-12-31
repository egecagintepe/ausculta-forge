# Laboratuvar Deney Sonuçları ve Doğrulama Raporu (2026-12-31)

Bu rapor, 2026-12-31 tarihinde öğretim üyeleri eşliğinde gerçekleştirilen yeni deney setinin ham verilerinin kaydedilmesi, istatistiksel hesaplamalarının doğrulanması ve özet değerlendirmesini içerir.

Tüm yapılandırılmış ham veriler ve analiz betiği şu klasör altında arşivlenmiştir:
- `experiments/lab_results_20261231/`
- Hesaplanan metrik özeti: `experiments/lab_results_20261231/computed_metrics_summary.json`
- Analiz betiği: `experiments/lab_results_20261231/analyze_lab_results.py`

---

## 1. Genel PCM Kontrolü (`LAB_pcm_check.json`)

| Parametre | Değer |
|---|---:|
| Dosya sayısı | 54 |
| Kalibrasyon eşiği (PCM'den) | `0.04489` |
| PCM tahmin uyumu | 24 |
| PCM PCG vuruş sayısı uyumu | 6 |

---

## 2. D06 — Pozisyon Özeti, Sessiz Referans, Olay Eşleşmeleri ve Sınırsız Tanısal Sonuçlar

### 2.1 Pozisyon Özeti (`LAB_position_summary.csv`)

| Pozisyon | Kod | Signal RMS | Quiet RMS | Raporlanan Ratio (dB) | Hesaplanan $20\log_{10}(\text{sig}/\text{quiet})$ | NCC | COH | Hits | Oran | MAE (ms) | Peak | Near (%) | Lag (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A1 | QA1 | 0.003316 | 0.000727 | 13.18 | 13.18 | 0.4517 | 0.2597 | 12/16 | %75.0 | 6.69 | 0.0818 | 0.0 | 13.79 |
| A2 | QA2 | 0.004141 | 0.000742 | 14.93 | 14.93 | 0.6137 | 0.3864 | 14/16 | %87.5 | 4.01 | 0.0967 | 0.0 | 14.33 |
| A3 | QA3 | 0.004030 | 0.000847 | 13.54 | 13.55 | 0.5696 | 0.3984 | 14/16 | %87.5 | 4.90 | 0.1411 | 0.0 | 14.42 |
| B1 | QB1 | 0.001561 | 0.000706 | 6.89 | 6.89 | 0.2168 | 0.0452 | 12/16 | %75.0 | 25.35 | 0.0997 | 0.0 | -2.56 |
| B2 | QB2 | 0.002774 | 0.000746 | 11.41 | 11.41 | 0.0668 | 0.0133 | 14/16 | %87.5 | 5.29 | 0.0851 | 0.0 | 26.10 |
| B3 | QB3 | 0.002540 | 0.000708 | 11.10 | 11.10 | 0.2578 | 0.0583 | 12/16 | %75.0 | 5.30 | 0.1005 | 0.0 | 24.25 |

**Grup Ortalamaları:**
- **A grubu (A1–A3):** Ort. Ratio `13.88 dB`, Ort. NCC `0.5450`, Ort. COH `0.3482`, Toplam Hits `40/48 (%83.33)`, Ort. MAE `5.20 ms`, Ort. Lag `14.18 ms`.
- **B grubu (B1–B3):** Ort. Ratio `9.80 dB`, Ort. NCC `0.1805`, Ort. COH `0.0389`, Toplam Hits `38/48 (%79.17)`, Ort. MAE `11.98 ms`, Ort. Lag `15.93 ms`.
- **Genel Toplam Hits:** `78/96 (%81.25)`.

### 2.2 Sessiz Referans (`LAB_quiet.csv`)

| Kod | Full RMS | Steady RMS | Steady (dB) | Peak | Near (%) |
|---|---:|---:|---:|---:|---:|
| QA1 | 0.002702 | 0.000729 | -62.75 | 0.0886 | 0.0 |
| QA2 | 0.004155 | 0.000741 | -62.60 | 0.1403 | 0.0 |
| QA3 | 0.003100 | 0.000844 | -61.47 | 0.0967 | 0.0 |
| QB1 | 0.002353 | 0.000705 | -63.04 | 0.0750 | 0.0 |
| QB2 | 0.003906 | 0.000743 | -62.58 | 0.1305 | 0.0 |
| QB3 | 0.004142 | 0.000709 | -62.99 | 0.1315 | 0.0 |

- **Ortalama Steady RMS:** `0.000745` (`-62.55 dB`), Standart Sapma: `0.000051`.

### 2.3 Olay Eşleşmeleri (`data/D06/LAB_event_matches.csv`)

| Pozisyon | Tespit | Eksik Olaylar |
|---|---:|---|
| A1 | 12/16 | 3, 6, 11, 16 |
| A2 | 14/16 | 4, 16 |
| A3 | 14/16 | 1, 4 |
| B1 | 12/16 | 5, 10, 13, 16 |
| B2 | 14/16 | 9, 16 |
| B3 | 12/16 | 3, 7, 9, 16 |

### 2.4 Sınırsız Tanısal Sonuçlar (`data/D06/LAB_diagnostic_only_unbounded.csv`)

| Pozisyon | Ratio (dB) | NCC | COH | Hits | MAE (ms) | Lag (ms) | Eşik Altı Bayrakları |
|---|---:|---:|---:|---:|---:|---:|---|
| A1 | 13.18 | 0.4517 | 0.2597 | 12/16 (%75.0) | 6.69 | 13.79 | `COH` |
| A2 | 14.93 | 0.6137 | 0.3864 | 14/16 (%87.5) | 4.01 | 14.33 | `COH` |
| A3 | 13.54 | 0.5696 | 0.3984 | 14/16 (%87.5) | 4.90 | 14.42 | `COH` |
| B1 | 6.89 | 0.2379 | 0.0734 | 9/14 (%64.29) | 16.42 | -980.79 | `LEVEL+NCC+COH+EVENT` |
| B2 | 11.41 | 0.2996 | 0.0841 | 8/8 (%100.0) | 21.89 | -4014.29 | `LEVEL+NCC+COH` |
| B3 | 11.10 | 0.3770 | 0.1368 | 10/14 (%71.43) | 18.48 | -985.96 | `LEVEL+COH` |

---

## 3. D07/08 — Şebeke Gürültüsü / Mains ve WS Voltaj Ölçümü

### 3.1 Koşul Bazlı Ortalamalar ve Zayıflama Doğrulaması (`LAB_mains.csv`)

| Koşul | Ölçek | Beklenen Δ (dB) | Ort. Steady RMS | Ort. PSD50 (dB) | Ort. PSD100 (dB) | Ort. PSD150 (dB) | Δ50 vs R0-T0 | Δ100 vs R0-T0 | Δ150 vs R0-T0 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| R0-T0 | 1.00 | 0.00 | 0.000745 | -71.55 | -69.68 | -71.28 | 0.00 | 0.00 | 0.00 |
| R1-T0 | 0.64 | -3.88 | 0.000707 | -75.23 | -73.62 | -75.06 | -3.68 | -3.94 | -3.78 |
| R1-T1 | 0.46 | -6.74 | 0.000693 | -77.89 | -76.52 | -77.76 | -6.33 | -6.84 | -6.48 |

Ölçek faktörlerine karşılık gelen teorik dB zayıflamaları ($20\log_{10}(\text{scale})$) ile ölçülen PSD farkları 50/100/150 Hz harmoniklerinin tamamında tutarlıdır.

### 3.2 WS Voltaj Manuel Ölçümü (`supplement_from_eee495/D07_08/ws_voltage_manual.json`)

- `ws_v_min`: `-2.3 V`
- `ws_v_max`: `4.93 V`
- `vpp_v`: `7.23 V`
- Prob: `10x`, kısa-toprak yaylı klips (short-ground spring clip)

---

## 4. D11 — Gecikme / Latency

| Kaynak | n | Ortalama (ms) | Medyan (ms) | Std (ms) | Min (ms) | Max (ms) | Not |
|---|---:|---:|---:|---:|---:|---:|---|
| `LAB_latency_summary.json` / `e2e_latency_report.json` | 10 | 11.43 | 11.40 | 1.11 | 10.24 | 13.82 | Marker düzeltmesi: 0.8 ms (±0.1 ms), aralık genişliği: 3.58 ms |
| `data/D11/LAB_latency.csv` (marker) | 10 | 0.821 | — | 0.043 | 0.763 | 0.876 | — |
| `data/D11/LAB_latency.csv` (aux→pc toplam) | 10 | 11.476 | 11.604 | 0.535 | 10.589 | 12.149 | — |
| `supplement_from_eee495/D11/latency_measurements.csv` | 10 | 11.43 | 11.41 | 1.11 | 10.24 | 13.82 | Tekil değerler ±0.15 ms |

---

## 5. D12 — Çerçeve Sayacı ve 30 Dakika Dayanıklılık Testi

### 5.1 10s Çerçeve Sayacı (`LAB_10s_frame_counter_example.csv`)

| Senaryo | Frame | Sample | Gap | Max dt (µs) | Regresyon | Kayıp (%) | Doğrulama |
|---|---:|---:|---:|---:|---:|---:|---|
| `nominal` | 1875 | 480000 | 0 | 5334 | 0 | 0.0 | $48000 \times 10 / 256 = 1875$ |
| `missing_frame_901` | 1874 | 479744 | 1 | 10666 | 0 | 0.0533 | $1/1875 = \%0.0533$ |

### 5.2 30 Dakika Dayanıklılık Testi (`supplement_from_eee495/D12/endurance_manifest.json`)

- **Firmware:** `G3 1.2.0`
- **Süre:** `1800.0 s` (30 dk) @ `48000 Hz`
- **Alınan sample / frame:** `86,400,000` sample / `337,500` frame (beklenen ile birebir eşit)
- **Sequence gap:** `0`, **CRC hatası:** `0`, **Duplicate frame:** `0`, **Dropped sample:** `0`
- **DMA/ring overflow:** `0`, **USB partial/timeout/disconnect:** `0`
- **Stop ACK:** alındı (`stop_reason: 0`, `error_code: 0`)

---

## 6. D13 — Kalibrasyon ve Kalite Algılama

### 6.1 Kalibrasyon Eşiği (`LAB_calibration.csv`)

- `CAL_clean` (4 dosya): `[0.00505, 0.00526, 0.00665, 0.00715]`, ort. `0.00603`, maks. `0.00715`
- `CAL_hum` (4 dosya): `[0.08263, 0.16021, 0.22229, 0.41414]`, ort. `0.21982`, min. `0.08263`
- Orta nokta eşiği: $(0.00715 + 0.08263) / 2 = \mathbf{0.04489}$ (raporlanan ve PCM kontrol eşiği ile birebir eşleşmektedir).

### 6.2 Kalite Algılama Performansı (`LAB_quality_detection.json` & `LAB_test_predictions.csv`)

| Sınıf | Toplam | Doğru Sınıf | Uyarı Verilen | Uyarısız | Not |
|---|---:|---:|---:|---:|---|
| `clean` | 6 | 6/6 | 0 | 6 | Yanlış pozitif yok |
| `clip` | 6 | 6/6 | 6 | 0 | Peak `1.0`, tümü yakalandı |
| `hum` | 6 | 5/6 | 5 | 1 | `T_hum_1` (hum `0.0382` < eşik `0.04489`) kaçırıldı |
| `loss` | 6 | 4/6 | 4 | 2 | `T_loss_5` ve `T_loss_6` `clean` tahmin edildi |

- **Genel Doğruluk (Accuracy):** `21/24 (%87.50)`
- **Bozuk Dosya Yakalama Oranı (Recall):** `15/18 (%83.33)`
- **Yanlış Pozitif Oranı (FPR):** `0/6 (%0.00)`

---

## 7. Görseller ve Ham WAV Envanteri (`Yeni klasör (8)`)

Kaynak klasörde toplam **149 dosya** (`83.74 MB`) doğrulanmıştır: **86 `.wav`** (`9,644–1,440,044` byte), **38 `.json`**, **17 `.csv`** ve **8 `.jpeg`** görsel.

Görseller içeriklerine uygun ve açık etiketli dosya adlarıyla `experiments/lab_results_20261231/photos/` altına kopyalanmıştır:

| Orijinal Ad | Yeni Dosya Adı | Durum / İçerik Notu |
|---|---|---|
| `p1.jpeg` | `01_sweep_20_500hz_NOT_MEASURED.jpeg` | `NOT_MEASURED` (20–500 Hz sweep frekans yanıtı grafiği boş) |
| `p2.jpeg` | `02_repeat_stability_10x_NOT_MEASURED.jpeg` | `NOT_MEASURED` (10 tekrar kararlılık grafiği boş) |
| `p3.jpeg` | `03_oscilloscope_aux_to_pc_latency_SIMULATED_FIXTURE.jpeg` | **`[SIMULATED FIXTURE]`** etiketli AUX→PC gecikme osiloskop görüntüsü (Δt = 11.40 ms) |
| `p4.jpeg` | `04_valid_measurement_coverage_SIMULATED.jpeg` | **`[SIMULATED]`** etiketli geçerli ölçüm kapsam çubuk grafiği |
| `p5.jpeg` | `05_contact_loss_rms_NOT_MEASURED.jpeg` | `NOT_MEASURED` (temas kaybı RMS grafiği boş) |
| `p6.jpeg` | `06_latency_repeat_distribution.jpeg` | Host-observed gecikme tekrar dağılımı histogramı (software timing only) |
| `p7.jpeg` | `07_mains_50hz_spectrum_by_layout.jpeg` | 50 Hz şebeke gürültüsü spektrumu (`R0-T0`, `R1-T0`, `R1-T1`, Notch OFF) |
| `p8.jpeg` | `08_p01_ref_vs_captured_waveform_syn_exp06_pos_a_p01_r01.jpeg` | P01 referans vs yakalanan dalga formu (`syn_exp06_pos_a_p01_r01`) |

> [!NOTE]
> Toplam 86 adet `.wav` dosyası git deposunu şişirmemek için doğrudan commit edilmemiş, yerel kaynak klasörde (`Yeni klasör (8)`) korunmuştur. Arşivlemek için GitHub Release veya paylaşılan Drive bağlantısı önerilir.

