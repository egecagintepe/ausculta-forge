
# AuscultaForge yazılım teslimi · 8 Aralık 2026

**Kontrollü laboratuvar çalışmasına hazırlık GO. Fiziksel kabul açık.**

## Doğrulanan teslim

- G3 ESP32-S3 adayı ESP-IDF 5.5.1 ile derlendi. Fiziksel G2 geri dönüşü için uygulama, bootloader ve partition binary hash'leri eşleşti. G2 `sdkconfig` için başlangıçtaki hash uyuşmazlığı kayıtlı. [Başlangıç ve rollback kayıtları](BASELINE_RUN_20261208.md)
- G3 çekirdeğinin sanal 30 dakikası ve Python kanonik Profile B loopback kaydı ayrı ayrı 86.400.000 örnek ve 337.500 çerçeve üretti. Python kaydında sıfır CRC, sıra, indeks ve timestamp hatası. Float32 WAV hash ve uzunluk kontrolü geçti. [Uçtan uca sanal kayıt](wire_benchmark.json)
- Masaüstünde artımlı WAV, süreç kesilince kısmi veriyi kurtarma, gerçek firmware kimliği ve STOP_ACK temelli kapanış uygulandı. 662 Python testi, 6 Rust release testi, TypeScript senaryoları ve C11 doğrulamaları geçti. Bir Python testi lisanslı yerel veri manifesti beklediği için atlandı. Fiziksel CLI devam ettirme yolu ayrıca bir mock testten geçti.
- Windows x64 taşınabilir uygulama açıldı. Model bulunmadığında çekirdek kampanya çalıştı. Unicode veri yolu, kimlik doğrulama, yeniden başlatma, yeniden açınca geçmiş ve kapanışta alt süreç temizliği doğrulandı. NSIS imzasız olarak üretildi. Temiz makine kurulum testi yapılmadı. [Native test](native_smoke.json) · [Paket SHA-256](release_checksums.json)
- Gerçek tarayıcı arayüzünde yedi sanal görev, yerel CirCor WAV açma, kayıt geçmişi, ZIP ve Türkçe karanlık görünüm görüldü. [Açık tema](../../design/screenshots/lab-campaign-light.png) · [Koyu tema](../../design/screenshots/lab-campaign-dark-tr.png) · [Windows WebView](../../design/screenshots/windows-native-campaign.png)
- Yerel MurmurMIL hash'leri kayıtla eşleşti. CPU'da eager ve TorchScript çıktı farkı 0. Artefakt araştırma sınıflandırması için doğrulandı. [CPU raporu](ml_model_parity.json)

## Ölçüm ayrımı

2 Aralık arşivi yerelde bulunamadığı için 2 Aralık fiziksel önce/sonra hesabı açık. Resmî P01 kararı INCONCLUSIVE. Sentetik sabit-cevap örneğinde 125 ms gecikme bulundu. Ham signed NCC `−0,94361`, 20–500 Hz sonrası `−0,99881`. 25–250 Hz varyantında SNR `31,33 dB`, ham SNR `28,46 dB`. Bunlar aynı sentetik çiftte hesaplanan yöntem göstergeleridir. Bant geçirme bir ek zarf olayı ürettiğinden bu örnekte F1 1,000'den 0,980'e indi. [Sentetik yöntem sonuçları](dsp_fixture_summary.json)

Temas kaybı adayı ayrılmış 8 CirCor deneğinde 24 dijital enjeksiyonun 21'ini buldu. Recall %0'dan %87,5'e çıktı. Enjeksiyonsuz sekiz kontrolün hiçbirinde yanlış alarm oluşmadı. Fiziksel temas kaybı ayrı ölçülecek. [Denek ayrımı ve karışıklık matrisleri](../../lab/2026-12-08/contact_loss_offline_evaluation.json)

## Paket açma ve operatör devri

Taşınabilir ZIP'i yeni bir klasöre çıkarıp `auscultaforge-desktop.exe` dosyasını açın. Arayüzde **Lab Campaign** yerel sanal testleri ve kanıt ZIP'ini açar. Fiziksel deneyler, doğrulanmış CDC portuyla rehberli CLI üzerinden yürütülür. [Karar kapıları ve komut](PHYSICAL_LAB_GO_NO_GO.md)

Açık fiziksel işler G3 onaylı manuel flash ve geri dönüş, gerçek USB stres ve kesintisiz 30 dakika, ortak saat tabanlı gecikme, Q01 ve P01 ölçümleri, kontrollü temas kaybı ve gerekli 50 Hz karşılaştırmasıdır. Masaüstünden canlı kampanya yürütme ve bütün mevcut ekranların Türkçeleştirilmesi ürün tarafında açık. Fiziksel CLI `--resume` ile önceki cihazı doğrular, yarım adımları yeni dizine kaydeder ve önceki kanıtı korur.

[Week 11 PR](https://github.com/egecagintepe/ausculta-forge/pull/41) · [Ana program PR](https://github.com/egecagintepe/ausculta-forge/pull/42) · [Kabul matrisi](MASTER_ACCEPTANCE_MATRIX.csv) · [Ara rapor](EEE495_INTERIM_REPORT_DRAFT.md) · [Kanıt föyü](LAB_EVIDENCE_TEMPLATE.pdf)
