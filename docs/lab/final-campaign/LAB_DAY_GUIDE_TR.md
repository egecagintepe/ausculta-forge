# AuscultaForge — Final Laboratuvar Gunu Kilavuzu (A4 Yazdirilabilir)

**Kapsam:** Donem I son fiziksel olcum kampanyasi (`G3 1.2.0` firmware donmus, rollback `G2 1.1.0`).
**Komut:** `.\START_LAB_FINAL.ps1 -Port COMxx -Operator "Kaan_Ozan_Ege"` *(ilk prova: `-Simulate -NonInteractive`)*

---

## 1. Ekip Rolleri ve Ekipman

| Uye | Modul | Sorumluluk |
|---|---|---|
| **Kaan** | A (Donanim/Akustik) | Fantom yerlesimi, stetoskop/INMP441 kuplaji, Pozisyon A/B, temas kaybi mudahalesi, ortam sessizligi |
| **Ozan** | B (Gomulu/USB) | `3.3 V` VDD kontrolu, pin baglantilari (`GPIO4=SCK`, `GPIO5=WS`, `GPIO6=SD`, `L/R=GND`), `50 Hz` kablo duzenleri (`R0-T0/R1-T0/R1-T1`), osiloskop guvenligi, 30 dk kesintisiz dayaniklilik |
| **Ege** | C (Yazilim/Analiz) | Laptop, `START_LAB_FINAL.ps1`, COM port kontrolu, `campaign_state.json`, yedek ZIP ve `build_thesis_results.py` |

**Gerekli Ekipman:** ESP32-S3 (`G3 1.2.0`), INMP441, silikon fantom + stetoskop, `PAM8403` + `12 Ω` exciter + `5 V` DC kaynak, 3.5 mm AUX kablo, multimetre, osiloskop (yalnizca I2S / harici marker icin), bos disk `>= 2 GB`, bu kilavuz.

---

## 2. Guvenlik Kurallari (Zorunlu)

> **BTL UYARISI:** `PAM8403` hoparlor cikislari bridge-tied load (BTL) yapisindadir. **ASLA** toprakli osiloskop probunu veya GND hattini `PAM8403` cikis uclarina degdirmeyin!

- `INMP441 VDD` olculmus deger **`3.3 V`** olmalidir (`5 V` modulu yakar).
- `COM` portuna ayni anda yalnizca **tek** surec baglanabilir (baska seri monitor kapatilir).
- Sistem sesi/amplifikator kazanci olcum serisi boyunca sabit tutulur ve deftere kaydedilir.
- Anormal isi, koku, guc kararsizligi veya mekanik surtunme gorulurse **derhal durdurulur**.

---

## 3. Adim Sirasi (10 Adim — `START_LAB_FINAL.ps1`)

| Adim | Gorev | Not / Kriter |
|---|---|---|
| 0 | **Preflight + Sessiz Isinma** | Disk, `40058_AV.wav` SHA-256, `HELLO`, 3 sn smoke kayit, `winsound` soguk baslangic isinmasi |
| 1 | Pilot P01 + Polarite Kalibrasyonu | Polariteyi tek pilotla sabitle (`+1` veya `-1`) |
| 2 | Pozisyon A: `3 sessiz + 3 P01 + 1 sessiz` | Tam sessizlik; fantoma dokunulmaz |
| 3 | Pozisyon A: `3x 20-500 Hz Sweep` | `coh >= 0.50` binler `100 Hz`'e gore raporlanir |
| 4 | Pozisyon A: `10x Tekrarlanabilirlik` | `0.6 s` baslangic haric, `ddof=1` SD ve `% CV` |
| 5 | Pozisyon B: `3 sessiz + 3 P01 + 1 sessiz` | Yeni temas pozisyonu; ayri dosya |
| 6 | Temas Kaybi (`3x` 10 sn) | `0-3 s` temas, `3-5 s` kaldir (ENTER), `5-10 s` geri koy (ENTER) |
| 7 | `50 Hz` Duzenleri (`R0-T0`, `R1-T0`, `R1-T1`) `3x` | Notch **OFF**; `4 s` Welch penceresi |
| 8 | Manuel `WS` Voltaj Girisi | Min, max, prob (`1x/10x`), GND referansi, ekran goruntusu |
| 9 | E2E Gecikme (`10x`) | Harici marker yoksa `NOT_MEASURED` (`host_observed_lag_ms` ayri) |
| 10 | Opsiyonel `30 dk` Dayaniklilik | Tek oturum: `86,400,000` ornek, `337,500` frame, `0` drop/CRC/dup |

---

## 4. Kapanis ve Sorun Giderme

- **Program kesilirse / USB koparsa:** `.\START_LAB_FINAL.ps1 -Resume -Port COMxx` (tamamlanan adimlar tekrar calismaz; basarisiz denemeler yeni ID ile saklanir).
- **Tamamen sifir / sabit sinyal:** `INMP441` `VDD=3.3V`, `L/R=GND`, `GPIO4/5/6` baglantilarini olcun.
- **COM port mesgul:** Acik seri monitor/UI pencerelerini kapatin, kabloyu cikarip takin.
- **Adim atlama:** Istemde `a` yazip atlama nedenini girin (`NOT_EXECUTED` olarak kaydedilir).
- **Sonuc paketi:** Kampanya sonunda `sha256_manifest.json` + `campaign_backup.zip` olusur; ardindan `build_thesis_results.py --campaign-dir <klasor>` calistirilir.
