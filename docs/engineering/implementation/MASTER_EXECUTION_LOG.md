
# AuscultaForge uygulama günlüğü · 8 Aralık 2026

| Faz | Kaydedilen değişiklik ve kanıt |
| --- | --- |
| 0 · Başlangıç | Week 11 devir noktası `0db0d1b` üstüne bağımsız ana dal açıldı. Yerel arşiv yokluğu, G2 kaynak config hash farkı ve tarihsel model kayıtları kontrol edildi. [Başlangıç](BASELINE_RUN_20261208.md) |
| 1 · Firmware | `5d341f1`. G3 ESP-IDF 5.5.1 derlemesi ve sanal C doğrulaması geçti. C11 protokol ve concurrency derlemesi `gcc -O2 -Wall -Wextra -Werror` ile geçti. [G3 kanıtı](../../lab/2026-12-08/g3_model_validation.json) |
| 2 · Veri yolu | `7c3e5bf`, `327c275`. Bloklar artımlı WAV'a yazılır. Çökme sonrası özgün dosya korunarak kopya kurtarılır. STOP kabulü ve firmware sayaçları uygulama kararına bağlandı. [30 dakika kanonik sanal kayıt](wire_benchmark.json) |
| 3 · DSP ve kalite | `88a7114`. Aynı gecikme, ayrılmış gruplar, CSV, dört SVG ve yapılandırma hash'i. Bilinen cevap fixture'ı geçti. Ham 2 Aralık arşivi bekliyor. [Fixture metrikleri](dsp_fixture_summary.json) |
| 4 · ML | `88a7114`. Yerel weights, TorchScript ve manifest SHA eşleşti. Eager/TorchScript farkı ve maske etkisi 0. [CPU raporu](ml_model_parity.json) |
| 5 · Görsel ürün | `8be361a`, `1cdea1d`. Logo, Tauri ikonları, yerel fontlar, sanal kampanyanın Türkçe/İngilizce görünümü. [Marka](../../design/BRAND_GUIDELINES.md) |
| 6 · Kampanya | `327c275`. Yedi sanal kontrol, deneme geçmişi, ZIP ve her çıktı için SHA. Fiziksel operatör komutu 11 adımlı önizleme üretti. `267a581` ile cihaz UID teyidi ve kısmi veriyi koruyan yeniden başlatma için 1 odaklı mock test geçti. [Fiziksel kapılar](PHYSICAL_LAB_GO_NO_GO.md) |
| 7 · Paketleme | `78a16b6`. PyInstaller, Vite ve Tauri NSIS başarıyla paketlendi. Native smoke ayrı kanıtta. [Release hash'leri](release_checksums.json) |
| 8 · QA | C, 30 dakikalık gerçek Python simulator wire hattı, Python ve TypeScript regresyonu, Rust release workspace ve Windows WebView testleri. Python toplam koşusunda 662 geçiş ve 1 lisanslı yerel veri atlaması. Sonraki devam ettirme testi ayrıca geçti. Rust release 6/6. [Kabul tablosu](MASTER_ACCEPTANCE_MATRIX.csv) |
| 9 · Akademik devir | W13 modül taslakları, tek ara rapor, PDF/HTML föy ve W14 prova hazır. [Ara rapor](EEE495_INTERIM_REPORT_DRAFT.md) |
| 10 · PR | Week 11 ve ana program ayrı inceleme dallarında. Fiziksel doğrulama ve danışman incelemesi açıktır. |

`benchmark_wire_recording.py`, 86.400.000 örneği yaklaşık 293 s duvar süresinde işler. Bu hız simülatör ve aynı makinedeki yükü kapsar. RSS örnekleri 122.048.512–122.474.496 bayt aralığında. WAV doğrulaması SHA-256, örnek sayısı ve örnekleme hızını eşleştirdi. Fiziksel 30 dakikanın süresi ve teslim zamanlaması ancak cihaz bağlıyken ölçülecektir.
