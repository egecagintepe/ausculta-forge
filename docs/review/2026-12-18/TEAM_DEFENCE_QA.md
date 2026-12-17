# TEAM DEFENCE Q&A — JOINT SYSTEM QUESTIONS (18 DECEMBER 2026)

1. **Q: Did your end-to-end system actually work on real heart sounds, or only on synthetic data?**  
   **A:** It worked physically on real clinical PCG playback (`CirCor 40058_AV.wav`) through the silicone/cardboard phantom: `Nov 25` achieved `0.633` coherence and `10/16` (`62.5%` `bp_20_500`, `15/16` = `93.8%` `bp_20_250`) S1/S2 match; `Dec 02` achieved `15.48 dB` SNR (`PCG_V2`), `120/240 Hz` (`+26.85/+30.70 dB`), and `76.47%` mean S1/S2 match across `N=10` repeats (`1.59%` RMS CV). Strict `NCC ≥ 0.35` on raw unfiltered silicone captures remains `INCONCLUSIVE` and is separated honestly from synthetic/simulation tests.

2. **Q: Why didn't you record real human heart sounds to get cleaner S1/S2 waveforms?**  
   **A:** `SDP4_Digital_Stethoscope_Plan_EN.docx §4` strictly prohibits human subject recordings at any stage (no ethics committee application; phantom provides a known repeatable input).

3. **Q: How is the grade split, and how is individual contribution evidenced?**  
   **A:** Per `SDP_Assessment_Criteria_for_Students.docx`, `70%` is team and `30%` is individual (`15%` module quality/isolated tests, `10%` repo history & review, `5%` oral defence). All three modules have separate dated submissions (`docs/sdp/week-01..11/`), PRs (#46–#50 for Kaan, #36+, and Dec 18 PR), and module-specific tests.

4. **Q: What is the single biggest technical bottleneck preventing `NCC ≥ 0.35` on the silicone phantom?**  
   **A:** Two coupled factors: (1) low-frequency attenuation (`-13.0 to -13.2 dB` at `75 Hz` in Dec 09 `H1` sweeps) and phase dispersion in the experimental plastic-bag sleeve, and (2) room-noise sensitivity (Dec 09 `Q01_ON_1` non-stationary room noise invalidating the cross-recording level ratio at `-2.63 dB`). A rigid 3D-printed O-ring coupler + quiet enclosure is the Semester II priority.

5. **Q: What happens if the live ESP32-S3 demo fails during Friday's meeting?**  
   **A:** `DEMO_RUNBOOK.md` provides a 2-step sequence: (1) live `COM` port + `48 kHz` capture + DSP/Spectrogram UI if hardware is present, and (2) an explicitly labelled **Offline Replay Fallback** using pre-recorded physical phantom WAVs (`Nov 25` / `Dec 02` / `Dec 09`) and the `auscultaforge_research_models_v1` advisory demo.
