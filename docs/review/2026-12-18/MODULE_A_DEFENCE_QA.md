# MODULE A DEFENCE Q&A — KAAN (HARDWARE & ACOUSTIC CHARACTERISATION)

1. **Q: Why did you switch from the PUI digital microphone to the INMP441, and why is the analogue comparison missing?**  
   **A:** The `INMP441` was selected in W04 (`W04_A_acquisition-requirements-freeze.md`) for standard 24-bit I²S integration (`48 kHz`) and local availability. Overseas delivery of the `Kingstate KECG2740PBJ` analogue capsule was delayed, so with advisor scope clarification, the analogue AFE (`MCP6022` + ADC) comparison was deferred to Semester II (`W10_A_transducer-comparison_v01.pdf`).

2. **Q: Why did the `20–500 Hz` sweeps show `-10.5 to -14.2 dB` attenuation below `75 Hz` relative to `100 Hz`?**  
   **A:** The `12 Ω` exciter + RTV-2 silicone phantom + stethoscope tubing + experimental plastic-bag sleeve act as a mechanical/acoustic band-emphasis coupler whose resonance peaks around `200–500 Hz` and rolls off below `75 Hz`. Because we lacked an electrical `H1(f)` reference and calibrated SPL meter, we report this strictly as relative end-to-end response (`dec09_comprehensive_dsp_analysis.json`).

3. **Q: How do you explain the `1.59%` RMS CV in Stage D (`N=10`) vs `INCONCLUSIVE` P01 waveform NCC?**  
   **A:** Stage D proves **amplitude/level repeatability** (`CV = 1.59%`, mean `76.47%` S1/S2 peak match) when the coupling geometry is fixed. Waveform `NCC` (`< 0.35` raw) is sensitive to phase/polarity inversion, low-frequency attenuation (`<75 Hz`), and tubing dispersion—which envelope NCC (`0.71–0.96` after bandpass) and `76.47%` peak timing match confirm.

4. **Q: Why was December 9 P01 SNR (`-2.63 dB` steady) much worse than December 2 `PCG_V2` (`15.48 dB`)?**  
   **A:** The crowded December 9 lab raised the `20–500 Hz` steady noise floor (`Q01_ON_1 = 0.003185 FS`) by **3.3–4.4×** compared to December 2 (`0.000722–0.000959 FS`) at the same playback drive.

5. **Q: What did the December 9 physical Contact Loss test prove, and why is the automated detector `INCONCLUSIVE`?**  
   **A:** Lifting the chestpiece reduced `20–500 Hz` RMS by `32.3%` (`0.002772 -> 0.001876 FS`, `0` CRC/drops), proving physical coupling sensitivity. However, crowded-lab room noise kept the lifted interval above the detector's silence threshold, and a `1–2 s` countdown lag shifted the actual lift to `4–6 s`.

6. **Q: What is the Semester II hardware fix for coupling and analogue comparison?**  
   **A:** Replace the plastic-bag sleeve with a rigid O-ring-sealed 3D-printed coupler, add a controlled mounting load, and run `N=10` alternating `INMP441` vs `KECG2740PBJ` paired trials in a quiet enclosure.
