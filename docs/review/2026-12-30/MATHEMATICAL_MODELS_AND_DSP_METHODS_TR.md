# AuscultaForge — Matematiksel Modeller ve Sayısal Sinyal İşleme (DSP) Yöntemleri

**Tarih:** 30 Aralık 2026  
**Kapsam:** EEE 495 Dönem I Nihai Teknik Dokümantasyonu (Modül A/B/C ortak yöntem referansı)  
**Kod Tabanı Referansı:** `feature/semester-1-final @ 9f0a34a` (`G3 1.2.0` final firmware, `G2 1.1.0` rollback)

> [!NOTE]
> Bu belgede verilen tüm eşitlikler, pencere uzunlukları, bant sınırları ve karar eşikleri doğrudan depo içindeki doğrulama araçlarının (`tools/hardware/*.py`) gerçek kaynak kodlarıyla birebir örtüşür. Ölçüm statüleri (`VERIFIED_IN_REPO` vs `PENDING_RAW_PACKAGE`) ilgili deney raporunda ayrıca korunur. **Öğrenci projesi kapsamında hazırlanmıştır; klinik tanı amacı taşımaz.**

---

## 1. I²S Saatleme, Çerçeveleme ve Veri Akış Modeli

INMP441 dijital MEMS mikrofon ve ESP32-S3 arasındaki tek kanallı (`mono`) 24-bit / 48 kHz I²S zinciri aşağıdaki kesin saat ve paket büyüklüğü bağıntılarıyla modellenir:

$$f_{\mathrm{BCLK}} = 64 \cdot f_s = 64 \times 48\,000\ \mathrm{Hz} = 3{,}072\ \mathrm{MHz}$$

$$f_{\mathrm{WS}} = f_s = 48\,000\ \mathrm{Hz}$$

Her USB ses paketi (çerçeve) $N_{\mathrm{frame}} = 256$ örnek taşır:

$$T_{\mathrm{frame}} = \frac{N_{\mathrm{frame}}}{f_s} = \frac{256}{48\,000} \approx 5{,}333\ \mathrm{ms}$$

$$R_{\mathrm{frame}} = \frac{f_s}{N_{\mathrm{frame}}} = 187{,}5\ \mathrm{çerçeve/s} \quad \Longrightarrow \quad 10\ \mathrm{s} = 1\,875\ \mathrm{çerçeve}$$

Tek bir çerçevenin `10 s` kayıt içindeki göreli örnek kaybı etkisi:

$$\epsilon_{\mathrm{1\,frame, 10\,s}} = \frac{256}{480\,000} \times 100\% = \%0{,}0533$$

30 dakikalık (`1800 s`) tek oturumlu kesintisiz `G3` dayanıklılık kaydı için zorunlu örnek ve çerçeve sayıları (`validate_endurance_manifest.py`):

$$N_{\mathrm{30\,min}} = 1\,800 \times 48\,000 = 86\,400\,000\ \mathrm{örnek}, \qquad F_{\mathrm{30\,min}} = \frac{86\,400\,000}{256} = 337\,500\ \mathrm{çerçeve}$$

Saatlik ham float32 depolama gereksinimi (`4 byte/örnek`, 1 kanal — `ADR-0006`):

$$B_{\mathrm{hour}} = 48\,000 \times 4 \times 3\,600 = 691\,200\,000\ \mathrm{B/saat} \quad (24\text{-bit paketlenmiş: } 518{,}4\ \mathrm{MB/saat})$$

*(Not: `ADR-0006` içindeki `518,4 MB/saat` değeri $48\,000 \times 3 \times 3\,600 = 518{,}4 \times 10^6\ \mathrm{B}$ hesabı ile 24-bit/örnek paketlenmiş ham veri hızına karşılık gelir.)*

---

## 2. Bant Sınırlı RMS, SNR ve Kırpılma Payı (Headroom)

Açılış geçişi (`I²S` ilk `0,5–1,0 s`) kararlı durum istatistiklerini bozmaması için dışlanır; ham `.wav` kayıtları kesinlikle kırpılmadan veya değiştirilmeden saklanır.

**4. dereceden sıfır-fazlı Butterworth bant geçiren filtre** (`20–500 Hz`, `sosfiltfilt`) sonrası kararlı pencere $x_b[n]$ ($n = n_0, \dots, N-1$) üzerinde RMS:

$$x_{\mathrm{RMS}} = \sqrt{\frac{1}{N - n_0} \sum_{n=n_0}^{N-1} x_b[n]^2}$$

**Aktif / Sessiz Seviye Oranı (SNR yaklaşımı, dB):**

$$\mathrm{SNR}_{\mathrm{dB}} = 20 \log_{10}\!\left(\frac{x_{\mathrm{RMS, aktif}}}{x_{\mathrm{RMS, sessiz}}}\right)$$

Örnek oturumlar arası karşılaştırma (2 Ara → 9 Ara `PAM8403 ON` ilk sessiz kayıtlar):

$$\Delta L_{\mathrm{noise}} = 20 \log_{10}\!\left(\frac{0{,}003185}{0{,}000722}\right) = 12{,}89\ \mathrm{dB}$$

Bu artış, aynı uyarı seviyesinde 2 Ara D1 (`11,02 dB`) kaydından düşüldüğünde $11{,}02 - 12{,}89 = -1{,}87\ \mathrm{dB}$ seviyesini açıklar; 9 Ara'da ölçülen `-2,63 dB` ile kalan `0,76 dB` fark, `30 s` sessiz kaydın etkin kayıt uzunluğuna eşlenmesi kaynaklı pencere etkisidir.

**Dijital Kırpılma Payı (Headroom, dB):**

$$H_{\mathrm{dB}} = -20 \log_{10}\!\left(\frac{\max_n |x[n]|}{\mathrm{FS}}\right)$$

---

## 3. Welch Güç Spektral Yoğunluğu (PSD) ve 50 Hz Belirginlik Modeli

Şebeke girişimi analizleri **notch filtresi kapalı (`notch_enabled = false`)**, ilk `skip_s = 1,0 s` açılış geçişi atlanarak ve **`4 s` Hann penceresi** (`%50` örtüşme) ile yapılır (`tools/hardware/analyze_mains_layouts.py`):

$$N_{\mathrm{perseg}} = 4 \cdot f_s, \qquad \Delta f = \frac{f_s}{N_{\mathrm{perseg}}} = 0{,}25\ \mathrm{Hz}$$

$\Delta f = 0{,}25\ \mathrm{Hz}$ çözünürlüğü, `50 Hz`, `100 Hz` ve `150 Hz` dar bant tepelerinin komşu gürültü tabanından ayrılması için yeterlidir. Her merkez frekans $f_c \in \{50, 100, 150\}\ \mathrm{Hz}$ için tepe ve yerel arka plan bantları:

$$\mathcal{B}_{\mathrm{peak}}(f_c) = [f_c - 1{,}5,\ f_c + 1{,}5]\ \mathrm{Hz}$$

$$\mathcal{B}_{\mathrm{bg}}(f_c) = [f_c - 8{,}0,\ f_c - 2{,}5]\ \mathrm{Hz} \;\cup\; [f_c + 2{,}5,\ f_c + 8{,}0]\ \mathrm{Hz}$$

**50 Hz Yerel Belirginlik (`prominence`, dB):**

$$P_{\mathrm{prom}}(f_c) = 10 \log_{10}\!\left(\frac{\max_{f \in \mathcal{B}_{\mathrm{peak}}(f_c)} S_{xx}(f)}{\operatorname{median}_{f \in \mathcal{B}_{\mathrm{bg}}(f_c)} S_{xx}(f)}\right)$$

**Düzenler arası kablo (`R`) ve referans (`T`) etkisi karar kuralı:**

$$\Delta_{\mathrm{cable}} = \operatorname{median}\!\left(P_{\mathrm{R1\text{-}T0}}\right) - \operatorname{median}\!\left(P_{\mathrm{R0\text{-}T0}}\right)$$

$$\Delta_{\mathrm{ref}} = \operatorname{median}\!\left(P_{\mathrm{R1\text{-}T1}}\right) - \operatorname{median}\!\left(P_{\mathrm{R1\text{-}T0}}\right)$$

$$R_{\mathrm{rep}} = \max\!\left(\mathrm{range}_A,\ \mathrm{range}_B\right), \qquad \text{karar} = \begin{cases}\mathrm{INCONCLUSIVE}, & |\Delta| < R_{\mathrm{rep}} \\ \mathrm{RESOLVED}, & |\Delta| \ge R_{\mathrm{rep}}\end{cases}$$

Bu kural, tekrar içi dalgalanmadan küçük farkların istatistiksel olarak kesin iyileşme sayılmasını engeller.

---

## 4. Aktarım Fonksiyonu $H_1(f)$ ve Koherens $\gamma^2(f)$

`20–500 Hz` frekans taraması (sweep) ölçümlerinde referans uyarım $x(t)$ ve yakalanan fantom yanıtı $y(t)$ arasında çapraz ve öz spektral yoğunluklar kullanılarak $H_1$ tahmincisi hesaplanır:

$$H_1(f) = \frac{S_{xy}(f)}{S_{xx}(f)}, \qquad \gamma^2(f) = \frac{|S_{xy}(f)|^2}{S_{xx}(f)\,S_{yy}(f)} \in [0, 1]$$

**Kalibre Edilmiş `-3 dB` Bant Sınırı Kısıtı:**

1. $S_{xx}(f)$ uyarım enerjisi `498–500 Hz` kenar bantlarında çok düştüğünde $1 / S_{xx}(f)$ bölmesi yapay olarak büyük (`+77..+80 dB` mertebesinde) güvenilmez genlik tahminleri üretir.
2. Bu nedenle yetersiz uyarım enerjisi taşıyan frekans gözleri açıkça güvenilmez olarak işaretlenir ve mutlak SPL / elektriksel referans bulunmadığından **yalnızca göreli $H_1(f)$ yanıtı** raporlanır; kalibre edilmiş bir `-3 dB` kesim frekansı beyan edilmez.

---

## 5. Polarite Duyarlı Nedensel NCC Hizalaması (`v2`), Zarf NCC ve S1/S2 Eşleşmesi

İlk `v1` değerlendirmesindeki mutlak tepe arama (`argmax |NCC|`), polaritesi ters dönmüş (`p = -1`) sinyallerde yarım periyotluk (`~1,4–2,85 ms`) sahte gecikme kaymalarına yol açtığı için `v2` hizalama algoritması polariteye duyarlı ve nedensel ($\tau \ge 0$) hale getirilmiştir (`compute_causal_ncc_alignment_v2`):

$$\operatorname{NCC}(\tau) = \frac{\sum_{n} \tilde{r}[n]\,\tilde{y}[n + \tau]}{\sqrt{\sum_{n} \tilde{r}[n]^2 \cdot \sum_{n} \tilde{y}[n + \tau]^2}}$$

$$\hat{\tau} = \arg\max_{\tau \ge 0} \left(p \cdot \operatorname{NCC}(\tau)\right), \qquad p \in \{+1, -1\}$$

- Pilot kalibrasyon adımında (`calibrate_polarity_pilot`) `search_abs_peak = True` ile sistemin sabit polaritesi $p$ belirlenir.
- Sonraki tüm denemelerde (`Pos A`, `Pos B`, `10×`) varsayılan `search_abs_peak = False` kullanılarak gerçek işaretli $\operatorname{NCC}(\hat{\tau})$ raporlanır; negatif NCC hiçbir koşulda pozitife çevrilerek `PASS` sayılmaz.
- Teşhis amaçlı `diagnostic_abs_peak_*` alanları ayrı sütunda saklanır.

**Hilbert Zarf NCC:** Darbe zarfları $e_r(t) = |\mathcal{H}\{\tilde{r}(t)\}|$ ve $e_y(t) = |\mathcal{H}\{\tilde{y}(t)\}|$ arasındaki korelasyon, faz kayması veya hafif dispersiyon altında S1/S2 enerji zarfı tutarlılığını ölçer:

$$\operatorname{NCC}_{\mathrm{env}} = \operatorname{corr}\!\left(e_r(t),\ e_y(t + \hat{\tau})\right)$$

**S1/S2 Olay Eşleşmesi ve Zaman Hatası (`MAE`):** Hizalanmış referans ve yakalanan S1/S2 tepe zamanları $t_i^{\mathrm{ref}}$ ve $t_i^{\mathrm{cap}}$ arasında maksimum tolerans $\Delta t_{\max} = 45\ \mathrm{ms}$ içinde bire-bir eşleşme aranır:

$$f_{\mathrm{match}} = \frac{M_{\mathrm{matched}}}{M_{\mathrm{ref}}}, \qquad \mathrm{MAE}_t = \frac{1}{M_{\mathrm{matched}}} \sum_{i=1}^{M_{\mathrm{matched}}} \left|t_i^{\mathrm{cap}} - t_i^{\mathrm{ref}}\right|$$

*(Bilinen şema düzeltmesi: `match_fraction` yerine gerçek değerlendirici anahtarı olan `matched_fraction` kullanılır.)*

---

## 6. Temas Kaybı Kalan RMS Modeli (Deney 09)

Temas kaybı sırasında ideal akustik yol `L` dB zayıflarken, toplam kayıttaki ortam/arka plan sızıntısı ve elektriksel tabanın toplam başlangıç RMS içindeki oranı $k \in [0, 1]$ ise kalan göreli RMS şu kapalı formülle modellenir:

$$r(L, k) = \sqrt{k^2 + (1 - k^2) \cdot 10^{-L/10}}$$

| Akustik Zayıflama $L$ | $k = 0{,}08$ | $k = 0{,}25$ | $k = 0{,}66$ |
|---|---:|---:|---:|
| `10 dB` | `%32,5` | `%39,5` | `%70,1` |
| `12 dB` | `%26,3` | `%34,9` | `%68,6` |
| `14 dB` | `%21,4` | `%31,6` | `%67,7` |
| `16 dB` | `%17,7` | `%29,3` | `%67,1` |
| `18 dB` | `%14,9` | `%27,8` | `%66,7` |

**9 Aralık Fiziksel Gözlemi:**

$$r_{\mathrm{obs}} = \frac{\mathrm{RMS}_{3{,}2\text{–}4{,}8\,\mathrm{s}}}{\mathrm{RMS}_{1\text{–}3\,\mathrm{s}}} = \frac{0{,}001876}{0{,}002772} = 0{,}6768 \approx \%67{,}7$$

Model, kalabalık laboratuvar gürültüsü altında (`k ≈ 0,66`, `L ≈ 14 dB`) gerçek akustik kayıp `14 dB` olsa bile toplam RMS düşüşünün yalnızca `~%32,3` (`%67,7` kalan RMS) olarak gözleneceğini nicel olarak doğrular.

---

## 7. Tekrarlanabilirlik, Uçtan Uca Gecikme ve Güvenlik Sınırları

**Tekrarlanabilirlik (`ddof = 1`):** $M$ geçerli tekrarın `20–500 Hz` RMS değerleri $\{r_1, \dots, r_M\}$ için (`validate_endurance_manifest.py::compute_repeatability_metrics`):

$$\bar{r} = \frac{1}{M}\sum_{i=1}^{M} r_i, \qquad s = \sqrt{\frac{1}{M-1}\sum_{i=1}^{M}(r_i - \bar{r})^2}, \qquad \mathrm{CV}_{\%} = \frac{s}{\bar{r}} \times 100\%$$

Geçersiz veya sessiz tekrarlar sessizce dışlanmaz; `invalid_captures` listesinde gerekçesiyle birlikte raporlanır.

**Uçtan Uca (`E2E`) Gecikme Ayrımı (`measure_e2e_latency.py`):**

- `host_observed_lag_ms`: Yalnızca bilgisayar `perf_counter_ns` tabanlı yazılım gözlemlenen gecikmedir; ortak donanım saati veya harici tetik işareti olmadan fiziksel `DAC → ADC` gecikmesi iddiası **kurulamaz** (`e2e_latency_status = "NOT_MEASURED"`).
- `marker_latency_ms`: Harici osiloskop/marker CSV ile doğrulanmış gerçek uçtan uca süredir (`e2e_latency_status = "MEASURED_WITH_EXTERNAL_MARKER"`).
- **Eşik kalibrasyonu:** Her tekrarın `0,5 s` sessiz ön ekinden hesaplanan $\theta = \max(\theta_{\min},\ \mu_{\mathrm{sil}} + 8\sigma_{\mathrm{sil}})$ ile sahte tetik sayıları ayrıca izlenir.

> [!CAUTION]
> **PAM8403 BTL Güvenlik Kuralı:** PAM8403 hoparlör çıkışları **Bridge-Tied Load (BTL)** yapısındadır. Çıkış uçlarının hiçbiri **asla** topraklı osiloskop probuna veya ortak `GND` hattına bağlanmamalıdır.

---

## 8. Bozulma Algılama Karmaşıklık Matrisi (Deney 13)

`evaluate_quality_detection.py` betiği, temiz ebeveyn kayıtlardan türetilen kırpılma, `3–6 s` zayıflatma ve `50 Hz` hum kopyalarını **ebeveyn kayıt bazında** (aynı oturumun tekrarları eğitim/test arasında sızmadan) ayırır ve dijital enjeksiyon (`digital_injected`) ile fiziksel (`physical`) tabloları ayrı raporlar:

$$\mathrm{Recall} = \frac{\mathrm{TP}}{\mathrm{TP} + \mathrm{FN}}, \qquad \mathrm{FPR} = \frac{\mathrm{FP}}{\mathrm{FP} + \mathrm{TN}}$$

Payda `0` olduğunda oran uydurulmaz; açıkça `NOT_COMPUTABLE` olarak yazılır.

**Karar eşikleri (`detect_artifact_flags`):**
- **Kırpılma (`clipping`):** $|x[n]| \ge 0{,}98$ örnek oranı $\ge \%0{,}05$
- **Temas kaybı / zayıflama (`attenuation`):** $0{,}5\ \mathrm{s}$ pencere $\min(\mathrm{RMS}) / \operatorname{median}(\mathrm{RMS}) < 0{,}25$
- **50 Hz girişim (`hum_50hz`):** $\Delta f \le 1{,}0\ \mathrm{Hz}$ çözünürlükte $P_{48\text{–}52} / P_{20\text{–}500} \ge 0{,}20$
