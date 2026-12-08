
"""Save offline plots from the same aligned signals that enter comparison metrics."""

from pathlib import Path

import numpy as np
from scipy import signal


def render(directory: Path, fs: int, reference: np.ndarray, variants: dict,
           reference_events_s: list, captured_events_s: dict, fft: int) -> None:
    from matplotlib.figure import Figure

    directory.mkdir()
    fig = Figure(figsize=(10.5, 5))
    ax = fig.subplots()
    for name, samples in {"reference": reference, **variants}.items():
        f, power = signal.welch(samples, fs, window="hann", nperseg=fft, noverlap=fft // 2)
        ax.plot(f, 10 * np.log10(np.maximum(power, 1e-20)), label=name)
    ax.set(xlim=(0, 600), xlabel="Frequency (Hz)", ylabel="Welch PSD (dBFS²/Hz)",
           title="Aligned playback and capture spectra")
    ax.grid(alpha=0.25)
    ax.legend(loc="best", fontsize=8)
    fig.savefig(directory / "psd_overlay.svg", bbox_inches="tight")

    fig = Figure(figsize=(10.5, 4))
    ax = fig.subplots()
    window = slice(0, min(len(reference), 2 * fs), 4)
    t = np.arange(len(reference))[window] / fs
    for name, samples in {"reference": reference, "raw": variants["raw"], "bandpass": variants["bandpass"]}.items():
        ax.plot(t, samples[window], label=name, alpha=0.78)
    ax.set(xlabel="Aligned time (s)", ylabel="Amplitude (FS)", title="First two seconds of aligned data")
    ax.legend(loc="best")
    fig.savefig(directory / "waveform_overlay.svg", bbox_inches="tight")

    fig = Figure(figsize=(10.5, 6), layout="constrained")
    axes = fig.subplots(2, 1, sharex=True, sharey=True)
    for ax, name in zip(axes, ("raw", "bandpass")):
        f, t, z = signal.stft(variants[name], fs, nperseg=fft)
        levels = 20 * np.log10(np.maximum(np.abs(z), 1e-9))
        image = ax.pcolormesh(t, f, levels, vmin=-100, vmax=0, shading="auto")
        ax.set(ylim=(0, 600), ylabel="Frequency (Hz)", title=name)
    axes[-1].set_xlabel("Aligned time (s)")
    fig.colorbar(image, ax=axes, label="STFT magnitude (dBFS)")
    fig.savefig(directory / "spectrogram_comparison.svg")

    fig = Figure(figsize=(10.5, 4))
    ax = fig.subplots()
    event_sets = {"reference events": reference_events_s, **captured_events_s}
    for i, (name, events) in enumerate(event_sets.items()):
        ax.eventplot(events, lineoffsets=i, linelengths=0.65)
    ax.set(yticks=list(range(len(event_sets))), yticklabels=list(event_sets),
           xlabel="Aligned time (s)", title="Reference timings and candidate envelope events")
    fig.savefig(directory / "s1s2_event_timeline.svg", bbox_inches="tight")
