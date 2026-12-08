
# Başlangıç regresyonu · 8 Aralık 2026

| Denetim | Başlangıç kanıtı |
| --- | --- |
| Git | `origin/main:c48b41c`, Week 11 `0db0d1b`, önceki PR #39 birleşmiş, Week 11 inceleme PR #41. |
| Python | Windows, Python 3.11.9, `pytest software/tests -q`. 654 geçti, 1 atlandı. Bu çalışma, ana dalda yeni kayıt değişikliği öncesi başlatıldı. |
| Ön yüz | Node.js 24.18.0, `npm run lint`, `npm test`, `npm run build` çalıştırıldı. |
| C ve G3 | Kanonik C11 bilinen cevap, sınır, wire, SPSC ve concurrency doğrulandı. G3 çekirdeğinin sanal 30 dakikası ve ESP-IDF 5.5.1 derlemesi Week 11'de geçti. |
| Fiziksel referans | 2 Aralık raporlarında 23 × 10 s ve 11.040.000 örnek. Geçmiş P01 SNR 12,26 dB, NCC 0,02345, coherence 0,3054 ve zarf eşleşmesi %58,82. Resmî karar INCONCLUSIVE. |
| 2 Aralık ham veri | Arşiv ve fiziksel WAV klasörü bulunamadı. Yerelde bulunan CirCor örneği ayrı kaynak. |
| G2 rollback | Uygulama, bootloader ve partition binary SHA eşleşti. Arşivlenen `sdkconfig` için SHA beklenen `fc56de3b…`, görülen `4595a31e…`. Kaynak ve binary paketine bu dalda değişiklik yapılmadı. |
| Model | Tarihsel CirCor 1.0.3 eğitim kayıtları ile yerel model dosyaları saptandı. Ana program CPU parity kanıtı ayrı kaydedildi. |

[2 Aralık fiziksel kanıt kaynakları](../../lab/2026-12-02/DEC02_PHYSICAL_EVIDENCE_RECONCILIATION.md) · [G3 çevrimdışı sonuç](../../lab/2026-12-08/g3_model_validation.json)
