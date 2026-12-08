"""Windows CPU Benchmark & Sustained Virtual Acquisition Verification for M11B Research AI.

Measures:
- Cold load latencies for small models and AST encoder/head
- Warm p50/p95 timings across thread counts (1, 2, 4) for HeartQC, HeartClean,
  HeartSeg, QC-routed display path, M8 DSP, AST prep, AST forward, and full dual branch
- Process RSS memory footprint across lifecycle stages
- Sustained virtual acquisition (StreamManager synthetic_dev source) concurrent with
  background Research AI jobs, checking dropped frames and /api/status p50/p95 latency.

Virtual fixture test only; no claim of physical hardware or clinical validation.
"""
from __future__ import annotations

import json
import os
import platform
import statistics
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np
import psutil
import torch
from fastapi.testclient import TestClient
from scipy import signal

from pcg_app.app import create_app
from pcg_app.ml.bundle_importer import default_bundle_dir, verify_installed_bundle
from pcg_app.ml.research_pipeline import (
    M8_DSP_CONFIG,
    ResearchAIBundleRuntime,
    apply_m8_spectral_subtraction,
    normalize_signal,
    prepare_ast_bag_input,
)


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    arr = sorted(vals)
    idx = int(round((p / 100.0) * (len(arr) - 1)))
    return round(float(arr[idx]), 3)


def _stats(vals: list[float]) -> dict[str, Any]:
    return {
        "n": len(vals),
        "p50_ms": round(float(statistics.median(vals)), 3),
        "p95_ms": _pct(vals, 95.0),
        "min_ms": round(float(min(vals)), 3),
        "max_ms": round(float(max(vals)), 3),
    }


def _rss_mib() -> float:
    proc = psutil.Process(os.getpid())
    return round(proc.memory_info().rss / (1024.0 * 1024.0), 2)


def run_benchmarks() -> dict[str, Any]:
    bdir = default_bundle_dir()
    report = verify_installed_bundle(bdir)
    fx = np.load(bdir / "synthetic_2khz_bag.npy", allow_pickle=False).astype(np.float32)

    rss_baseline = _rss_mib()

    # Cold load measurements in a clean runtime
    rt = ResearchAIBundleRuntime(bdir)
    rt._configure_cpu_torch(2)
    t0 = time.perf_counter()
    small = rt._ensure_small_models()
    small_cold_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    rss_after_small = _rss_mib()

    t0 = time.perf_counter()
    ast = rt._ensure_ast_models()
    ast_cold_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    # One warm-up AST call
    _ = rt._run_ast_forward(ast, fx)
    rss_after_ast = _rss_mib()

    thread_results: dict[str, Any] = {}
    recordings = [
        {
            "recording_id": f"bench_clip_{i + 1}",
            "auscultation_site": f"site_{i + 1}",
            "samples_2khz": fx[i].copy(),
        }
        for i in range(4)
    ]

    # Pre-warm small tensors
    z_one = torch.from_numpy(fx[:1, None])
    seg_one = torch.from_numpy(normalize_signal(signal.resample_poly(fx[0], 1, 2))[None, None])

    for threads in (1, 2, 4):
        rt._configure_cpu_torch(threads)

        qc_times: list[float] = []
        clean_times: list[float] = []
        seg_times: list[float] = []
        dsp_times: list[float] = []
        routed_times: list[float] = []
        ast_prep_times: list[float] = []
        ast_fwd_times: list[float] = []
        dual_branch_times: list[float] = []

        with torch.inference_mode():
            # Warmup
            _ = small.heartqc(z_one)
            _ = small.heartclean(z_one)
            _ = small.heartseg(seg_one)

            for _ in range(15):
                t = time.perf_counter()
                _ = small.heartqc(z_one)
                qc_times.append((time.perf_counter() - t) * 1000.0)

                t = time.perf_counter()
                _ = small.heartclean(z_one)
                clean_times.append((time.perf_counter() - t) * 1000.0)

                t = time.perf_counter()
                _ = small.heartseg(seg_one)
                seg_times.append((time.perf_counter() - t) * 1000.0)

                t = time.perf_counter()
                _ = apply_m8_spectral_subtraction(fx[0], M8_DSP_CONFIG)
                dsp_times.append((time.perf_counter() - t) * 1000.0)

        for _ in range(10):
            res_a = rt.run_dual_branch_analysis(
                recordings=recordings,
                is_synthetic_fixture=True,
                run_ast=False,
                num_threads=threads,
            )
            routed_times.append(float(res_a["timings_ms"]["total_wall_ms"]))

        for _ in range(5):
            t_p = time.perf_counter()
            inp = prepare_ast_bag_input(fx, ast.extractor)
            ast_prep_times.append((time.perf_counter() - t_p) * 1000.0)

            with torch.inference_mode():
                t_f = time.perf_counter()
                b, k, tb, fb = inp.shape
                pooled = ast.encoder(input_values=inp.reshape(b * k, tb, fb), return_dict=True).pooler_output
                _ = torch.sigmoid(ast.head(pooled.float().reshape(b, k, 768).mean(1)).squeeze(-1)).item()
                ast_fwd_times.append((time.perf_counter() - t_f) * 1000.0)

            res_full = rt.run_dual_branch_analysis(
                recordings=recordings,
                is_synthetic_fixture=True,
                run_ast=True,
                num_threads=threads,
            )
            dual_branch_times.append(float(res_full["timings_ms"]["total_wall_ms"]))

        thread_results[str(threads)] = {
            "heartqc_single_4s": _stats(qc_times),
            "heartclean_single_4s": _stats(clean_times),
            "heartseg_single_4s": _stats(seg_times),
            "m8_dsp_single_4s": _stats(dsp_times),
            "branch_a_4clip_bag": _stats(routed_times),
            "ast_dsp_prep_4clip_bag": _stats(ast_prep_times),
            "ast_forward_4clip_bag": _stats(ast_fwd_times),
            "full_dual_branch_4clip_bag": _stats(dual_branch_times),
        }

    rt.unload_ast()
    rss_after_ast_unload = _rss_mib()
    rt.unload_all()

    # Sustained virtual acquisition concurrency test (num_threads=2)
    with tempfile.TemporaryDirectory(prefix="af_bench_") as tmp:
        tmp_path = Path(tmp)
        app = create_app(
            sessions_dir=tmp_path / "sessions",
            assets_dir=tmp_path / "assets",
            analysis_dir=tmp_path / "analysis",
        )
        status_latencies_ms: list[float] = []
        stream_dropped_frames = -1
        frames_produced = 0
        job_wall_ms = 0.0
        job_status = "UNKNOWN"

        with TestClient(app) as client:
            # Start virtual synthetic stream via StreamManager
            manager = app.state.stream_manager
            manager.select_source("synthetic_dev")
            # Connect a dummy websocket to exercise display frame pipeline
            with client.websocket_connect("/ws") as _ws:
                client.post("/api/research/ai/feature-flag", json={"enabled": True})
                sub = client.post(
                    "/api/research/ai/jobs",
                    json={"input_mode": "synthetic_fixture", "run_ast": True, "num_threads": 2},
                ).json()
                job_id = sub["job_id"]

                # Poll /api/status rapidly while virtual stream & background AST job both run
                t_start = time.perf_counter()
                while time.perf_counter() - t_start < 30.0:
                    ts0 = time.perf_counter()
                    st_resp = client.get("/api/status")
                    status_latencies_ms.append((time.perf_counter() - ts0) * 1000.0)
                    assert st_resp.status_code == 200
                    jb = client.get(f"/api/research/ai/jobs/{job_id}").json()
                    if jb["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                        job_status = jb["status"]
                        if jb.get("result"):
                            job_wall_ms = float(jb["result"]["timings_ms"]["total_wall_ms"])
                        break
                    time.sleep(0.05)

                final_state = client.get("/api/status").json()["state"]
                disp = final_state.get("display_telemetry", {})
                stream_dropped_frames = int(disp.get("frames_dropped", 0))
                frames_produced = int(disp.get("frames_produced", 0))

            manager.select_source("none")

    return {
        "virtual_fixture_only": True,
        "physical_validation_claimed": False,
        "bundle_version": report.bundle_version,
        "manifest_sha256": report.manifest_sha256,
        "platform": {
            "os": platform.platform(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
            "torch": str(torch.__version__),
            "numpy": str(np.__version__),
        },
        "cold_load_ms": {
            "small_models_bundle": small_cold_ms,
            "ast_encoder_and_head": ast_cold_ms,
        },
        "memory_rss_mib": {
            "baseline_before_ml": rss_baseline,
            "after_small_models_loaded": rss_after_small,
            "after_ast_loaded_and_forward": rss_after_ast,
            "after_ast_unloaded": rss_after_ast_unload,
            "ast_delta_mib": round(rss_after_ast - rss_after_small, 2),
        },
        "timings_by_threads": thread_results,
        "sustained_virtual_acquisition": {
            "source_mode": "synthetic_dev",
            "background_job_threads": 2,
            "background_job_status": job_status,
            "background_job_wall_ms": job_wall_ms,
            "display_frames_produced": frames_produced,
            "display_frames_dropped": stream_dropped_frames,
            "api_status_latency": _stats(status_latencies_ms),
        },
    }


if __name__ == "__main__":
    out_dir = Path("docs/research")
    out_dir.mkdir(parents=True, exist_ok=True)
    results = run_benchmarks()
    out_path = out_dir / "2026-12-08_windows_ai_benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
    print(f"\nSaved benchmark report to {out_path}")
