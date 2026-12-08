
# EEE495 ara rapor taslağı · AuscultaForge

## Özet

AuscultaForge, fantomda üretilen kalp sesi referanslarını dijital mikrofon, ESP32-S3 ve Windows iş istasyonu üzerinden ölçmek için geliştirilmiş bir mühendislik sistemidir. 2 Aralık tarihli 23 fiziksel kayıt, 48 kHz veri yolu ve kısa süreli bütünlük için kanıt sağladı. G3 adayı ile 30 dakikalık gerçek kabul sonraki laboratuvar çalışmasına bağlı.

## A · Fiziksel düzenek ve akustik referans, Kaan

PAM8403, 12 Ω exciter ve RTV-2 fantom, oynatma referansını stetoskop başlığına ulaştırır. Geometrik kuplaj, başlık konumu ve fiziksel ortam tekrarların parçasıdır. 2 Aralık'ta 10 tekrarın RMS CV değeri %1,59'dur. Sweep gözlemleri göreli FS değerleriyle raporlanır. P01 resmi sonucu INCONCLUSIVE. [Modül A taslağı](../../sdp/week-13/submissions/module-a-kaan/W13_A_interim-report-hardware-section.md)

## B · Gömülü sistem, Ozan

INMP441 kanalı 48 kHz mono ölçüm sağlar. ESP32-S3, USB CDC üzerinden Profile B ile 256 örneklik çerçeveleri sıra, indeks, zaman damgası ve CRC ile iletir. Ozan fiziksel doğrulama ve akademik savunmanın sahibi, Ege teslim edilen firmware ve host kodunun uygulama sahibidir. Sanal G3 testinde 337.500 çerçevede 86.400.000 örnek ve geçerli STOP_ACK görüldü. [Modül B taslağı](../../sdp/week-13/submissions/module-b-ozan/W13_B_interim-report-embedded-protocol.md)

## C · Uygulama, DSP ve metrikler, Ege

Masaüstü ham örnekleri birim ölçeği korunarak diske yazar. Deney analizi ham ve işlenmiş kopyayı ayrı değerlendirir. Bant geçiren ve gürültü azaltan yöntemleri tek, sabit hizalamayla değerlendirin. SNR, gürültü gücü bağımsız olarak ölçüldüğünde raporlanır. Temas kaybı adayı ayrılmış 8 CirCor deneğinde 24 dijital enjeksiyonun 21'ini buldu. [Modül C taslağı](../../sdp/week-13/submissions/module-c-ege/W13_C_interim-report-software-evaluation.md)

## Yöntem ve belirsizlik

- Örnek sayısı / nominal hız süreyi tanımlar. Fiziksel osilatör sapması ayrıca ölçülür.
- Signed NCC, işaret değiştiren ses zincirini görünür kılar. Coherence, bant ve Welch parametreleri bildirilerek yorumlanır.
- Ortak zaman tabanlı gecikme ölçümü tetik ve bitiş noktasına göre raporlanır. Ortam gürültüsü, kazanç, kuplaj ve zaman tabanı belirsizlikleri ayrı yazılır.
- Göreli dBFS analizi akustik tepkiyi karşılaştırır. SPL için fiziksel basınç kalibrasyonu gerekir.
- Akademik savunmada P01, tekrarlanabilirlik, ses kalitesi ve dijital bütünlük sonuçlarını kendi deney kapsamlarıyla açıklayın.

[Yöntem denklemleri](../science/DSP_MATHEMATICS.md) · [Kalan fiziksel kapılar](PHYSICAL_LAB_GO_NO_GO.md) · [Week 14 prova](../../sdp/week-14/integration-demo-rehearsal.md)
