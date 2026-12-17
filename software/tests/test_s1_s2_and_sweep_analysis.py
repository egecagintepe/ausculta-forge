"""Regression tests for S1/S2 matched_fraction schema and sweep time-window alignment."""

from pathlib import Path

import numpy as np
import scipy.io.wavfile
import scipy.signal

from tools.hardware.analyze_dec09_comprehensive_dsp import _analyze_sweep_transfer
from tools.hardware.run_phantom_pcg_experiment import verify_s1_s2_morphological_correspondence


def test_s1_s2_returns_matched_fraction_key() -> None:
    sr = 48000
    t = np.linspace(0, 5.0, int(5.0 * sr), endpoint=False)
    sig = np.zeros_like(t, dtype=np.float32)
    for beat_t in (0.8, 1.1, 1.8, 2.1, 2.8, 3.1, 3.8, 4.1):
        env = np.exp(-0.5 * ((t - beat_t) / 0.02) ** 2)
        sig += (0.5 * env * np.sin(2 * np.pi * 80.0 * t)).astype(np.float32)
    is_matched, _, detail = verify_s1_s2_morphological_correspondence(sig, sig, sr, delay_ms=0.0)
    assert "matched_fraction" in detail
    assert "match_fraction" not in detail
    assert is_matched is True
    assert detail["matched_fraction"] >= 0.9


def test_sweep_transfer_aligns_delayed_chirp(tmp_path: Path) -> None:
    sr = 48000
    dur = 10.0
    n = int(dur * sr)
    t = np.linspace(0, dur, n, endpoint=False)
    ref = np.zeros(n, dtype=np.float32)
    active = (t >= 1.0) & (t <= 8.5)
    ref[active] = 0.25 * scipy.signal.chirp(t[active] - 1.0, f0=20.0, f1=500.0, t1=7.5, method="logarithmic")

    delay_samples = int(0.25 * sr)
    cap = np.zeros(n, dtype=np.float32)
    cap[delay_samples:] = 0.5 * ref[: n - delay_samples]

    ref_wav = tmp_path / "ref.wav"
    cap_wav = tmp_path / "cap.wav"
    scipy.io.wavfile.write(str(ref_wav), sr, ref)
    scipy.io.wavfile.write(str(cap_wav), sr, cap)

    res = _analyze_sweep_transfer(cap_wav, ref_wav, "synthetic_delayed_chirp")
    assert abs(res["alignment_delay_ms"] - 250.0) < 15.0
    assert res["mean_coherence_20_500"] > 0.90


def test_sweep_transfer_masks_unexcited_edge_bins(tmp_path: Path) -> None:
    sr = 48000
    dur = 10.0
    n = int(dur * sr)
    t = np.linspace(0, dur, n, endpoint=False)
    ref = np.zeros(n, dtype=np.float32)
    active = (t >= 1.0) & (t <= 8.5)
    # Chirp stops at 350 Hz so 500 Hz has near-zero reference excitation
    ref[active] = 0.25 * scipy.signal.chirp(t[active] - 1.0, f0=20.0, f1=350.0, t1=7.5, method="logarithmic")

    rng = np.random.default_rng(42)
    cap = 0.5 * ref + 0.005 * rng.standard_normal(n).astype(np.float32)

    ref_wav = tmp_path / "ref_350.wav"
    cap_wav = tmp_path / "cap_350.wav"
    scipy.io.wavfile.write(str(ref_wav), sr, ref)
    scipy.io.wavfile.write(str(cap_wav), sr, cap)

    res = _analyze_sweep_transfer(cap_wav, ref_wav, "band_limited_chirp")
    assert res["freq_points"]["500"]["unreliable"] is True
    assert res["freq_points"]["500"]["rel_db_vs_100hz_h1"] is None
    assert res["peak_freq_hz"] is None or res["peak_freq_hz"] <= 360.0


def test_sweep_h1_recovers_flat_gain_under_noise_while_proxy_overestimates(tmp_path: Path) -> None:
    sr = 48000
    dur = 10.0
    n = int(dur * sr)
    t = np.linspace(0, dur, n, endpoint=False)
    ref = np.zeros(n, dtype=np.float32)
    active = (t >= 1.0) & (t <= 8.5)
    # Linear chirp gives uniform spectral excitation across 20-500 Hz; add uncorrelated output noise
    ref[active] = 0.20 * scipy.signal.chirp(t[active] - 1.0, f0=20.0, f1=500.0, t1=7.5, method="linear")
    rng = np.random.default_rng(42)
    noise = rng.standard_normal(n).astype(np.float32)
    sos_n = scipy.signal.butter(4, [290.0, 310.0], btype="bandpass", fs=sr, output="sos")
    noise_300 = scipy.signal.sosfiltfilt(sos_n, noise).astype(np.float32)
    cap = 0.5 * ref + 0.65 * noise_300

    ref_wav = tmp_path / "ref_flat.wav"
    cap_wav = tmp_path / "cap_flat.wav"
    scipy.io.wavfile.write(str(ref_wav), sr, ref)
    scipy.io.wavfile.write(str(cap_wav), sr, cap)

    res = _analyze_sweep_transfer(cap_wav, ref_wav, "flat_gain_noisy")
    # Flat gain -> H1 relative to 100 Hz stays within +-1 dB while proxy overestimates at noisy 300 Hz
    pt300 = res["freq_points"]["300"]
    assert abs(pt300["rel_db_vs_100hz_h1"]) < 1.0
    assert pt300["rel_db_vs_100hz_psd_ratio_proxy"] > 3.0
    assert pt300["low_coherence"] is True
