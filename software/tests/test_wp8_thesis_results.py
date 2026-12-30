"""Tests for WP8 thesis results builder (including target_met, quality eval, and endurance validator)."""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parents[2]
_PATH = REPO_ROOT / "tools" / "hardware" / "build_thesis_results.py"


def _load():
    spec = importlib.util.spec_from_file_location("build_thesis_results_wp8", _PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_build_thesis_results_simulated_watermark_and_missing_not_measured(tmp_path: Path):
    mod = _load()
    camp = tmp_path / "sim_camp"
    camp.mkdir()
    (camp / "campaign_state.json").write_text(json.dumps({
        "is_simulated": True,
        "watermark": "SIMULATED",
        "steps": {
            "step_02_pos_a_p01": {"status": "COMPLETED_SIMULATED", "attempts": [{"attempt_id": "a1"}]},
        },
    }), encoding="utf-8")

    res = mod.build_thesis_results(camp)
    assert res["is_simulated"] is True
    assert res["watermark"] == "SIMULATED"

    master_csv = Path(res["master_csv"])
    master_md = Path(res["master_md"])
    assert master_csv.is_file()
    assert master_md.is_file()
    assert "SIMULATED" in master_md.read_text(encoding="utf-8")

    with master_csv.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0].keys()) == mod.MASTER_COLUMNS
    by_key = {(r["experiment"], r["metric"]): r for r in rows}
    assert by_key[("Endurance_30min_SingleSession", "samples_received")]["status"] == "NOT_MEASURED"
    assert by_key[("Endurance_30min_SingleSession", "samples_received")]["target_met"] == "NOT_MEASURED"
    assert by_key[("E2E_Latency", "marker_latency_ms")]["measured"] == "NOT_MEASURED"
    assert any(p.endswith(".png") and Path(p).stat().st_size > 1000 for p in res["figures"])
    assert any(p.endswith(".svg") and "SIMULATED" in Path(p).read_text(encoding="utf-8") for p in res["figures"])


def test_p01_level_ratio_jitter_target_met_auto_quality_and_short_endurance_rejected(tmp_path: Path):
    mod = _load()
    camp = tmp_path / "real_camp"
    camp.mkdir()

    # Build two clean parent WAVs for auto quality detection
    sr = 48000
    t = np.arange(sr * 6) / sr
    wav_a = camp / "p01_a.wav"
    wav_b = camp / "p01_b.wav"
    sf.write(str(wav_a), 0.08 * np.sin(2.0 * np.pi * 85.0 * t), sr)
    sf.write(str(wav_b), 0.08 * np.sin(2.0 * np.pi * 105.0 * t), sr)

    (camp / "pos_a").mkdir()
    step2_json = camp / "pos_a" / "step_summary.json"
    step2_json.write_text(json.dumps({
        "p01": [
            {
                "trial_id": "t1",
                "alignment_and_similarity": {"normalized_cross_correlation": 0.40},
                "evaluation_v2": {
                    "signed_ncc": 0.50,
                    "coherence_20_250": 0.65,
                    "s1_s2_matched_fraction": 0.85,
                    "mean_timing_jitter_ms": 18.0,
                    "steady_level_ratio_db": 14.5,
                    "lag_ms": 150.0,
                },
                "capture": {"raw_wav_path": str(wav_a)},
            },
            {
                "trial_id": "t2",
                "alignment_and_similarity": {"normalized_cross_correlation": 0.42},
                "evaluation_v2": {
                    "signed_ncc": 0.52,
                    "coherence_20_250": 0.68,
                    "s1_s2_matched_fraction": 0.88,
                    "mean_timing_jitter_ms": 20.0,
                    "steady_level_ratio_db": 15.0,
                    "lag_ms": 151.0,
                },
                "capture": {"raw_wav_path": str(wav_b)},
            },
        ]
    }), encoding="utf-8")

    # Short endurance manifest claiming "PASSED" MUST be rejected as FAIL
    short_end_json = camp / "endurance_manifest.json"
    short_end_json.write_text(json.dumps({
        "status": "PASSED",
        "samples_received": 12032,
        "frames_received": 47,
        "sequence_gaps": 0,
        "crc_errors": 0,
        "duplicate_frames": 0,
        "firmware_version": "1.2.0",
        "timestamp_utc_start": "2026-12-30T19:00:00+00:00",
        "stop_ack": {
            "dma_overflow_events": 0, "ring_overflow_events": 0,
            "usb_timeout_events": 0, "usb_disconnect_events": 0,
            "error_code": 0, "stop_reason": 0, "dropped_samples": 0,
            "generated_samples": 12032, "fully_queued_samples": 12032, "audio_frames_queued": 47,
        },
    }), encoding="utf-8")

    # Pos B with failing level ratio (< 12 dB) and failing jitter (> 45 ms)
    (camp / "pos_b").mkdir()
    step5_json = camp / "pos_b" / "step_summary.json"
    step5_json.write_text(json.dumps({
        "p01": [{
            "trial_id": "tb1",
            "alignment_and_similarity": {"normalized_cross_correlation": 0.10},
            "evaluation_v2": {
                "signed_ncc": 0.12,
                "coherence_20_250": 0.20,
                "s1_s2_matched_fraction": 0.40,
                "mean_timing_jitter_ms": 60.0,
                "steady_level_ratio_db": 9.5,
                "lag_ms": 152.0,
            },
        }]
    }), encoding="utf-8")

    (camp / "campaign_state.json").write_text(json.dumps({
        "is_simulated": False,
        "steps": {
            "step_02_pos_a_p01": {"attempts": [{"files": [str(step2_json)]}]},
            "step_05_pos_b_p01": {"attempts": [{"files": [str(step5_json)]}]},
            "step_10_endurance_30min": {"attempts": [{"files": [str(short_end_json)]}]},
        },
    }), encoding="utf-8")

    res = mod.build_thesis_results(camp)
    # 1. Auto-generated quality_detection.json exists
    assert (camp / "quality_detection.json").is_file()

    with Path(res["master_csv"]).open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    by_key = {(r["experiment"], r["metric"]): r for r in rows}

    # 2. P01 Pos A level ratio & jitter PASS
    assert by_key[("P01_PosA", "v2_steady_level_ratio_db")]["target_met"] == "PASS"
    assert by_key[("P01_PosA", "v2_mean_timing_jitter_ms")]["target_met"] == "PASS"

    # 3. P01 Pos B level ratio & jitter FAIL
    assert by_key[("P01_PosB", "v2_steady_level_ratio_db")]["target_met"] == "FAIL"
    assert by_key[("P01_PosB", "v2_mean_timing_jitter_ms")]["target_met"] == "FAIL"

    # 4. Quality detection rows populated
    assert by_key[("Quality_Detection_Digital", "attenuation_recall")]["status"] == "EVALUATED"
    assert by_key[("Quality_Detection_Digital", "hum_50hz_recall")]["status"] == "EVALUATED"

    # 5. Short endurance manifest MUST NOT appear as PASSED
    end_row = by_key[("Endurance_30min_SingleSession", "samples_received")]
    assert end_row["status"] == "FAIL"
    assert end_row["target_met"] == "FAIL"
    assert int(end_row["N"]) == 0


def test_full_86_4m_valid_endurance_manifest_passes(tmp_path: Path):
    mod = _load()
    camp = tmp_path / "full_end_camp"
    camp.mkdir()
    full_end = camp / "endurance_manifest.json"
    full_end.write_text(json.dumps({
        "status": "PASSED",
        "samples_received": 86_400_000,
        "frames_received": 337_500,
        "sequence_gaps": 0,
        "crc_errors": 0,
        "duplicate_frames": 0,
        "firmware_version": "1.2.0",
        "timestamp_utc_start": "2026-12-30T19:00:00+00:00",
        "stop_ack": {
            "dma_overflow_events": 0, "ring_overflow_events": 0,
            "usb_timeout_events": 0, "usb_disconnect_events": 0,
            "error_code": 0, "stop_reason": 0, "dropped_samples": 0,
            "generated_samples": 86_400_000, "fully_queued_samples": 86_400_000, "audio_frames_queued": 337_500,
        },
    }), encoding="utf-8")
    (camp / "campaign_state.json").write_text(json.dumps({
        "is_simulated": False,
        "steps": {"step_10_endurance_30min": {"attempts": [{"files": [str(full_end)]}]}},
    }), encoding="utf-8")

    res = mod.build_thesis_results(camp)
    with Path(res["master_csv"]).open("r", encoding="utf-8") as f:
        by_key = {(r["experiment"], r["metric"]): r for r in csv.DictReader(f)}
    end_row = by_key[("Endurance_30min_SingleSession", "samples_received")]
    assert end_row["status"] == "PASS"
    assert end_row["target_met"] == "PASS"
    assert int(end_row["N"]) == 1
