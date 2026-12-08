# 9 Aralık laboratuvar hazırlık raporu

**Karar** Düzenek ön kontrolü ve G2 referans/stres oturumu için hazırlık GO. Fiziksel G3 geçişi, gerçek 30 dakika ve akustik kabul operatör kanıtına bağlı. Bu hazırlıkta fiziksel flash veya kayıt yapılmadı.

## Arşiv ve P01

2 Aralık arşivinin beklenen adı `AuscultaForge_Dec02_Complete_W01_W10_Package_20261202_105244.zip`, kayıtlı SHA-256 `440e70a4e6fa555a583e0810d8ac5ee6fc8d41c1dd0b2d82aa77f16745cbd47c`. Proje ve deney klasörleri, Downloads, yerel depolama ve bağlı Drive dosya adları tarandı. Ayrıca 44 ilgili yerel ZIP'in SHA-256 ve kayıt adları kontrol edildi. Eşleşme bulunmadı. 2 Aralık fiziksel karşılaştırması açık. Resmî P01 kararı **INCONCLUSIVE**. Handoff içindeki SHA doğrulanmış `40058_AV.wav` oynatma referansıdır. [Orijinal arşiv kaydı](../2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md)

## Firmware ve rollback

- **G3 1.2.0** uygulama SHA-256 `856fa5e85aca9896523df14d98ccd5d3ad4a46f37efb1e8524059e03276e8bec`. ESP32-S3 görüntü başlığı, iç checksum ve doğrulama özeti geçerli. ESP-IDF 5.5.1, DIO, 80 MHz, 16 MB. Flash eşlemesi 0x0 bootloader, 0x8000 partition table, 0x10000 app. Partition tablosu 3 MiB factory alanı gösteriyor. Paket doğrulama manifesti G3 dosyalarının tek tek hash'lerini tutar. [G3 flash manifesti](G3_FLASH_MANIFEST.json)
- **G2 1.1.0** uygulama SHA-256 `22af47eef7a4a51765254a1144627bf44b39c53dfab8b8ce13f18a10ebd67dbb`. Üç flash binary ve manifest ofsetleri tarihsel paketle eşleşiyor. 7 SHA girdisinden 6'sı bire bir eşleşti. Sapma yalnız `sdkconfig`. Beklenen özet `fc56de3b…`, diskteki `4595a31e…`, Git LF blobu `9ef09409…`. Diskteki hash **17 Kasım I²S compile-check manifestindeki hash ile aynıdır**. CRLF → LF dönüşümü tarihsel hash'i geri getirmiyor. Orijinal tarihsel config byte'ları bulunamadı. G2 manifesti ve tarihsel SHA listesi korundu. Mevcut doğrulayıcı bu iki bilinen config gösterimini tanır ve binary denetimlerini sürdürür. Rollback paketi `PREPARED_NOT_AUTHORIZED_FOR_FLASH` durumunu koruyor. [G2 tekil SHA denetimi](G2_VERIFICATION.json) · [Compile-check kaydı](../../../firmware/evidence/first_contact/i2s_compile_manifest.json)

## Windows ve laptop teslimi

PR #42'nin Tauri kabuğu, yeniden paketlenen Python arka ucuyla çalıştırıldı. Native WebView üzerinde simülatör bağlantısı, başlangıç ve STOP, **480.000 örneğin otomatik tam kapanışı**, WAV hash, oturum manifesti, replay, analiz, gerçek referans WAV açma, 7/7 sanal prova ve kanıt ZIP'i doğrulandı. Arka uç yeniden başlatıldığında deneme geçmişi korundu. Uygulama kapandığında arka uç süreci sonlandı. [Native test kanıtı](NATIVE_SMOKE.json) · [Operatör kılavuzu](../../../START_HERE_2026-12-09.md)

Paket taşınabilir uygulama, G3/G2 firmware, bağımlılık wheelhouse'u, imzası doğrulanmış Python ve WebView2 kurucuları, deney kaynakları, ekran görüntüleri ve rapor şablonlarını içerir. Temiz Python ortamında `--no-index` kurulum ve komutun donanımsız önizlemesi doğrulandı. Fiziksel komut, yarım adımları **aynı cihaz UID ve sürüm doğrulamasından sonra** yeni deneme alanında sürdürür. Sisteme kurucu çalıştırılmadı.

## PR #42 incelemesi

**Standartlar.** Kısa otomatik kayıt sayacının yanlış erişimi düzeltildi ve test tam örnek sayısı ile otomatik STOP kapanışını doğruluyor. Belgelenen G2 bitiş kuyruğu yalnız tam 1.1.0/256 örnek/host STOP deseninde kabul edilir. Bozuk CRC veya G3 durumunda aynı desen hâlâ başarısızdır. Manuel masaüstü Stop işlemi host dosyasını kapatabilir. Fiziksel kabul için STOP_ACK doğrulayan CLI tercih edilir.

**Şartname.** Git dışında kalan referans WAV, hash kontrolüyle hem CLI hem taşınabilir backend dizinine alındı. Paket SHA ve kartın HELLO sürümü ayrı denetimlerdir. Devam modu tamamlanmış ölçümlerin kararını korur. Aynı ölçümü tekrar etmek için yeni çıktı dizini kullanılır. Kılavuz çalışan P01 sınırlarını tarihsel ölçüm kaydından ayırır.

**Öneri** Düzeltmeler, native test ve yeşil CI ile yazılım PR'ı manuel birleştirme incelemesine hazır. Laboratuvar ölçümleri, firmware yükleme yetkisi ve bilimsel kabul ayrı kalır. [PR #42](https://github.com/egecagintepe/ausculta-forge/pull/42)

## Fiziksel kısa liste

- [ ] Kaan ve Ozan, güvenli toprak, INMP441 3,3 V, pinler, sabit kuplaj ve çıkış düzeyini doğrular.
- [ ] Ege, gerçek COM/UID, G2 kısa kayıt ve USB sonrası temiz denemeyi saklar.
- [ ] Ozan, yetki varsa G3 geçişi ve geri dönüşü izler. Ege tek 30 dakika ölçümünü ve normal STOP_ACK'yi kaydeder.
- [ ] Kaan ve Ozan ortak saatli AUX–I²S ölçümünü yapar. PAM8403 BTL çıkışına topraklı prob bağlanmaz.
- [ ] Ege ve Kaan Q01, sweep, P01, temas kaybı ve gerekli 50 Hz sonuçlarını ham WAV ve SHA ile arşivler.

[İzole ML içe aktarma planı](FUTURE_ML_IMPORT_PLAN.md)
