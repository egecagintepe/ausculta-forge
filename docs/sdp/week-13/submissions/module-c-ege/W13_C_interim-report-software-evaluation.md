
# W13 Module C · Masaüstü yazılımı, DSP ve ölçüm otomasyonu

**Sahip** Ege
**Durum** Ara rapor taslağı

## Yazılım ve metrikler

Masaüstü kayıt aracı Profile B örneklerini, orijinal 24-bit PCM çözünürlüğünü koruyarak WAV'a artımlı yazar. Endurance manifesti START/STOP, CRC, sıra, örnek indeksi, nominal cihaz saat sürekliliği, firmware sayaçları ve dosya özeti üzerinden üretilecek kanıtı tanımlar. USB stres aracı host okumalarını kontrollü duraklatır ve yeni oturumda toparlanmayı ölçer.

## DSP ve sinyal kalitesi

Eşleşmiş referans ve kayıtla çalıştırılan DSP deneyi ham, bant geçiren, spektral gürültü azaltma ve geliştirme setinden göreli yanıt telafisini karşılaştırır. İşaretli NCC, coherence, faz, eşleşmiş sessiz taban varsa SNR ve kalp sesi zarf olayları raporlanır. Arşiv getirilince 2 Aralık metrikleri aynı değerlendirme planıyla yeniden üretilir.

Kısa temas kaybı adayı ayrılmış 8 CirCor deneğinde 24 dijital enjeksiyonun 21'ini buldu. Hem kontrol hem enjeksiyon numuneleri gerçek CirCor kaynaklarından türetildi. Fantomda fiziksel temas kaybı kabulü sonraki laboratuvar oturumuna bağlı. [Çevrimdışı değerlendirme](../../../../lab/2026-12-08/W11_PRELAB_CLOSEOUT.md)
