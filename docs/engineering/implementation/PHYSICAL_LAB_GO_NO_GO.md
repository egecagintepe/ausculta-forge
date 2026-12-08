
# Fiziksel laboratuvar karar kapıları

**Hazırlık GO** Montaj, port ve güvenlik kontrolüyle laboratuvar çalışması başlayabilir. **Fiziksel ürün kabulü bekliyor.**

| Kapı | Durum | Sahip veya şart |
| --- | --- | --- |
| Kart/fixtür kimliği ve INMP441 3,3 V | Fiziksel teyit bekliyor | Kaan ve Ozan |
| G2 rollback | Flash bileşen hash'leri eşleşti | Ozan uygulama, bootloader ve partition bileşenlerini doğrular. G2 sdkconfig kaynak hash uyuşmazlığı kayıtlı. |
| G3 aday derlemesi | Yazılım kanıtı tamam | Ozan cihaz kimliği eşleşince ve açık yetkiyle elle yükler, geri dönüşü sınar. |
| Gerçek USB ve 30 dakika | Bekliyor | Ege kayıt ve stres araçlarını çalıştırır. Ozan UART ve USB kanıtını toplar. |
| Ortak saat tabanlı AUX-I²S | Ölçülmedi | Kaan ve Ozan. PAM8403 BTL çıkışına topraklı prob bağlanmaz. |
| Q01, P01, temas kaybı, gerekiyorsa 50 Hz | Bekliyor | Kaan fiziksel koşulu, Ege kayıt ve analiz kanıtını yürütür. 2 Aralık P01 INCONCLUSIVE. |
| 2 Aralık yeni DSP karşılaştırması | Yerel WAV arşivi eksik | Ege arşiv hash'ini doğrulayıp ayrılmış gruplarla tekrarlayacak. |

Önizleme komutu:

```powershell
.venv/Scripts/python -X utf8 tools/hardware/run_w11_pre_lab_campaign.py --output experiments/sessions/lab_preview
```

Gerçek kampanya için yeni bir çıktı dizini, cihazda gözlenen CDC portu ve `--live` gerekir. Yazılım otomatik flash veya elektriksel değişiklik yapmaz. Isınma, koku, beklenmedik saturasyon veya yanlış ses yolu gözlemlenirse fiziksel operatör süreci durdurur. [Week 11 operatör akışı](../../lab/2026-12-08/W11_PRELAB_CLOSEOUT.md)

Kesinti sonrası aynı çıktı dizini ve doğrulanmış CDC portuyla `--live --resume` kullanın. CLI cihaz UID ve sürümünü doğrular. Yarım kalan deney yeni deneme dizinine gider ve önceki durum `campaign.json` geçmişinde saklanır.
