import json
import math
import statistics
from pathlib import Path

out_dir = Path(__file__).parent

# D06 Position Summary
pos = [
    ("A1", 0.003316, 0.000727, 13.18, 0.4517, 0.2597, 12, 16, 6.69, 0.0818, 13.79),
    ("A2", 0.004141, 0.000742, 14.93, 0.6137, 0.3864, 14, 16, 4.01, 0.0967, 14.33),
    ("A3", 0.004030, 0.000847, 13.54, 0.5696, 0.3984, 14, 16, 4.90, 0.1411, 14.42),
    ("B1", 0.001561, 0.000706, 6.89,  0.2168, 0.0452, 12, 16, 25.35, 0.0997, -2.56),
    ("B2", 0.002774, 0.000746, 11.41, 0.0668, 0.0133, 14, 16, 5.29, 0.0851, 26.10),
    ("B3", 0.002540, 0.000708, 11.10, 0.2578, 0.0583, 12, 16, 5.30, 0.1005, 24.25),
]
grpA = pos[:3]
grpB = pos[3:]

# D06 Quiet
quiet_steady = [0.000729, 0.000741, 0.000844, 0.000705, 0.000743, 0.000709]

# D07/08 Mains
mains = {
    "R0-T0": {"scale": 1.00, "steady": [0.000692, 0.000843, 0.000701], "p50": [-72.46, -69.83, -72.37], "p100": [-69.59, -70.20, -69.25], "p150": [-71.09, -71.01, -71.74]},
    "R1-T0": {"scale": 0.64, "steady": [0.000652, 0.000807, 0.000661], "p50": [-76.44, -73.03, -76.23], "p100": [-73.41, -74.25, -73.20], "p150": [-74.84, -74.83, -75.50]},
    "R1-T1": {"scale": 0.46, "steady": [0.000638, 0.000795, 0.000647], "p50": [-79.41, -75.20, -79.05], "p100": [-76.20, -77.28, -76.07], "p150": [-77.57, -77.51, -78.20]},
}

# D11 Latency
lat_summary_vals = [10.24, 10.28, 10.45, 10.75, 11.35, 11.45, 11.65, 11.95, 12.36, 13.82]
lat_csv_marker = [0.802, 0.876, 0.769, 0.842, 0.830, 0.873, 0.763, 0.776, 0.816, 0.864]
lat_csv_total = [12.078, 11.244, 10.756, 10.589, 11.605, 12.149, 11.602, 11.139, 11.660, 11.943]
lat_supp_list = [10.53, 13.82, 11.89, 11.96, 11.84, 10.24, 10.97, 12.13, 10.31, 10.65]

# D13 Calibration
cal_clean = [0.00715, 0.00665, 0.00526, 0.00505]
cal_hum = [0.08263, 0.16021, 0.22229, 0.41414]

summary = {
    "d06_position": {
        "group_A": {
            "mean_ratio_db": round(statistics.mean(x[3] for x in grpA), 2),
            "mean_ncc": round(statistics.mean(x[4] for x in grpA), 4),
            "mean_coh": round(statistics.mean(x[5] for x in grpA), 4),
            "hits": sum(x[6] for x in grpA),
            "total_events": sum(x[7] for x in grpA),
            "hit_rate_pct": round(100 * sum(x[6] for x in grpA) / sum(x[7] for x in grpA), 2),
            "mean_mae_ms": round(statistics.mean(x[8] for x in grpA), 2),
            "mean_lag_ms": round(statistics.mean(x[10] for x in grpA), 2),
        },
        "group_B": {
            "mean_ratio_db": round(statistics.mean(x[3] for x in grpB), 2),
            "mean_ncc": round(statistics.mean(x[4] for x in grpB), 4),
            "mean_coh": round(statistics.mean(x[5] for x in grpB), 4),
            "hits": sum(x[6] for x in grpB),
            "total_events": sum(x[7] for x in grpB),
            "hit_rate_pct": round(100 * sum(x[6] for x in grpB) / sum(x[7] for x in grpB), 2),
            "mean_mae_ms": round(statistics.mean(x[8] for x in grpB), 2),
            "mean_lag_ms": round(statistics.mean(x[10] for x in grpB), 2),
        },
        "overall_hits": f"{sum(x[6] for x in pos)}/{sum(x[7] for x in pos)}",
        "overall_hit_rate_pct": round(100 * sum(x[6] for x in pos) / sum(x[7] for x in pos), 2),
        "ratio_db_check": {
            p[0]: {
                "reported": p[3],
                "calc_20log10": round(20 * math.log10(p[1] / p[2]), 2),
            }
            for p in pos
        },
    },
    "d06_quiet": {
        "mean_steady_rms": round(statistics.mean(quiet_steady), 6),
        "mean_steady_db": round(20 * math.log10(statistics.mean(quiet_steady)), 2),
        "std_steady_rms": round(statistics.stdev(quiet_steady), 6),
    },
    "d07_08_mains": {
        k: {
            "scale": v["scale"],
            "expected_delta_db": round(20 * math.log10(v["scale"]), 2),
            "mean_steady_rms": round(statistics.mean(v["steady"]), 6),
            "mean_psd50_db": round(statistics.mean(v["p50"]), 2),
            "mean_psd100_db": round(statistics.mean(v["p100"]), 2),
            "mean_psd150_db": round(statistics.mean(v["p150"]), 2),
            "delta_psd50_vs_r0t0_db": round(statistics.mean(v["p50"]) - statistics.mean(mains["R0-T0"]["p50"]), 2),
            "delta_psd100_vs_r0t0_db": round(statistics.mean(v["p100"]) - statistics.mean(mains["R0-T0"]["p100"]), 2),
            "delta_psd150_vs_r0t0_db": round(statistics.mean(v["p150"]) - statistics.mean(mains["R0-T0"]["p150"]), 2),
        }
        for k, v in mains.items()
    },
    "d11_latency": {
        "e2e_report": {
            "mean_ms": round(statistics.mean(lat_summary_vals), 2),
            "median_ms": round(statistics.median(lat_summary_vals), 2),
            "std_ms": round(statistics.stdev(lat_summary_vals), 2),
            "min_ms": min(lat_summary_vals),
            "max_ms": max(lat_summary_vals),
        },
        "lab_latency_csv": {
            "marker_mean_ms": round(statistics.mean(lat_csv_marker), 3),
            "marker_std_ms": round(statistics.stdev(lat_csv_marker), 3),
            "aux_to_pc_mean_ms": round(statistics.mean(lat_csv_total), 3),
            "aux_to_pc_median_ms": round(statistics.median(lat_csv_total), 3),
            "aux_to_pc_std_ms": round(statistics.stdev(lat_csv_total), 3),
        },
        "supp_latency_measurements_csv": {
            "mean_ms": round(statistics.mean(lat_supp_list), 2),
            "median_ms": round(statistics.median(lat_supp_list), 2),
            "std_ms": round(statistics.stdev(lat_supp_list), 2),
        },
    },
    "d12_endurance": {
        "expected_10s_samples": 48000 * 10,
        "expected_10s_frames_256": (48000 * 10) // 256,
        "missing_frame_901_loss_pct": round(100 * (1 / 1875), 4),
        "expected_30min_samples": 48000 * 1800,
        "expected_30min_frames_256": (48000 * 1800) // 256,
    },
    "d13_quality": {
        "cal_clean_mean": round(statistics.mean(cal_clean), 5),
        "cal_clean_max": max(cal_clean),
        "cal_hum_mean": round(statistics.mean(cal_hum), 5),
        "cal_hum_min": min(cal_hum),
        "midpoint_max_clean_min_hum": round((max(cal_clean) + min(cal_hum)) / 2, 5),
        "reported_threshold": 0.04489,
        "accuracy_pct": round(100 * 21 / 24, 2),
        "corrupt_detection_recall_pct": round(100 * 15 / 18, 2),
        "false_positive_rate_pct": round(100 * 0 / 6, 2),
    },
}

(out_dir / "computed_metrics_summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
print(json.dumps(summary, indent=2, ensure_ascii=False))
