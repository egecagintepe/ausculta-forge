"""Background Job Runner & Feature Flag Manager for M11B Research AI.

Runs CPU-heavy research AI inference on a dedicated single-worker background executor
with bounded queue depth, cooperative cancellation, temporary comparison WAV cleanup,
and clean shutdown. Feature flag is OFF by default.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import threading
import time
import uuid
import wave
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .bundle_importer import (
    BundleVerificationError,
    default_bundle_dir,
    import_verified_bundle,
    verify_installed_bundle,
)
from .research_pipeline import (
    TARGET_FS_2KHZ,
    CancellationRequestedError,
    ResearchAIBundleRuntime,
    SignalInputError,
    load_wav_audio,
    resample_to_2khz,
    validate_mono_waveform,
)


class FeatureDisabledError(PermissionError):
    """Raised when Research AI endpoints are invoked while feature flag is OFF."""


class QueueFullError(RuntimeError):
    """Raised when the bounded research AI job queue is full."""


class JobNotFoundError(KeyError):
    """Raised when a requested job ID does not exist."""


def _write_comparison_wav_pcm16(path: Path, samples: np.ndarray, sample_rate_hz: int, peak_ref: float) -> None:
    """Write a temporary PCM_16 WAV for browser auditioning using shared scale."""
    path.parent.mkdir(parents=True, exist_ok=True)
    scale = max(float(peak_ref), 1e-6)
    clipped = np.clip(samples / scale, -1.0, 1.0)
    pcm16 = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate_hz))
        wf.writeframes(pcm16.tobytes())


@dataclass
class ResearchAIJobRecord:
    job_id: str
    input_mode: str
    run_ast: bool
    num_threads: int
    status: str = "QUEUED"  # QUEUED | RUNNING | COMPLETED | CANCELLED | FAILED
    stage: str = "queued"
    progress: float = 0.0
    created_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    started_at_utc: str | None = None
    finished_at_utc: str | None = None
    error: str | None = None
    result: dict[str, Any] | None = None
    audio_dir: Path | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    future: Future | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "input_mode": self.input_mode,
            "run_ast": self.run_ast,
            "num_threads": self.num_threads,
            "status": self.status,
            "stage": self.stage,
            "progress": round(float(self.progress), 3),
            "created_at_utc": self.created_at_utc,
            "started_at_utc": self.started_at_utc,
            "finished_at_utc": self.finished_at_utc,
            "error": self.error,
            "has_audio_comparison": bool(
                self.audio_dir is not None
                and (self.audio_dir / "raw.wav").is_file()
                and (self.audio_dir / "processed.wav").is_file()
            ),
            "result": self.result,
        }


class ResearchAIJobRunner:
    """Thread-safe bounded background runner for optional offline M11B research AI."""

    def __init__(
        self,
        *,
        runtime: ResearchAIBundleRuntime | None = None,
        max_queued: int = 4,
        max_history: int = 10,
        enabled: bool | None = None,
    ) -> None:
        self.runtime = runtime or ResearchAIBundleRuntime()
        self.max_queued = max(1, int(max_queued))
        self.max_history = max(2, int(max_history))
        if enabled is None:
            self._enabled = os.environ.get("AUSCULTAFORGE_ENABLE_RESEARCH_AI") == "1"
        else:
            self._enabled = bool(enabled)
        self._lock = threading.RLock()
        self._executor: ThreadPoolExecutor | None = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="af-research-ai"
        )
        self._jobs: dict[str, ResearchAIJobRecord] = {}
        self._job_order: list[str] = []
        self._temp_root = Path(tempfile.mkdtemp(prefix="af_research_ai_"))
        self._shutting_down = False

    def is_enabled(self) -> bool:
        with self._lock:
            return self._enabled

    def set_enabled(self, enabled: bool) -> bool:
        with self._lock:
            self._enabled = bool(enabled)
            if not self._enabled:
                for job in self._jobs.values():
                    if job.status in ("QUEUED", "RUNNING"):
                        job.cancel_event.set()
            return self._enabled

    def _require_enabled(self) -> None:
        if not self.is_enabled():
            raise FeatureDisabledError(
                "Research AI feature flag is disabled by default. Enable it explicitly in AI Research Lab to run."
            )

    def get_status_summary(self) -> dict[str, Any]:
        bdir = self.runtime.bundle_dir
        bundle_verified = False
        bundle_error: str | None = None
        bundle_version: str | None = None
        manifest_sha256: str | None = None
        ast_seed: int | None = None
        limitations: list[str] = []

        if bdir.exists():
            try:
                report = verify_installed_bundle(bdir)
                bundle_verified = True
                bundle_version = report.bundle_version
                manifest_sha256 = report.manifest_sha256
                ast_seed = int(report.contract.get("ast_seed", 51))
                limitations = list(report.contract.get("limitations", []))
            except BundleVerificationError as bve:
                bundle_error = f"{bve.code}: {bve.message}"
        else:
            bundle_error = f"MISSING_ARCHIVE: Bundle directory not found at {bdir}"

        deps = self._check_dependencies()
        with self._lock:
            active_jobs = sum(1 for j in self._jobs.values() if j.status in ("QUEUED", "RUNNING"))
            recent_jobs = [self._jobs[jid].to_dict() for jid in reversed(self._job_order[-5:]) if jid in self._jobs]

        return {
            "feature_enabled": self.is_enabled(),
            "feature_flag_default": False,
            "research_only": True,
            "test_evaluated": False,
            "offline_only": True,
            "bundle_dir": str(bdir),
            "bundle_verified": bundle_verified,
            "bundle_version": bundle_version,
            "manifest_sha256": manifest_sha256,
            "bundle_error": bundle_error,
            "ast_seed": ast_seed,
            "limitations": limitations,
            "dependencies": deps,
            "small_models_loaded": self.runtime.are_small_models_loaded(),
            "ast_loaded": self.runtime.is_ast_loaded(),
            "active_or_queued_jobs": active_jobs,
            "max_queued_jobs": self.max_queued,
            "recent_jobs": recent_jobs,
        }

    def _check_dependencies(self) -> dict[str, Any]:
        versions: dict[str, str | None] = {
            "torch": None,
            "transformers": None,
            "safetensors": None,
            "soundfile": None,
            "numpy": None,
            "scipy": None,
        }
        missing: list[str] = []
        for pkg in list(versions.keys()):
            try:
                mod = __import__(pkg)
                versions[pkg] = str(getattr(mod, "__version__", "installed"))
            except Exception:
                missing.append(pkg)
        return {
            "ready": len(missing) == 0,
            "missing": missing,
            "versions": versions,
        }

    def import_bundle(self, zip_path: str, target_root: str | None = None) -> dict[str, Any]:
        report = import_verified_bundle(
            Path(zip_path),
            Path(target_root) if target_root else None,
        )
        # Update runtime bundle_dir if imported to non-default root
        if target_root:
            self.runtime = ResearchAIBundleRuntime(bundle_dir=Path(report.bundle_dir))
        else:
            self.runtime.unload_all()
        return report.to_dict()

    def unload_ast(self) -> dict[str, Any]:
        unloaded = self.runtime.unload_ast()
        return {"ast_unloaded": unloaded, "ast_loaded": self.runtime.is_ast_loaded()}

    def verify_synthetic_fixture(self, *, num_threads: int = 2) -> dict[str, Any]:
        self._require_enabled()
        return self.runtime.run_synthetic_fixture_verification(num_threads=num_threads)

    def submit_job(
        self,
        *,
        input_mode: str,
        resolved_recordings: list[dict[str, Any]] | None = None,
        run_ast: bool = False,
        num_threads: int = 2,
    ) -> ResearchAIJobRecord:
        self._require_enabled()

        if input_mode not in ("synthetic_fixture", "wav_files", "session"):
            raise SignalInputError(f"Unsupported input_mode: {input_mode!r}")

        with self._lock:
            if self._shutting_down or self._executor is None:
                raise RuntimeError("Research AI job runner is shutting down.")

            active_count = sum(1 for j in self._jobs.values() if j.status in ("QUEUED", "RUNNING"))
            if active_count >= self.max_queued:
                raise QueueFullError(
                    f"Research AI job queue is full ({active_count}/{self.max_queued} queued/running)."
                )

            job_id = f"rai_{uuid.uuid4().hex[:12]}"
            audio_dir = self._temp_root / job_id
            record = ResearchAIJobRecord(
                job_id=job_id,
                input_mode=input_mode,
                run_ast=bool(run_ast),
                num_threads=max(1, int(num_threads)),
                audio_dir=audio_dir,
            )
            self._jobs[job_id] = record
            self._job_order.append(job_id)
            self._evict_old_jobs_locked()

            record.future = self._executor.submit(
                self._execute_job,
                record,
                resolved_recordings or [],
            )
            return record

    def _evict_old_jobs_locked(self) -> None:
        while len(self._job_order) > self.max_history:
            oldest_id = self._job_order[0]
            oldest = self._jobs.get(oldest_id)
            if oldest is not None and oldest.status in ("QUEUED", "RUNNING"):
                break
            self._job_order.pop(0)
            if oldest is not None:
                if oldest.audio_dir and oldest.audio_dir.exists():
                    shutil.rmtree(oldest.audio_dir, ignore_errors=True)
                self._jobs.pop(oldest_id, None)

    def _execute_job(
        self,
        record: ResearchAIJobRecord,
        resolved_recordings: list[dict[str, Any]],
    ) -> None:
        def update_progress(stage: str, pct: float) -> None:
            with self._lock:
                record.stage = stage
                record.progress = pct

        with self._lock:
            if record.cancel_event.is_set() or self._shutting_down:
                record.status = "CANCELLED"
                record.stage = "cancelled"
                record.finished_at_utc = datetime.now(timezone.utc).isoformat()
                return
            record.status = "RUNNING"
            record.started_at_utc = datetime.now(timezone.utc).isoformat()
            record.stage = "loading_inputs"
            record.progress = 0.02

        try:
            t0 = time.perf_counter()
            if record.input_mode == "synthetic_fixture":
                self.runtime.verify_bundle()
                fx_path = self.runtime.bundle_dir / "synthetic_2khz_bag.npy"
                fx = np.load(fx_path, allow_pickle=False).astype(np.float32)
                if fx.shape != (4, 8000):
                    raise SignalInputError(f"Unexpected synthetic fixture shape {fx.shape}.")
                prepared_recordings = [
                    {
                        "recording_id": f"synthetic_clip_{i + 1}",
                        "auscultation_site": f"synthetic_site_{i + 1}",
                        "samples_2khz": validate_mono_waveform(fx[i], TARGET_FS_2KHZ, label=f"synthetic_clip_{i + 1}"),
                    }
                    for i in range(4)
                ]
                is_synthetic = True
            else:
                if not resolved_recordings:
                    raise SignalInputError("No WAV recordings provided for analysis.")
                prepared_recordings = []
                for rec in resolved_recordings:
                    if record.cancel_event.is_set() or self._shutting_down:
                        raise CancellationRequestedError("Job cancelled while loading WAV audio.")
                    wav_path = Path(rec["file_path"])
                    arr, sr = load_wav_audio(wav_path)
                    arr_2k = resample_to_2khz(arr, sr)
                    validate_mono_waveform(arr_2k, TARGET_FS_2KHZ, label=wav_path.name)
                    prepared_recordings.append(
                        {
                            "recording_id": rec.get("recording_id") or wav_path.name,
                            "auscultation_site": rec.get("auscultation_site") or "unspecified",
                            "samples_2khz": arr_2k,
                        }
                    )
                is_synthetic = False

            analysis_out = self.runtime.run_dual_branch_analysis(
                recordings=prepared_recordings,
                is_synthetic_fixture=is_synthetic,
                run_ast=record.run_ast,
                num_threads=record.num_threads,
                cancel_event=record.cancel_event,
                progress_cb=update_progress,
            )

            audio_arrays = analysis_out.pop("_audio_arrays")
            if record.audio_dir is not None:
                raw_arr = audio_arrays["raw"]
                proc_arr = audio_arrays["processed"]
                shared_peak = float(max(np.max(np.abs(raw_arr)), np.max(np.abs(proc_arr)), 1e-6))
                _write_comparison_wav_pcm16(record.audio_dir / "raw.wav", raw_arr, TARGET_FS_2KHZ, shared_peak)
                _write_comparison_wav_pcm16(
                    record.audio_dir / "processed.wav", proc_arr, TARGET_FS_2KHZ, shared_peak
                )

            analysis_out["timings_ms"]["end_to_end_job_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)

            with self._lock:
                if record.cancel_event.is_set():
                    record.status = "CANCELLED"
                    record.stage = "cancelled"
                    record.result = None
                else:
                    record.status = "COMPLETED"
                    record.stage = "completed"
                    record.progress = 1.0
                    record.result = analysis_out
                record.finished_at_utc = datetime.now(timezone.utc).isoformat()
        except CancellationRequestedError:
            with self._lock:
                record.status = "CANCELLED"
                record.stage = "cancelled"
                record.finished_at_utc = datetime.now(timezone.utc).isoformat()
                if record.audio_dir and record.audio_dir.exists():
                    shutil.rmtree(record.audio_dir, ignore_errors=True)
        except Exception as exc:
            with self._lock:
                record.status = "FAILED"
                record.stage = "failed"
                record.error = str(exc).replace("\\", "/")
                record.finished_at_utc = datetime.now(timezone.utc).isoformat()
                if record.audio_dir and record.audio_dir.exists():
                    shutil.rmtree(record.audio_dir, ignore_errors=True)

    def get_job(self, job_id: str) -> ResearchAIJobRecord:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise JobNotFoundError(f"Research AI job '{job_id}' not found.")
            return job

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise JobNotFoundError(f"Research AI job '{job_id}' not found.")
            job.cancel_event.set()
            if job.status == "QUEUED":
                job.status = "CANCELLED"
                job.stage = "cancelled"
                job.finished_at_utc = datetime.now(timezone.utc).isoformat()
            return job.to_dict()

    def get_job_audio_path(self, job_id: str, variant: str) -> Path:
        if variant not in ("raw", "processed"):
            raise SignalInputError("Audio variant must be 'raw' or 'processed'.")
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise JobNotFoundError(f"Research AI job '{job_id}' not found.")
            if job.status != "COMPLETED" or job.audio_dir is None:
                raise SignalInputError("Audio comparison is only available for completed jobs.")
            wav_path = job.audio_dir / f"{variant}.wav"
            if not wav_path.is_file():
                raise SignalInputError(f"Comparison WAV for variant '{variant}' is unavailable.")
            return wav_path

    def shutdown(self) -> None:
        with self._lock:
            self._shutting_down = True
            for job in self._jobs.values():
                job.cancel_event.set()
            executor = self._executor
            self._executor = None

        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)

        self.runtime.unload_all()
        if self._temp_root.exists():
            shutil.rmtree(self._temp_root, ignore_errors=True)
