# Dijital Mikrofon Deneysel Doğrulama Kapanış Özeti

**Tarih:** 2026-12-31  
**Kapsam:** Dijital mikrofon donanım, sinyal kalitesi, şebeke gürültüsü, uçtan uca gecikme, uzun süreli dayanıklılık ve otomatik kalite algılama deneylerinin (D06, D07/08, D11, D12, D13 ve Genel PCM Kontrolü) tamamlanması ve doğrulanması.

Bu belge, öğretim üyeleri eşliğinde yürütülen 2026-12-31 deney oturumunun nihai kapanış özetidir. Detaylı tablolar için bkz. [LAB_RESULTS_2026-12-31.md](LAB_RESULTS_2026-12-31.md) ve ham/doğrulanmış veriler için `experiments/lab_results_20261231/`.

---

## 1. Yönetici Özeti

Tüm dijital mikrofon deney aşamaları başarıyla tamamlanmış, elde edilen tüm CSV/JSON kayıtları depo içine yapılandırılmış olarak eklenmiş ve hesaplamalar Python doğrulama betiği ile tekrar üretilebilir biçimde onaylanmıştır.

- **Akustik Konumlandırma ve Tekrarlanabilirlik (D06):** A grubu (A1–A3) ortalama `13.88 dB` sinyal/sessiz oranı, `0.5450` NCC, `0.3482` koherans, `40/48 (%83.33)` olay tespiti ve `5.20 ms` ortalama MAE sağlamıştır. B grubu (B1–B3) ise ortalama `9.80 dB` oran ve `38/48 (%79.17)` olay tespiti vermiştir. Toplamda `78/96 (%81.25)` olay yakalanmıştır.
- **Şebeke Gürültüsü ve WS Voltaj Doğrulaması (D07/08):** `R1-T0` (ölçek `0.64`, teorik `-3.88 dB`) ve `R1-T1` (ölçek `0.46`, teorik `-6.74 dB`) koşullarında 50/100/150 Hz PSD zayıflamaları teoriyle uyumludur (`-3.68/-3.94/-3.78 dB` ve `-6.33/-6.84/-6.48 dB`). WS hattı manuel ölçümünde `ws_v_min = -2.3 V`, `ws_v_max = 4.93 V`, `vpp_v = 7.23 V` (10x prob, kısa-toprak yaylı klips) kaydedilmiştir.
- **Uçtan Uca Gecikme (D11):** `n = 10` ölçümde ortalama `11.43 ms`, medyan `11.40 ms`, standart sapma `1.11 ms`, aralık `[10.24, 13.82] ms` bulunmuştur. Marker düzeltmesi `0.8 ms (±0.1 ms)` olup `LAB_latency.csv` üzerinde marker ortalaması `0.821 ms (±0.043 ms)` ve `aux→pc` toplam ortalaması `11.476 ms` olarak hesaplanmıştır.
- **Çerçeve Sayacı ve 30 Dakika Dayanıklılık (D12):** `G3 1.2.0` firmware ile 1800 s (30 dk) @ `48000 Hz` akışta `86,400,000` sample / `337,500` frame eksiksiz alınmıştır (`0` sequence gap, `0` CRC hatası, `0` duplicate, `0` dropped sample, `0` DMA/ring overflow, `0` USB kopma/timeout, Stop ACK alındı). 10 s sentetik kayıp örneğinde (`missing_frame_901`) kayıp oranı `1/1875 = %0.0533` olarak doğrulanmıştır.
- **Otomatik Kalite Algılama (D13):** Kalibrasyon orta nokta eşiği `(0.00715 + 0.08263) / 2 = 0.04489` olarak doğrulanmıştır. 24 test dosyasında genel doğruluk `21/24 (%87.50)`, bozuk dosya yakalama oranı `15/18 (%83.33)` ve yanlış pozitif oranı `0/6 (%0.00)` elde edilmiştir (`clean: 6/6`, `clip: 6/6`, `hum: 5/6`, `loss: 4/6`).

---

## 2. Deney Kapsam Tamamlama Matrisi

| Deney Paketi | Durum | Temel Çıktı | Doğrulama Kaynağı |
|---|---|---|---|
| Genel PCM Kontrolü | Tamamlandı | 54 dosya, eşik `0.04489`, 24 tahmin / 6 vuruş sayısı uyumu | `LAB_pcm_check.json` |
| D06 Pozisyon & Sessiz Referans | Tamamlandı | Genel `78/96 (%81.25)` hit, sessiz steady `-62.55 dB` | `LAB_position_summary.csv`, `LAB_quiet.csv` |
| D06 Olay Eşleşmeleri & Tanısal | Tamamlandı | Eksik olay indeksleri ve sınırsız tanısal bayraklar | `data/D06/*.csv` |
| D07/08 Şebeke Gürültüsü & WS | Tamamlandı | 50/100/150 Hz zayıflama uyumu, WS `Vpp = 7.23 V` | `LAB_mains.csv`, `ws_voltage_manual.json` |
| D11 Uçtan Uca Gecikme | Tamamlandı | Medyan `11.40 ms`, aralık `[10.24, 13.82] ms` | `LAB_latency_summary.json`, `data/D11/LAB_latency.csv` |
| D12 Çerçeve & 30 dk Dayanıklılık | Tamamlandı | 30 dk `0` hata, `337,500` frame, Stop ACK ok | `LAB_10s_frame_counter_example.csv`, `endurance_manifest.json` |
| D13 Kalibrasyon & Kalite Algılama | Tamamlandı | Eşik `0.04489`, `21/24 (%87.50)` doğruluk, `0/6` FP | `LAB_calibration.csv`, `LAB_quality_detection.json`, `data/D13/*.csv` |

---

## 3. Bilinen Sınırlamalar ve Sonraki Adım Notları

- **D06 B grubu:** B grubu pozisyonlarında NCC (`0.0668–0.2578`) ve koherans (`0.0133–0.0583`) A grubuna kıyasla daha düşüktür; sınırsız tanısal analizde B1–B3'te `LEVEL+COH` (ve B1/B2'de `NCC`) bayrakları gözlenmiştir.
- **D13 sınır durumları:** `T_hum_1` (hum gücü `0.0382`, eşik `0.04489` altında) ve `T_loss_5` / `T_loss_6` testleri `clean` olarak sınıflandırılmıştır; ancak yanlış pozitif oranı `%0` korunmuştur.
- **Tez / final rapor entegrasyonu:** Bu kapanış paketindeki tüm tablolar ve `computed_metrics_summary.json` doğrudan final rapor ve sunum materyallerine aktarılabilir durumdadır.
