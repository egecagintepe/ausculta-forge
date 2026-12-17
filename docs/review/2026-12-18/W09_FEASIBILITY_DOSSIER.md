# W09 PHANTOM PCG FEASIBILITY DOSSIER

**Prepared:** 15 December 2026  
**Reference Stimulus:** CirCor DigiScope `40058_AV.wav` (`SHA-256: 108df8f77491a5706209aa5b467ed10ac43f2a0b847801fe666ba8146dcbf8e8`)  
**Scope:** Semester I Phantom PCG Feasibility (No human subjects; no diagnostic claim)

---

## 1. Chronological P01 Trial Summary (Preserved Official Verdicts)

*Metric definition: "SNR" below is `20·log10(RMS(capture)/RMS(quiet))` computed between two separate recordings—an `(S+N)/N` cross-recording level ratio, not a same-window SNR.*

| Date | Trial ID / Series | Coupling / Setup | Official Raw Gate | Steady 20–500 Hz Level Ratio | Signed NCC (Raw) | Coherence 20–250 Hz | S1/S2 Match (Official) |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **2026-11-25** | `trial_20261125_095717_275ae8` | Cardboard suspended plate + silicone | Exploratory POC | `17.30 dB` (same-day `093843`) / `23.47 dB` (cross-session Dec 02) | `-0.2456` | `0.6315` | `25.0%` raw / `62.5%` (`10/16`) `bp_20_500` |
| **2026-12-02** | `trial_20261202_101416_1bcb7c` (`PCG_V2`) | Silicone + plastic sleeve | `INCONCLUSIVE` | `15.48 dB` | `-0.0472` | `0.1585` | `42.9%` raw / `57.1%` `bp_20_500` |
| **2026-12-02** | `trial_20261202_102828_b0fbfb` (Stage B) | Silicone + plastic sleeve | `INCONCLUSIVE` | `12.26 dB` | `0.02345` | `0.3054` | `58.82%` |
| **2026-12-02** | `stage_d_10repeat` (`N=10` repeats; Rep 1 shown) | Fixed sleeve geometry | Repeatability series | `11.02 dB` (`bp_20_500`: `11.25 dB`) | `-0.0468` (`bp_20_500`: `-0.3110`) | `0.2871` (`bp_20_500`: `0.2926`) | `76.47%` series mean (`RMS CV 1.59%`, `campaign_state.json`) |
| **2026-12-09** | `trial_20261209_095843_7ccc5f` (`P01`) | Silicone + plastic sleeve, crowded lab | `PHYSICAL_GATE_INCONCLUSIVE` | `-2.63 dB` (`-2.5 dB` full; invalid under non-stationary noise) | `0.00640` | `0.0907` | `58.8%` |

*(Alignment check on `Dec02_Silicone_PCG_V2`: estimated stimulus cardiac cycle `0.7731 s`; `bp_20_500` `NCC@953.5ms = -0.1906` vs `NCC@180.4ms = -0.0049`, confirming alignment did not skip a stronger `180 ms` beat.)*

---

## 2. Corrected Offline DSP Re-analysis (Dec 15 Fix: `matched_fraction` + `20–500 Hz` Ref)

After correcting the `match_fraction` → `matched_fraction` schema bug in `tools/hardware/analyze_dec09_comprehensive_dsp.py` and bandpassing the `stimulus_pcg_48000hz.wav` reference (`20–500 Hz`, steady-state `t > 1.0 s`), the reproduced results are:

| Trial | Filter Variant | Steady SNR (dB) | Max \|NCC\| | Envelope NCC | Coherence (20–250 Hz) | S1/S2 Match |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `Nov25_Cardboard_P01` | `raw` | `23.47` | `0.2456` | `0.5908` | `0.6315` | `25.0% (4/16)` |
| `Nov25_Cardboard_P01` | `bp_20_500` | `23.26` | `0.5858` | `0.9569` | `0.6327` | `62.5% (10/16)` |
| `Nov25_Cardboard_P01` | `bp_20_250` | `20.93` | `0.4703` | `0.8572` | `0.6092` | `93.8% (15/16)` |
| `Dec02_StageD_Repeat1` | `raw` | `11.02` | `0.0468` | `0.4890` | `0.2871` | `37.5% (6/16)` |
| `Dec02_StageD_Repeat1` | `bp_25_400` | `11.70` | `0.3204` | `0.8558` | `0.2956` | `75.0% (12/16)` |
| `Dec09_Silicone_P01` | `raw` | `-2.63` | `0.0266` | `0.4574` | `0.0811` | `18.8% (3/16)` |
| `Dec09_Silicone_P01` | `bp_20_250` | `-3.84` | `0.1911` | `0.3483` | `0.0875` | `62.5% (10/16)` |

---

## 3. Root-Cause Limitations & Controlled Semester II Improvement Plan

1. **Why Dec 09 P01 Reported `-2.63 dB`:** Crowded-lab `Q01_ON_1` steady noise floor (`0.003185 FS`, with room speech) was **3.3–4.4× higher** than Dec 02 `Stage A ON` (`0.000722–0.000959 FS`), making the `Q01_ON_1` reference period louder than the P01 period—so the cross-recording `(S+N)/N` estimator is invalid under non-stationary noise and does **not** prove the PCG was below noise.
2. **Low-Frequency Attenuation (`H1` Estimator):** Dec 09 `H1` sweeps show `-13.01 to -13.17 dB` at `75 Hz` relative to `100 Hz` (Dec 02 official sweeps: `-0.40 to -0.68 dB` at `75 Hz`), reducing fundamental S1/S2 energy on Dec 09.
3. **Polarity / Phase Distortion:** Negative signed NCC (`-0.2456` Nov 25, `-0.311` Dec 02 Stage D `bp_20_500`) reflects acoustic/electrical phase inversion + tubing dispersion.
4. **I²S Startup Transient:** Initial `~0.5–0.6 s` transient (`peak ~0.99 FS`) triggers clipping flags unless masked.
5. **Controlled Improvement Plan (Semester II):**
   - Replace experimental plastic-bag sleeve with a rigid, O-ring-sealed 3D-printed coupler (`INMP441` port concentric with tubing).
   - Add a `0.6 s` hardware/software mute/mask on I²S startup.
   - Perform matched INMP441 vs `KECG2740PBJ` paired tests (`N=10`) inside an acoustically quiet enclosure.

**Evidence Figures:** [fig3_w09_w10_p01_dsp_comparison.png](../../lab/2026-12-09/reports/figures/fig3_w09_w10_p01_dsp_comparison.png)
