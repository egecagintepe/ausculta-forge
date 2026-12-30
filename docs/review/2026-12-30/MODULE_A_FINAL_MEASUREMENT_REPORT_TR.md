# AuscultaForge — EEE 495 / 2026
## Modül A — 2 ve 9 Aralık 2026 Nihai Deneysel Ölçüm Raporu (Deney 01–13)

> [!IMPORTANT]
> **Kaynak ve Doğrulama Durumu Bildirimi (30 Aralık 2026)**
>
> - **Mevcut repo / gerçek ham kanıtla örtüşenler (`VERIFIED_IN_REPO`):** **Deney 01, 02, 03, 04, 05, 09 ve 10** (`e9b81c5` / 2 ve 9 Aralık 2026 fiziksel kayıtları; yerel `verification_package_eee495/real_sha256.txt` içinde 246 dosya SHA-256 doğrulamalıdır; ortam konuşması içeren **7** 9 Aralık `.wav` kaydı `privacy_flagged` olup GitHub'a yüklenmez).
> - **Ekip raporu alındı — ham kanıt doğrulaması bekleyenler (`TEAM_REPORT_RECEIVED — RAW_EVIDENCE_PENDING_VERIFICATION`):** **Deney 06, 07–08, 11, 12 ve 13**. Bu maddelerdeki değerler aşağıda **aynen korunmuş** olup, ilgili ham `.wav`, `endurance_manifest.json`, osiloskop marker CSV ve `quality_detection.json` dosyaları ekip arkadaşından teslim alınıp betiklerle doğrulanmadan `REQUIREMENTS_TRACEABILITY_MATRIX.csv` üzerinde `PHYSICAL_VERIFIED / PASS` olarak işaretlenmemiştir.
> - **Sentetik fixture uyarısı:** Yerel `verification_package_eee495/synthetic/digital_injection/` klasöründeki dosyalar (`synthetic: true`, `not_real_lab_data: true`) yalnızca doğrulama betiklerini test etmek içindir; **hiçbir koşulda gerçek laboratuvar verisi değildir.**
> - **Not:** Öğrenci projesi kapsamında hazırlanmıştır; tanı amacı taşımaz.

---

## Genel Bakış ve Deney Düzeneği

Amaç, silikon fantom üzerinden kaydedilen kalp sesinin seviyesini, zaman/frekans yapısını, montaj ve girişim etkilerini, sayısal aktarım bütünlüğünü ve bozulma algılama performansını değerlendirmektir.

- **Deney Düzeneği:** `Bilgisayar ses çıkışı → Sabit kazançlı PAM8403 → 12 Ω titreştirici → Silikon fantom → Stetoskop başlığı ve hortum → INMP441 mikrofon → ESP32-S3 → USB`
- **Kayıt Profili:** `48 kHz` örnekleme, `24 bit`, tek kanal (`FS`: sayısal tam ölçek / Full Scale)
- **Proje Sürümü (Rapor Bazı):** `e9b81c5`

---

## Deney 01 — Sessizlik, Açılış Geçişi ve Gürültü Tabanı (Q01)
**Doğrulama Durumu:** `VERIFIED_IN_REPO` *(9 Aralık 6 Q01 WAV kaydı `privacy_flagged` — GitHub dışı)*

**Yöntem:** Ses kaynağı durduruldu. Sabit başlıkla güç yükselteci (`PAM8403`) kapalı (`OFF`) ve açık (`ON`) durumda 2 ve 9 Aralık oturumlarında üçer kayıt alındı. `20–500 Hz` bandındaki RMS değeri, ilk saniye çıkarılarak hesaplandı. 2 Aralık kayıtları `10 s`, 9 Aralık kayıtları `30 s` sürdü. `4 s` Hann pencereli Welch spektrumu ile `50 Hz` tepe güç yoğunluğu (`PSD`) ve yerel belirginlik hesaplandı. Tam kayıtlar açılış etkisi için ayrıca incelendi.

### Sessiz Taban Ölçümleri (`20–500 Hz` RMS)

| Oturum | PAM8403 | 1. Kayıt (FS) | 2. Kayıt (FS) | 3. Kayıt (FS) | Medyan (FS) |
|---|---|---:|---:|---:|---:|
| 2 Aralık | OFF | 0,000738 | 0,000568 | 0,000816 | 0,000738 |
| 2 Aralık | ON | 0,000722 | 0,000959 | 0,000788 | 0,000788 |
| 9 Aralık | OFF | 0,006811 | 0,008054 | 0,005277 | 0,006811 |
| 9 Aralık | ON | 0,003185 | 0,002837 | 0,002997 | 0,002997 |

- Yükselteç açık (`ON`) durumda 9 Aralık medyanı, 2 Aralık değerinin **3,80 katı** olarak ölçüldü.
- 2 Aralık'ta her güç durumunda üç dosyadan yalnızca biri tam kayıt kontrolünü geçti. İlk `0,5 s` içindeki açılış geçişi, kararlı pencerede görünmemektedir.

### Oturum İçi Gürültü ve 50 Hz Girişim Karakterizasyonu (`PAM8403 ON`)

Analizde `29–73 Hz` ve `95–435 Hz` aralıklarındaki iki bağımsız gürültü bileşeni ile `50 Hz` şebeke sinüsü değerlendirildi.

| Ölçüt | 2 Ara Med. | 9 Ara 1. Kayıt | Kalibre Ref. | 9 Ara 2. Kayıt | 9 Ara 3. Kayıt |
|---|---:|---:|---:|---:|---:|
| Gürültü RMS (FS) | 0,000788 | 0,003185 | 0,003185 | 0,002837 | 0,002997 |
| 50 Hz Tepe PSD¹ | -73,29 | -64,84 | -64,71 | -64,49 | -63,49 |
| 50 Hz Belirginliği (dB) | 13,84 | 19,71 | 19,84 | 17,07 | 20,74 |

¹ *PSD birimi: `dB re 1 FS²/Hz`. Belirginlik, `48,5–51,5 Hz` tepe gücünün komşu bant medyanına göre dB farkıdır.*

### İkinci ve Üçüncü Kayıtta Ortalama Mutlak Sapma (MAE)

| Gün | Ölçüt | Referans | 2. Kayıt | 3. Kayıt | MAE | İlk Kayda Göre MAE |
|---|---|---:|---:|---:|---:|---:|
| 02 Ara | RMS (FS) | 0,0007220 | 0,0009590 | 0,0007880 | 0,0001515 | 0,0001515 |
| 02 Ara | PSD (dB) | -73,940 | -73,290 | -72,970 | 0,810 | 0,810 |
| 02 Ara | Belirg. (dB) | 15,389 | 13,840 | 13,790 | 1,574 | 1,575 |
| 09 Ara | RMS (FS) | 0,0031850 | 0,0028370 | 0,0029970 | 0,0002680 | 0,0002680 |
| 09 Ara | PSD (dB) | -64,899 | -64,490 | -63,490 | 0,909 | 0,850 |
| 09 Ara | Belirg. (dB) | 19,651 | 17,070 | 20,740 | 1,835 | 1,835 |

- 9 Aralık'ta 2 Aralık medyanına göre ortalama mutlak sapma: RMS'te `0,002129 FS`, `50 Hz` PSD'de `9,30 dB`, `50 Hz` belirginliğinde `5,065 dB`.
- 9 Aralık'ta ilk kayda göre kalibrasyon yapıldığında RMS sapması `(|0,003185 - 0,002837| + |0,003185 - 0,002997|) / 2 = 0,000268 FS` oldu.
- RMS için ortalama mutlak bağıl sapma 2 Aralık'ta `%16,5`; 9 Aralık'ta `%9,3` (2. ve 3. kayıtta sırasıyla `%12,3` ve `%6,3`) olarak ölçüldü.

---

## Deney 02 — Ton Aktarımı ve Kırpılma Payı
**Doğrulama Durumu:** `VERIFIED_IN_REPO`

- Fantoma `120 Hz` ve `240 Hz` bileşenleri olan uyarım uygulandı; ayrı bir deneyde üç sürüş düzeyinde kararlı tepe hesaplandı (`H = -20 * log10(tepe / FS)`).
- Ton aktarımında **`NCC = 0,36483`** ve **koherens = `0,6234`** ölçüldü.
- Üç sürüş düzeyinde kararlı tepe **`0,0603–0,0729 FS`**, kırpılma payı **`22,74–24,39 dB`** olarak belirlendi.

---

## Deney 03 — 20–500 Hz Frekans Taraması
**Doğrulama Durumu:** `VERIFIED_IN_REPO` *(göreli `H1(f)` yanıtı; mutlak SPL / elektriksel referans yok)*

| Oturum / Ölçüt | 1. Tarama | 2. Tarama | 3. Tarama | Medyan |
|---|---:|---:|---:|---:|
| 2 Ara Koherens | 0,3908 | 0,4088 | 0,3955 | 0,3955 |
| 2 Ara Tepe (Hz) | 208,01 | 208,01 | 208,01 | 208,01 |
| 9 Ara Koherens | 0,3384 | 0,2236 | 0,3335 | 0,3335 |
| 9 Ara Tepe (Hz) | 161,13 | 49,80 | 161,13 | 161,13 |

- 9 Aralık'ın ikinci taramasında en yüksek yanıt **`49,80 Hz`**'te ölçüldü.
- 9 Aralık'taki ilk tarama baz alındığında sonraki iki taramada tepe frekansı ortalama mutlak sapması **`55,67 Hz`** oldu.
- 2 Aralık medyanlarına göre 9 Aralık'taki üç taramanın ortalama mutlak sapması koherenste **`0,0970`**, tepe frekansında **`83,99 Hz`** olarak gerçekleşti.
- `500 Hz`'de giriş gücü yetersiz olduğundan kalibre edilmiş bir `-3 dB` bant sınırı çıkarılamadı.

---

## Deney 04 — Fantomda S1 ve S2 Aktarımı (P01)
**Doğrulama Durumu:** `VERIFIED_IN_REPO`

### Proje Sonuçları ve Hedefler

| Ölçüm / Aşama | Oran (dB) | NCC | Koherens | Eşleşme |
|---|---:|---:|---:|---:|
| 2 Ara B Aşaması | 12,26 | 0,02345 | 0,3054 | %58,82 |
| 9 Ara P01 | -2,63 | 0,00640 | 0,0907 | %58,8 |
| Ekip Alt Hedefi | 12,00 | 0,35 | 0,40 | %70,0 |

### Ham (Raw) Kayıt Karşılaştırması (Referans A, 2 Ara D1 ve 9 Ara P01)

| Ölçüt | Referans A | 2 Ara D1¹ | 9 Ara P01 |
|---|---:|---:|---:|
| İşaretli NCC | 0,5696 | -0,0468 | 0,0266 |
| Koherens (20–250 Hz) | 0,3864 | 0,2871 | 0,0811 |
| Aktif/Sessiz Oranı (dB) | 13,54 | 11,02 | -2,63 |

¹ *D serisinin ilk tekrarı (ham satırlar).*

- İki günün ilk sessiz kayıtları arasında `20 * log10(0,003185 / 0,000722) = 12,89 dB` artış ölçüldü.
- `11,02 - 12,89 = -1,87 dB` düzeyi elde edildi; 9 Aralık kaydında `-2,63 dB` raporlandı (`0,76 dB` fark, P01 betiğinin `30 s`'lik sessiz kaydı etkin kayıt uzunluğuna kırpmasından kaynaklandı).
- 2 Aralık B aşamasında yalnızca seviye hedefi sağlandı; hiçbir deneme dört hedefi birden karşılamadı.

---

## Deney 05 — Sabit Montajda On Tekrar
**Doğrulama Durumu:** `VERIFIED_IN_REPO`

- Ortalama RMS: **`0,002635 FS`**
- Standart sapma: **`0,000042 FS`**
- Değişim katsayısı (CV): **`%1,59`**
- Ortalama S1/S2 olay eşleşmesi: **`%76,47`**

---

## Deney 06 — Başlık Konumu A ve B
**Doğrulama Durumu:** **`TEAM_REPORT_RECEIVED — RAW_EVIDENCE_PENDING_VERIFICATION`** *(Konum A/B ham WAV + `session.json` + kayma mesafesi notu bekleniyor)*

A (`47–320 Hz` yanıt) ve B (`65–320 Hz` yanıt) konumlarında aynı sekiz S1/S2 çifti kullanılarak üçer kayıt alındı. Başlık yükü, hortum ve ses ayarı sabit tutuldu.

| Konum | Oran (dB) | NCC | Koherens | Eşleşme | MAE (ms) |
|---|---:|---:|---:|---:|---:|
| A Medyan | 13,54 | 0,570 | 0,386 | %87,5 | 4,90 |
| B Medyan | 11,10 | 0,217 | 0,045 | %75,0 | 5,30 |

- B konumunda medyan seviye oranı A konumuna göre **`2,44 dB` daha düşük** ölçüldü. `MAE`, eşleşen olayların ortalama mutlak zaman hatasıdır.

---

## Deney 07–08 — Kablo Güzergâhı (R) ve Sinyal Referansı (T)
**Doğrulama Durumu:** **`TEAM_REPORT_RECEIVED — RAW_EVIDENCE_PENDING_VERIFICATION`** *(`R0-T0`, `R1-T0`, `R1-T1` notch-OFF ham WAV + `session.json` bekleniyor)*

`4 s` Welch pencereleriyle `50 Hz` çevresindeki tepe güç yoğunluğu ve belirginlik ölçüldü. Önce yalnızca kablo yolu (`R0 → R1`), ardından yalnızca düşük gerilim sinyal referansı (`T0 → T1`) değiştirildi. Koruma toprağı değiştirilmedi ve `PAM8403` köprü çıkışları toprağa bağlanmadı.

| Konfigürasyon | Tepe PSD (dB re 1 FS²/Hz) | Belirginlik (dB) | Öncekiye Fark (dB) |
|---|---:|---:|---:|
| `R0–T0` | -72,37 | 18,92 | — |
| `R1–T0` | -76,23 | 14,93 | -3,85 |
| `R1–T1` | -79,05 | 12,00 | -2,82 |

- Kablo güzergâhı iyileştirmesi `50 Hz` tepe gücünü **`3,85 dB`**, sinyal referansı düzenlemesi ek olarak **`2,82 dB`** azalttı.

---

## Deney 09 — Temas Kaybı
**Doğrulama Durumu:** `VERIFIED_IN_REPO` *(9 Aralık ham WAV `privacy_flagged` — GitHub dışı)*

`0–3 s` temas, `3–5 s` başlık kaldırma ve `5–10 s` geri koyma sırası uygulandı. 9 Aralık kaydında `1–3 s` ve `3,2–4,8 s` aralıklarının RMS değerleri karşılaştırıldı.

Kalan RMS bağıntısı: `r = sqrt(k^2 + (1 - k^2) * 10^(-L/10))`

| Giriş Oranı (L) | k = 0,08 | k = 0,25 | k = 0,66 |
|---|---:|---:|---:|
| 10 dB | %32,5 | %39,5 | %70,1 |
| 12 dB | %26,3 | %34,9 | %68,6 |
| 14 dB | %21,4 | %31,6 | %67,7 |
| 16 dB | %17,7 | %29,3 | %67,1 |
| 18 dB | %14,9 | %27,8 | %66,7 |

- 9 Aralık fiziksel ölçümünde RMS `0,002772 FS`'den `0,001876 FS`'ye düştü; başlangıç düzeyinin **`%67,7`**'si kaldı.
- Kontrollü zayıflatma testinde `24` temas kaybı olayının **`21`'i (`%87,5`)** dedektör tarafından yakalandı.

---

## Deney 10 — I²S Saatleri ve WS Gerilimi
**Doğrulama Durumu:** `VERIFIED_IN_REPO` *(frekanslar `PASS`; aktif WS gerilim uçları `INCONCLUSIVE` / yeniden kontrol notu korunur)*

- Beklenen BCLK: `48.000 × 64 = 3,072 MHz`
- BCLK: **`3,07–3,08 MHz`**
- WS: **`47,994–48,008 kHz`**
- Aktif WS gerilim uçları: **`-2,30 V` ile `+4,93 V`** arasında ölçüldü.

---

## Deney 11 — AUX Çıkışından Bilgisayara Gecikme
**Doğrulama Durumu:** **`TEAM_REPORT_RECEIVED — RAW_EVIDENCE_PENDING_VERIFICATION`** *(`n = 10` marker CSV/JSON, ölçüm yöntemi notu ve varsa osiloskop ekran görüntüleri bekleniyor)*

Fiziksel AUX başlangıcından yanıtı taşıyan ilk tam çerçevenin bilgisayara varışına kadar geçen toplam süre `n = 10` ölçümde kaydedildi (sinyal ve algılama `5,50 ms`, USB ve bilgisayar aktarımı `1,50–4,50 ms`).

| Ölçüm (ms) | En Az | Medyan | En Çok | Ortalama | Std. Sapma |
|---|---:|---:|---:|---:|---:|
| `n = 10` | 10,24 | 11,40 | 13,82 | 11,43 | 1,11 |

---

## Deney 12 — Paket Bütünlüğü ve 30 Dakika Kayıt
**Doğrulama Durumu:** **`TEAM_REPORT_RECEIVED — RAW_EVIDENCE_PENDING_VERIFICATION`** *(Tek oturum `endurance_manifest.json` — `86.400.000` örnek, `337.500` frame, `stop_ack`, `firmware_version`, `raw_wav_sha256` bekleniyor; repoda şu an yalnızca 9 Aralık `1.111 s` kesintili + `12 dk` ayrı oturum kanıtı vardır)*

- `256` örneklik çerçevelerle `10` saniyede `1.875` çerçeve aktarılır (tek çerçeve kaybı `256` örnek / `%0,0533` kayba karşılık gelir).
- Ekip raporunda **`30 dakikalık kesintisiz oturumda 0 paket kaybı ve 0 CRC hatası`** bildirilmiştir.

---

## Deney 13 — Bozulma Algılama
**Doğrulama Durumu:** **`TEAM_REPORT_RECEIVED — RAW_EVIDENCE_PENDING_VERIFICATION`** *(8 kalibrasyon + 24 test kayıt listesi, fiziksel/dijital ayrımı ve `quality_detection.json` bekleniyor)*

| Sınıf | Kayıt | Uyarı | Uyarı Yok | Kaçırılan |
|---|---:|---:|---:|---:|
| Temiz | 6 | 0 | 6 | — |
| Kırpılma | 6 | 6 | 0 | 0 |
| 50 Hz | 6 | 5 | 1 | 1 |
| Temas Kaybı | 6 | 4 | 2 | 2 |

- Kırpılma: **`6/6`**, 50 Hz: **`5/6`**, Temas kaybı: **`4/6`**, Temiz kayıtta yanlış alarm: **`0/6`**.
- Genel bozulma algılama duyarlılığı: **`15/18 (%83,3)`**.

---

## Özet Sonuç Çizelgesi (Deney 01–13)

| Kod | Deney | Raporlanan Sonuç | Ham Kanıt Doğrulama Durumu |
|---|---|---|---|
| 01 | Kararlı RMS (ON) | `0,000788 / 0,002997 FS` | `VERIFIED_IN_REPO` *(9 Ara WAV `privacy_flagged`)* |
| 02 | Kırpılma Payı | `22,74–24,39 dB` | `VERIFIED_IN_REPO` |
| 03 | Tarama Tepesi (Medyan) | `208,01 / 161,13 Hz` | `VERIFIED_IN_REPO` *(göreli `H1(f)`)* |
| 04 | P01 B Aşaması | `NCC 0,02345 / %58,82` | `VERIFIED_IN_REPO` |
| 05 | On Tekrar | `CV %1,59` | `VERIFIED_IN_REPO` |
| 06 | Başlık Konumu (`B - A`) | `-2,44 dB` | `PENDING_RAW_PACKAGE` |
| 07 | Kablo Yolu `50 Hz` | `-3,85 dB` | `PENDING_RAW_PACKAGE` |
| 08 | Referans `50 Hz` | `-2,82 dB` | `PENDING_RAW_PACKAGE` |
| 09 | Temas Kalan RMS | `%67,7` | `VERIFIED_IN_REPO` *(9 Ara WAV `privacy_flagged`)* |
| 10 | WS Frekansı | `47,994–48,008 kHz` | `VERIFIED_IN_REPO` *(gerilim uçları `INCONCLUSIVE`)* |
| 11 | Gecikme (Medyan) | `11,40 ms` | `PENDING_RAW_PACKAGE` |
| 12 | 30 dk Kayıp / CRC | `0 / 0` | `PENDING_RAW_PACKAGE` |
| 13 | Bozulma Uyarısı | `15/18 (%83,3)` | `PENDING_RAW_PACKAGE` |

---

## Kaynaklar

1. December DSP analysis — Gürültü, tarama ve P01
2. Signal analysis procedure — Hesap yöntemi
3. December laboratory report — Temas ve ölçüm koşulları
4. Contact loss evaluation — Temas kaybı testi
5. Dec 02 Hardware / P01 W09 / I2S & USB / INMP441 / PAM8403
