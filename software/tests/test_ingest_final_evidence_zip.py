"""Unit tests for tools/hardware/ingest_final_evidence_zip.py."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import zipfile

import numpy as np
import pytest
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_HW = REPO_ROOT / "tools" / "hardware"
if str(TOOLS_HW) not in sys.path:
    sys.path.insert(0, str(TOOLS_HW))

from ingest_final_evidence_zip import ingest_evidence, safe_extract_zip


def _valid_endurance_manifest(samples: int = 86_400_000, frames: int = 337_500, status: str = "PASSED") -> dict:
    return {
        "status": status,
        "firmware_version": "1.2.0",
        "timestamp_utc_start": "2026-12-30T10:00:00Z",
        "samples_received": samples,
        "frames_received": frames,
        "sequence_gaps": 0,
        "crc_errors": 0,
        "duplicate_frames": 0,
        "stop_ack": {
            "dma_overflow_events": 0,
            "ring_overflow_events": 0,
            "usb_timeout_events": 0,
            "usb_disconnect_events": 0,
            "error_code": 0,
            "stop_reason": 0,
            "dropped_samples": 0,
            "generated_samples": samples,
            "fully_queued_samples": samples,
            "audio_frames_queued": frames,
        },
    }


def _write_tone_wav(path: Path, freq_hz: float = 50.0, amp: float = 0.05, sr: int = 4000, dur_s: float = 6.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    t = np.arange(int(sr * dur_s), dtype=np.float64) / float(sr)
    rng = np.random.default_rng(42)
    sig = amp * np.sin(2.0 * np.pi * freq_hz * t) + 0.002 * rng.standard_normal(t.size)
    sf.write(str(path), sig, sr, subtype="PCM_16")


def _build_zip_from_dir(src_dir: Path, zip_path: Path) -> Path:
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(src_dir.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(src_dir).as_posix())
    return zip_path


def _exp_by_prefix(report: dict, prefix: str) -> dict:
    for exp in report["experiments"]:
        if exp["experiment"].startswith(prefix):
            return exp
    raise KeyError(prefix)


def test_valid_real_zip_verifies_all_experiments(tmp_path: Path) -> None:
    src = tmp_path / "src"
    # Deney 06
    _write_tone_wav(src / "exp06" / "pos_a" / "rep1.wav", freq_hz=80.0, dur_s=2.0)
    _write_tone_wav(src / "exp06" / "pos_b" / "rep1.wav", freq_hz=80.0, dur_s=2.0)
    # Deney 07-08
    for layout, amp in (("R0-T0", 0.02), ("R1-T0", 0.06), ("R1-T1", 0.01)):
        _write_tone_wav(src / "exp07_08" / layout / "r1.wav", freq_hz=50.0, amp=amp, sr=4000, dur_s=6.0)
    # Deney 11
    mcsv = src / "exp11" / "markers.csv"
    mcsv.parent.mkdir(parents=True, exist_ok=True)
    mcsv.write_text(
        "repeat,marker_latency_ms,marker_uncertainty_ms\n1,12.4,0.5\n2,12.8,0.5\n",
        encoding="utf-8",
    )
    lat_rep = src / "exp11" / "e2e_latency_report.json"
    lat_rep.write_text(
        json.dumps(
            {
                "e2e_latency_status": "NOT_MEASURED",
                "repeats": [
                    {"repeat": 1, "marker_latency_ms": None, "marker_uncertainty_ms": None},
                    {"repeat": 2, "marker_latency_ms": None, "marker_uncertainty_ms": None},
                ],
            }
        ),
        encoding="utf-8",
    )
    # Deney 12
    end_p = src / "exp12" / "endurance_manifest.json"
    end_p.parent.mkdir(parents=True, exist_ok=True)
    end_p.write_text(json.dumps(_valid_endurance_manifest()), encoding="utf-8")
    # Deney 13
    qd_p = src / "exp13" / "quality_detection.json"
    qd_p.parent.mkdir(parents=True, exist_ok=True)
    qd_p.write_text(
        json.dumps(
            {
                "digital_injected": {"clipping": {"TP": 4, "FN": 0, "FP": 0, "TN": 12}},
                "physical": {"contact_loss": {"TP": 1, "FN": 0, "FP": 0, "TN": 0}},
            }
        ),
        encoding="utf-8",
    )

    zpath = _build_zip_from_dir(src, tmp_path / "real_lab.zip")
    out_dir = tmp_path / "out"
    report = ingest_evidence(zip_path=zpath, out_dir=out_dir)

    assert Path(report["sha256_manifest"]).is_file()
    assert Path(report["report_json"]).is_file()
    assert Path(report["report_md"]).is_file()
    assert report["synthetic_file_count"] == 0
    assert report["privacy_flagged_count"] == 0
    assert _exp_by_prefix(report, "Deney 06")["status"] == "VERIFIED_REAL"
    assert _exp_by_prefix(report, "Deney 07")["status"] == "VERIFIED_REAL"
    assert _exp_by_prefix(report, "Deney 11")["status"] == "VERIFIED_REAL"
    assert _exp_by_prefix(report, "Deney 12")["status"] == "VERIFIED_REAL"
    assert _exp_by_prefix(report, "Deney 13")["status"] == "VERIFIED_REAL"


def test_synthetic_fixtures_are_strictly_rejected(tmp_path: Path) -> None:
    src = tmp_path / "syn_src"
    end_p = src / "exp12" / "endurance_manifest.json"
    end_p.parent.mkdir(parents=True, exist_ok=True)
    syn_manifest = _valid_endurance_manifest()
    syn_manifest["synthetic"] = True
    syn_manifest["not_real_lab_data"] = True
    end_p.write_text(json.dumps(syn_manifest), encoding="utf-8")

    # Synthetic path segment with WAVs inside R0-T0/R1-T0/R1-T1
    for layout in ("R0-T0", "R1-T0", "R1-T1"):
        _write_tone_wav(src / "synthetic" / "digital_injection" / layout / "syn.wav", dur_s=6.0)

    qd_p = src / "exp13" / "quality_detection.json"
    qd_p.parent.mkdir(parents=True, exist_ok=True)
    qd_p.write_text(
        json.dumps(
            {
                "not_real_lab_data": True,
                "digital_injected": {"clipping": {"TP": 4, "FN": 0, "FP": 0, "TN": 12}},
            }
        ),
        encoding="utf-8",
    )

    zpath = _build_zip_from_dir(src, tmp_path / "syn_lab.zip")
    report = ingest_evidence(zip_path=zpath, out_dir=tmp_path / "out_syn")

    assert report["synthetic_file_count"] >= 5
    assert _exp_by_prefix(report, "Deney 07")["status"] == "REJECTED_SYNTHETIC"
    assert _exp_by_prefix(report, "Deney 12")["status"] == "REJECTED_SYNTHETIC"
    assert _exp_by_prefix(report, "Deney 13")["status"] == "REJECTED_SYNTHETIC"
    for exp in report["experiments"]:
        assert exp["status"] != "VERIFIED_REAL"


def test_short_endurance_manifest_fails_validation_even_if_status_passed(tmp_path: Path) -> None:
    src = tmp_path / "short_src"
    end_p = src / "endurance_manifest.json"
    src.mkdir(parents=True, exist_ok=True)
    end_p.write_text(json.dumps(_valid_endurance_manifest(samples=34_560_000, frames=135_000, status="PASSED")), encoding="utf-8")

    zpath = _build_zip_from_dir(src, tmp_path / "short.zip")
    report = ingest_evidence(zip_path=zpath, out_dir=tmp_path / "out_short")

    exp12 = _exp_by_prefix(report, "Deney 12")
    assert exp12["status"] == "FAILED_VALIDATION"
    assert exp12["manifests"][0]["valid"] is False


def test_zip_slip_path_traversal_is_rejected(tmp_path: Path) -> None:
    bad_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../evil.txt", "pwned")

    with pytest.raises(ValueError, match="traversal"):
        safe_extract_zip(bad_zip, tmp_path / "dest")


def test_non_empty_destination_requires_fresh_flag(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("ok", encoding="utf-8")
    zpath = _build_zip_from_dir(src, tmp_path / "ok.zip")

    dest = tmp_path / "dest"
    dest.mkdir()
    (dest / "existing.txt").write_text("keep", encoding="utf-8")

    with pytest.raises(FileExistsError):
        safe_extract_zip(zpath, dest, fresh=False)

    safe_extract_zip(zpath, dest, fresh=True)
    assert (dest / "a.txt").is_file()
    assert not (dest / "existing.txt").exists()


def test_privacy_flagged_speech_files_are_marked(tmp_path: Path) -> None:
    src = tmp_path / "priv_src"
    wav_p = src / "q01_off_1" / "endurance_raw.wav"
    _write_tone_wav(wav_p, dur_s=1.0)
    meta_p = src / "q01_off_1" / "session.json"
    meta_p.write_text(
        json.dumps({"contains_potential_room_speech": True, "raw_wav": "endurance_raw.wav"}),
        encoding="utf-8",
    )

    zpath = _build_zip_from_dir(src, tmp_path / "priv.zip")
    report = ingest_evidence(zip_path=zpath, out_dir=tmp_path / "out_priv")

    assert "q01_off_1/endurance_raw.wav" in report["privacy_flagged_files"]
    assert "q01_off_1/session.json" in report["privacy_flagged_files"]
    md = Path(report["report_md"]).read_text(encoding="utf-8")
    assert "q01_off_1/endurance_raw.wav" in md
