# EEE495 -- Week 12 -- Mains Interference and Protocol Freeze

- **Theme:** Mains Interference and Protocol Freeze
- **Status as of 2026-11-17:** `PLANNED` (Future scheduled week — physical 50 Hz mains interference tests and v1.0 protocol freeze are `NOT_EXECUTED`; software `compute_mains_interference` and `evaluate_quality_detection_benchmark` synthetic benchmark are ready)

## Submission Structure

| Folder | Owner | Module | Status |
|---|---|---|---|
| `submissions/module-a-kaan/` | Kaan | A -- Acquisition Hardware and Characterisation | **PLANNED / NOT_EXECUTED** ([W12_A_mains-interference-test.md](submissions/module-a-kaan/W12_A_mains-interference-test.md)) |
| `submissions/module-b-ozan/` | Ozan | B -- Embedded Acquisition and Data Path | **PLANNED / NOT_EXECUTED** ([W12_B_protocol-freeze.md](submissions/module-b-ozan/W12_B_protocol-freeze.md)) |
| `submissions/module-c-ege/` | Ege | C -- Computer Application and Quality Assessment | **PLANNED / SOFTWARE FOUNDATION READY** ([W12_C_quality-check-evaluation.md](submissions/module-c-ege/W12_C_quality-check-evaluation.md)) |

## Decisions & Notes

- See [decisions.md](decisions.md) and [`PROGRESS_ASOF_2026-11-17.md`](../PROGRESS_ASOF_2026-11-17.md).
- Keep synthetic quality-detection verification strictly separated from future physical mains/artifact recordings.

## Week 11 devri

Kaan eşleşmiş sessiz taban, 50 Hz karşılaştırması ve fiziksel kuplajı kaydeder. Ozan G2/G3 kimliğini, geri dönüşü, fiziksel dayanımı ve protokol kanıtını inceler. Ege arşiv sağlandığında 2 Aralık DSP karşılaştırmasını tekrar üretir ve yeni fiziksel temas kaybını ayrı kanıt olarak değerlendirir. [Fiziksel kabul kapıları](../../lab/2026-12-08/W11_PRELAB_CLOSEOUT.md)
