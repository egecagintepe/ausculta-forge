# AuscultaForge — Tez Kanıt Durumu Özeti (30 Aralık 2026)

**Amaç:** Mevcut depo kanıtları, yerel doğrulama paketi (`verification_package_eee495`) ve ekip arkadaşının ilettiği **Deney 01–13** raporunu tek tabloda çelişkisiz biçimde eşleştirmek.

> [!NOTE]
> Ham kanıt paketi teslim alınıp doğrulama betiklerinden (`rc=0`) geçene kadar `PENDING_RAW_PACKAGE` satırları `REQUIREMENTS_TRACEABILITY_MATRIX.csv` üzerinde değiştirilmemiştir.

| Deney | Konu | Depodaki Gerçek Kanıt | Ekip Raporu (30 Ara) | Doğrulama Durumu | Gizlilik / GitHub Notu |
|---|---|---|---|---|---|
| **01** | Sessizlik / Q01 OFF & ON | 2 Ara (`stage_a_quiet_*`) & 9 Ara (`q01_*`) | 2 Ara ON `0,000788 FS`, 9 Ara ON `0,002997 FS` | `VERIFIED_IN_REPO` | **6 adet 9 Ara Q01 WAV `privacy_flagged`** (GitHub dışı) |
| **02** | Ton Aktarımı & Headroom | `cal_120hz`, `stage_e_headroom` | `NCC 0,36483`, `Coh 0,6234`, `22,74–24,39 dB` | `VERIFIED_IN_REPO` | GitHub-güvenli özetler mevcut |
| **03** | 20–500 Hz Sweep (`H1(f)`) | `stage_c_sweeps`, `sweeps_3x` | 2 Ara `208,01 Hz` / 9 Ara `161,13 Hz` | `VERIFIED_IN_REPO` | Göreli yanıt (mutlak SPL yok) |
| **04** | P01 S1/S2 Aktarımı | `stage_b_p01`, `p01_real`, `p01_v1_v2_rescore.csv` | 2 Ara B `12,26 dB`, `NCC 0,02345`, `%58,82` | `VERIFIED_IN_REPO` | v1 resmi sonuçları değişmedi |
| **05** | 10× Tekrarlanabilirlik | `stage_d_10repeat` | `CV %1,59`, `S1/S2 %76,47` | `VERIFIED_IN_REPO` | 10 ardışık kayıt mevcut |
| **06** | Başlık Konumu A ve B | Yok *(yerelde yalnız sentetik fixture)* | `B - A = -2,44 dB` | `PENDING_RAW_PACKAGE` | Ham WAV + `session.json` bekleniyor |
| **07–08** | 50 Hz `R0-T0 / R1-T0 / R1-T1` | Yok *(yerelde yalnız sentetik fixture)* | `-3,85 dB` kablo, `-2,82 dB` referans | `PENDING_RAW_PACKAGE` | Notch-OFF ham WAV bekleniyor |
| **09** | Temas Kaybı | `contact_loss_real` + `21/24` offline eval | Kalan RMS `%67,7`, offline `21/24` | `VERIFIED_IN_REPO` | **1 adet 9 Ara WAV `privacy_flagged`** (GitHub dışı) |
| **10** | I²S Saatleri & WS Gerilimi | `oscilloscope_measurements.json`, `scope_i2s_*` | BCLK `3,07–3,08 MHz`, WS `47,994–48,008 kHz`, `-2,30..+4,93 V` | `VERIFIED_IN_REPO` | Frekans `PASS`; gerilim uçları `INCONCLUSIVE` |
| **11** | `AUX → PC` Gecikme (`n=10`) | Yok *(yerelde yalnız sentetik fixture)* | Medyan `11,40 ms` (`10,24–13,82 ms`) | `PENDING_RAW_PACKAGE` | Marker CSV/JSON + yöntem notu bekleniyor |
| **12** | 30 dk Kesintisiz G3 Kayıt | Yalnız 9 Ara `1.111 s` (`25` gap, `1` CRC) + `12 dk` (`0` gap) | `0` kayıp / `0` CRC | `PENDING_RAW_PACKAGE` | `endurance_manifest.json` (`86.4M` örnek) bekleniyor |
| **13** | Bozulma Algılama (`24` test) | Yalnız `stage_g_artifacts` (`N=16`) | `15/18 (%83,3)`, temiz `0/6` FP | `PENDING_RAW_PACKAGE` | Kayıt listesi + `quality_detection.json` bekleniyor |

## Gizlilik-Hariç Tutulan 7 Kayıt (`privacy_flagged`)

1. `experiments/sessions/dec09_physical_campaign/q01_off_1/endurance_raw.wav`
2. `experiments/sessions/dec09_physical_campaign/q01_off_2/endurance_raw.wav`
3. `experiments/sessions/dec09_physical_campaign/q01_off_3/endurance_raw.wav`
4. `experiments/sessions/dec09_physical_campaign/q01_on_1/endurance_raw.wav`
5. `experiments/sessions/dec09_physical_campaign/q01_on_2/endurance_raw.wav`
6. `experiments/sessions/dec09_physical_campaign/q01_on_3/endurance_raw.wav`
7. `experiments/sessions/dec09_physical_campaign/contact_loss_real/session_20261209_100222_fe57d51f/raw.wav`

## İlişkili Belgeler

- [MODULE_A_FINAL_MEASUREMENT_REPORT_TR.md](MODULE_A_FINAL_MEASUREMENT_REPORT_TR.md)
- [EVIDENCE_INGESTION_CHECKLIST.md](EVIDENCE_INGESTION_CHECKLIST.md)
- [SEMESTER1_SOFTWARE_CLOSEOUT.md](../SEMESTER1_SOFTWARE_CLOSEOUT.md) *(PR #53 — `feature/semester-1-final`, dondurulmuş)*
