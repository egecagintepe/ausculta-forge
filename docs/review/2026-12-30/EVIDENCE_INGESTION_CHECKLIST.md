# AuscultaForge — Ham Kanıt Teslim Alma ve Doğrulama Listesi (30 Aralık 2026)

Ekip arkadaşından **Deney 06, 07–08, 11, 12 ve 13** ham dosyaları geldiğinde aşağıdaki yerel klasör düzenine yerleştirip tek seferde doğrulayabilirsin. *(Büyük ham `.wav` dosyaları ve konuşma içeren kayıtlar GitHub'a **yüklenmez**.)*

---

## 1. Önerilen Yerel Klasör Yapısı

```text
experiments/final_ingestion_2026-12-30/
├── exp06_pos_a_b/
│   ├── pos_a/                      # 3x ham .wav + session.json + varsa sessiz referans
│   └── pos_b/                      # 3x ham .wav + session.json + kayma mesafesi notu
├── exp07_08_mains_50hz/
│   ├── R0-T0/                      # notch OFF ham .wav tekrarları
│   ├── R1-T0/                      # notch OFF ham .wav tekrarları
│   └── R1-T1/                      # notch OFF ham .wav tekrarları
├── exp11_latency/
│   ├── markers.csv                 # repeat,marker_latency_ms,marker_uncertainty_ms
│   └── scope_screenshots/          # opsiyonel osiloskop ekran görüntüleri
├── exp12_endurance_30min/
│   └── endurance_manifest.json     # 86,400,000 örnek, 337,500 frame, stop_ack, raw_wav_sha256
└── exp13_quality_detection/
    ├── quality_detection.json      # sınıf bazlı TP/FN/FP/TN + fiziksel/dijital ayrımı
    └── file_list.csv               # 8 kalibrasyon + 24 test kayıt kaynağı
```

---

## 2. Tek Komutla Otomatik İçe Alma ve Doğrulama (Önerilen)

```powershell
.\.venv\Scripts\python.exe tools\hardware\ingest_final_evidence_zip.py --zip <paket.zip>
```

Bu komut:
- ZIP arşivini zip-slip korumalı olarak `experiments\final_ingestion_2026-12-30\` altına açar (var olan dolu klasörün üzerine sessizce yazmaz; gerekirse `--fresh` ekle).
- Her dosya için `sha256_manifest.json` üretir.
- `"synthetic": true` / `"not_real_lab_data": true` (veya `synthetic/` yolu altındaki) dosyaları **`REJECTED_SYNTHETIC`** olarak işaretler ve gerçek kanıt saymaz.
- `"contains_potential_room_speech": true` / `"privacy_flagged": true` dosyalarını **`PRIVACY_EXCLUDED_FROM_GITHUB`** olarak raporlar.
- Deney 06, 07–08, 11, 12, 13 doğrulayıcılarını otomatik çalıştırıp `INGESTION_VERIFICATION_REPORT.json` ve `INGESTION_VERIFICATION_REPORT.md` dosyalarını üretir.

---

## 3. Tekil Doğrulama Komutları (İsteğe Bağlı)

```powershell
# 1. Deney 12 — Tek oturum 30 dk kesintisiz endurance manifest doğrulaması
.\.venv\Scripts\python.exe tools\hardware\validate_endurance_manifest.py `
  experiments\final_ingestion_2026-12-30\exp12_endurance_30min\endurance_manifest.json

# 2. Deney 07–08 — 50 Hz R0-T0 / R1-T0 / R1-T1 analizi (notch OFF, 4 s Welch)
.\.venv\Scripts\python.exe tools\hardware\analyze_mains_layouts.py `
  --input-dir experiments\final_ingestion_2026-12-30\exp07_08_mains_50hz `
  --out experiments\final_ingestion_2026-12-30\exp07_08_mains_50hz\mains_analysis.json

# 3. Deney 11 — Harici osiloskop marker CSV ile gecikme raporunu güncelleme (varsa)
.\.venv\Scripts\python.exe tools\hardware\measure_e2e_latency.py `
  --update-report experiments\final_ingestion_2026-12-30\exp11_latency\e2e_latency_report.json `
  --manual-markers-csv experiments\final_ingestion_2026-12-30\exp11_latency\markers.csv

# 4. Deney 13 — Kalite algılama değerlendirme çıktısı (ham temiz ebeveyn WAV'lar ile)
.\.venv\Scripts\python.exe tools\hardware\evaluate_quality_detection.py `
  --out experiments\final_ingestion_2026-12-30\exp13_quality_detection\quality_detection_recheck.json

# 5. Tüm kampanya dizininden nihai tez CSV + 300 dpi PNG/SVG üretimi
.\.venv\Scripts\python.exe tools\hardware\build_thesis_results.py `
  --campaign-dir experiments\final_ingestion_2026-12-30
```

---

## 4. Kapanış Öncesi Kontrol Listesi

- [ ] `validate_endurance_manifest.py` → `valid: true`, `samples_received: 86400000`, `frames_received: 337500`, `sequence_gaps: 0`, `crc_errors: 0`, `duplicate_frames: 0`.
- [ ] `analyze_mains_layouts.py` → 3 düzen de `COMPUTED`, `notch_enabled: false`.
- [ ] `exp11_latency/markers.csv` → `n = 10`, ölçüm yöntemi/BTL güvenlik notu mevcut.
- [ ] `exp13_quality_detection/` → fiziksel ve dijital-enjeksiyon kayıtları ayrı etiketlenmiş.
- [ ] `SHA-256` özetleri eşleştirildi; ortam konuşmalı kayıtlar GitHub dışı bırakıldı.
- [ ] Doğrulama tamamlanınca `REQUIREMENTS_TRACEABILITY_MATRIX.csv` ve tez tabloları güncellenir.
