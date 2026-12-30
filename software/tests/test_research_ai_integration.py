"""Comprehensive integration & security tests for AuscultaForge M11B Research AI."""
from __future__ import annotations

import hashlib
import json
import os
import socket
import time
import wave
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from pcg_app.app import create_app
from pcg_app.ml.bundle_importer import (
    BUNDLE_VERSION_V1,
    EXPECTED_FILE_SET_V1,
    EXPECTED_MANIFEST_SHA256_V1,
    EXPECTED_ZIP_BYTES_V1,
    EXPECTED_ZIP_SHA256_V1,
    BundleVerificationError,
    default_bundle_dir,
    import_verified_bundle,
    verify_installed_bundle,
)
from pcg_app.ml.job_runner import QueueFullError, ResearchAIJobRunner
from pcg_app.ml.registry import ModelStatus, ResearchModelRegistry
from pcg_app.ml.research_pipeline import (
    M8_DSP_CONFIG,
    ResearchAIBundleRuntime,
    SignalInputError,
    apply_m8_spectral_subtraction,
    load_wav_audio,
    normalize_signal,
    validate_mono_waveform,
)

ARTIFACTS_ZIP = Path(r"C:\Dev\AuscultaForge_Artifacts\auscultaforge_research_models_v1.zip")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_test_wav(path: Path, samples: np.ndarray, sr_hz: int = 2000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = max(float(np.max(np.abs(samples))), 1e-6)
    pcm = (np.clip(samples / max(peak, 1.0), -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr_hz)
        wf.writeframes(pcm.tobytes())
    return path


def _make_heartbeat_signal(duration_s: float = 4.5, sr_hz: int = 2000) -> np.ndarray:
    t = np.arange(int(duration_s * sr_hz), dtype=np.float64) / float(sr_hz)
    rng = np.random.default_rng(2026)
    a = np.zeros_like(t)
    for center in np.arange(0.2, duration_s, 0.78):
        for delay, hz, amp in [(0.0, 70.0, 1.0), (0.29, 105.0, 0.65)]:
            z = t - center - delay
            a += amp * np.sin(2.0 * np.pi * hz * z) * np.exp(-0.5 * (z / 0.035) ** 2)
    a += 0.015 * rng.standard_normal(len(t))
    return a.astype(np.float32)


def _build_synthetic_mini_bundle_zip(tmp_path: Path, *, corrupt_entry: str | None = None) -> tuple[Path, str, int, str]:
    """Create a minimal deterministic synthetic zip with exact 12-file structure for importer security tests."""
    payloads: dict[str, bytes] = {}
    for rel in sorted(EXPECTED_FILE_SET_V1):
        if rel in ("MANIFEST.json", "MODEL_CONTRACT.json"):
            continue
        payloads[rel] = f"dummy-payload-for-{rel}".encode("utf-8")

    contract = {
        "bundle_version": BUNDLE_VERSION_V1,
        "research_only": True,
        "test_evaluated": False,
        "ast_seed": 51,
        "ast_base": "MIT/ast-finetuned-audioset-10-10-0.4593",
        "ast_revision": "f826b80d28226b62986cc218e5cec390b1096902",
        "limitations": ["test"],
    }
    payloads["MODEL_CONTRACT.json"] = json.dumps(contract, indent=2).encode("utf-8")
    manifest_files = {
        rel: {"bytes": len(data), "sha256": _sha256_bytes(data)}
        for rel, data in sorted(payloads.items())
    }
    manifest_bytes = json.dumps({"files": manifest_files, "research_only": True}, indent=2).encode("utf-8")
    payloads["MANIFEST.json"] = manifest_bytes

    zip_path = tmp_path / "mini_bundle.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        for rel, data in sorted(payloads.items()):
            zf.writestr(rel, data)
        if corrupt_entry == "traversal":
            zf.writestr("../escape.txt", b"bad")
        elif corrupt_entry == "symlink":
            zi = zipfile.ZipInfo("ast_encoder/sym.txt")
            zi.external_attr = (0o120777 << 16)
            zf.writestr(zi, b"/etc/passwd")
        elif corrupt_entry == "unexpected":
            zf.writestr("extra_unexpected.bin", b"extra")

    raw_bytes = zip_path.read_bytes()
    return zip_path, _sha256_bytes(raw_bytes), len(raw_bytes), _sha256_bytes(manifest_bytes)


class TestBundleImporterSecurity:
    def test_rejects_missing_archive(self, tmp_path: Path) -> None:
        with pytest.raises(BundleVerificationError) as exc:
            import_verified_bundle(tmp_path / "nonexistent.zip", tmp_path / "out")
        assert exc.value.code == "MISSING_ARCHIVE"

    def test_rejects_zip_size_and_hash_mismatch(self, tmp_path: Path) -> None:
        zp, sha, size, msha = _build_synthetic_mini_bundle_zip(tmp_path)
        with pytest.raises(BundleVerificationError) as exc_sz:
            import_verified_bundle(
                zp,
                tmp_path / "out",
                expected_zip_bytes=size + 1,
                expected_zip_sha256=sha,
                expected_manifest_sha256=msha,
            )
        assert exc_sz.value.code == "ZIP_SIZE_MISMATCH"

        with pytest.raises(BundleVerificationError) as exc_ha:
            import_verified_bundle(
                zp,
                tmp_path / "out",
                expected_zip_bytes=size,
                expected_zip_sha256="0" * 64,
                expected_manifest_sha256=msha,
            )
        assert exc_ha.value.code == "ZIP_HASH_MISMATCH"

    def test_rejects_path_traversal_symlink_and_unexpected_files(self, tmp_path: Path) -> None:
        for kind, expected_code in [
            ("traversal", "UNSAFE_ARCHIVE_PATH"),
            ("symlink", "SYMLINK_REJECTED"),
            ("unexpected", "UNEXPECTED_OR_MISSING_FILES"),
        ]:
            sub = tmp_path / kind
            sub.mkdir()
            zp, sha, size, msha = _build_synthetic_mini_bundle_zip(sub, corrupt_entry=kind)
            with pytest.raises(BundleVerificationError) as exc:
                import_verified_bundle(
                    zp,
                    sub / "out",
                    expected_zip_bytes=size,
                    expected_zip_sha256=sha,
                    expected_manifest_sha256=msha,
                )
            assert exc.value.code == expected_code

    def test_rejects_tampered_manifest_and_tampered_extracted_file(self, tmp_path: Path) -> None:
        zp, sha, size, msha = _build_synthetic_mini_bundle_zip(tmp_path)
        with pytest.raises(BundleVerificationError) as exc_m:
            import_verified_bundle(
                zp,
                tmp_path / "out_bad_manifest",
                expected_zip_bytes=size,
                expected_zip_sha256=sha,
                expected_manifest_sha256="f" * 64,
            )
        assert exc_m.value.code == "MANIFEST_HASH_MISMATCH"

        report = import_verified_bundle(
            zp,
            tmp_path / "out_ok",
            expected_zip_bytes=size,
            expected_zip_sha256=sha,
            expected_manifest_sha256=msha,
        )
        assert report.verified is True
        target_file = Path(report.bundle_dir) / "README.md"
        target_file.write_bytes(b"TAMPERED")
        with pytest.raises(BundleVerificationError) as exc_f:
            verify_installed_bundle(Path(report.bundle_dir), expected_manifest_sha256=msha)
        assert exc_f.value.code == "FILE_HASH_MISMATCH"


class TestInputValidationAndCoreIsolation:
    def test_rejects_short_silent_and_nonfinite_inputs(self, tmp_path: Path) -> None:
        # Short (<4s)
        short_wav = _write_test_wav(tmp_path / "short.wav", _make_heartbeat_signal(duration_s=2.0), sr_hz=2000)
        with pytest.raises(SignalInputError, match="shorter than required 4.000s"):
            load_wav_audio(short_wav)

        # Silent
        silent_wav = _write_test_wav(tmp_path / "silent.wav", np.zeros(8000, dtype=np.float32), sr_hz=2000)
        with pytest.raises(SignalInputError, match="silent"):
            load_wav_audio(silent_wav)

        # Non-finite
        bad = _make_heartbeat_signal(duration_s=4.2, sr_hz=2000)
        bad[100] = np.nan
        with pytest.raises(SignalInputError, match="NaN or Inf"):
            validate_mono_waveform(bad, 2000, "nan_test")

    def test_unicode_windows_path_audio_load(self, tmp_path: Path) -> None:
        unicode_wav = _write_test_wav(
            tmp_path / "öçşığü_çalışma" / "kalp_sesi_ğüşöç.wav",
            _make_heartbeat_signal(duration_s=4.5, sr_hz=2000),
            sr_hz=2000,
        )
        arr, sr = load_wav_audio(unicode_wav)
        assert sr == 2000
        assert len(arr) >= 8000
        assert np.isfinite(arr).all()

    def test_missing_bundle_and_feature_flag_off_preserve_core_app(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("AUSCULTAFORGE_RESEARCH_AI_BUNDLE_DIR", str(tmp_path / "nonexistent_bundle"))
        monkeypatch.delenv("AUSCULTAFORGE_ENABLE_RESEARCH_AI", raising=False)

        app = create_app(
            sessions_dir=tmp_path / "sessions",
            assets_dir=tmp_path / "assets",
            analysis_dir=tmp_path / "analysis",
        )
        with TestClient(app) as client:
            assert client.get("/api/health").status_code == 200
            assert client.get("/api/status").status_code == 200
            assert client.get("/api/scientific/segmentation/models").status_code == 200

            status = client.get("/api/research/ai/status").json()
            assert status["feature_enabled"] is False
            assert status["feature_flag_default"] is False
            assert status["bundle_verified"] is False

            # Feature flag OFF -> 403
            resp = client.post(
                "/api/research/ai/jobs",
                json={"input_mode": "synthetic_fixture", "run_ast": False},
            )
            assert resp.status_code == 403

            resp_v = client.post("/api/research/ai/verify-synthetic", json={"num_threads": 2})
            assert resp_v.status_code == 403

        import importlib.util

        reg = ResearchModelRegistry(root_dir=tmp_path)
        models = {m.model_id: m for m in reg.list_models()}
        has_torch = importlib.util.find_spec("torch") is not None
        has_tf = importlib.util.find_spec("transformers") is not None
        expected_qc = ModelStatus.MISSING_ARTIFACT if has_torch else ModelStatus.DEPENDENCY_MISSING
        expected_ast = ModelStatus.MISSING_ARTIFACT if (has_torch and has_tf) else ModelStatus.DEPENDENCY_MISSING
        assert models["af_heartqc_v1"].status == expected_qc
        assert models["af_ast_research_seed51_v1"].status == expected_ast


class TestRealBundleOfflineParityAndJobs:
    @pytest.fixture(autouse=True)
    def _ensure_bundle_available(self) -> None:
        import importlib.util

        if importlib.util.find_spec("torch") is None:
            pytest.skip("PyTorch not installed in this environment (use .venv_ml).")
        bdir = default_bundle_dir()
        if not bdir.exists():
            if not ARTIFACTS_ZIP.is_file():
                pytest.skip("Private model bundle archive not present on this machine.")
            import_verified_bundle(
                ARTIFACTS_ZIP,
                bdir.parent,
                expected_zip_sha256=EXPECTED_ZIP_SHA256_V1,
                expected_zip_bytes=EXPECTED_ZIP_BYTES_V1,
                expected_manifest_sha256=EXPECTED_MANIFEST_SHA256_V1,
            )

    def test_strict_offline_no_network_parity_and_lazy_unload(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Block outbound network sockets completely and prove exact M11B parity."""

        def _blocked_network(*args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("Network blocked in offline test")

        monkeypatch.setattr(socket, "create_connection", _blocked_network)

        runtime = ResearchAIBundleRuntime()
        assert runtime.is_ast_loaded() is False
        parity = runtime.run_synthetic_fixture_verification(num_threads=2)

        assert parity["passed"] is True
        assert parity["ast_abs_diff"] <= 1e-5
        assert parity["qc_logits_max_abs_diff"] <= 1e-4
        assert parity["clean_shape"] == [1, 1, 8000]
        assert parity["seg_shape"] == [1, 4, 400]
        assert parity["all_finite"] is True
        assert runtime.is_ast_loaded() is True

        assert runtime.unload_ast() is True
        assert runtime.is_ast_loaded() is False

    def test_m8_dsp_determinism(self) -> None:
        fx = np.load(default_bundle_dir() / "synthetic_2khz_bag.npy", allow_pickle=False)
        out1 = apply_m8_spectral_subtraction(fx[0], M8_DSP_CONFIG)
        out2 = apply_m8_spectral_subtraction(fx[0], M8_DSP_CONFIG)
        assert out1.dtype == np.float32
        assert out1.shape == (8000,)
        np.testing.assert_allclose(out1, out2, atol=0.0, rtol=0.0)

    def test_end_to_end_api_jobs_cancel_queue_unicode_and_shutdown(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("AUSCULTAFORGE_ALLOWED_AUDIO_DIRS", str(tmp_path))
        monkeypatch.delenv("AUSCULTAFORGE_ENABLE_RESEARCH_AI", raising=False)

        unicode_wav = _write_test_wav(
            tmp_path / "türkçe_klasör" / "deneme_ığüşöç.wav",
            _make_heartbeat_signal(duration_s=4.5, sr_hz=2000),
            sr_hz=2000,
        )
        short_wav = _write_test_wav(
            tmp_path / "short_4s_less.wav",
            _make_heartbeat_signal(duration_s=1.5, sr_hz=2000),
            sr_hz=2000,
        )

        app = create_app(
            sessions_dir=tmp_path / "sessions",
            assets_dir=tmp_path / "assets",
            analysis_dir=tmp_path / "analysis",
        )
        with TestClient(app) as client:
            # 1. Opt in feature flag
            flag_resp = client.post("/api/research/ai/feature-flag", json={"enabled": True})
            assert flag_resp.status_code == 200
            assert flag_resp.json()["feature_enabled"] is True

            # 2. Synthetic fixture (Branch A only -> AST stays unloaded!)
            j1 = client.post(
                "/api/research/ai/jobs",
                json={"input_mode": "synthetic_fixture", "run_ast": False, "num_threads": 2},
            ).json()
            for _ in range(120):
                polled = client.get(f"/api/research/ai/jobs/{j1['job_id']}").json()
                if polled["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                    break
                time.sleep(0.05)
            assert polled["status"] == "COMPLETED"
            assert polled["result"]["is_synthetic_fixture"] is True
            assert polled["result"]["summary"]["auto_rejected_count"] == 0
            assert polled["result"]["ast_research_branch"] is None
            assert client.get("/api/research/ai/status").json()["ast_loaded"] is False

            # Audio comparison endpoints return valid WAVs
            raw_wav_resp = client.get(f"/api/research/ai/jobs/{j1['job_id']}/audio/raw")
            proc_wav_resp = client.get(f"/api/research/ai/jobs/{j1['job_id']}/audio/processed")
            assert raw_wav_resp.status_code == 200
            assert proc_wav_resp.status_code == 200
            assert raw_wav_resp.content[:4] == b"RIFF"
            assert proc_wav_resp.content[:4] == b"RIFF"

            # 3. Unicode WAV path run + repeated start/stop cycle
            j2 = client.post(
                "/api/research/ai/jobs",
                json={
                    "input_mode": "wav_files",
                    "file_paths": [str(unicode_wav)],
                    "run_ast": False,
                    "num_threads": 2,
                },
            ).json()
            for _ in range(120):
                p2 = client.get(f"/api/research/ai/jobs/{j2['job_id']}").json()
                if p2["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                    break
                time.sleep(0.05)
            assert p2["status"] == "COMPLETED"
            assert p2["result"]["is_synthetic_fixture"] is False

            # 4. Short WAV fails explicitly (never zero-padded)
            j_short = client.post(
                "/api/research/ai/jobs",
                json={"input_mode": "wav_files", "file_paths": [str(short_wav)], "run_ast": False},
            ).json()
            for _ in range(60):
                ps = client.get(f"/api/research/ai/jobs/{j_short['job_id']}").json()
                if ps["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                    break
                time.sleep(0.05)
            assert ps["status"] == "FAILED"
            assert "shorter than required 4.000s" in (ps["error"] or "")

            # 5. Cancellation test (submit and cancel immediately)
            j_cancel = client.post(
                "/api/research/ai/jobs",
                json={"input_mode": "synthetic_fixture", "run_ast": True, "num_threads": 1},
            ).json()
            c_resp = client.post(f"/api/research/ai/jobs/{j_cancel['job_id']}/cancel")
            assert c_resp.status_code == 200
            for _ in range(120):
                pc = client.get(f"/api/research/ai/jobs/{j_cancel['job_id']}").json()
                if pc["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                    break
                time.sleep(0.05)
            assert pc["status"] in ("CANCELLED", "COMPLETED")

            # 6. Bounded queue 429 test via runner unit check
            temp_root = app.state.research_ai_runner._temp_root
            assert temp_root.exists()

        # After TestClient context exit (FastAPI lifespan shutdown), temp_root must be cleaned up!
        assert not temp_root.exists()

    def test_bounded_queue_rejects_when_full(self) -> None:
        runner = ResearchAIJobRunner(max_queued=1, enabled=True)
        try:
            # Block the single worker briefly by submitting synthetic+AST, then second job must raise QueueFullError
            j1 = runner.submit_job(input_mode="synthetic_fixture", run_ast=True, num_threads=1)
            with pytest.raises(QueueFullError):
                runner.submit_job(input_mode="synthetic_fixture", run_ast=False, num_threads=1)
            runner.cancel_job(j1.job_id)
        finally:
            runner.shutdown()
