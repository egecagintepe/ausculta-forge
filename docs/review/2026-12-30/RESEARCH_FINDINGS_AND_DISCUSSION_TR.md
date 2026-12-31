# AuscultaForge — Araştırma Bulguları, Tartışma ve Dönem I Değerlendirmesi

**Tarih:** 30 Aralık 2026  
**Ders / Proje:** EEE 495 Bitirme Projesi — Dönem I Kapanış Özeti  
**Sorumlu Modüller:** Modül A (Kaan — Donanım/Akustik), Modül B (Ozan — ESP32-S3/I²S/USB), Modül C (Ege — DSP/Yazılım/Entegrasyon)

> [!IMPORTANT]
> **Kanıt Dürüstlüğü ve Kapsam Bildirimi**
>
> - **Repoda doğrulanmış gerçek fiziksel kanıt (`VERIFIED_IN_REPO`):** **Deney 01, 02, 03, 04, 05, 09 ve 10**.
> - **Ekip raporu alındı — ham paket doğrulaması bekleyenler (`PENDING_RAW_PACKAGE`):** **Deney 06, 07–08, 11, 12 ve 13**. Bu deneylerin ham dosyaları `tools/hardware/ingest_final_evidence_zip.py` ile doğrulanmadan `REQUIREMENTS_TRACEABILITY_MATRIX.csv` üzerinde `PHYSICAL_VERIFIED / PASS` olarak değiştirilmez.
> - **Sentetik test fixture'ları** (`synthetic: true`, `not_real_lab_data: true`) yalnızca yazılım regresyon testleri içindir ve **hiçbir bulguda fiziksel ölçüm olarak kullanılmamıştır.**
> - **Gizlilik:** Ortam konuşması içerebilecek **7 adet 9 Aralık `.wav` kaydı** `privacy_flagged` olup GitHub dışında tutulur.
> - **Klinik Uyarı:** AuscultaForge bir öğrenci mühendislik prototipidir; tıbbi tanı amacıyla kullanılamaz.

---

## 1. Yürütücü Özet (Deney 01–13 Sentezi)

1. **Uçtan uca fiziksel akustik zincir doğrulandı:** `AUX → PAM8403 → 12 Ω titreştirici → silikon fantom → stetoskop → INMP441 → ESP32-S3 → USB` hattında `120/240 Hz` kalibrasyon tonu ile gerçek aktarım (**`NCC = 0,36483`**, **koherens = `0,6234`**, kırpılma payı **`22,74–24,39 dB`**) kanıtlandı (`VERIFIED_IN_REPO`).
2. **Mekanik tekrarlanabilirlik güçlü:** Sabit montajda ardışık 10 gerçek PCG kaydında RMS değişim katsayısı **`CV = %1,59`** (`0,002635 ± 0,000042 FS`) ve ortalama S1/S2 eşleşmesi **`%76,47`** elde edildi (`VERIFIED_IN_REPO`).
3. **Ortam gürültüsü oturumlar arası en büyük karıştırıcı değişken:** `PAM8403 ON` kararlı sessizlik tabanı 2 Aralık (`0,000788 FS`) ile 9 Aralık (`0,002997 FS`) arasında **3,80 kat (`+12,89 dB`)** arttı (`VERIFIED_IN_REPO`).
4. **Polarite farkı hizalama doğruluğunu doğrudan etkiledi:** `v2` polarite duyarlı nedensel NCC ile yapılan `15/15` yeniden skorlamada ters polariteli eski kayıtlarda **`~1,4–2,85 ms`** yarım periyot kayması saptandı; bu nedenle pilot polarite kalibrasyonu (`calibrate_polarity_pilot`) zorunlu hale getirildi.
5. **Saat frekansları doğrulandı, gerilim uçları not edildi:** `BCLK = 3,07–3,08 MHz` ve `WS = 47,994–48,008 kHz` değerleri `48 kHz` / `64×` teorisiyle tam uyumludur (`PASS`); ancak aktif WS hattındaki **`-2,30 V` ile `+4,93 V`** aşımı teknik kısıtlama (`INCONCLUSIVE`) olarak korunmaktadır.
6. **Ekip raporunda bildirilen ileri deneyler (`PENDING_RAW_PACKAGE`):** Başlık konumu `B - A = -2,44 dB` (Deney 06), `50 Hz` kablo/referans iyileştirmeleri `-3,85 dB` ve `-2,82 dB` (Deney 07–08), harici marker gecikmesi medyan `11,40 ms` (`n = 10`, Deney 11), `30 dk` tek oturum `0/0` kayıp (Deney 12) ve bozulma algılama `15/18 (%83,3)` (Deney 13) raporlanmıştır; ham paket teslim alındığında otomatik doğrulama betikleriyle kesinleştirilecektir.

---

## 2. Oturumlar Arası Karşılaştırma ve Ortam Gürültüsü Etkisi

| Oturum / Koşul | `20–500 Hz` RMS (FS) | `50 Hz` Belirginlik (dB) | Temel Gözlem |
|---|---:|---:|---|
| **2 Ara — `PAM8403 OFF` (medyan)** | `0,000738` | — | Düşük oda gürültüsü; ilk `0,5 s` açılış geçişi dışlandı |
| **2 Ara — `PAM8403 ON` (medyan)** | `0,000788` | `13,84` | Referans temiz taban (`CV/bağıl sapma %16,5`) |
| **9 Ara — `PAM8403 OFF` (medyan)** | `0,006811` | — | Kalabalık laboratuvar gürültüsü (`privacy_flagged`) |
| **9 Ara — `PAM8403 ON` (medyan)** | `0,002997` | `17,07–20,74` | 2 Ara `ON` medyanının **3,80 katı** (`+12,89 dB`) |

**Bilimsel Yorum:** 9 Aralık oturumunda P01 aktif/sessiz oranının `-2,63 dB` çıkmasının ana nedeni akustik yolun bozulması değil, sessiz tabanın **`+12,89 dB`** yükselmesidir (`11,02 - 12,89 = -1,87 dB`; kalan `0,76 dB` fark `30 s` sessiz kaydın kırpılma uzunluğundan kaynaklanır). Buna ek olarak, Windows ana ses seviyesinin tüm 2 Aralık deneylerinde **`%100`** olduğu operatör tarafından sonradan doğrulanmıştır; erken analizlerdeki `%5–10` varsayımı geçersiz sayılmış ve bu düzeltme tüm türetilmiş raporlara işlenmiştir.

---

## 3. Polarite Duyarlı `v2` Yeniden Skorlama Bulguları (15/15 Kayıt)

`PR #53` (`4a9ce7b`) kapsamında `compute_causal_ncc_alignment_v2` algoritması `argmax(|NCC|)` yerine `argmax(p · NCC)` (varsayılan `p = +1`) yapısına geçirildiğinde 15 eski kaydın tamamı yeniden skorlandı (`docs/review/p01_v1_v2_rescore.{csv,json}`):

- **25 Kasım (`Nov25_Cardboard_P01`):** Gecikme `143,167 → 141,750 ms` (`-1,42 ms`), işaretli NCC `-0,62481 → +0,43407`, S1/S2 eşleşmesi `%70,59` (sabit).
- **2 Aralık Stage D (`R01–R10`):** Tüm 10 tekrarda gecikme sistematik olarak **`+2,81 .. +2,85 ms`** kaydı (yarım periyot ters polarite imzası); işaretli NCC `-0,315..-0,333` bandından `+0,310..+0,320` bandına döndü; S1/S2 eşleşmeleri (`%70,59–%82,35`) değişmedi.
- **9 Aralık (`Dec09_P01_Real`):** Polarite zaten `+1` yönünde olduğundan gecikme (`162,729 ms`), işaretli NCC (`0,15737`), koherens (`0,0803`) ve S1/S2 (`%58,82`) tamamen sabit kaldı.

**Sonuç:** Fiziksel akustik/elektriksel zincirdeki sabit bir faz terslenmesi (`180°`), mutlak tepe araması kullanıldığında zararsız görünse de işaretli NCC ve gecikme tahmininde milisaniye düzeyinde yanlılık üretir. Bu nedenle her fiziksel kampanyanın 1. adımında pilot polarite kalibrasyonu uygulanır.

---

## 4. Akustik Kuplaj, Yerleşim Duyarlılığı ve Temas Kaybı

- **Deney 03 (`H1(f)` Tarama):** 2 Aralık'ta 3 taramada tepe frekansı tam tekrarlanabilir şekilde **`208,01 Hz`** (`koherens medyan 0,3955`) ölçüldü; 9 Aralık'ta ortam gürültüsü nedeniyle 2. taramada `49,80 Hz` şebeke tepesi baskın hale geldi ve medyan tepe `161,13 Hz`'e (`koherens medyan 0,3335`) kaydı. `500 Hz` civarındaki düşük uyarım enerjisi nedeniyle `-3 dB` bant sınırı çıkarılmadı.
- **Deney 05 (`10×` Sabit Montaj):** `CV = %1,59` sonucu, başlık/hortum/poşet kuplaj sabit kaldığında kısa vadeli ölçüm kararlılığının yüksek olduğunu gösterir.
- **Deney 06 (`Pos A / Pos B`, `PENDING_RAW_PACKAGE`):** Raporlanan `-2,44 dB` fark (`A: 13,54 dB`, `B: 11,10 dB`) ve koherens düşüşü (`0,386 → 0,045`), stetoskop diyafram yerleşiminin `20–250 Hz` enerji aktarımını belirgin biçimde etkilediğine işaret eder. Ham WAV doğrulaması beklenmektedir.
- **Deney 09 (Temas Kaybı, `VERIFIED_IN_REPO`):** 9 Aralık fiziksel kaldırma deneyinde RMS **`%67,7`** düzeyine düştü (`0,002772 → 0,001876 FS`). Bölüm 6'daki analitik model (`k ≈ 0,66`, `L ≈ 14 dB`) bu oranın gürültülü laboratuvar ortamından beklendiğini doğrular. Kontrollü zayıflatma değerlendirmesinde **`21/24 (%87,5)`** olay yakalandı.

---

## 5. Donanım ve Yazılım Bütünlüğü (I²S, USB, Testler, ML)

- **Deney 10 (`VERIFIED_IN_REPO`):** Osiloskop frekans doğrulaması (`BCLK 3,07–3,08 MHz`, `WS 47,994–48,008 kHz`) nominal `3,072 MHz / 48 kHz` ile uyumludur. Aktif WS hattındaki **`-2,30 V .. +4,93 V`** (`Vpp 7,24 V`) aşımı, prob topraklama/yansıma kaynaklı olabilir; yüksek hızlı dijital kenar bütünlüğü açısından `INCONCLUSIVE` notu korunur ve Dönem II'de kısa toprak yayı / seri sönümleme direnciyle yeniden ölçüm önerilir.
- **Deney 12 (Dayanıklılık, `PENDING_RAW_PACKAGE`):** Repodaki doğrulanmış 9 Aralık oturumları iki ayrı parçadan oluşur: ilk `1.111 s` oturum (`25` gap, `1` CRC — kesintili) ve ek `12 dk` oturum (`0` gap, `0` CRC). Ekip raporunda bildirilen **`30 dk` kesintisiz `0/0`** sonucu, yalnızca tek oturumlu **`86.400.000` örnek / `337.500` çerçeve** `endurance_manifest.json` dosyası `validate_endurance_manifest.py` betiğinden `PASS` alırsa resmi kabul olarak işlenecektir.
- **Yazılım Regresyonu (`PR #53`, `feature/semester-1-final @ 9f0a34a`):**
  - Ana `.venv` paketi: **`705 passed, 8 skipped, 2 warnings, 0 failed`** (`WP1–WP11`, yinelenen çerçeve reddi `B-OPEN-01`, `10` adımlı canlı yol E2E + bilinen cevap testleri).
  - İçe alma hattı (`tools/hardware/ingest_final_evidence_zip.py`): **`6 passed, 0 failed`**.
  - `WP9` (masaüstü arayüzü): `@google/genai` temizlendi, `lint + 10 tsx suite + vite build` geçti; Chrome remote debugging (`DevToolsActivePort`) bulunmadığından görsel ekran görüntüsü turu `KISMİ` bırakıldı.
- **Araştırma ML Ortamı (`.venv_ml`):** `HeartClean`, `HeartQC`, `HeartSeg` ve `AST LoRA Seed 51` çıkarım hattı ana uygulamadan izole `.venv_ml` ortamında doğrulandı (`15 passed, 2 warnings`). Bu modeller **araştırma/değerlendirme** kapsamındadır; klinik geçerlilik iddiası taşımaz.

---

## 6. Kısıtlamalar ve Dönem II Yol Haritası

| Öncelik | Konu | Gerekçe / Beklenen Çıktı |
|---|---|---|
| **P0** | Deney 06, 07–08, 11, 12, 13 ham paket doğrulaması | `ingest_final_evidence_zip.py --zip <paket.zip>` ile SHA-256 + validator kapanışı |
| **P0** | `REQUIREMENTS_TRACEABILITY_MATRIX.csv` senkronizasyonu | Yalnızca `VERIFIED_REAL` olan satırların güncellenmesi |
| **P1** | Kontrollü sessiz odada `Q01 / P01 / Sweep` tekrarı | `+12,89 dB` oda gürültüsü karıştırıcısını gidermek |
| **P1** | Sert/tekrarlanabilir akustik kuplaj mekaniği | Poşetli geçici kuplaj yerine 3B baskı sızdırmaz oda (konum ve polarite kararlılığı) |
| **P1** | WS gerilim aşımı (`-2,30..+4,93 V`) ölçüm tekrarı | Kısa toprak yayı / seri direnç (`22–33 Ω`) kontrolü |
| **P2** | Kalibre referans mikrofon / SPL ölçümü | Göreli `H1(f)` yerine mutlak duyarlılık ve `-3 dB` bant genişliği |
| **P2** | Chrome DevTools ile masaüstü arayüz ekran görüntüleri | `WP9` (`KISMİ`) maddesinin görsel kapanışı |
| **P2** | GitHub Actions runner kuyruk kontrolü | `PR #53` CI işlerinin `QUEUED` durumundan çıkarılması veya yerel CI özeti |
