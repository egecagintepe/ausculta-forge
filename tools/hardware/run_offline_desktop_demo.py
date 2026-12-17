#!/usr/bin/env python3
"""Execute a real end-to-end offline desktop backend demonstration and capture evidence."""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "software") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "software"))

from pcg_app.app import create_app


def main() -> None:
    app = create_app()
    evidence: dict = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "OFFLINE_REPLAY_FALLBACK",
        "steps": [],
    }
    ref_wav = REPO_ROOT / "data/raw/week6_real_pcg_20261026/circor/40058_AV.wav"
    phantom_wav = sorted((REPO_ROOT / "experiments/phantom/trial_20261125_095717_275ae8").glob("**/raw.wav"))[0]

    with TestClient(app) as client:
        # 1. Health & Status
        h = client.get("/api/health").json()
        s = client.get("/api/status").json()
        evidence["steps"].append({"step": "health_and_status", "health": h, "status_keys": list(s.keys())})

        # 2. Upload & stream clinical reference 40058_AV.wav with DSP filter toggle
        with ref_wav.open("rb") as f:
            up_ref = client.post("/api/stream/upload_source_wav", files={"file": (ref_wav.name, f, "audio/wav")})
        evidence["steps"].append({"step": "upload_reference_wav", "status_code": up_ref.status_code, "response": up_ref.json()})

        # 3. Upload & record imported physical phantom recording (Nov25_Cardboard_P01)
        with phantom_wav.open("rb") as f:
            up_ph = client.post("/api/stream/upload_source_wav", files={"file": ("nov25_cardboard_p01.wav", f, "audio/wav")})
        flt_on = client.post("/api/stream/filter", json={"bandpass_enabled": True, "low_hz": 20.0, "high_hz": 500.0, "notch_50hz": True})
        st_start = client.post("/api/stream/start", json={"source": "wav"})
        rec_start = client.post("/api/recording/start", json={"notes": "Offline Dec18 Demo Fallback"})
        time.sleep(0.5)
        rec_stop = client.post("/api/recording/stop")
        client.post("/api/stream/stop")
        rec_json = rec_stop.json()
        sid = rec_json.get("session_id")
        evidence["steps"].append({
            "step": "phantom_stream_dsp_and_record",
            "upload_status": up_ph.status_code,
            "filter_toggle_status": flt_on.status_code,
            "stream_start_status": st_start.status_code,
            "record_stop_status": rec_stop.status_code,
            "session_id": sid,
        })

        # 4. Waveform/Spectrogram Analysis Summary & Manifest Export
        if sid:
            ana = client.get(f"/api/sessions/{sid}/analysis-summary")
            man = client.get(f"/api/sessions/{sid}/manifest")
            evidence["steps"].append({
                "step": "analysis_and_export",
                "analysis_status": ana.status_code,
                "analysis_keys": list(ana.json().keys()) if ana.status_code == 200 else None,
                "manifest_status": man.status_code,
                "manifest_keys": list(man.json().keys()) if man.status_code == 200 else None,
            })

        # 5. Graceful AI Fallback (no torch in core .venv, feature flag OFF)
        ai_st = client.get("/api/research/ai/status").json()
        ai_job = client.post("/api/research/ai/jobs", json={"input_mode": "synthetic_fixture", "run_ast": False})
        evidence["steps"].append({
            "step": "graceful_ai_fallback",
            "ai_status": ai_st,
            "ai_job_disabled_status_code": ai_job.status_code,
        })

    out_path = REPO_ROOT / "docs/review/2026-12-18/DEMO_EXECUTION_EVIDENCE.json"
    out_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print("Saved demo execution evidence:", out_path)
    for st in evidence["steps"]:
        print(" ", st["step"], "->", {k: v for k, v in st.items() if k != "step" and k != "ai_status"})


if __name__ == "__main__":
    main()
