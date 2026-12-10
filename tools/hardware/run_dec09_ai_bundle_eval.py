#!/usr/bin/env python3
"""Evaluate auscultaforge_research_models_v1 bundle (HeartQC, HeartClean, HeartSeg, AST LoRA Seed 51) on physical recordings."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import scipy.io.wavfile
import scipy.signal
import torch
import torch.nn as nn
from safetensors.torch import load_file
from transformers import AutoFeatureExtractor, AutoModel

REPO_ROOT = Path(__file__).resolve().parents[2]
BUNDLE_DIR = REPO_ROOT / "research_models/v1"
REPORT_DIR = REPO_ROOT / "docs/lab/2026-12-09/reports"

QC_CLASSES = ["unmodified", "white", "colored", "hum", "motion", "mixed", "contact_loss", "clipping"]
SEG_CLASSES = ["S1", "systole", "S2", "diastole"]


def _normalize(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float32)
    x = x - np.mean(x)
    s = float(np.std(x))
    return (x / s).astype(np.float32) if s > 1e-8 else np.zeros_like(x, dtype=np.float32)


def _dsp_spectral_sub(x: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    nfft = int(cfg.get("nfft", 256))
    hop = max(nfft // 4, 1)
    _, _, Zxx = scipy.signal.stft(x, fs=2000, nperseg=nfft, noverlap=nfft - hop)
    mag = np.abs(Zxx)
    phase = np.angle(Zxx)
    noise_est = np.quantile(mag, float(cfg.get("quantile", 0.2)), axis=1, keepdims=True)
    clean_mag = np.maximum(mag - float(cfg.get("strength", 2.0)) * noise_est, float(cfg.get("floor", 0.1)) * mag)
    _, y = scipy.signal.istft(clean_mag * np.exp(1j * phase), fs=2000, nperseg=nfft, noverlap=nfft - hop)
    if len(y) >= len(x):
        return y[: len(x)].astype(np.float32)
    return np.pad(y, (0, len(x) - len(y))).astype(np.float32)


def _load_wav_2khz(path: Path) -> np.ndarray:
    sr, data = scipy.io.wavfile.read(str(path))
    if data.ndim > 1:
        data = data[:, 0]
    if data.dtype == np.int16:
        xf = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        xf = data.astype(np.float32) / 2147483648.0
    else:
        xf = data.astype(np.float32)
    if sr != 2000:
        from math import gcd
        g = gcd(2000, sr)
        xf = scipy.signal.resample_poly(xf, 2000 // g, sr // g).astype(np.float32)
    return xf


class ASTBundleModel(nn.Module):
    def __init__(self, bundle_dir: Path) -> None:
        super().__init__()
        self.encoder = AutoModel.from_pretrained(
            bundle_dir / "ast_encoder",
            local_files_only=True,
            trust_remote_code=False,
            attn_implementation="sdpa",
        )
        self.head = nn.Sequential(
            nn.LayerNorm(768),
            nn.Linear(768, 128),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(128, 1),
        )
        self.head.load_state_dict(load_file(str(bundle_dir / "ast_head.safetensors"), device="cpu"), strict=True)

    def forward_bag(self, input_values: torch.Tensor) -> torch.Tensor:
        # input_values: [1, 4, 1024, 128]
        b, k, t, f = input_values.shape
        flat = input_values.view(b * k, t, f)
        out = self.encoder(input_values=flat).pooler_output
        pooled = out.view(b, k, -1).mean(dim=1)
        return self.head(pooled).squeeze(-1)


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    contract = json.loads((BUNDLE_DIR / "MODEL_CONTRACT.json").read_text(encoding="utf-8"))
    expected = json.loads((BUNDLE_DIR / "synthetic_expected.json").read_text(encoding="utf-8"))
    dsp_cfg = contract["dsp_config"]

    with open(BUNDLE_DIR / "heartqc_cpu.pt", "rb") as f:
        qc = torch.jit.load(f, map_location="cpu").eval()
    with open(BUNDLE_DIR / "heartclean_cpu.pt", "rb") as f:
        cl = torch.jit.load(f, map_location="cpu").eval()
    with open(BUNDLE_DIR / "heartseg_tcn_cpu.pt", "rb") as f:
        sg = torch.jit.load(f, map_location="cpu").eval()
    ast_model = ASTBundleModel(BUNDLE_DIR).cpu().eval()
    ast_ex = AutoFeatureExtractor.from_pretrained(
        BUNDLE_DIR / "ast_encoder", local_files_only=True, trust_remote_code=False
    )

    # 1. Smoke test on synthetic_2khz_bag.npy
    fx = np.load(BUNDLE_DIR / "synthetic_2khz_bag.npy")
    ast_clips = [_normalize(scipy.signal.resample_poly(_dsp_spectral_sub(x, dsp_cfg), 8, 1)) for x in fx]
    ast_in = ast_ex(ast_clips, sampling_rate=16000, return_tensors="pt")["input_values"][None]
    with torch.inference_mode():
        ast_score = float(torch.sigmoid(ast_model.forward_bag(ast_in)).item())
        z = torch.from_numpy(fx[:1, None].astype(np.float32))
        q_out = qc(z)
        c_out = cl(z)
        s_in = torch.from_numpy(_normalize(scipy.signal.resample_poly(c_out.numpy()[0, 0], 1, 2))[None, None])
        s_out = sg(s_in)

    smoke_diff = abs(ast_score - float(expected["ast_probability_like_score"]))
    qc_diff = float(np.max(np.abs(q_out.numpy() - np.array(expected["qc_logits"]))))
    smoke_check = {
        "ast_score_actual": round(ast_score, 8),
        "ast_score_expected": expected["ast_probability_like_score"],
        "ast_abs_diff": smoke_diff,
        "qc_max_logit_diff": qc_diff,
        "clean_shape": list(c_out.shape),
        "seg_shape": list(s_out.shape),
        "smoke_pass": bool(smoke_diff <= expected["ast_reload_tolerance"] and qc_diff <= 1e-4),
    }
    print("Smoke check:", json.dumps(smoke_check), flush=True)

    # 2. Evaluate physical & reference recordings
    def _find_wav(d: Path) -> Path | None:
        hits = sorted(d.glob("**/raw.wav"))
        return hits[0] if hits else None

    targets: list[tuple[str, Path, float]] = [
        ("Clinical_Ref_40058_AV", REPO_ROOT / "data/raw/week6_real_pcg_20261026/circor/40058_AV.wav", 0.0),
    ]
    for lbl, td, skip in [
        ("Nov25_Cardboard_P01", REPO_ROOT / "experiments/phantom/trial_20261125_095717_275ae8", 1.0),
        ("Dec02_Silicone_PCG_V2", REPO_ROOT / "experiments/phantom/trial_20261202_101416_1bcb7c", 1.0),
        ("Dec09_Silicone_P01", REPO_ROOT / "experiments/sessions/dec09_physical_campaign/p01_real/trial_20261209_095843_7ccc5f", 1.0),
    ]:
        w = _find_wav(td)
        if w:
            targets.append((lbl, w, skip))
    for td in sorted((REPO_ROOT / "experiments/w11_lab/dec02_final_campaign/stage_d_10repeat").glob("trial_*"))[:1]:
        w = _find_wav(td)
        if w:
            targets.append(("Dec02_StageD_Repeat1", w, 1.0))
    for lbl, p, skip in [
        ("Dec09_Q01_OFF_1", REPO_ROOT / "experiments/sessions/dec09_physical_campaign/q01_off_1/endurance_raw.wav", 1.0),
        ("Dec09_Q01_ON_1", REPO_ROOT / "experiments/sessions/dec09_physical_campaign/q01_on_1/endurance_raw.wav", 1.0),
        ("Dec09_ContactLoss_1_5s", REPO_ROOT / "experiments/sessions/dec09_physical_campaign/contact_loss_real/session_20261209_100222_fe57d51f/raw.wav", 1.0),
        ("Dec09_ContactLoss_5_9s", REPO_ROOT / "experiments/sessions/dec09_physical_campaign/contact_loss_real/session_20261209_100222_fe57d51f/raw.wav", 5.0),
    ]:
        if p.exists():
            targets.append((lbl, p, skip))

    # Load reference 2kHz steady clip for clean correlation comparison
    ref_2k = _load_wav_2khz(REPO_ROOT / "data/raw/week6_real_pcg_20261026/circor/40058_AV.wav")
    ref_clip = _normalize(ref_2k[2000:10000]) if len(ref_2k) >= 10000 else _normalize(np.pad(ref_2k, (0, max(0, 8000 - len(ref_2k))))[:8000])

    rows = []
    for lbl, wav_p, skip_s in targets:
        x2k = _load_wav_2khz(wav_p)
        start = int(skip_s * 2000)
        seg = x2k[start:] if len(x2k) > start + 8000 else x2k
        if len(seg) < 8000:
            seg = np.pad(seg, (0, 8000 - len(seg)))
        clip_4s = _normalize(seg[:8000])

        # Build 4 x 4s bag for AST (sliding/tiled over available steady audio)
        bag = []
        for idx in range(4):
            off = (idx * 4000) % max(len(seg) - 8000 + 1, 1)
            c4 = seg[off : off + 8000]
            if len(c4) < 8000:
                c4 = np.pad(c4, (0, 8000 - len(c4)))
            bag.append(_normalize(c4))
        ast_in_rec = ast_ex(
            [_normalize(scipy.signal.resample_poly(_dsp_spectral_sub(b, dsp_cfg), 8, 1)) for b in bag],
            sampling_rate=16000,
            return_tensors="pt",
        )["input_values"][None]

        with torch.inference_mode():
            t_in = torch.from_numpy(clip_4s[None, None].astype(np.float32))
            qc_logits = qc(t_in)[0]
            qc_probs = torch.softmax(qc_logits, dim=0).numpy()
            qc_top_idx = int(np.argmax(qc_probs))
            cleaned_4s = cl(t_in).numpy()[0, 0]

            # HeartSeg raw vs HeartClean (1 kHz, 4000 samples)
            s_raw_in = torch.from_numpy(_normalize(scipy.signal.resample_poly(clip_4s, 1, 2))[None, None])
            s_cl_in = torch.from_numpy(_normalize(scipy.signal.resample_poly(cleaned_4s, 1, 2))[None, None])
            seg_raw_pred = torch.argmax(sg(s_raw_in)[0], dim=0).numpy()
            seg_cl_pred = torch.argmax(sg(s_cl_in)[0], dim=0).numpy()

            ast_p = float(torch.sigmoid(ast_model.forward_bag(ast_in_rec)).item())

        # Compare HeartClean vs raw envelope correlation with reference
        def _max_abs_ncc(a: np.ndarray, b: np.ndarray) -> float:
            corr = scipy.signal.correlate(a, b, mode="full") / max(len(b), 1)
            return float(np.max(np.abs(corr)))

        raw_ncc = _max_abs_ncc(clip_4s, ref_clip)
        cl_ncc = _max_abs_ncc(_normalize(cleaned_4s), ref_clip)

        row = {
            "recording": lbl,
            "qc_top_class": QC_CLASSES[qc_top_idx],
            "qc_top_prob": round(float(qc_probs[qc_top_idx]), 4),
            "qc_unmodified_prob": round(float(qc_probs[0]), 4),
            "qc_hum_prob": round(float(qc_probs[3]), 4),
            "qc_contact_loss_prob": round(float(qc_probs[6]), 4),
            "raw_4s_max_abs_ncc_vs_ref": round(raw_ncc, 4),
            "heartclean_4s_max_abs_ncc_vs_ref": round(cl_ncc, 4),
            "seg_raw_s1_pct": round(float(np.mean(seg_raw_pred == 0) * 100.0), 1),
            "seg_raw_s2_pct": round(float(np.mean(seg_raw_pred == 2) * 100.0), 1),
            "seg_clean_s1_pct": round(float(np.mean(seg_cl_pred == 0) * 100.0), 1),
            "seg_clean_s2_pct": round(float(np.mean(seg_cl_pred == 2) * 100.0), 1),
            "ast_seed51_score": round(ast_p, 4),
        }
        rows.append(row)
        print(json.dumps(row), flush=True)

    out = {"smoke_check": smoke_check, "contract": contract, "evaluations": rows}
    (REPORT_DIR / "dec09_ai_bundle_evaluation.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    if rows:
        with (REPORT_DIR / "dec09_ai_bundle_evaluation.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print("AI bundle evaluation saved.")


if __name__ == "__main__":
    main()
