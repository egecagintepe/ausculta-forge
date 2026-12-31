# AuscultaForge — 30 Aralık 2026 Nihai Kanıt ve Rapor Paketi

Bu klasör (`docs/review/2026-12-30/`), **Modül A Deney 01–13** raporunun bilimsel olarak doğrulanmış, matematiksel modelleri ve araştırma tartışmasıyla bütünleştirilmiş sürümünü içerir. Ana teslim dalı olan `feature/semester-1-final` (**PR #53**, `9f0a34a`) ve `firmware/` **dondurulmuş durumdadır**.

## İçindekiler

| Dosya | İçerik |
|---|---|
| [MODULE_A_FINAL_MEASUREMENT_REPORT_TR.md](MODULE_A_FINAL_MEASUREMENT_REPORT_TR.md) | Deney 01–13 tabloları, ham değerler ve `VERIFIED_IN_REPO` / `PENDING_RAW_PACKAGE` durum ayrımı |
| [MATHEMATICAL_MODELS_AND_DSP_METHODS_TR.md](MATHEMATICAL_MODELS_AND_DSP_METHODS_TR.md) | I²S saat/veri akışı, bant sınırlı RMS/SNR, `4 s` Welch PSD & `50 Hz` belirginlik, `H1(f)`, polarite duyarlı `v2` NCC, temas kaybı modeli, `ddof=1` CV ve BTL güvenlik kuralları |
| [RESEARCH_FINDINGS_AND_DISCUSSION_TR.md](RESEARCH_FINDINGS_AND_DISCUSSION_TR.md) | Oturumlar arası gürültü analizi (`+12,89 dB`), `15/15` `v2` polarite yeniden skorlaması, yazılım/ML özeti, kısıtlamalar ve Dönem II yol haritası |
| [THESIS_EVIDENCE_STATUS_SUMMARY.md](THESIS_EVIDENCE_STATUS_SUMMARY.md) | Depodaki gerçek kanıt, ekip raporu ve `7` gizlilik-hariç (`privacy_flagged`) kaydın tek tablo özeti |
| [EVIDENCE_INGESTION_CHECKLIST.md](EVIDENCE_INGESTION_CHECKLIST.md) | Beklenen yerel klasör düzeni, tek komutlu ZIP doğrulama ve kapanış kontrol listesi |

## Ham Kanıt ZIP Geldiğinde Tek Komut

Ekip arkadaşından **Deney 06, 07–08, 11, 12 ve 13** ham dosyalarını içeren `.zip` paketi geldiğinde:

```powershell
.\.venv\Scripts\python.exe tools\hardware\ingest_final_evidence_zip.py --zip <paket.zip>
```

Betik otomatik olarak zip-slip kontrolü yapar, `sha256_manifest.json` üretir, sentetik test fixture'larını (`REJECTED_SYNTHETIC`) ve konuşma içerebilecek kayıtları (`PRIVACY_EXCLUDED_FROM_GITHUB`) ayırır, ilgili tüm doğrulayıcıları çalıştırıp `INGESTION_VERIFICATION_REPORT.{json,md}` raporunu oluşturur.

## İlişkili Belgeler

- [SEMESTER1_SOFTWARE_CLOSEOUT.md](../SEMESTER1_SOFTWARE_CLOSEOUT.md) *(PR #53, `feature/semester-1-final @ 9f0a34a`, dondurulmuş)*
- [tools/hardware/ingest_final_evidence_zip.py](../../../tools/hardware/ingest_final_evidence_zip.py)
- [software/tests/test_ingest_final_evidence_zip.py](../../../software/tests/test_ingest_final_evidence_zip.py)
