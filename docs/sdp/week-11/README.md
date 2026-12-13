# EEE495 -- Week 11 -- Repeatability and Stress Testing

- **Theme:** Repeatability and Stress Testing
- **Status as of 2026-11-17:** `PLANNED` (Future scheduled week — physical 10+ repeatability runs and USB/DMA stress testing are `NOT_EXECUTED`; software repeatability statistics and `inject_controlled_artifact` benchmark helpers are already implemented and tested)

## Submission Structure

| Folder | Owner | Module | Status |
|---|---|---|---|
| `submissions/module-a-kaan/` | Kaan | A -- Acquisition Hardware and Characterisation | **Repeatability verified for the tested setup** · [10 captures and statistics](submissions/module-a-kaan/W11_A_repeatability-test.md) · [Illustrated report](submissions/module-a-kaan/W11_A_experimental-results-and-laboratory-measurements_v01.pdf) |
| `submissions/module-b-ozan/` | Ozan | B -- Embedded Acquisition and Data Path | **PLANNED / NOT_EXECUTED** ([W11_B_buffer-stress-test.md](submissions/module-b-ozan/W11_B_buffer-stress-test.md)) |
| `submissions/module-c-ege/` | Ege | C -- Computer Application and Quality Assessment | **PLANNED / SOFTWARE FOUNDATION READY** ([W11_C_controlled-artifact-injection.md](submissions/module-c-ege/W11_C_controlled-artifact-injection.md)) |

## Decisions & Notes

- See [decisions.md](decisions.md) and [`PROGRESS_ASOF_2026-11-17.md`](../PROGRESS_ASOF_2026-11-17.md).
- Module A update, 13 December 2026. The ten captures acquired on 2 December yielded a 1.59% coefficient of variation in steady RMS. The 9 December raw PCG feasibility result remains inconclusive.

## 8 Aralık hazırlık durumu

Kaan'ın 2 Aralık 10 tekrar kanıtı mevcut. Ege'nin G3 ve host hazırlığı çevrimdışı doğrulandı. Ozan'ın USB stres, geri dönüş ve 30 dakika fiziksel kabulü ile Kaan'ın yeni kuplaj ve temas kaybı ölçümleri laboratuvar turunda açık. [Week 11 kapanış ve kampanya](../../lab/2026-12-08/W11_PRELAB_CLOSEOUT.md)
