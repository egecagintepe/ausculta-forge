#!/usr/bin/env python3
"""AuscultaForge — E2E Latency Measurement Tool (WP4).

Safety notice (BTL):
    PAM8403 speaker outputs are bridge-tied load (BTL). NEVER connect either PAM8403
    output terminal to a grounded oscilloscope probe or common ground!

Methodology:
- Silence prefix (0.5 s) + short low-level 120 Hz calibration burst (0.15 s) + tail (0.55 s),
  repeated N times (default 10).
- Detection threshold calibrated from each repeat's silence prefix (mean + k * std).
- Counts false triggers occurring during silence prefixes.
- Records first threshold-crossing frame metadata:
  ``sequence_id``, ``sample_index_start``, ``timestamp_us``, ``perf_counter_ns``.
- Supports real live hardware acquisition via ``CanonicalSessionEngine`` (with injectable
  ``engine_factory`` and ``playback_fn`` hooks for lowest-layer faking in tests).
- Pluggable ``ExternalMarkerProvider`` + manual CSV import
  (columns: ``repeat,marker_latency_ms,marker_uncertainty_ms``), plus post-hoc
  ``update_latency_report_with_markers()`` / ``--update-report`` CLI.
- Without a common clock or external marker, strictly reports
  ``e2e_latency_status = "NOT_MEASURED"`` and labels software timing
  ``host_observed_lag_ms`` (never claiming physical DAC-to-ADC latency).
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Optional, Protocol, Sequence
import wave

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "software") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "software"))

BTL_SAFETY_WARNING = (
    "BTL GUVENLIK UYARISI: PAM8403 hoparlor cikislari BTL (bridge-tied load) yapisindadir. "
    "PAM8403 cikis uclarini ASLA toprakli osiloskop probuna veya GND hattina baglamayin!"
)


class ExternalMarkerProvider(Protocol):
    """Optional external hardware marker source providing synchronized trigger latency."""

    def get_marker(self, repeat_index: int) -> Optional[dict[str, float]]:
        """Return ``{'marker_latency_ms': float, 'marker_uncertainty_ms': float}`` or None."""
        ...


@dataclass(slots=True)
class RepeatLatencyResult:
    repeat: int
    threshold_fs: float
    false_triggers_in_silence: int
    detected: bool
    first_crossing_sequence_id: Optional[int]
    first_crossing_sample_index_start: Optional[int]
    first_crossing_timestamp_us: Optional[int]
    first_crossing_perf_counter_ns: Optional[int]
    host_observed_lag_ms: Optional[float]
    marker_latency_ms: Optional[float] = None
    marker_uncertainty_ms: Optional[float] = None


def import_manual_marker_csv(csv_path: Path) -> dict[int, dict[str, float]]:
    """Load manual oscilloscope/external marker measurements keyed by 1-based repeat."""
    out: dict[int, dict[str, float]] = {}
    with Path(csv_path).open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rep = int(row["repeat"])
            out[rep] = {
                "marker_latency_ms": float(row["marker_latency_ms"]),
                "marker_uncertainty_ms": float(row.get("marker_uncertainty_ms", 0.0) or 0.0),
            }
    return out


def generate_latency_burst_wav(
    wav_path: Path,
    *,
    sample_rate_hz: int = 48000,
    silence_duration_s: float = 0.5,
    burst_duration_s: float = 0.15,
    tail_duration_s: float = 0.55,
    freq_hz: float = 120.0,
    amp: float = 0.12,
) -> Path:
    """Write a short low-level silence+tone+silence calibration WAV for latency testing."""
    wav_path = Path(wav_path)
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    n_sil = int(round(silence_duration_s * sample_rate_hz))
    n_bur = int(round(burst_duration_s * sample_rate_hz))
    n_tail = int(round(tail_duration_s * sample_rate_hz))
    t = np.arange(n_bur, dtype=np.float64) / float(sample_rate_hz)
    burst = amp * np.sin(2.0 * np.pi * freq_hz * t)
    fade = min(n_bur // 8, int(round(0.01 * sample_rate_hz)))
    if fade > 1:
        burst[:fade] *= np.linspace(0.0, 1.0, fade)
        burst[-fade:] *= np.linspace(1.0, 0.0, fade)
    sig = np.concatenate([np.zeros(n_sil), burst, np.zeros(n_tail)])
    pcm16 = np.clip(sig * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate_hz)
        wf.writeframes(pcm16.tobytes())
    return wav_path


def analyze_frame_sequence(
    frames: Sequence[dict[str, Any]],
    *,
    repeat: int,
    stimulus_start_perf_ns: int,
    silence_duration_s: float = 0.5,
    sample_rate_hz: int = 48000,
    sigma_mult: float = 8.0,
    min_threshold_fs: float = 0.005,
    marker: Optional[dict[str, float]] = None,
) -> RepeatLatencyResult:
    """Calibrate threshold from silence prefix, count false triggers, and locate first crossing."""
    silence_end_sample = int(round(silence_duration_s * sample_rate_hz))
    silence_peaks: list[float] = []
    for fr in frames:
        arr = np.abs(np.asarray(fr["samples"], dtype=np.float64))
        if int(fr["sample_index_start"]) < silence_end_sample:
            silence_peaks.append(float(np.max(arr)) if arr.size else 0.0)

    if silence_peaks:
        mu = float(np.mean(silence_peaks))
        sd = float(np.std(silence_peaks, ddof=1)) if len(silence_peaks) >= 2 else 0.0
        threshold = max(min_threshold_fs, mu + sigma_mult * max(sd, 1e-6))
    else:
        threshold = min_threshold_fs

    false_triggers = 0
    first_cross: Optional[dict[str, Any]] = None
    for fr in frames:
        arr = np.abs(np.asarray(fr["samples"], dtype=np.float64))
        peak = float(np.max(arr)) if arr.size else 0.0
        idx_start = int(fr["sample_index_start"])
        if peak >= threshold:
            if idx_start < silence_end_sample:
                false_triggers += 1
            elif first_cross is None:
                first_cross = fr

    if first_cross is None:
        return RepeatLatencyResult(
            repeat=repeat,
            threshold_fs=round(threshold, 6),
            false_triggers_in_silence=false_triggers,
            detected=False,
            first_crossing_sequence_id=None,
            first_crossing_sample_index_start=None,
            first_crossing_timestamp_us=None,
            first_crossing_perf_counter_ns=None,
            host_observed_lag_ms=None,
            marker_latency_ms=marker["marker_latency_ms"] if marker else None,
            marker_uncertainty_ms=marker["marker_uncertainty_ms"] if marker else None,
        )

    host_lag_ms = (int(first_cross["perf_counter_ns"]) - int(stimulus_start_perf_ns)) / 1_000_000.0
    return RepeatLatencyResult(
        repeat=repeat,
        threshold_fs=round(threshold, 6),
        false_triggers_in_silence=false_triggers,
        detected=True,
        first_crossing_sequence_id=int(first_cross["sequence_id"]),
        first_crossing_sample_index_start=int(first_cross["sample_index_start"]),
        first_crossing_timestamp_us=int(first_cross["timestamp_us"]),
        first_crossing_perf_counter_ns=int(first_cross["perf_counter_ns"]),
        host_observed_lag_ms=round(float(host_lag_ms), 3),
        marker_latency_ms=marker["marker_latency_ms"] if marker else None,
        marker_uncertainty_ms=marker["marker_uncertainty_ms"] if marker else None,
    )


def summarize_latency_repeats(
    results: Sequence[RepeatLatencyResult],
    *,
    is_simulated: bool = False,
    mode: Optional[str] = None,
) -> dict[str, Any]:
    """Summarize repeat results while strictly separating host lag from external marker E2E latency."""
    host_lags = [r.host_observed_lag_ms for r in results if r.detected and r.host_observed_lag_ms is not None]
    marker_lags = [r.marker_latency_ms for r in results if r.marker_latency_ms is not None]
    total_false = sum(r.false_triggers_in_silence for r in results)

    has_marker = len(marker_lags) > 0
    return {
        "schema_version": "1.1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": mode or ("SIMULATED" if is_simulated else "PHYSICAL"),
        "is_simulated": is_simulated,
        "watermark": "SIMULATED" if is_simulated else "",
        "btl_safety_warning": BTL_SAFETY_WARNING,
        "repeats_total": len(results),
        "repeats_detected": sum(1 for r in results if r.detected),
        "false_triggers_total": total_false,
        "e2e_latency_status": "MEASURED_WITH_EXTERNAL_MARKER" if has_marker else "NOT_MEASURED",
        "e2e_latency_note": (
            "External synchronized marker provided."
            if has_marker
            else "No common hardware clock or external marker provided; host_observed_lag_ms is software timing ONLY."
        ),
        "host_observed_lag_ms_median": round(float(np.median(host_lags)), 3) if host_lags else None,
        "host_observed_lag_ms_range": round(float(max(host_lags) - min(host_lags)), 3) if len(host_lags) >= 2 else None,
        "marker_latency_ms_median": round(float(np.median(marker_lags)), 3) if marker_lags else None,
        "marker_latency_ms_range": round(float(max(marker_lags) - min(marker_lags)), 3) if len(marker_lags) >= 2 else None,
        "repeats": [asdict(r) for r in results],
    }


def update_latency_report_with_markers(report_path: Path, manual_markers_csv: Path) -> dict[str, Any]:
    """Update an existing ``e2e_latency_report.json`` later with oscilloscope marker CSV rows."""
    report_path = Path(report_path)
    data = json.loads(report_path.read_text(encoding="utf-8"))
    marker_map = import_manual_marker_csv(manual_markers_csv)
    marker_lags: list[float] = []
    for rep in data.get("repeats", []):
        r_idx = int(rep["repeat"])
        if r_idx in marker_map:
            rep["marker_latency_ms"] = marker_map[r_idx]["marker_latency_ms"]
            rep["marker_uncertainty_ms"] = marker_map[r_idx]["marker_uncertainty_ms"]
        if rep.get("marker_latency_ms") is not None:
            marker_lags.append(float(rep["marker_latency_ms"]))

    if marker_lags:
        data["e2e_latency_status"] = "MEASURED_WITH_EXTERNAL_MARKER"
        data["e2e_latency_note"] = f"Updated from manual oscilloscope marker CSV: {Path(manual_markers_csv).name}"
        data["marker_latency_ms_median"] = round(float(np.median(marker_lags)), 3)
        data["marker_latency_ms_range"] = round(float(max(marker_lags) - min(marker_lags)), 3) if len(marker_lags) >= 2 else None
    else:
        data["e2e_latency_status"] = "NOT_MEASURED"
    data["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    report_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


def _default_play_wav(wav_path: Path) -> None:
    import winsound

    winsound.PlaySound(str(wav_path), winsound.SND_FILENAME)


def _capture_live_latency_repeat(
    *,
    repeat: int,
    port: str,
    burst_wav: Path,
    sample_rate_hz: int = 48000,
    silence_duration_s: float = 0.5,
    capture_duration_s: float = 1.2,
    engine_factory: Optional[Callable[..., Any]] = None,
    playback_fn: Optional[Callable[[Path], None]] = None,
    marker: Optional[dict[str, float]] = None,
) -> RepeatLatencyResult:
    """Capture one real Profile B latency repeat using CanonicalSessionEngine."""
    from pcg_app.canonical.codec import MSG_TYPE_AUDIO_DATA
    from pcg_app.canonical.engine import CanonicalSessionEngine

    target_samples = int(round(capture_duration_s * sample_rate_hz))
    frames: list[dict[str, Any]] = []
    done = threading.Event()
    disc_err: list[str] = []
    stim_start_ns: list[int] = [0]
    play_done = threading.Event()
    play_err: list[str] = []
    play_callable = playback_fn or _default_play_wav

    def _on_audio(pkt: Any) -> bool:
        now_ns = time.perf_counter_ns()
        if pkt.msg_type != MSG_TYPE_AUDIO_DATA or not pkt.crc_ok:
            return True
        norm = np.asarray(pkt.raw_samples, dtype=np.float64) / 8388608.0
        frames.append({
            "sequence_id": int(pkt.sequence_id),
            "sample_index_start": int(pkt.sample_index_start),
            "timestamp_us": int(pkt.timestamp_us),
            "perf_counter_ns": now_ns,
            "samples": norm,
        })
        if (int(pkt.sample_index_start) + len(norm)) >= target_samples:
            done.set()
        return True

    def _on_disc(reason: str) -> None:
        disc_err.append(reason)
        done.set()

    def _play_worker() -> None:
        try:
            stim_start_ns[0] = time.perf_counter_ns()
            play_callable(burst_wav)
        except Exception as exc:
            play_err.append(str(exc))
        finally:
            play_done.set()

    factory = engine_factory or CanonicalSessionEngine
    engine = factory(on_audio_packet=_on_audio, on_disconnect=_on_disc)
    try:
        engine.connect(port, timeout_s=4.0).result(timeout=6.0)
        engine.start_acquisition(target_samples=target_samples, source_mode=0).result(timeout=6.0)
        pb_thread = threading.Thread(target=_play_worker, daemon=True)
        pb_thread.start()
        done.wait(timeout=capture_duration_s + 6.0)
        play_done.wait(timeout=4.0)
    finally:
        try:
            engine.stop_acquisition().result(timeout=4.0)
        except Exception:
            pass
        try:
            engine.disconnect().result(timeout=4.0)
        except Exception:
            pass

    if disc_err:
        raise RuntimeError(f"Latency repeat {repeat} disconnected: {disc_err[0]}")
    if play_err:
        raise RuntimeError(f"Latency repeat {repeat} playback failed: {play_err[0]}")
    if not frames:
        raise RuntimeError(f"Latency repeat {repeat} captured zero audio frames.")

    ref_ns = stim_start_ns[0] or int(frames[0]["perf_counter_ns"])
    return analyze_frame_sequence(
        frames,
        repeat=repeat,
        stimulus_start_perf_ns=ref_ns + int(round(silence_duration_s * 1_000_000_000)),
        silence_duration_s=silence_duration_s,
        sample_rate_hz=sample_rate_hz,
        marker=marker,
    )


def _simulate_repeat_frames(
    repeat: int,
    *,
    sample_rate_hz: int = 48000,
    frame_samples: int = 256,
    silence_duration_s: float = 0.5,
    tone_delay_ms: float = 120.0,
) -> tuple[int, list[dict[str, Any]]]:
    rng = np.random.default_rng(100 + repeat)
    t0_ns = time.perf_counter_ns()
    frames: list[dict[str, Any]] = []
    tone_start_s = silence_duration_s + tone_delay_ms / 1000.0
    total_frames = int(round(1.2 * sample_rate_hz / frame_samples))
    for seq in range(total_frames):
        idx_start = seq * frame_samples
        ts_us = int(round(idx_start * 1_000_000 / sample_rate_hz))
        t = (idx_start + np.arange(frame_samples)) / float(sample_rate_hz)
        noise = rng.normal(0.0, 0.0008, size=frame_samples)
        tone = np.where((t >= tone_start_s) & (t < tone_start_s + 0.15), 0.12 * np.sin(2.0 * np.pi * 120.0 * t), 0.0)
        frames.append({
            "sequence_id": seq,
            "sample_index_start": idx_start,
            "timestamp_us": ts_us,
            "perf_counter_ns": t0_ns + int(round((idx_start / float(sample_rate_hz)) * 1_000_000_000)),
            "samples": noise + tone,
        })
    return t0_ns + int(round(silence_duration_s * 1_000_000_000)), frames


def run_latency_experiment(
    *,
    port: Optional[str],
    out_dir: Path,
    simulate: bool = False,
    repeats: int = 10,
    manual_markers_csv: Optional[Path] = None,
    marker_provider: Optional[ExternalMarkerProvider] = None,
    non_interactive: bool = False,
    input_fn: Callable[[str], str] = input,
    engine_factory: Optional[Callable[..., Any]] = None,
    playback_fn: Optional[Callable[[Path], None]] = None,
) -> dict[str, Any]:
    """Run latency measurement campaign (live hardware or deterministic simulation)."""
    print(f"\n[SAFETY] {BTL_SAFETY_WARNING}\n", flush=True)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manual_map = import_manual_marker_csv(manual_markers_csv) if manual_markers_csv else {}
    results: list[RepeatLatencyResult] = []

    if simulate:
        for rep in range(1, repeats + 1):
            stim_ns, frames = _simulate_repeat_frames(rep, tone_delay_ms=115.0 + rep)
            marker = marker_provider.get_marker(rep) if marker_provider else manual_map.get(rep)
            results.append(analyze_frame_sequence(frames, repeat=rep, stimulus_start_perf_ns=stim_ns, marker=marker))
        summary = summarize_latency_repeats(results, is_simulated=True, mode="SIMULATED")
    else:
        if not port:
            raise ValueError("Canli gecikme olcumu icin --port COMxx gerekli.")
        if not non_interactive:
            ans = input_fn(
                "BTL guvenlik onayi (PAM8403 cikislarinda toprakli osiloskop probu YOK). "
                "Devam icin 'EVET' yazin: "
            ).strip().upper()
            if ans != "EVET":
                summary = {
                    "schema_version": "1.1.0",
                    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                    "mode": "PHYSICAL",
                    "is_simulated": False,
                    "watermark": "",
                    "btl_safety_warning": BTL_SAFETY_WARNING,
                    "status": "ABORTED_BTL_NOT_CONFIRMED",
                    "e2e_latency_status": "NOT_MEASURED",
                    "repeats_total": 0,
                    "repeats_detected": 0,
                    "false_triggers_total": 0,
                    "repeats": [],
                }
                (out_dir / "e2e_latency_report.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
                return summary

        burst_wav = generate_latency_burst_wav(out_dir / "latency_burst_120hz.wav")
        for rep in range(1, repeats + 1):
            marker = marker_provider.get_marker(rep) if marker_provider else manual_map.get(rep)
            res = _capture_live_latency_repeat(
                repeat=rep,
                port=port,
                burst_wav=burst_wav,
                engine_factory=engine_factory,
                playback_fn=playback_fn,
                marker=marker,
            )
            results.append(res)
        summary = summarize_latency_repeats(results, is_simulated=False, mode="PHYSICAL")
        summary["burst_wav_path"] = str(burst_wav)
        summary["btl_safety_confirmed"] = True if not non_interactive else "NON_INTERACTIVE_TEST"

    out_path = out_dir / "e2e_latency_report.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="WP4 E2E latency measurement tool.")
    parser.add_argument("--port", default=None)
    parser.add_argument("--out-dir", type=Path, default=Path("experiments/latency"))
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--manual-markers-csv", type=Path, default=None)
    parser.add_argument("--update-report", type=Path, default=None, help="Update an existing e2e_latency_report.json from --manual-markers-csv.")
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument("--simulate", action="store_true")
    args = parser.parse_args(argv)

    if args.update_report is not None:
        if args.manual_markers_csv is None:
            print("[ERROR] --update-report requires --manual-markers-csv.", file=sys.stderr)
            return 2
        updated = update_latency_report_with_markers(args.update_report, args.manual_markers_csv)
        print(json.dumps(updated, indent=2, ensure_ascii=False))
        return 0

    summary = run_latency_experiment(
        port=args.port,
        out_dir=args.out_dir,
        simulate=args.simulate,
        repeats=args.repeats,
        manual_markers_csv=args.manual_markers_csv,
        non_interactive=args.non_interactive,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
