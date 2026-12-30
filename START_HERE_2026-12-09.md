> **Redirect:** Superseded for Semester I closeout — see [docs/lab/final-campaign/LAB_DAY_GUIDE_TR.md](docs/lab/final-campaign/LAB_DAY_GUIDE_TR.md) and `START_LAB_FINAL.ps1`.

# AuscultaForge · 9 Aralık Çarşamba laboratuvar kılavuzu

**Hazırlık GO. Fiziksel kabul ve flash yetkisi açık.** Kaan düzenek, kuplaj ve ölçüm koşullarını yönetir. Ozan bağlantı, cihaz kimliği, yetkili firmware geçişi ve osiloskop ölçümünü yönetir. Ege uygulamayı, deney sırasını ve kanıt dosyalarını yönetir.

## 1. Laptop hazırlığı

Paketi yerel, yazılabilir bir klasöre çıkarın ve PowerShell'i paket kökünde açın. Paket SHA-256 değerini teslimdeki dış `SHA256.txt` ile karşılaştırın. Çıkarılan dosyalar için kökte `SHA256SUMS.txt` bulunur. **Windows x64**, Python **3.11 x64** ve WebView2 Runtime kullanın. Eksikse `dependencies/installers` altındaki imzası doğrulanmış kurucuları kullanıcı yetkisiyle açın. Kurulumu bir kez yapın. [Python 3.11.9](https://www.python.org/downloads/release/python-3119/) · [Microsoft WebView2](https://developer.microsoft.com/en-us/microsoft-edge/webview2/)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install --no-index --find-links dependencies/wheelhouse -r software/requirements.txt matplotlib
.\app\auscultaforge-desktop.exe
```

- **Sensor Hardware** ekranında fiziksel cihazın portunu Aygıt Yöneticisinden teyit edin. 2 Aralık'taki port COM10 idi. Bu oturumda aynı port numarasını varsaymayın.
- **Lab Campaign** ekranında simülasyon kutusunu işaretleyerek çevrimdışı prova yapın. ZIP içinde `campaign_manifest.json`, `run_index.csv` ve `SHA256SUMS.txt` beklenir. Fiziksel adımlar için aşağıdaki PowerShell komutu kullanılır.
- **Validation Workbench** kayıt inceleme içindir. Ev ekranındaki dosya seçiciyle paket içindeki `data/raw/week6_real_pcg_20261026/circor/40058_AV.wav` dosyasını açarak çevrimdışı görüntülemeyi kontrol edin. Bu WAV oynatma referansıdır. 2 Aralık mikrofon kaydı olarak etiketlemeyin.
- Fiziksel komuttan önce masaüstünde **STOP → Disconnect** yapın. Aynı seri portu uygulama, CLI ve bir terminal eşzamanlı kullanmasın.

| Ekran | Kontrol |
| --- | --- |
| [Cihaz bağlantısı](docs/lab/2026-12-09/screenshots/01-device-simulated.png) | Görselde test kaynağı simülasyondur. Fiziksel oturumda COM + UID + firmware arayın. |
| [Validation Workbench](docs/lab/2026-12-09/screenshots/02-analysis-workbench.png) | Kayıt meta verisini, ham dalgayı ve bütünlük raporunu açın. |
| [Çevrimdışı referans WAV](docs/lab/2026-12-09/screenshots/03-reference-wav.png) | Dosya adı ve kaynak etiketini kontrol edin. |
| [Türkçe kampanya provası](docs/lab/2026-12-09/screenshots/04-campaign-turkish.png) | 7/7 sanal kontrol, fiziksel bekleme ve kanıt ZIP'i görünür. |

## 2. Bağlantılar ve fiziksel kontrol

Bağlantıları güç kapalıyken, kart üstündeki baskıları ve mevcut onaylı düzeni okuyarak kontrol edin. Fixture, kullanılan çıkış kanalı, ses düzeyi ve gerçek besleme voltajını kayda geçirin. [2 Aralık donanım kaydı](docs/lab/2026-12-02/MODULE_A_KAAN_DEC02_HARDWARE_REPORT.md) · [2 Aralık USB ve pin kaydı](docs/lab/2026-12-02/MODULE_B_OZAN_DEC02_EMBEDDED_USB_REPORT.md)

| Kaynak | Hedef |
| --- | --- |
| ESP32-S3 **3V3** | INMP441 **VDD**. Multimetreyi VDD–GND üzerine bağlayıp yaklaşık 3,3 V doğrulayın. INMP441'e 5 V vermeyin. |
| ESP32-S3 **GND** | INMP441 **GND** ve **L/R**. Sol I²S slotu. |
| ESP32-S3 **GPIO4** | INMP441 **SCK/BCLK**. |
| ESP32-S3 **GPIO5** | INMP441 **WS/LRCLK**. |
| INMP441 **SD** | ESP32-S3 **GPIO6/DIN**. |
| Laptop veri kablosu | ESP32-S3 kartın native **USB** girişi. CDC numarasını yeniden kontrol edin. |
| Laptop AUX | PAM8403 tek uçlu **L-IN** için 3,5 mm TRS tip, **R-IN** için ring, giriş GND için sleeve. Onaylı mevcut kanalı koruyun. L ve R'yi kısa devre etmeyin. |
| Regüle **5 V** | PAM8403 **VCC/5V** ve kendi besleme **GND** ucu. Kart etiketini ve polariteyi teyit edin. |
| 12 Ω exciter | Seçilen kanalın eşleşen **L+/L−** veya **R+/R−** ucu. İki ucu da BTL çıkışına bırakın. |
| Exciter ve fantom | Sabit transfer yüzeyi → silikon fantom → stetoskop başlığı → sızdırmaz akustik hacim → INMP441. Açıklığı kapatmayın. |

Üretici kaynakları. [INMP441](https://invensense.tdk.com/wp-content/uploads/2015/02/INMP441.pdf) · [PAM8403](https://www.diodes.com/part/view/PAM8403)

- [ ] Kablolar ve 3,3 V kontrol edildi. Seyrek kopma, ısınma, koku veya sürücü klibi görülürse durun.
- [ ] PAM8403 sabit kazançlı. Windows çıkış cihazı ve düzeyi teyit edildi. 2 Aralık'taki %100 değerini başlangıç ayarı olarak almayın. Düşük seviyeden başlayın.
- [ ] Fantom ve göğüs başlığı sabit. Kuplaj, ses seviyesi ve ortam koşulu not edildi. Numune verisi diski yazılabilir ve yeterli boş alanı var.
- [ ] G2 ve G3 paket hash'leri kontrol edildi. Fiziksel yükleme kararı ve geri dönüş planı Ozan'da.
- [ ] Osiloskop ve prob toprakları güvenli. Hazır değilse gecikme adımını atlayın.

## 3. Osiloskop ve zaman tabanı

**PAM8403 hoparlör çıkışlarının hiçbir ucuna topraklı prob veya logic analyzer GND takmayın.** İki uç da sürülür. Toprak referansları önceden doğrulanmış ortak güvenli referansa bağlanır. Referansların birleştirilmesi güvenli değilse uygun izole/diferansiyel giriş kullanın. Bu kurulumda PAM8403 çıkışını ölçmeye gerek yoktur. [PAM8403 üretici sayfası](https://www.diodes.com/part/view/PAM8403)

1. Bir MSO/ortak zaman tabanında CH1 prob ucunu seçilen **tek uçlu AUX giriş sinyaline** ve referansını doğrulanmış AUX giriş toprağına bağlayın. Dijital girişlerde **BCLK/WS/SD** ile doğrulanmış ESP32 GND'yi görüntüleyin. Topraklanmış ayrı problarla iki bağımsız toprağı farkında olmadan birleştirmeyin.
2. Aynı güvenli kısa uyarımı tekrar edin. AUX başlangıç eşiğini ve I²S sol slotunda akustik tepkiyi saptama kuralını ölçümden önce yazın ve sabit tutun. BCLK/WS kenarları sürekli aktığı için tek başına akustik tepki işareti olarak kullanılmaz.
3. En az üç olayda `t_I2S_tepki − t_AUX` ölçün. Ölçüm ekranı, zaman tabanı, örnek aralığı, eşik, koşul ve belirsizliği saklayın. CLI'ya başlığında `delay_ms` olan CSV ve pozitif belirsizlik değeri verin. Çıktı medyan, p95, maksimum ve belirsizliktir.
4. Bu yol **AUX–I²S** gecikmesidir. USB/PC/render uç noktası için ortak saat üzerinde ayrıca doğrulanmış işaret gerekir.

## 4. Tek kampanya komutu

Paket kökünde `COMx` yerine doğrulanmış portu girin. Aynı komut mevcut `campaign.json` varsa **devam moduna** geçer. Her fiziksel adım için ekrandaki **EVET** onayı operatöre aittir.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/hardware/START_LAB_2026-12-09.ps1 -Port COMx
```

Donanımsız kontrol için ayrı çıktı dizini kullanarak `-Port COMx` yerine `-Preview -Output experiments/sessions/wednesday_preview` verin. `campaign.json` içinde `OFFLINE_PREVIEW` ve 11 adet `NOT_EXECUTED` beklenir.

| Adım | Beklenen çıktı ve kabul |
| --- | --- |
| Kimlik ve G2 kısa referansı | Gerçek COM, UID, HELLO **1.1.0**, 48 kHz mono. `g2_reference` altında 480.000 örneklik WAV ve yan kayıt. |
| G2 USB stresi | `g2_usb.json` içinde 0/20/100/500 ms, gerçek uygulanan duraklamalar ve temiz son deneme. Hata/kayıp varsa ilgili koşul FAIL. Temiz 1.1.0 STOP'ta belgelenen tek 256 örneklik bitiş kuyruğu ayrı sayılır. |
| G3 geçişi | Aynı UID ve HELLO **1.2.0**. Paket SHA yalnız dosyanın bütünlüğünü, HELLO yanıtı kartın bildirdiği sürümü gösterir. Manuel geçiş ve rollback fiziksel yetkiyle yürütülür. Yetki yoksa promptu geçmeyin. |
| Kesintisiz 30 dakika | `g3_endurance/endurance_manifest.json` + `endurance_raw.wav`. Tek oturumda 86.400.000 örnek, 337.500 frame, 259.200.044 bayt PCM24 WAV, sıfır CRC/indeks/sıra/taşma ve normal STOP_ACK. |
| Gecikme, Q01 ve sweep | Scope CSV sonucu `campaign.json` içinde. Q01 için OFF/ON koşullarının her birinde 3 × 30 s. Sweep, kalibre edilmemiş göreli yanıt olarak saklanır. |
| P01 | `p01` raporu ve eşleşmiş sessiz taban. Çalışan gate SNR ≥12 dB, signed NCC ≥0,35, 20–250 Hz coherence ≥0,40, S1/S2 ≥%70 ve zamanlama kapıları. Near-clip için `abs(x)≥0.98` oranı <%0,05, peak <0,99 ve sabit/sessiz sinyal reddi. 2 Aralık tarihli tarihsel kılavuzda geçen %0,01 farklı bir hedeftir. |
| Temas kaybı ve 50 Hz | `contact/contact_loss_report.json` 3–5 s işaretli aralığı verir. Gerekli ise aynı mekanik koşullarda sessiz 50 Hz karşılaştırmasını kaydedin. |

## 5. Hata durumunda

- **Port kayıp veya meşgul** UI'ı ve diğer seri okuyucuları kapatın. Veri kablosu ve native USB girişini doğrulayın. Aygıt Yöneticisini yeniden açıp yeni COM değeriyle aynı komutu çalıştırın.
- **UID veya sürüm uyuşmuyor** Ölçümü başlatmayın. Önce fiziksel kartı ve yetkili firmware paketini doğrulayın. G2 rollback dizini `firmware/releases/g2_candidate_20261117`. G3 dosyaları `firmware/flash/G3`. Paket üzerindeki hazırlık durumu flash yetkisi içermez.
- **Ctrl+C, kablo kopması veya STOP hatası** `campaign.json` ve `attempts/` dizinini koruyun. Cihazın durduğunu teyit edip aynı komutu çalıştırın. CLI aynı UID ve beklenen sürümden sonra yarım kalan adımı yeni deneme dizinine yazar. Masaüstü **manuel Stop** dosyayı kapatabilir. Cihazın STOP aldığı ayrıca teyit edilir.
- **Tamamlanmış FAIL/INCONCLUSIVE** İlk sonucu saklayın. Yeni ölçüm için komuta yeni `-Output` verin. Akustik performans düşüklüğünü ölçüm koşulu ve kuplajla birlikte raporlayın.
- **Boş alan veya yazma izni hatası** Yeni yazılabilir yerel dizin seçin. Eksik dosyanın üzerine yazmayın. Nihai kanıt, WAV ve SHA ile JSON birlikte değerlendirilir.

[Laboratuvar kanıt föyü](docs/engineering/implementation/LAB_EVIDENCE_TEMPLATE.pdf) · [9 Aralık hazırlık raporu](docs/lab/2026-12-09/READINESS_REPORT.md)
