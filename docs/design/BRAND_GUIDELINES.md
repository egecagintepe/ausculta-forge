
# AuscultaForge görsel kimliği

Birinci konsept olan [dalga ve işaret](logo_concepts/01-wave-and-index.svg) ana marka olarak seçildi. Dalga, örnekleme zincirine atıfta bulunan soyut çizgidir. Altın nokta referans işaretini temsil eder. [Başlık konsepti](logo_concepts/02-chestpiece.svg) fiziksel donanımı daha doğrudan gösterir, ancak küçük boyutta adı açıklayan şekil ilişkisi daha zayıftır.

- İşaret zemini koyu bordo `#572A31`, dalga fildişi `#F6EEE1`, referans noktası altın `#D5A76D`.
- Koyu zeminde açık varyant, tek renk baskıda monokrom varyant kullanın. İşaret çevresinde en az 28/512 oranında boşluk bırakın.
- 16–32 pikselde yalnız işareti, geniş yerleşimde yatay logoyu kullanın. Oranı koruyun. Marka dalgasını ölçülmüş PCG veya EKG olarak etiketlemeyin.
- Arayüz yerel sistem fontlarına düşer. Uygulama sistem dışı font kaynağına ihtiyaç duymaz.
- İşaretler projeye özgü çizimlerdir. Harici ikon veya çizim gömülmedi.

Vektör kaynakları [assets/brand](../../assets/brand). Yerel Tauri ikonlarını üretmek için `software/frontend` içinden `npm run tauri icon -- ../../assets/brand/logo-mark.svg` çalıştırın. `tauri.conf.json` Windows paketinde 32/128/256 kaynak görselleri ve ICO kullanır.
