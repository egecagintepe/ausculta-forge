
# AuscultaForge ana program açıkları · 8 Aralık 2026

Başlangıç `origin/main:c48b41c`, Week 11 devir noktası `0db0d1b`. Çalışma dalı `feature/auscultaforge-master-completion`. 2 Aralık raporları fiziksel başlangıç kanıtıdır. Arşiv dosyaları yerel teslimde bulunamadı. [Week 11 devir kaydı](../../lab/2026-12-08/W11_PRELAB_CLOSEOUT.md)

| Alan | Başlangıç durumu | Uygulama veya açık koşul |
| --- | --- | --- |
| FW G2 | EXISTING_VERIFIED, binary hash | G2 ve geri dönüş korunuyor. Üç flash bileşeni eşleşti. G2 sdkconfig özeti mevcut kayıtta uyuşmuyor. |
| FW G3 | EXISTING_VERIFIED, derleme ve sanal C | 1.2.0 aday, Profile B ve watchdog. USB, I²S, ilk yükleme ve 30 dakika gerçek kabul PHYSICAL_BLOCKED. |
| Masaüstü WAV | BROKEN, RAM'de tüm örnekler | Artımlı float32 WAV ve çökme sonrası kısmi dışa aktarma. v1/v2 okuma ve doğrulama korunuyor. |
| USB sahipliği | EXISTING_UNVERIFIED | Tek transport worker ve Windows seri port paylaşım engeli. Aktif kayıt sırasında REST yeniden bağlanma 409. |
| Masaüstü sınırlı deney | BROKEN, STOP olmadan kayıt kapanışı | Tamamlandı kararı STOP_ACK ve firmware/decoder/örnek bütünlüğüne bağlı. |
| DSP | EXISTING_UNVERIFIED, arşiv eksik | Ayrılmış gruplar, altı yöntem ve raporlama. Arşivdeki WAV metrikleri MISSING_LOCAL_DATA. |
| Temas kaybı | EXISTING_VERIFIED, dijital enjeksiyon | 21/24 ayrılmış vaka. Phantom fiziksel ölçüm PHYSICAL_BLOCKED. |
| MurmurMIL | EXISTING_UNVERIFIED, yerel dosyalar | Ağırlık, TorchScript ve manifest SHA eşleşmesi. CPU parity ve mask değişmezliği doğrulandı. |
| Kalite ML ve denoiser | OUT_OF_SCOPE | Eğitim/bağımsız hedef verisi bulunmadı. Akustik sınıflandırma çalışması ayrı. |
| Ürün UI | EXISTING_VERIFIED, mevcut araçlar | Yeni sanal kampanya ekranı, marka ve çevrimdışı kaynaklar. Bütün eski görünümlerin TR çevirisi hedeften açık. |
| Sanal kampanya | MISSING | Sunucuya kalıcı deneme, yeniden deneme, ZIP, CSV, Markdown, HTML ve SHA. |
| Fiziksel kampanya | EXISTING_UNVERIFIED | CLI akışı ve operatör kapıları mevcut. Fiziksel işlemler CLI'da operatör tarafından yürütülecek. CLI kaldığı yerden sürdürmeyi simüle edilmiş operatör testinde doğruladı. Masaüstünden canlı kampanya yürütme açık. |
| Q01, sweep, 50 Hz | PHYSICAL_BLOCKED | Aynı oturumda güvenli koşullar teyit edilecek. Göreli tarama ve Q01 CLI hazır. |
| Donanımsal gecikme | PHYSICAL_BLOCKED | Ortak zaman tabanlı AUX-I²S ölçümü ve kapsamı tanımlı. Mutlak USB teslim gecikmesi için ek işaret gerekir. |
| Masaüstü paketleme | EXISTING_UNVERIFIED | Derleyici, kilit dosyaları ve NSIS zinciri mevcut. Çıktılar teslim kaydında. Kurulum için fiziksel Windows ortamı ve yetki gerekir. |
| Analog | OUT_OF_SCOPE, fiziksel | Ortak veri kontratı ve EEE496 deney protokolü var. ADC seçimi ve kalibrasyon açık. |
| Tez ve rapor | EXISTING_UNVERIFIED | W13 modül taslakları ve W14 prova akışı hazırlanmış durumda. Danışman değerlendirmesi bekliyor. |
