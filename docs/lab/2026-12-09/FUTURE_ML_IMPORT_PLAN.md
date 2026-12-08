# Laboratuvar sonrası izole ML içe aktarma planı

| Araştırma adayı | Bildirilen validation | Gelecek kayıt türü |
| --- | --- | --- |
| HeartSeg WaveTCN v1 | S1/S2 event F1 = 0,937126 | S1/S2 olay bölümleme |
| HeartClean ResidualUNet1D v1 | Sentetik gürültülü girdiye karşı SNR iyileşmesi = 7,258 dB | İşlenmiş, türetilmiş ses |

Bu sayılar ekipten gelen validation sonuçlarıdır. Bağımsız test seti kilitli. CPU export ve checkpoint'ler için bildirilen yol `AuscultaForge_AI/runs`. Bu sürümün inşasında model veya checkpoint indirilmedi, yeniden eğitim yapılmadı ve kayıt defterine etkin model eklenmedi. [Drive runs klasörü](https://drive.google.com/drive/folders/1rvf6lIkIwguV43TCcHdEqL-8qHMgLULx)

1. Laboratuvar sonrasında ayrı özellik dalı ve yerel, Git dışında bir model klasörü açın. Sadece yetki verildiğinde CPU export, üretici SHA-256, sürüm, lisans, çalışma zamanı, giriş örnekleme hızı, normalizasyon, şekil ve çıktı birimleri doğrulanır. Checkpoint incelemesi gerekiyorsa güvenilir kaynak ve güvenli yükleyici zorunludur.
2. Her modeli ayrı registry girdisi yapın. Varsayılanı kurulu değil veya doğrulanmadı tutun. CPU belleği/süre, shape, deterministik fixture, hatalı girdi, eksik bağımlılık, hash uyuşmazlığı ve tekrar üretilebilirlik testlerini paket dışındaki opsiyonel ortamda çalıştırın.
3. HeartSeg çıktısını mevcut S1/S2 olay gösterimine kaynak ve model sürümüyle ekleyin. Algoritma başarı değerini yalnız raporlandığı validation bölümüne bağlayın. Belirli eval konfigürasyonu, seed ve toleransı kaydedin.
4. HeartClean yalnız ayrı bir türetilmiş WAV üretsin. Ham WAV hash'i korunur. SNR, dalga biçimi ve olay bozulması kontrollü çiftlerde ölçülür. P01 resmi analizi, ham kayıt ve sabit gate ile yürür.
5. Bağımsız set ancak ekip onayıyla açılır. O zamana kadar genelleme, fiziksel fantom iyileşmesi ya da final test sonucu ilan edilmez. Model veya bağımlılık hatası kayıt, playback ve çıkış paketini etkilememeli.
