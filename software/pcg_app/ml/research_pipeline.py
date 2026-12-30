"""AuscultaForge M11B Offline Dual-Branch Research AI Pipeline.

Executable implementation aligned to archived M10 (AuscultaForge_AI_13_Dual_Branch.py)
and M11B (AuscultaForge_AI_15_Desktop_Bundle.py) protocols:
- Branch A (Display & Segmentation): HeartQC -> conditional HeartClean (additive
  classes 1..5 only; bypass unmodified 0 and severe advisory 6..7) -> HeartSeg TCN.
- Branch B (Optional Independent AST): Raw 2 kHz clips -> fixed M8 spectral subtraction
  -> 8x resample to 16 kHz -> DC/std normalize -> local-only AST encoder (merged seed 51)
  & head -> sigmoid on mean pooler embedding across 4 clips.

Strictly non-clinical research tool. Offline CPU only. Original WAVs are never modified.
"""
from __future__ import annotations

import gc
import json
import math
import os
import threading
import time
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable

import numpy as np
from scipy import signal

from .bundle_importer import (
    BundleVerificationError,
    BundleVerificationReport,
    default_bundle_dir,
    verify_installed_bundle,
)

QC_CLASSES: tuple[str, ...] = (
    "unmodified",
    "white",
    "colored",
    "hum",
    "motion",
    "mixed",
    "contact_loss",
    "clipping",
)
ADDITIVE_QC_CLASS_INDICES: frozenset[int] = frozenset({1, 2, 3, 4, 5})
SEVERE_QC_CLASS_INDICES: frozenset[int] = frozenset({6, 7})
SEG_CLASSES: tuple[str, ...] = ("S1", "systole", "S2", "diastole")

M8_DSP_CONFIG: dict[str, Any] = {
    "family": "spectral_subtraction",
    "floor": 0.1,
    "nfft": 256,
    "quantile": 0.2,
    "strength": 2.0,
}

TARGET_FS_2KHZ = 2000
TARGET_FS_1KHZ = 1000
TARGET_FS_16KHZ = 16000
CLIP_SECONDS = 4.0
SAMPLES_4S_2KHZ = 8000
SAMPLES_4S_1KHZ = 4000
SEG_FRAME_RATE_HZ = 100
MIN_STD_FOR_VALID_SIGNAL = 1e-6

NONCLINICAL_POLICY_TEXT = (
    "RESEARCH ONLY — NOT A CLINICAL DIAGNOSTIC DEVICE. "
    "Single seed 51 AST model (NOT equivalent to M10 three-seed ensemble; "
    "do NOT interpret any single score as 91% accuracy). "
    "Scores are uncalibrated research outputs and must NEVER be used for medical diagnosis, "
    "patient triage, or automatic recording rejection. "
    "Development-only weights; independent test set and physical sensor validation remain separate gates."
)


class SignalInputError(ValueError):
    """Raised when input audio violates signal integrity or duration contracts."""


class CancellationRequestedError(RuntimeError):
    """Raised when cooperative cancellation is triggered during processing."""


def normalize_signal(x: np.ndarray) -> np.ndarray:
    """Exact M10/M11B DC-removal and std normalization in float32."""
    arr = np.asarray(x, dtype=np.float32)
    return ((arr - arr.mean()) / max(float(arr.std()), 1e-6)).astype(np.float32)


def apply_m8_spectral_subtraction(
    x_2khz: np.ndarray,
    cfg: dict[str, Any] | None = None,
) -> np.ndarray:
    """Exact M8/M10/M11B spectral subtraction at 2 kHz."""
    c = cfg or M8_DSP_CONFIG
    x = np.asarray(x_2khz, dtype=np.float32)
    n = int(c["nfft"])
    _, _, z_stft = signal.stft(
        x,
        fs=TARGET_FS_2KHZ,
        nperseg=n,
        noverlap=3 * n // 4,
        boundary="zeros",
        padded=True,
    )
    power = np.abs(z_stft) ** 2
    noise_power = np.quantile(power, float(c["quantile"]), axis=1, keepdims=True)
    gain = np.sqrt(
        np.maximum(
            float(c["floor"]) ** 2,
            1.0 - float(c["strength"]) * noise_power / np.maximum(power, 1e-12),
        )
    )
    _, z_out = signal.istft(
        z_stft * gain,
        fs=TARGET_FS_2KHZ,
        nperseg=n,
        noverlap=3 * n // 4,
        boundary=True,
    )
    return z_out[: len(x)].astype(np.float32)


def resample_to_2khz(x: np.ndarray, source_sr_hz: int) -> np.ndarray:
    """Resample mono float32 waveform to 2000 Hz using exact rational polyphase filtering."""
    arr = np.asarray(x, dtype=np.float32)
    if source_sr_hz <= 0:
        raise SignalInputError(f"Invalid sample rate: {source_sr_hz} Hz.")
    if source_sr_hz == TARGET_FS_2KHZ:
        return arr.copy()
    frac = Fraction(TARGET_FS_2KHZ, int(source_sr_hz)).limit_denominator(1000)
    return signal.resample_poly(arr, frac.numerator, frac.denominator).astype(np.float32)


def validate_mono_waveform(x: np.ndarray, sr_hz: int, label: str = "recording") -> np.ndarray:
    """Validate finiteness, minimum 4.0 s duration, and non-silence without inventing signal."""
    arr = np.asarray(x, dtype=np.float32)
    if arr.ndim == 2:
        if arr.shape[1] == 1:
            arr = arr[:, 0]
        elif arr.shape[1] > 1:
            arr = np.mean(arr, axis=1, dtype=np.float32)
        else:
            raise SignalInputError(f"{label}: audio has zero channels.")
    elif arr.ndim != 1:
        raise SignalInputError(f"{label}: expected 1D/2D audio array, got shape {arr.shape}.")

    if arr.size == 0:
        raise SignalInputError(f"{label}: audio buffer is empty.")
    if not np.isfinite(arr).all():
        raise SignalInputError(f"{label}: contains NaN or Inf non-finite samples.")
    if sr_hz <= 0:
        raise SignalInputError(f"{label}: invalid sample rate {sr_hz} Hz.")

    duration_s = float(arr.size) / float(sr_hz)
    if duration_s < CLIP_SECONDS:
        raise SignalInputError(
            f"{label}: duration {duration_s:.3f}s is shorter than required 4.000s window; "
            "short inputs are rejected rather than zero-padded."
        )

    std_val = float(arr.std())
    peak_val = float(np.max(np.abs(arr)))
    if std_val < MIN_STD_FOR_VALID_SIGNAL or peak_val < MIN_STD_FOR_VALID_SIGNAL:
        raise SignalInputError(
            f"{label}: silent or near-constant signal (std={std_val:.3e}, peak={peak_val:.3e}); "
            "refusing to fabricate confidence on silent input."
        )
    return arr


def load_wav_audio(path: Path) -> tuple[np.ndarray, int]:
    """Load WAV file safely (supporting Unicode Windows paths) without modifying the file."""
    import soundfile as sf

    try:
        data, sr = sf.read(str(path), dtype="float32", always_2d=False)
    except Exception as exc:
        raise SignalInputError(f"Failed to decode WAV '{path.name}': {exc}") from exc
    arr = validate_mono_waveform(np.asarray(data, dtype=np.float32), int(sr), label=path.name)
    return arr, int(sr)


def _softmax_np(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=-1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=-1, keepdims=True)


def decode_segmentation_intervals(
    seg_logits_1x4x400: np.ndarray,
    window_offset_s: float,
) -> tuple[list[dict[str, Any]], list[int]]:
    """Decode [1, 4, 400] 100 Hz logits into timestamp-aligned contiguous intervals."""
    logits = np.asarray(seg_logits_1x4x400, dtype=np.float32)
    if logits.shape != (1, 4, 400):
        raise ValueError(f"Unexpected HeartSeg output shape {logits.shape}, expected (1, 4, 400).")
    probs = _softmax_np(logits[0].T)  # [400, 4]
    states = np.argmax(probs, axis=-1).astype(int).tolist()  # length 400

    intervals: list[dict[str, Any]] = []
    if not states:
        return intervals, states

    cur_state = states[0]
    start_idx = 0
    for idx in range(1, len(states) + 1):
        if idx == len(states) or states[idx] != cur_state:
            mean_conf = float(np.mean(probs[start_idx:idx, cur_state]))
            intervals.append(
                {
                    "state_index": int(cur_state),
                    "state_name": SEG_CLASSES[cur_state],
                    "start_s": round(window_offset_s + start_idx / float(SEG_FRAME_RATE_HZ), 4),
                    "end_s": round(window_offset_s + idx / float(SEG_FRAME_RATE_HZ), 4),
                    "duration_s": round((idx - start_idx) / float(SEG_FRAME_RATE_HZ), 4),
                    "start_frame_100hz": int(start_idx),
                    "end_frame_100hz": int(idx),
                    "mean_softmax_score": round(mean_conf, 4),
                }
            )
            if idx < len(states):
                cur_state = states[idx]
                start_idx = idx
    return intervals, states


def prepare_ast_bag_input(bag_2khz: np.ndarray, extractor: Any) -> Any:
    """Exact M11B preprocessing for 4x4s 2 kHz bag -> [1, 4, 1024, 128] tensor."""
    bag = np.asarray(bag_2khz, dtype=np.float32)
    if bag.shape != (4, SAMPLES_4S_2KHZ):
        raise SignalInputError(f"AST requires bag shape (4, 8000) at 2 kHz; got {bag.shape}.")
    waves = [
        normalize_signal(signal.resample_poly(apply_m8_spectral_subtraction(clip, M8_DSP_CONFIG), 8, 1))
        for clip in bag
    ]
    extracted = extractor(waves, sampling_rate=TARGET_FS_16KHZ, return_tensors="pt")["input_values"]
    inp = extracted[None]
    if tuple(inp.shape) != (1, 4, 1024, 128):
        raise ValueError(f"Unexpected AST feature shape {tuple(inp.shape)}, expected (1, 4, 1024, 128).")
    return inp


def select_four_ast_clips(
    recordings_2khz: list[dict[str, Any]],
) -> tuple[np.ndarray, dict[str, Any]]:
    """Select 4 valid 4s clips with explicit provenance and M6 recipe matching disclosure.

    Each item in `recordings_2khz` must contain:
      - `samples_2khz`: 1D float32 array >= 8000 samples (4.0s)
      - `recording_id`: str
      - `auscultation_site`: str | None
    """
    if not recordings_2khz:
        raise SignalInputError("No recordings provided for 4-clip AST selection.")

    n_rec = len(recordings_2khz)
    selected_clips: list[np.ndarray] = []
    clip_meta: list[dict[str, Any]] = []

    if n_rec >= 4:
        # Match M6/M11B clip selection across sorted/ordered recordings (4 positions j=0..3)
        for j in range(4):
            rec_idx = int(j * (n_rec - 1) / 3)
            rec = recordings_2khz[rec_idx]
            arr = rec["samples_2khz"]
            if len(arr) < SAMPLES_4S_2KHZ:
                raise SignalInputError(f"Recording {rec['recording_id']} shorter than 4.0s at 2 kHz.")
            off = int((len(arr) - SAMPLES_4S_2KHZ) * (0.2 + 0.6 * j / 3.0))
            clip_raw = arr[off : off + SAMPLES_4S_2KHZ]
            if float(clip_raw.std()) < MIN_STD_FOR_VALID_SIGNAL:
                raise SignalInputError(f"Selected 4s clip from {rec['recording_id']} is silent.")
            selected_clips.append(normalize_signal(clip_raw))
            clip_meta.append(
                {
                    "clip_index": j,
                    "recording_id": rec["recording_id"],
                    "auscultation_site": rec.get("auscultation_site") or "unspecified",
                    "offset_s": round(off / float(TARGET_FS_2KHZ), 4),
                    "duration_s": CLIP_SECONDS,
                }
            )
        matches_m6 = True
        recipe_name = "m6_4_recording_offset_selection"
        recipe_note = "Matches M6/M11B 4-clip patient-bag selection across 4 recording positions."
    else:
        # Extract non-overlapping 4s clips across 1..3 recordings if at least 4 valid windows exist
        candidates: list[tuple[np.ndarray, dict[str, Any]]] = []
        for rec in recordings_2khz:
            arr = rec["samples_2khz"]
            n_wins = len(arr) // SAMPLES_4S_2KHZ
            for w in range(n_wins):
                off = w * SAMPLES_4S_2KHZ
                clip_raw = arr[off : off + SAMPLES_4S_2KHZ]
                if float(clip_raw.std()) >= MIN_STD_FOR_VALID_SIGNAL:
                    candidates.append(
                        (
                            normalize_signal(clip_raw),
                            {
                                "recording_id": rec["recording_id"],
                                "auscultation_site": rec.get("auscultation_site") or "unspecified",
                                "offset_s": round(off / float(TARGET_FS_2KHZ), 4),
                                "duration_s": CLIP_SECONDS,
                            },
                        )
                    )
        if len(candidates) < 4:
            raise SignalInputError(
                f"AST requires 4 valid non-silent 4-second clips; only {len(candidates)} available "
                f"from {n_rec} recording(s). Provide 4 recordings >= 4s or >= 16s of continuous non-silent audio."
            )
        pick_indices = np.linspace(0, len(candidates) - 1, 4, dtype=int)
        for j, idx in enumerate(pick_indices):
            clip_norm, meta = candidates[int(idx)]
            selected_clips.append(clip_norm)
            clip_meta.append({"clip_index": j, **meta})
        matches_m6 = False
        recipe_name = "desktop_non_overlapping_window_selection"
        recipe_note = (
            "Desktop deployment clip selection differs from M6 4-recording validation recipe; "
            "prior M6 development metrics do not validate this selection recipe."
        )

    return np.stack(selected_clips, axis=0), {
        "selection_recipe": recipe_name,
        "recipe_matches_m6_validation": matches_m6,
        "recipe_note": recipe_note,
        "clips": clip_meta,
    }


def _downsample_for_plot(samples: np.ndarray, sr_hz: int, max_points: int = 1200) -> dict[str, Any]:
    arr = np.asarray(samples, dtype=np.float32)
    n = int(arr.size)
    if n <= max_points:
        t = (np.arange(n, dtype=np.float64) / float(sr_hz)).round(5).tolist()
        return {"time_s": t, "amplitude": arr.astype(float).round(6).tolist()}
    step = int(math.ceil(n / float(max_points)))
    idx = np.arange(0, n, step, dtype=int)
    t = (idx.astype(np.float64) / float(sr_hz)).round(5).tolist()
    return {"time_s": t, "amplitude": arr[idx].astype(float).round(6).tolist()}


@dataclass
class LoadedSmallModels:
    heartqc: Any
    heartclean: Any
    heartseg: Any
    bundle_dir: Path
    report: BundleVerificationReport


@dataclass
class LoadedAstModels:
    encoder: Any
    head: Any
    extractor: Any
    bundle_dir: Path


class ResearchAIBundleRuntime:
    """Thread-safe lazy offline loader & dual-branch inference engine for M11B bundle."""

    def __init__(self, bundle_dir: Path | str | None = None) -> None:
        self._explicit_bundle_dir = Path(bundle_dir) if bundle_dir is not None else None
        self._lock = threading.RLock()
        self._small: LoadedSmallModels | None = None
        self._ast: LoadedAstModels | None = None
        self._verified_report: BundleVerificationReport | None = None

    @property
    def bundle_dir(self) -> Path:
        return self._explicit_bundle_dir if self._explicit_bundle_dir is not None else default_bundle_dir()

    def is_ast_loaded(self) -> bool:
        with self._lock:
            return self._ast is not None

    def are_small_models_loaded(self) -> bool:
        with self._lock:
            return self._small is not None

    def unload_ast(self) -> bool:
        """Release AST encoder/head (~345 MB) from memory."""
        with self._lock:
            was_loaded = self._ast is not None
            self._ast = None
        if was_loaded:
            gc.collect()
        return was_loaded

    def unload_all(self) -> None:
        with self._lock:
            self._ast = None
            self._small = None
            self._verified_report = None
        gc.collect()

    def verify_bundle(self) -> BundleVerificationReport:
        report = verify_installed_bundle(self.bundle_dir, force_rehash=True)
        with self._lock:
            self._verified_report = report
        return report

    def _configure_cpu_torch(self, num_threads: int) -> None:
        import torch

        clamped = max(1, min(int(num_threads), os.cpu_count() or 4))
        torch.set_num_threads(clamped)
        torch.set_float32_matmul_precision("highest")

    def _ensure_small_models(self) -> LoadedSmallModels:
        import torch

        with self._lock:
            bdir = self.bundle_dir
            if self._small is not None and self._small.bundle_dir == bdir:
                return self._small
            report = self.verify_bundle()
            with (bdir / "heartqc_cpu.pt").open("rb") as f:
                qc = torch.jit.load(f, map_location="cpu").eval()
            with (bdir / "heartclean_cpu.pt").open("rb") as f:
                cl = torch.jit.load(f, map_location="cpu").eval()
            with (bdir / "heartseg_tcn_cpu.pt").open("rb") as f:
                sg = torch.jit.load(f, map_location="cpu").eval()
            self._small = LoadedSmallModels(
                heartqc=qc,
                heartclean=cl,
                heartseg=sg,
                bundle_dir=bdir,
                report=report,
            )
            return self._small

    def _ensure_ast_models(self) -> LoadedAstModels:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

        import torch
        from safetensors.torch import load as load_safetensors_bytes
        from torch import nn
        from transformers import AutoFeatureExtractor, AutoModel

        with self._lock:
            bdir = self.bundle_dir
            if self._ast is not None and self._ast.bundle_dir == bdir:
                return self._ast
            if self._verified_report is None or self._verified_report.bundle_dir != str(bdir.resolve()):
                self.verify_bundle()

            enc_dir = bdir / "ast_encoder"
            encoder = AutoModel.from_pretrained(
                enc_dir,
                local_files_only=True,
                trust_remote_code=False,
                attn_implementation="sdpa",
            )
            encoder = encoder.cpu().eval()
            encoder.requires_grad_(False)

            extractor = AutoFeatureExtractor.from_pretrained(
                enc_dir,
                local_files_only=True,
                trust_remote_code=False,
            )

            head = nn.Sequential(
                nn.LayerNorm(768),
                nn.Linear(768, 128),
                nn.GELU(),
                nn.Dropout(0.1),
                nn.Linear(128, 1),
            )
            head_state = load_safetensors_bytes((bdir / "ast_head.safetensors").read_bytes())
            head.load_state_dict(head_state, strict=True)
            head = head.cpu().eval()
            head.requires_grad_(False)

            self._ast = LoadedAstModels(
                encoder=encoder,
                head=head,
                extractor=extractor,
                bundle_dir=bdir,
            )
            return self._ast

    def _run_ast_forward(self, ast: LoadedAstModels, bag_2khz: np.ndarray) -> tuple[float, float, float]:
        import torch

        t_prep0 = time.perf_counter()
        inp = prepare_ast_bag_input(bag_2khz, ast.extractor)
        t_prep1 = time.perf_counter()

        with torch.inference_mode():
            b, k, t_bins, f_bins = inp.shape
            pooled = ast.encoder(
                input_values=inp.reshape(b * k, t_bins, f_bins),
                return_dict=True,
            ).pooler_output
            logits = ast.head(pooled.float().reshape(b, k, 768).mean(1)).squeeze(-1)
            prob = float(torch.sigmoid(logits).item())
        t_fwd1 = time.perf_counter()
        return prob, (t_prep1 - t_prep0) * 1000.0, (t_fwd1 - t_prep1) * 1000.0

    def _check_cancel(self, cancel_event: threading.Event | None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise CancellationRequestedError("Research AI job cancelled by operator.")

    def run_dual_branch_analysis(
        self,
        *,
        recordings: list[dict[str, Any]],
        is_synthetic_fixture: bool,
        run_ast: bool = False,
        num_threads: int = 2,
        cancel_event: threading.Event | None = None,
        progress_cb: Callable[[str, float], None] | None = None,
    ) -> dict[str, Any]:
        """Execute Branch A (QC/Clean/Seg) and optional Branch B (M8 DSP + AST Seed 51).

        Returns structured JSON-serializable result + raw/processed 2 kHz float32 waveforms
        under `_audio_arrays` for temporary WAV comparison serving.
        """
        import torch

        def report_stage(stage: str, pct: float) -> None:
            if progress_cb is not None:
                progress_cb(stage, pct)

        t_total0 = time.perf_counter()
        self._check_cancel(cancel_event)
        report_stage("verifying_bundle", 0.05)

        self._configure_cpu_torch(num_threads)
        small_cold = not self.are_small_models_loaded()
        t_load_small0 = time.perf_counter()
        small = self._ensure_small_models()
        small_load_ms = (time.perf_counter() - t_load_small0) * 1000.0

        self._check_cancel(cancel_event)
        report_stage("branch_a_qc_clean_seg", 0.2)

        window_results: list[dict[str, Any]] = []
        all_intervals: list[dict[str, Any]] = []
        raw_segments_2k: list[np.ndarray] = []
        proc_segments_2k: list[np.ndarray] = []

        qc_ms_list: list[float] = []
        clean_ms_list: list[float] = []
        seg_ms_list: list[float] = []
        routed_clean_count = 0
        severe_advisory_count = 0

        timeline_offset_s = 0.0
        recordings_2khz_for_ast: list[dict[str, Any]] = []

        for rec in recordings:
            self._check_cancel(cancel_event)
            arr_raw = rec["samples_2khz"]
            rec_id = str(rec["recording_id"])
            site = rec.get("auscultation_site") or "unspecified"
            recordings_2khz_for_ast.append(
                {"recording_id": rec_id, "auscultation_site": site, "samples_2khz": arr_raw}
            )

            n_windows = len(arr_raw) // SAMPLES_4S_2KHZ
            for w_idx in range(n_windows):
                self._check_cancel(cancel_event)
                start_samp = w_idx * SAMPLES_4S_2KHZ
                win_raw = arr_raw[start_samp : start_samp + SAMPLES_4S_2KHZ].astype(np.float32)
                raw_mean = float(win_raw.mean())
                raw_std = max(float(win_raw.std()), 1e-6)
                win_norm = ((win_raw - raw_mean) / raw_std).astype(np.float32)
                z_tensor = torch.from_numpy(win_norm[None, None])

                with torch.inference_mode():
                    t0 = time.perf_counter()
                    qc_logits = small.heartqc(z_tensor)
                    qc_ms = (time.perf_counter() - t0) * 1000.0
                    qc_ms_list.append(qc_ms)

                    qc_logits_np = qc_logits[0].cpu().numpy().astype(float)
                    if not np.isfinite(qc_logits_np).all():
                        raise SignalInputError(f"Non-finite HeartQC logits for {rec_id} window {w_idx}.")
                    qc_probs_np = _softmax_np(qc_logits_np)
                    qc_idx = int(np.argmax(qc_logits_np))
                    qc_label = QC_CLASSES[qc_idx]

                    if qc_idx in ADDITIVE_QC_CLASS_INDICES:
                        t_c0 = time.perf_counter()
                        clean_out = small.heartclean(z_tensor)
                        clean_ms = (time.perf_counter() - t_c0) * 1000.0
                        clean_ms_list.append(clean_ms)
                        routed_norm = clean_out[0, 0].cpu().numpy().astype(np.float32)
                        if not np.isfinite(routed_norm).all():
                            raise SignalInputError(f"Non-finite HeartClean output for {rec_id} window {w_idx}.")
                        win_processed = (routed_norm * raw_std + raw_mean).astype(np.float32)
                        processing_mode = "qc_routed_heartclean"
                        routed_clean_count += 1
                    elif qc_idx == 0:
                        clean_ms = 0.0
                        routed_norm = win_norm
                        win_processed = win_raw.copy()
                        processing_mode = "bypassed_unmodified"
                    else:
                        clean_ms = 0.0
                        routed_norm = win_norm
                        win_processed = win_raw.copy()
                        processing_mode = "bypassed_severe_advisory"
                        severe_advisory_count += 1

                    t_s0 = time.perf_counter()
                    seg_in_1k = normalize_signal(signal.resample_poly(routed_norm, 1, 2))[None, None]
                    seg_logits = small.heartseg(torch.from_numpy(seg_in_1k))
                    seg_ms = (time.perf_counter() - t_s0) * 1000.0
                    seg_ms_list.append(seg_ms)

                seg_logits_np = seg_logits.cpu().numpy().astype(np.float32)
                if not np.isfinite(seg_logits_np).all():
                    raise SignalInputError(f"Non-finite HeartSeg logits for {rec_id} window {w_idx}.")

                win_intervals, state_seq = decode_segmentation_intervals(seg_logits_np, timeline_offset_s)
                for item in win_intervals:
                    item["recording_id"] = rec_id
                    item["window_index"] = w_idx
                all_intervals.extend(win_intervals)

                raw_segments_2k.append(win_raw)
                proc_segments_2k.append(win_processed)

                window_results.append(
                    {
                        "recording_id": rec_id,
                        "auscultation_site": site,
                        "window_index": w_idx,
                        "start_s": round(timeline_offset_s, 4),
                        "end_s": round(timeline_offset_s + CLIP_SECONDS, 4),
                        "qc_predicted_index": qc_idx,
                        "qc_predicted_class": qc_label,
                        "qc_advisory_only": True,
                        "qc_severe_advisory": qc_idx in SEVERE_QC_CLASS_INDICES,
                        "qc_probabilities": {
                            cls_name: round(float(qc_probs_np[i]), 5)
                            for i, cls_name in enumerate(QC_CLASSES)
                        },
                        "qc_logits": [round(float(v), 6) for v in qc_logits_np],
                        "processing_mode": processing_mode,
                        "timings_ms": {
                            "heartqc": round(qc_ms, 3),
                            "heartclean": round(clean_ms, 3),
                            "heartseg": round(seg_ms, 3),
                        },
                        "state_counts_100hz": {
                            cls_name: int(sum(1 for s in state_seq if s == idx))
                            for idx, cls_name in enumerate(SEG_CLASSES)
                        },
                    }
                )
                timeline_offset_s += CLIP_SECONDS

        raw_concat = np.concatenate(raw_segments_2k, axis=0).astype(np.float32)
        proc_concat = np.concatenate(proc_segments_2k, axis=0).astype(np.float32)

        ast_result: dict[str, Any] | None = None
        ast_load_ms = 0.0
        ast_prep_ms = 0.0
        ast_forward_ms = 0.0
        ast_cold = False

        if run_ast:
            self._check_cancel(cancel_event)
            report_stage("branch_b_ast_selection", 0.55)
            bag_2khz, selection_info = select_four_ast_clips(recordings_2khz_for_ast)

            self._check_cancel(cancel_event)
            report_stage("branch_b_ast_loading", 0.65)
            ast_cold = not self.is_ast_loaded()
            t_ast_load0 = time.perf_counter()
            ast = self._ensure_ast_models()
            ast_load_ms = (time.perf_counter() - t_ast_load0) * 1000.0

            self._check_cancel(cancel_event)
            report_stage("branch_b_ast_inference", 0.8)
            score, ast_prep_ms, ast_forward_ms = self._run_ast_forward(ast, bag_2khz)
            if not math.isfinite(score):
                raise SignalInputError("Non-finite AST score produced.")

            ast_result = {
                "executed": True,
                "uncalibrated_research_score": round(score, 8),
                "score_interpretation": "uncalibrated_research_probability_seed51_only",
                "ast_seed": int(small.report.contract["ast_seed"]),
                "single_seed_51_only": True,
                "equivalent_to_3seed_ensemble": False,
                "do_not_interpret_as_91_percent_accuracy": True,
                "clinical_diagnosis_prohibited": True,
                "independent_dsp_path": M8_DSP_CONFIG,
                "selection": selection_info,
                "disclaimer": (
                    "Uncalibrated research score from AST seed 51 single model over fixed M8 spectral-subtraction "
                    "input. NOT equivalent to M10 3-seed ensemble; NOT a clinical or diagnostic verdict."
                ),
            }

        report_stage("finalizing", 0.95)
        total_ms = (time.perf_counter() - t_total0) * 1000.0

        s1_intervals = [iv for iv in all_intervals if iv["state_name"] == "S1"]
        s2_intervals = [iv for iv in all_intervals if iv["state_name"] == "S2"]

        result = {
            "research_only": True,
            "strictly_nonclinical": True,
            "test_evaluated": False,
            "is_synthetic_fixture": bool(is_synthetic_fixture),
            "source_kind": "SYNTHETIC_DEMONSTRATION_FIXTURE" if is_synthetic_fixture else "LOCAL_WAV_RECORDING",
            "source_notice": (
                "SYNTHETIC DEMONSTRATION FIXTURE — NOT A PHYSICAL RECORDING; NO ACCURACY OR CLINICAL MEANING."
                if is_synthetic_fixture
                else "Local offline WAV evaluation; unvalidated on physical ESP32-S3 MEMS stethoscope hardware."
            ),
            "bundle_provenance": {
                "bundle_version": small.report.bundle_version,
                "manifest_sha256": small.report.manifest_sha256,
                "ast_seed": small.report.contract["ast_seed"],
                "ast_base": small.report.contract["ast_base"],
                "ast_revision": small.report.contract["ast_revision"],
            },
            "policy_notice": NONCLINICAL_POLICY_TEXT,
            "summary": {
                "window_count": len(window_results),
                "duration_s": round(float(len(raw_concat)) / float(TARGET_FS_2KHZ), 3),
                "sample_rate_hz": TARGET_FS_2KHZ,
                "routed_to_heartclean_count": routed_clean_count,
                "bypassed_count": len(window_results) - routed_clean_count,
                "severe_advisory_count": severe_advisory_count,
                "auto_rejected_count": 0,
                "s1_event_count": len(s1_intervals),
                "s2_event_count": len(s2_intervals),
            },
            "windows": window_results,
            "segmentation_intervals": all_intervals,
            "waveforms": {
                "sample_rate_hz": TARGET_FS_2KHZ,
                "raw": _downsample_for_plot(raw_concat, TARGET_FS_2KHZ),
                "processed": _downsample_for_plot(proc_concat, TARGET_FS_2KHZ),
                "raw_rms": round(float(np.sqrt(np.mean(raw_concat**2))), 6),
                "processed_rms": round(float(np.sqrt(np.mean(proc_concat**2))), 6),
            },
            "ast_research_branch": ast_result,
            "timings_ms": {
                "num_threads": max(1, min(int(num_threads), os.cpu_count() or 4)),
                "small_models_cold_load": small_cold,
                "small_models_load_ms": round(small_load_ms, 3),
                "heartqc_total_ms": round(sum(qc_ms_list), 3),
                "heartclean_total_ms": round(sum(clean_ms_list), 3),
                "heartseg_total_ms": round(sum(seg_ms_list), 3),
                "ast_cold_load": ast_cold,
                "ast_load_ms": round(ast_load_ms, 3),
                "ast_dsp_preprocess_ms": round(ast_prep_ms, 3),
                "ast_forward_ms": round(ast_forward_ms, 3),
                "total_wall_ms": round(total_ms, 3),
            },
            "_audio_arrays": {
                "sample_rate_hz": TARGET_FS_2KHZ,
                "raw": raw_concat,
                "processed": proc_concat,
            },
        }
        return result

    def run_synthetic_fixture_verification(self, *, num_threads: int = 2) -> dict[str, Any]:
        """Verify numerical parity against bundled synthetic_2khz_bag.npy and synthetic_expected.json."""
        import torch
        import transformers

        bdir = self.bundle_dir
        report = self.verify_bundle()
        self._configure_cpu_torch(num_threads)

        fx = np.load(bdir / "synthetic_2khz_bag.npy", allow_pickle=False).astype(np.float32)
        expected = json.loads((bdir / "synthetic_expected.json").read_text(encoding="utf-8"))
        tolerance = float(expected.get("ast_reload_tolerance", 1e-5))

        small = self._ensure_small_models()
        ast = self._ensure_ast_models()

        with torch.inference_mode():
            z = torch.from_numpy(fx[:1, None])
            q = small.heartqc(z)
            c = small.heartclean(z)
            s = small.heartseg(torch.from_numpy(normalize_signal(signal.resample_poly(c.numpy()[0, 0], 1, 2))[None, None]))

        ast_score, ast_prep_ms, ast_fwd_ms = self._run_ast_forward(ast, fx)

        expected_ast = float(expected["ast_probability_like_score"])
        ast_abs_diff = abs(ast_score - expected_ast)
        expected_qc_logits = np.asarray(expected["qc_logits"], dtype=np.float64)
        observed_qc_logits = q.cpu().numpy().astype(np.float64)
        qc_max_abs_diff = float(np.max(np.abs(observed_qc_logits - expected_qc_logits)))

        clean_shape_ok = list(c.shape) == list(expected["clean_output_shape"])
        seg_shape_ok = list(s.shape) == list(expected["seg_output_shape"])
        all_finite = bool(
            np.isfinite(observed_qc_logits).all()
            and torch.isfinite(c).all().item()
            and torch.isfinite(s).all().item()
            and math.isfinite(ast_score)
        )
        passed = bool(ast_abs_diff <= tolerance and clean_shape_ok and seg_shape_ok and all_finite)

        return {
            "passed": passed,
            "bundle_version": report.bundle_version,
            "manifest_sha256": report.manifest_sha256,
            "tolerance": tolerance,
            "ast_expected_score": expected_ast,
            "ast_observed_score": ast_score,
            "ast_abs_diff": ast_abs_diff,
            "qc_logits_max_abs_diff": qc_max_abs_diff,
            "qc_expected_logits": expected["qc_logits"],
            "qc_observed_logits": observed_qc_logits.tolist(),
            "clean_shape": list(c.shape),
            "seg_shape": list(s.shape),
            "all_finite": all_finite,
            "timings_ms": {
                "ast_dsp_preprocess_ms": round(ast_prep_ms, 3),
                "ast_forward_ms": round(ast_fwd_ms, 3),
            },
            "environment": {
                "torch": str(torch.__version__),
                "transformers": str(transformers.__version__),
                "numpy": str(np.__version__),
                "num_threads": num_threads,
            },
        }
