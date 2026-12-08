
# EEE496 dijital ve analog araştırma protokolü

## Kaynak kontratı

G3 ve masaüstü **Profile B** için mevcut 40 bayt çerçeveyi ve 256 örneklik taşıma bloğunu kullanır. HELLO sürümü ve USB cihaz UID'si wire katmanından, fikstür/ADC/kalibrasyon kimliği ise operatör deney kaydından gelir. Bir adaptör örnek dizisi, mutlak örnek indeksi, örnekleme hızı, anlamlı bit, taşıyıcı bit, sıra, zaman damgası ve veri kökeni sağlamalıdır. Doğrulama ham WAV ve işlenmiş kopyayı ayrı yollar ve hash'lerle izler.

| Metadata | Dijital zincir | Analog aday |
| --- | --- | --- |
| Transducer / frontend / ADC | INMP441 / dijital I²S / sensör içi | Kingstate ECM / MCP6022 / ADC seçimi açık |
| Nominal format | 48 kHz mono, signed PCM24-in-32 | Hız, anlamlı bit ve tam ölçek kalibrasyonla seçilir |
| Kimlik | HELLO, doğrulanmış cihaz UID, fikstür ve seri kaydı | Operatör tarafından seçilen donanım ve ADC kimliği |
| Scale ve latency | Göreli FS, fiziksel saat/latency ölçümü bekler | Volt/FS ve ortak saat tabanı validasyonu bekler |
| Kaynak türü | Fiziksel INMP441, simülasyon veya dosya replay | Planlanan ECM+ADC acquisition adapter |

## Karşılaştırma

1. Aynı fantom, oynatma referansı ve güvenli seviye. Sensörleri aynı fikstürde dengelenmiş sırayla yeniden yerleştirin. Geliştirme ve ayrılmış oturum gruplarını deneyden önce kaydedin.
2. Sessiz taban, tarama, P01 ve kontrollü artefakt kayıtlarını ayrı tutun. ADC anti-alias koşulları, bias, analog headroom, örnek saati ve gürültü tabanı ölçüm öncesinde doğrulansın.
3. Aynı kaynak için ham ve sabit DSP yöntemlerini karşılaştırın. SNR, signed NCC, coherence, kalp sesi eşleşmesi, artefakt duyarlılığı, göreli yanıt ve belirsizliği raporlayın. dB SPL için bağımsız fiziksel kalibrasyon gerekir.
4. Bir öğrenilmiş yöntem eklenecekse, gerçek denoising hedefi ve bağımsız değerlendirilen ses artefaktı tutulur. MurmurMIL araştırma sınıflandırması ayrı çıktı türüdür.
5. Danışman kararları. ADC seçimi, ölçüm izinleri, kuplaj standardı, senkron gecikme uç noktaları ve minimum bağımsız tekrar sayısı.

[Protokol v0.1](../protocol/B_C_CANONICAL_PROTOCOL_V0_1.md) · [DSP ölçüm matematiği](../science/DSP_MATHEMATICS.md)
