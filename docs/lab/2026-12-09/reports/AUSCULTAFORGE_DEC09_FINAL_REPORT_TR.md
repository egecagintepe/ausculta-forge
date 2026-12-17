# AUSCULTAFORGE — 9 ARALIK 2026 FİZİKSEL OPERASYON KAPANIŞI VE KAPSAMLI MÜHENDİSLİK RAPORU

**Tarih:** 9 Aralık 2026  
**Depo / Dal:** `egecagintepe/ausculta-forge` (`main`)  
**Ekip ve Modül Sahipliği:**  
- **Module A (Kaan):** Fantom, stetoskop, akustik kuplaj, PAM8403 / exciter fiziksel düzeneği ve ölçüm protokolü  
- **Module B (Ozan):** ESP32-S3, INMP441 I²S donanımı, G2/G3 firmware doğrulaması ve osiloskop saat ölçümleri  
- **Module C (Ege):** Host yazılımı, protokol uyumluluğu, DSP optimizasyonu, AI değerlendirmesi, testler ve dokümantasyon  

---

## 1. FİZİKSEL OPERASYON KAPANIŞI VE GÜVENLİ KAPATMA

Bugünkü fiziksel laboratuvar kampanyası tamamlanmış olup tüm ham WAV dosyaları yerel olarak korunmuş ve SHA-256 bütünlük doğrulamaları yapılmıştır ([dec09_evidence_sha256_manifest.csv](file:///c:/Users/Ege%20Çağın/Downloads/AuscultaForge_Lab_Delivery_20261125/ausculta-forge/docs/lab/2026-12-09/reports/dec09_evidence_sha256_manifest.csv)).

### 1.1. Temas Kaybı (Contact Loss) Deneyi — Senkronizasyon ve Dedektör İncelemesi
- **Oturum:** `session_20261209_100222_fe57d51f` (`0` CRC hatası, `0` paket kaybı, `SHA-256: 6edeaf3370abfd26ebe3b096ccc44b633b9c33946d560d72c1afda48d9ab153e`)
- **Fiziksel Gözlem (`PASS`):** `1–3 sn` normal temas RMS `0,002772 FS` iken `3,2–4,8 sn` aralığında `0,001876 FS` düzeyine (`%32,3` enerji düşüşü, oran `0,6768`, `contact_drop_observed: true`) inmiştir.
- **Geri Sayım / Buffering Kök Nedeni:** `run_contact_loss_guided.py` betiği `Start-Process powershell` ile yeni bir pencerede başlatıldığında Python/SciPy import gecikmesi (~2–3 sn) ve `_run_countdown()` iş parçacığının sürekli sayaç yerine yalnızca 4 ayrık satır (`0s, 3s, 5s, 10s`) basması nedeniyle komutlar operatörlere neredeyse aynı anda ulaşmıştır. Gerçek 1 saniyelik RMS zaman çizelgesi (`q01_contamination_and_contact_timeline.json`) müdahalenin yaklaşık 1–2 sn kayarak `4–6 sn` aralığında (`4s: 0,011440 FS` kaldırma darbesi, `5–6s: 0,002092–0,001776 FS` düşük temas, `7–9s: 0,1066–0,0969 FS` yeniden temas) gerçekleştiğini göstermektedir.
- **Sonuç:** Gerçek müdahale zamanları kesin değildir ve laboratuvar ortam gürültüsü yüksektir; bu nedenle **fiziksel temas kaybı ve kayıt bütünlüğü `PASS`**, **otomatik dedektör doğrulaması (`offline_calibrated_intersects_cue: false`) ise `INCONCLUSIVE`** olarak kaydedilmiştir.

### 1.2. Q01 Ortam Kirlenmesi İncelemesi
2 Aralık'taki temiz laboratuvar (`QUIET_V3` = `0,000753 FS`) ile kıyaslandığında, 9 Aralık `Q01 OFF (3×30s)` ve `Q01 ON (3×30s)` kayıtlarının tamamında (`1.440.000` örnek/kayıt, `0` CRC, `0` gap) `300–3400 Hz` konuşma bandında medyanın `>2,5×` üzerinde ani pikler tespit edilmiştir (`q01_off_1..3` kararlı 20–500 Hz RMS: `0,005277–0,008054 FS`; `q01_on_1..3`: `0,002837–0,003185 FS`). Bu kayıtlar temiz sessiz referans olarak kullanılamaz ve konuşma içeren ham WAV dosyaları GitHub'a yüklenmeyecektir.

### 1.3. Güvenli Kapatma Kontrol Listesi (Tamamlandı)
1. 5 V DC Güç Kaynağı / PAM8403 `OFF` konumuna alındı ve ayrıldı.
2. Laptop 3,5 mm AUX kablosu çıkarıldı.
3. ESP32-S3 USB (`COM10`) bağlantısı kesildi.
4. Stetoskop, INMP441 ve silikon fantom mekanik gerilim olmadan toplandı.

---

## 2. BOYLAMSAL ANALİZ (25 KASIM, 2 ARALIK, 9 ARALIK — W05–W12)

| Hafta / Alan | Bulgu ve Ölçülen Değerler | Durum (Akademik / Katı Mühendislik) |
| :--- | :--- | :--- |
| **W05 (Gürültü & Taban)** | 2 Ara OFF `0,000568–0,000816 FS`, ON `0,000722–0,000959 FS`; 9 Ara OFF `0,005277–0,008054 FS`, ON `0,002837–0,003185 FS` | `ACADEMIC_PASS` / `PARTIAL` (9 Ara kalabalık ortam) |
| **W06 (Göreli Kazanç & Bant)** | Sweep `20–500 Hz` göreli `\|H(f)\|` 100 Hz'e göre: `<75 Hz` `-10,5..-14,2 dB` zayıflama, `300–500 Hz` `+7,7..+14,4 dB` vurgu | `ACADEMIC_PARTIAL_RELATIVE_ONLY` (Elektriksel `H1(f)` ve analog SPL ölçülmedi) |
| **W07 (Fantom & Aktarım)** | Silikon fantom + 12 Ω exciter + PAM8403 + stetoskop kuplajı fiziksel aktarım kanıtlandı | `ACADEMIC_PASS` |
| **W08 (Dayanıklılık & Saat)** | Kümülatif `30,50 dk` (`87.828.224` örnek), 12 dk kesintisiz `0` CRC / `0` gap (`PASS`), toplam kayıp `%0,0073` (`25/343.104` paket). Osiloskop: `BCLK 3,07–3,08 MHz`, `WS 47,994–48,008 kHz`, `64×` oran (`PASS`); aktif WS `-2,30..+4,93 V` (`INCONCLUSIVE`); E2E gecikme `NOT_MEASURED` | `ACADEMIC_PASS_SUBCRITERIA` / Kesintisiz 30 dk `FAIL` |
| **W09 (P01 PCG Aktarımı)** | 2 Ara `PCG_V2` SNR `15,48 dB`; 9 Ara `trial_20261209_095843_7ccc5f` (`0` CRC, `0` drop, `NCC=0,0064`, `Coh=0,0907`, `SNR=-2,5 dB`, `S1/S2=%58,8`) | `ACADEMIC_PARTIAL` / `PHYSICAL_GATE_INCONCLUSIVE` |
| **W10 (DSP & AI Kalite)** | Klasik DSP + `HeartQC`/`HeartClean`/`HeartSeg`/`AST LoRA Seed 51` fiziksel WAV'larda test edildi | `ACADEMIC_PASS_WITH_AI_LIMITATIONS` |
| **W11 (USB Stres & Tekrar)** | G2 USB stres: `0/20 ms` `PASS`, `100 ms` (`4` gap, `1` CRC), `500 ms` (`72` gap), `RECOVERY` `PASS`; 2 Ara 10 tekrar | `ACADEMIC_PASS` |
| **W12 (50 Hz Girişim)** | 2 Ara ON: `50 Hz +13,79..+15,39 dB`, `100 Hz +21,9..+26,9 dB`, `150 Hz +24,3..+26,7 dB`; 9 Ara ON: `50 Hz +17,07..+20,74 dB` | `ACADEMIC_PASS` (Doğal OFF/ON; kontrollü şebeke enjeksiyonu `NOT_EXECUTED`) |

**Eksik Analog / Fiziksel Ölçümler:** Elektriksel `H1(f)` referansı, kalibreli analog SPL, ikinci transdüser karşılaştırması ve gerçek akustik E2E gecikme (`NOT_MEASURED`).

---

## 3. DSP OPTİMİZASYONU VE YAPAY ZEKÂ (`auscultaforge_research_models_v1.zip`)

- **Paket Doğrulama:** `auscultaforge_research_models_v1.zip` (`347.844.309` bayt, `SHA-256: e05e43c68c3d80730ada0af85b87c3c427acc6a282d7ab678f803f43cf13a1f5`) açıldı ve `MANIFEST.json` içindeki **11/11** dosyanın SHA-256 özeti doğrulandı. Ayrı `.venv_ml` ortamı (`PyTorch 2.15.0+cpu`, `Transformers 5.27.0`) kuruldu.
- **Bugünkü P01 Neden 2 Aralık'tan Kötüydü?** 9 Aralık `Q01_ON_1` kararlı 20–500 Hz gürültü tabanı (`0,003185 FS`), 2 Aralık `Stage A ON` (`0,000722–0,000959 FS`) tabanından **3,3–4,4× daha yüksektir**. Sabit oynatma seviyesinde bu durum kararlı-pencere SNR'yi `-2,63 dB` düzeyine düşürmüştür (2 Ara `PCG_V2`: `15,48 dB`). Tam-pencere (`0–10 sn`) `15,34 dB` görünmesi yalnızca `t < 1 sn` I²S başlangıç geçici darbesinden kaynaklanmaktadır.
- **Klasik DSP Sonuçları ([w09_w10_p01_dsp_comparison.csv](file:///c:/Users/Ege%20Çağın/Downloads/AuscultaForge_Lab_Delivery_20261125/ausculta-forge/docs/lab/2026-12-09/reports/w09_w10_p01_dsp_comparison.csv)):**
  - `Nov25_Cardboard_P01`: `raw` → `bp_notch_spectral` ile `|NCC|` `0,2229 → 0,3704`, zarf NCC `0,6443 → 0,9379`, kararlı SNR `23,47 → 32,82 dB`.
  - `Dec02_StageD_Repeat1`: `raw` → `bp_notch_spectral` ile `|NCC|` `0,0248 → 0,1669`, zarf NCC `0,5506 → 0,7099`, kararlı SNR `11,02 → 19,14 dB`.
  - `Dec09_Silicone_P01`: `raw` → `bp_20_250` ile `|NCC|` `0,0178 → 0,0936`, koherens `0,0546 → 0,0921`, normalize RMSE `1,4417 → 1,2756`.
- **AI Model Paketi Bulguları ([dec09_ai_bundle_evaluation.csv](file:///c:/Users/Ege%20Çağın/Downloads/AuscultaForge_Lab_Delivery_20261125/ausculta-forge/docs/lab/2026-12-09/reports/dec09_ai_bundle_evaluation.csv)):**
  - `HeartClean` tüm fiziksel kayıtlarda 4 sn `|NCC|` değerini artırmıştır (`Nov25: 0,0735→0,0800`, `Dec02_StageD: 0,0395→0,0568`, `Dec09_P01: 0,0314→0,0431`, `ContactLoss_1_5s: 0,0440→0,0741`).
  - `HeartQC` ve `AST LoRA Seed 51` gerçek donanım/gürültülü ortamda belirgin alan kayması (domain shift) göstermiştir: `HeartQC` kırpılma olmayan kararlı donanım kayıtlarını `clipping` (`0,56–0,99`) olarak etiketlemiş, `AST Seed 51` ise kalp sesi içermeyen `Q01_ON_1` gürültüsüne `0,6301` puanı vermiştir. Modeller yalnızca araştırma/danışma amaçlıdır.

---

## 4. FIRMWARE, ENDURANCE KÖK NEDENİ VE YAZILIM TESTLERİ

- **30 Dakika (`g3_endurance`) vs 12 Dakika (`g3_endurance_part2_12min`):**
  - 30 dk denemesi `1.111,063 sn` sonunda (`53.268.224` örnek, `208.079` paket) `25` paket boşluğu (`31.584.512→31.586.560` arası `8` paket + `53.183.744→53.188.096` arası `17` paket = `6.400` örnek = `133,33 ms`) ve `seq 208104`'te `1` CRC hatası ile `SessionState.ERROR` durumuna geçerek durmuştur.
  - 12 dk ek kayıt `34.560.000` örnek, `135.000` paket, `0` CRC, `0` boşluk, `0` `usb_partial_write_events` ve `0` `ring_overflow_events` ile `PASSED` olmuştur.
  - İki oturum toplamda `87.828.224` örnek (`30,50 dk`) üretmiştir (`%0,00729` paket kaybı); kesintisiz 30 dk değildir ve iki ayrı oturum olarak belgelenmiştir.
- **Tampon ve USB Throughput Hesabı:** `144.180.000 bayt / 135.000 paket = 1.068 bayt/paket` (`256` örnek/paket @ `48 kHz` → `187,5 paket/sn`, `200.250 bayt/sn ≈ 195,56 KiB/sn ≈ 1,602 Mbps`, paket periyodu `5,333 ms`).
- **G3 Uyumluluk ve Regresyon Testleri:**
  - `software/pcg_app/canonical/session.py` (`SUPPORTED_FIRMWARE_VERSIONS` içine `(1, 2, 0)` eklendi) ve `software/tests/test_g3_firmware_compat.py` (`1 passed`).
  - Ana ortam (`.venv`, `torch` hariç): `665 passed, 8 skipped, 1 failed` (`test_missing_bundle_and_feature_flag_off_preserve_core_app`: `.venv` içinde `torch` olmadığı için `MISSING_ARTIFACT` yerine `DEPENDENCY_MISSING` döndürdü).
  - ML ortamı (`.venv_ml`): `research/ml/tests/test_pipeline.py` → `4 passed`.

---

## 5. GÖRSELLER VE EKLER
- [fig1_w05_w12_noise_and_50hz.png](file:///c:/Users/Ege%20Çağın/Downloads/AuscultaForge_Lab_Delivery_20261125/ausculta-forge/docs/lab/2026-12-09/reports/figures/fig1_w05_w12_noise_and_50hz.png)
- [fig2_w06_w08_sweep_transfer.png](file:///c:/Users/Ege%20Çağın/Downloads/AuscultaForge_Lab_Delivery_20261125/ausculta-forge/docs/lab/2026-12-09/reports/figures/fig2_w06_w08_sweep_transfer.png)
- [fig3_w09_w10_p01_dsp_comparison.png](file:///c:/Users/Ege%20Çağın/Downloads/AuscultaForge_Lab_Delivery_20261125/ausculta-forge/docs/lab/2026-12-09/reports/figures/fig3_w09_w10_p01_dsp_comparison.png)
- [fig4_dec09_contact_loss_and_ai.png](file:///c:/Users/Ege%20Çağın/Downloads/AuscultaForge_Lab_Delivery_20261125/ausculta-forge/docs/lab/2026-12-09/reports/figures/fig4_dec09_contact_loss_and_ai.png)
- [W01_W12_ACADEMIC_AND_ENGINEERING_MATRIX_2026-12-09.csv](file:///c:/Users/Ege%20Çağın/Downloads/AuscultaForge_Lab_Delivery_20261125/ausculta-forge/docs/lab/2026-12-09/reports/W01_W12_ACADEMIC_AND_ENGINEERING_MATRIX_2026-12-09.csv)

---

## 6. TARİHLİ DÜZELTME EKİ (15 ARALIK 2026 ADDENDUM)
- **S1/S2 & Sweep Düzeltmesi:** `analyze_dec09_comprehensive_dsp.py` betiğinde `match_fraction` → `matched_fraction` anahtar hatası giderildi (`Nov25` `raw` %25,0, `bp_20_500` %62,5, `bp_20_250` %93,8, `bp_20_500_notch50` %56,2; `Dec02_StageD_Repeat1` %75,0; `Dec09_P01` %56,2–%62,5), sweep analizi gecikme-hizalı pencereye alındı ve `500 Hz` kenar bandı düşük referans PSD uyarımı (`Pxx < 1e-3 * max`) nedeniyle `unreliable` olarak işaretlendi.
- **2 Aralık Sweep Kayıt Sayısı:** `stage_c_sweeps` klasöründeki 4 kaydın 3'ü resmi kampanya tekrarı (`102909`, `102922`, `102934`), `session_20261202_102841_b10e7b93` ise 28 sn önce alınmış keşif kaydıdır.
- **Orijinal Kanıt:** 9 Aralık ham WAV dosyaları ve resmi kararlar değiştirilmeden korunmuştur.

---

## 7. TARİHLİ DÜZELTME EKİ (17 ARALIK 2026 ADDENDUM)
- **Sweep `H1(f)` Kestiricisi:** Eski `sqrt(Pyy/Pxx)` vekili düşük koherensli (`γ² < 0,5`) bölgelerde kazancı abarttığı için (`300–500 Hz`'de `+7,7..+14,4 dB` ve `460 Hz`'de `+26,8 dB` ön-düzeltme değeri) `H1 = |Pxy/Pxx|` kestiricisi eklendi. `H1` ile 2 Aralık resmi sweep'leri `75 Hz`'de `-0,40..-0,68 dB`, `208,01 Hz`'de `+22,12..+23,41 dB` tepe ve `300–400 Hz`'de düşüş (`-5,24..-12,49 dB`); 9 Aralık sweep'leri ise `75 Hz`'de `-13,01..-13,17 dB` ve `161,13 Hz`'de `+5,54..+6,18 dB` göstermektedir. `Sweep 1`'deki `680–695 ms` gecikme manuel başlatma değil, programatik `winsound` ilk-açılış gecikmesidir.
- **SNR Tanımı & Nov 25:** Raporlanan SNR iki ayrı kayıt arası `(S+N)/N` seviye oranıdır (`20·log10(RMS(capture)/RMS(quiet))`). 9 Aralık `-2,63 dB` değeri `Q01_ON_1` konuşmalı tabanının P01'den yüksek olmasından kaynaklanır; PCG'nin gürültü altında kaldığını kanıtlamaz.
- **AI Düzeltmesi:** `HeartClean` 9 pencerenin 7'sinde 4 sn `|NCC|` artırmış, 2'sinde düşürmüştür (`Dec09_ContactLoss_5_9s: 0,0784→0,0753`, `Clinical_Ref_40058_AV: 0,1777→0,1458`). `.venv_ml` AST parity testi başarısız olduğundan (`2 failed, 2 passed`) fiziksel AST skorları model çıktısı olarak yorumlanamaz.
- **Matris Sütunu:** `Academic_Subcriteria_Status` sütunu `Team_Proposed_Academic_Status` olarak yeniden adlandırıldı ve satır bazlı kurallarla güncellendi.
