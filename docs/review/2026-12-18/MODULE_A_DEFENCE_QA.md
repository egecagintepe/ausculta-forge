# MODULE A DEFENCE Q&A — KAAN (HARDWARE & ACOUSTIC CHARACTERISATION)

1. **Q: Why did you switch from the PUI digital microphone to the INMP441, and why is the analogue comparison missing?**  
   **A:** The `INMP441` was selected in W04 (`W04_A_acquisition-requirements-freeze.md`) for standard 24-bit I²S integration (`48 kHz`) and local availability. The `Kingstate KECG2740PBJ` parts have arrived; deferral of the analogue AFE (`MCP6022` + ADC) comparison to Semester II (EEE 496) was discussed verbally with the advisor, and written confirmation is requested on 18 Dec (`DEC-01`, `W10_A_transducer-comparison_v01.pdf`).

2. **Q: What did the corrected `H1(f)` sweep estimator show for `20–500 Hz` on Dec 02 vs Dec 09?**  
   **A:** Using `H1 = |Pxy / Pxx|` over well-excited `γ² ≥ 0.5` bins (replacing the noisy `sqrt(Pyy/Pxx)` proxy that overstated low-coherence `300–500 Hz` gain), Dec 02 official sweeps 1–3 showed `-0.40 to -0.68 dB` at `75 Hz`, a peak at `208.01 Hz` (`+22.12 to +23.41 dB` vs `100 Hz`), and roll-off at `300–400 Hz` (`-5.24 to -12.49 dB`). Dec 09 sweeps 1–3 showed `-13.01 to -13.17 dB` at `75 Hz`, a peak at `161.13 Hz` (`+5.54 to +6.18 dB` in sweeps 1 & 3), and roll-off at `400 Hz` (`-8.82 to -11.98 dB`). Because we lacked an electrical `H1(f)` reference and calibrated SPL meter, this is strictly relative end-to-end (`dec09_comprehensive_dsp_analysis.json`).

3. **Q: How do you explain the `1.59%` RMS CV in Stage D (`N=10`) vs `INCONCLUSIVE` P01 waveform NCC?**  
   **A:** Stage D proves **amplitude/level repeatability** (`CV = 1.59%`, mean `76.47%` S1/S2 peak match) when the coupling geometry is fixed. Waveform `NCC` (`< 0.35` raw) is sensitive to phase/polarity inversion, low-frequency attenuation (`-13 dB` at `75 Hz` on Dec 09), and tubing dispersion—which envelope NCC (`0.71–0.96` after bandpass) and `76.47%` peak timing match confirm.

4. **Q: Why was December 9 P01 level ratio `-2.63 dB` steady vs December 2 `PCG_V2` (`15.48 dB`)?**  
   **A:** Our "SNR" metric is `20·log10(RMS(capture)/RMS(quiet))` across two separate recordings (`(S+N)/N` level ratio). On Dec 09, the speech-contaminated `Q01_ON_1` reference period (`0.003185 FS`, 3.3–4.4× louder than Dec 02) was louder than the P01 period, making the cross-recording estimator invalid under non-stationary noise (`-2.63 dB` does **not** prove the PCG was below the noise floor).

5. **Q: What did the December 9 physical Contact Loss test prove, and why is the automated detector `INCONCLUSIVE`?**  
   **A:** Lifting the chestpiece reduced `20–500 Hz` RMS amplitude by `32.3%` (`0.002772 -> 0.001876 FS`, squared-RMS `~54.2%`, `0` CRC/drops), proving physical coupling sensitivity. However, crowded-lab room noise kept the lifted interval above the detector's silence threshold, and a `1–2 s` countdown lag shifted the actual lift to `4–6 s`.

6. **Q: What is the Semester II hardware fix for coupling and analogue comparison?**  
   **A:** Replace the plastic-bag sleeve with a rigid O-ring-sealed 3D-printed coupler, add a controlled mounting load, and run `N=10` alternating `INMP441` vs `KECG2740PBJ` paired trials in a quiet enclosure.
