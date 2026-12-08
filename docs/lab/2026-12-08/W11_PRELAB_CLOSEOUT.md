
# Week 11 laboratuvar öncesi kapanış · 8 Aralık 2026

**Karar** Kontrollü laboratuvar çalışmasına GO. Fiziksel G3 kabulü ve P01 performans onayı bekliyor.

## G3, kayıt ve USB

| Kontrol | Sonuç |
| --- | --- |
| ESP32-S3, ESP-IDF 5.5.1 derlemesi | Derlendi. Uygulama SHA-256 `856fa5e85aca9896523df14d98ccd5d3ad4a46f37efb1e8524059e03276e8bec`. |
| Gerçek G3 oturum çekirdeğinin sanal zaman testi | 1.800,001 s, 337.500 çerçeve, 86.400.000 örnek, sıfır CRC/indeks/sıra hatası, STOP_ACK ile bitiş. Zaman damgası adımı 5.333–5.334 µs. |
| Sanal taşma ve toparlanma | Kısa duraklama, 500 ms aşırı yük, DMA arızası, USB arızası, STOP olmadan zaman aşımı ve dört toparlanma koşulu doğrulandı. Modelin 500 ms sonucu kayıp tespitidir. |
| 30 dakikalık host disk testi | 259.200.044 bayt PCM24 WAV ve SHA-256 üretildi. Girdi sentetik. |
| Host kanonik USB döngüsü | 0/20/100/500 ms okumayı duraklatma ve temiz yeni oturum çevrimdışı doğrulandı. Fiziksel USB tamponlama ve DMA davranışı laboratuvarda ölçülecek. |

[Firmware adayı](../../../firmware/candidates/g3_endurance/README.md) · [Çekirdek test çıktısı](g3_model_validation.json)

## PCG DSP karşılaştırması

2 Aralık arşivinin belgelenen adı `AuscultaForge_Dec02_Complete_W01_W10_Package_20261202_105244.zip`. Belgelenen SHA-256 `440e70a4e6fa555a583e0810d8ac5ee6fc8d41c1dd0b2d82aa77f16745cbd47c`. Arşiv ve yerel `dec02_final_campaign` fiziksel WAV'ları bulunamadı. Bu nedenle 2 Aralık için yeni SNR, NCC, coherence ve S1/S2 önce/sonra değerleri bekliyor. Mevcut resmi karar INCONCLUSIVE. Sentetik test, bilinen 125 ms gecikme ve ters polariteyi buldu, bant geçiren filtre mutlak NCC'yi artırdı. Fiziksel yarar arşiv açıldığında ölçülecek. [2 Aralık kayıt sahipliği ve arşiv bilgisi](../2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md)

Arşivi aldıktan sonra, dışarıda çıkarın ve `compare_w11_pcg_dsp.py --manifest pairs.json --output dsp.json` çalıştırın. Manifestin `scope` ve `pairs` alanları olmalı. Her çift `split` (`development` veya `held_out`), bağımsız oturum serisini tanımlayan `group`, `reference` ve `capture` alanlarını taşır. Dosya alanları manifest dizinine göre `path` ve doğrulanacak `sha256` içerir. Eşleşmiş sessiz WAV için aynı biçimde `quiet`, etiketli referans için isteğe bağlı `reference_onsets_s` içinde S1 ve S2 saniye listeleri kullanılır. Aynı grup iki bölüme girmez. Yöntemler aynı gecikme ve örtüşme aralığıyla kıyaslanır. SNR, eşleşmiş sessiz tabanla hesaplanır. Zarf tepeleri, etiket varsa referans S1 ve S2 zamanlarına bire bir eşleştirilir. Bu ölçüm, klinik sınıflandırma doğruluğu yerine işaretli olay kapsamasını verir.

## Temas kaybı

37 geliştirme ve 8 ayrılmış CirCor deneği kullanıldı. Her denekten bir kontrol ve üç dijital olarak zayıflatılmış varyant üretildi. `0,40` RMS oranı ve `0,50 s` süre geliştirme grubunda seçildi.

| Ayrılmış örnekler | TP / FP / FN / TN | Recall | Precision | FPR |
| --- | ---: | ---: | ---: | ---: |
| Tüm kayıt sessizlik eşiği | 0 / 0 / 24 / 8 | %0 | Tanımsız | %0 |
| Kısa pencere adayı | 21 / 0 / 3 / 8 | %87,5 | %100 | %0 |

FPR, enjeksiyonsuz sekiz kontrol kaydında ölçüldü. Pozitif kayıtta başka yerde uyarı oluşan bir örnek, kaçırılan üç olaydan biridir. Dijital zayıflatma kontrollü fantom temas kaybı ölçümü yapılana kadar yalnızca yazılım kanıtı sağlar. [Aday eşikleri](contact_loss_candidate.json) · [Ayrıntılı değerlendirme](contact_loss_offline_evaluation.json)

## Sonraki laboratuvar oturumu

Depo kökünden, yeni bir çıktı dizini ve cihazda teyit edilen CDC portuyla çalıştırın.

```powershell
.venv/Scripts/python -X utf8 tools/hardware/run_w11_pre_lab_campaign.py --output experiments/sessions/w11_next --port COMx --live
```

`--live` olmadan komut önizleme ve NOT_EXECUTED durumlu JSON üretir. Ozan G2'de stresi, G3'e yetkili manuel geçiş ve geri dönüşü, ardından 30 dakika boyunca UART kanıtını yönetir. Kaan ortak zaman tabanlı AUX-I²S ölçümünü ve güvenli kuplaj, P01, temas kaybı ve gerekli 50 Hz koşullarını yönetir. Ege kayıt, sonuç dosyaları ve yazılım akışından sorumludur. Gecikme CSV'si `delay_ms` sütununda en az üç gözlem içerir. PAM8403 BTL çıkışına topraklı prob bağlanmaz. AUX-I²S ölçümü USB teslim gecikmesini kapsamıyor.

[Week 13 A](../../sdp/week-13/submissions/module-a-kaan/W13_A_interim-report-hardware-section.md) · [Week 13 B](../../sdp/week-13/submissions/module-b-ozan/W13_B_interim-report-embedded-protocol.md) · [Week 13 C](../../sdp/week-13/submissions/module-c-ege/W13_C_interim-report-software-evaluation.md) · [Week 14 prova](../../sdp/week-14/integration-demo-rehearsal.md)
