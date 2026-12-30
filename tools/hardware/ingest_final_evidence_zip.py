#!/usr/bin/env python3
"""AuscultaForge — Automated Final Lab Evidence ZIP Ingestion & Verification Pipeline.

Safely extracts a lab evidence ZIP (or scans an existing directory), computes a full
SHA-256 manifest, rejects synthetic fixtures and flags privacy-sensitive speech files,
runs the canonical repository validators for Deney 06, 07-08, 11, 12, and 13, and writes
``INGESTION_VERIFICATION_REPORT.json`` + ``INGESTION_VERIFICATION_REPORT.md``.

Honesty guarantees:
- Any JSON metadata with ``"synthetic": true`` or ``"not_real_lab_data": true`` (or any
  path segment named ``synthetic``) is strictly flagged ``REJECTED_SYNTHETIC`` and is
  never counted as real physical evidence.
- Any file flagged with ``"contains_potential_room_speech": true`` or
  ``"privacy_flagged": true`` is flagged ``PRIVACY_EXCLUDED_FROM_GITHUB``.
- Short endurance manifests (< 86,400,000 samples / 337,500 frames) always fail
  validation even if the raw JSON says ``"status": "PASSED"``.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat
import sys
from typing import Any, Optional
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT / "software"), str(REPO_ROOT / "tools" / "hardware")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analyze_mains_layouts import LAYOUT_NAMES, analyze_mains_layouts_dir
from build_thesis_results import build_thesis_results
from measure_e2e_latency import import_manual_marker_csv, update_latency_report_with_markers
from validate_endurance_manifest import validate_endurance_manifest

DEFAULT_OUT_DIR = Path("experiments/final_ingestion_2026-12-30")
GENERATED_NAMES = {
    "sha256_manifest.json",
    "INGESTION_VERIFICATION_REPORT.json",
    "INGESTION_VERIFICATION_REPORT.md",
    "mains_analysis.json",
}
REQUIRED_CONFUSION_KEYS = {"TP", "FN", "FP", "TN"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _validate_zip_member_name(name: str) -> PurePosixPath:
    """Reject zip-slip traversal, absolute paths, Windows drive prefixes, and null bytes."""
    if "\x00" in name:
        raise ValueError(f"Unsafe ZIP entry containing NUL byte: {name!r}")
    normalized = name.replace("\\", "/")
    win_p = PureWindowsPath(name)
    posix_p = PurePosixPath(normalized)
    if win_p.is_absolute() or win_p.drive or posix_p.is_absolute() or normalized.startswith("/"):
        raise ValueError(f"Unsafe absolute path in ZIP: {name!r}")
    if ".." in posix_p.parts or ".." in win_p.parts:
        raise ValueError(f"Unsafe path traversal in ZIP: {name!r}")
    return posix_p


def safe_extract_zip(zip_path: Path, dest_dir: Path, *, fresh: bool = False) -> list[Path]:
    """Safely extract ``zip_path`` into ``dest_dir``, refusing zip-slip and non-empty overwrite."""
    zip_path = Path(zip_path).resolve()
    dest_dir = Path(dest_dir).resolve()

    if not zip_path.is_file():
        raise FileNotFoundError(f"ZIP file not found: {zip_path}")

    if dest_dir.exists() and any(dest_dir.iterdir()):
        if not fresh:
            raise FileExistsError(
                f"Destination directory is not empty: {dest_dir}. Pass --fresh to overwrite."
            )
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        # Validate every member before writing anything to disk.
        members: list[tuple[zipfile.ZipInfo, Path]] = []
        for info in zf.infolist():
            mode = (info.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                raise ValueError(f"Unsafe symlink entry in ZIP: {info.filename!r}")
            rel = _validate_zip_member_name(info.filename)
            if not rel.parts or rel.parts == (".",):
                continue
            target = (dest_dir / Path(*rel.parts)).resolve()
            try:
                target.relative_to(dest_dir)
            except ValueError as exc:
                raise ValueError(f"ZIP entry escapes destination directory: {info.filename!r}") from exc
            members.append((info, target))

        for info, target in members:
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted.append(target)

    return extracted


def _try_load_json(path: Path) -> Optional[Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _is_truthy_flag(val: Any) -> bool:
    return val is True or (isinstance(val, str) and val.strip().lower() in {"true", "1", "yes"})


def _json_has_synthetic_flag(obj: Any) -> bool:
    if isinstance(obj, dict):
        if _is_truthy_flag(obj.get("synthetic")) or _is_truthy_flag(obj.get("not_real_lab_data")):
            return True
    return False


def _extract_privacy_targets(json_path: Path, obj: Any, root_dir: Path) -> tuple[bool, set[str]]:
    """Return ``(self_flagged, flagged_relative_or_abs_paths)`` from a JSON object."""
    flagged_self = False
    targets: set[str] = set()

    def _add_ref(ref: Any) -> None:
        if isinstance(ref, str) and ref.strip():
            norm = ref.replace("\\", "/").lstrip("./")
            targets.add(norm.lower())
            # Also track relative to the JSON's parent directory.
            cand = (json_path.parent / ref).resolve()
            try:
                targets.add(cand.relative_to(root_dir.resolve()).as_posix().lower())
            except ValueError:
                pass
            targets.add(Path(norm).name.lower())

    if isinstance(obj, dict):
        if _is_truthy_flag(obj.get("contains_potential_room_speech")) or _is_truthy_flag(obj.get("privacy_flagged")):
            flagged_self = True
            for key in ("file", "path", "raw_wav", "wav_path", "source_file"):
                _add_ref(obj.get(key))
            for key in ("files", "flagged_files", "wavs"):
                items = obj.get(key)
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, str):
                            _add_ref(item)
                        elif isinstance(item, dict):
                            _add_ref(item.get("path") or item.get("file"))
        elif json_path.name.lower() == "privacy_flagged.json":
            flagged_self = True
            for val in obj.values():
                if isinstance(val, list):
                    for item in val:
                        if isinstance(item, str):
                            _add_ref(item)
                        elif isinstance(item, dict):
                            _add_ref(item.get("path") or item.get("file"))
    elif isinstance(obj, list) and json_path.name.lower() == "privacy_flagged.json":
        flagged_self = True
        for item in obj:
            if isinstance(item, str):
                _add_ref(item)
            elif isinstance(item, dict):
                _add_ref(item.get("path") or item.get("file"))

    return flagged_self, targets


def _scan_files_and_flags(root_dir: Path) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Walk ``root_dir``, compute SHA-256 for every file, and classify synthetic/privacy flags."""
    root_dir = root_dir.resolve()
    all_paths = sorted(p for p in root_dir.rglob("*") if p.is_file() and p.name not in GENERATED_NAMES)

    synthetic_dirs: set[Path] = set()
    explicit_synthetic_files: set[Path] = set()
    explicit_privacy_files: set[Path] = set()
    privacy_dir_wavs: set[Path] = set()
    privacy_ref_strings: set[str] = set()

    for p in all_paths:
        rel_parts_lower = [part.lower() for part in p.relative_to(root_dir).parts]
        if "synthetic" in rel_parts_lower:
            explicit_synthetic_files.add(p)
        if "privacy_flagged" in rel_parts_lower:
            explicit_privacy_files.add(p)

        if p.suffix.lower() == ".json":
            data = _try_load_json(p)
            if data is not None:
                if _json_has_synthetic_flag(data):
                    explicit_synthetic_files.add(p)
                    synthetic_dirs.add(p.parent)
                self_priv, refs = _extract_privacy_targets(p, data, root_dir)
                if self_priv:
                    explicit_privacy_files.add(p)
                    privacy_ref_strings.update(refs)
                    if not refs:
                        for sib in p.parent.glob("*.wav"):
                            privacy_dir_wavs.add(sib.resolve())

    manifest_entries: list[dict[str, Any]] = []
    by_rel: dict[str, dict[str, Any]] = {}

    for p in all_paths:
        rel_posix = p.relative_to(root_dir).as_posix()
        rel_lower = rel_posix.lower()
        name_lower = p.name.lower()

        is_synthetic = (
            p in explicit_synthetic_files
            or any(sdir == p.parent or sdir in p.parents for sdir in synthetic_dirs)
        )
        is_privacy = (
            p in explicit_privacy_files
            or p.resolve() in privacy_dir_wavs
            or rel_lower in privacy_ref_strings
            or name_lower in privacy_ref_strings
        )

        flags: list[str] = []
        if is_synthetic:
            flags.append("REJECTED_SYNTHETIC")
        if is_privacy:
            flags.append("PRIVACY_EXCLUDED_FROM_GITHUB")

        entry = {
            "path": rel_posix,
            "size_bytes": p.stat().st_size,
            "sha256": _sha256_file(p),
            "flags": flags,
            "is_synthetic": is_synthetic,
            "is_privacy_flagged": is_privacy,
        }
        manifest_entries.append(entry)
        by_rel[rel_posix] = entry

    return manifest_entries, by_rel


def _is_file_synthetic(root_dir: Path, path: Path, by_rel: dict[str, dict[str, Any]]) -> bool:
    rel = path.resolve().relative_to(root_dir.resolve()).as_posix()
    entry = by_rel.get(rel)
    if entry is not None:
        return bool(entry["is_synthetic"])
    return "synthetic" in [part.lower() for part in path.resolve().relative_to(root_dir.resolve()).parts]


def _validate_exp06(root_dir: Path, by_rel: dict[str, dict[str, Any]]) -> dict[str, Any]:
    real_pos_a: list[Path] = []
    real_pos_b: list[Path] = []
    syn_found = False

    for p in sorted(root_dir.rglob("*")):
        if not p.is_file():
            continue
        rel_parts = [part.lower() for part in p.relative_to(root_dir).parts]
        is_a = "pos_a" in rel_parts
        is_b = "pos_b" in rel_parts
        if not (is_a or is_b):
            continue
        if p.suffix.lower() not in {".wav", ".json"}:
            continue
        if _is_file_synthetic(root_dir, p, by_rel):
            syn_found = True
            continue
        if is_a:
            real_pos_a.append(p)
        if is_b:
            real_pos_b.append(p)

    if not real_pos_a and not real_pos_b:
        return {
            "experiment": "Deney 06 — Pos A / Pos B PCG Repeats",
            "status": "REJECTED_SYNTHETIC" if syn_found else "MISSING_IN_ZIP",
            "details": "Only synthetic fixture files found." if syn_found else "No pos_a/pos_b files found.",
            "pos_a_files": [],
            "pos_b_files": [],
        }

    wav_a = [p for p in real_pos_a if p.suffix.lower() == ".wav"]
    wav_b = [p for p in real_pos_b if p.suffix.lower() == ".wav"]
    sum_a = [p for p in real_pos_a if p.name == "step_summary.json"]
    sum_b = [p for p in real_pos_b if p.name == "step_summary.json"]

    ok = bool((wav_a or sum_a) and (wav_b or sum_b))
    return {
        "experiment": "Deney 06 — Pos A / Pos B PCG Repeats",
        "status": "VERIFIED_REAL" if ok else "FAILED_VALIDATION",
        "details": (
            f"pos_a={len(wav_a)} wav / {len(sum_a)} summary, pos_b={len(wav_b)} wav / {len(sum_b)} summary."
        ),
        "pos_a_files": [p.relative_to(root_dir).as_posix() for p in real_pos_a],
        "pos_b_files": [p.relative_to(root_dir).as_posix() for p in real_pos_b],
    }


def _validate_exp07_08(root_dir: Path, out_dir: Path, by_rel: dict[str, dict[str, Any]]) -> dict[str, Any]:
    candidate_parents: dict[Path, bool] = {}
    for d in sorted(root_dir.rglob("*")):
        if not d.is_dir():
            continue
        if d.name in LAYOUT_NAMES:
            wavs = sorted(d.glob("*.wav"))
            is_syn = (
                "synthetic" in [part.lower() for part in d.relative_to(root_dir).parts]
                or (bool(wavs) and all(_is_file_synthetic(root_dir, w, by_rel) for w in wavs))
            )
            parent = d.parent
            if parent not in candidate_parents:
                candidate_parents[parent] = is_syn
            else:
                candidate_parents[parent] = candidate_parents[parent] and is_syn

    real_parents = [p for p, is_syn in candidate_parents.items() if not is_syn]
    if not real_parents:
        has_syn = any(candidate_parents.values())
        return {
            "experiment": "Deney 07–08 — 50 Hz Mains Layouts (R0-T0 / R1-T0 / R1-T1)",
            "status": "REJECTED_SYNTHETIC" if has_syn else "MISSING_IN_ZIP",
            "details": (
                "Only synthetic layout fixtures found."
                if has_syn
                else "No R0-T0 / R1-T0 / R1-T1 layout directories found."
            ),
        }

    # Prefer directory containing the most layout subdirectories.
    best_parent = max(
        real_parents,
        key=lambda par: sum(1 for name in LAYOUT_NAMES if (par / name).is_dir()),
    )
    analysis = analyze_mains_layouts_dir(best_parent)
    out_dir.mkdir(parents=True, exist_ok=True)
    analysis_path = out_dir / "mains_analysis.json"
    analysis_path.write_text(json.dumps(analysis, indent=2, ensure_ascii=False), encoding="utf-8")

    statuses = {name: analysis["layouts"][name]["status"] for name in LAYOUT_NAMES}
    all_computed = all(st == "COMPUTED" for st in statuses.values())
    return {
        "experiment": "Deney 07–08 — 50 Hz Mains Layouts (R0-T0 / R1-T0 / R1-T1)",
        "status": "VERIFIED_REAL" if all_computed else "FAILED_VALIDATION",
        "layout_dir": best_parent.relative_to(root_dir).as_posix() or ".",
        "layout_statuses": statuses,
        "effects": analysis["effects"],
        "analysis_file": analysis_path.as_posix(),
        "details": f"Layout statuses: {statuses}",
    }


def _validate_exp11(root_dir: Path, out_dir: Path, by_rel: dict[str, dict[str, Any]]) -> dict[str, Any]:
    marker_csvs: list[Path] = []
    latency_reports: list[Path] = []
    syn_found = False

    for p in sorted(root_dir.rglob("*")):
        if not p.is_file():
            continue
        lower = p.name.lower()
        is_marker = lower.endswith(".csv") and "marker" in lower
        is_report = lower == "e2e_latency_report.json"
        if not (is_marker or is_report):
            continue
        if _is_file_synthetic(root_dir, p, by_rel):
            syn_found = True
            continue
        if is_marker:
            marker_csvs.append(p)
        if is_report:
            latency_reports.append(p)

    if not marker_csvs and not latency_reports:
        return {
            "experiment": "Deney 11 — External Marker E2E Latency",
            "status": "REJECTED_SYNTHETIC" if syn_found else "MISSING_IN_ZIP",
            "details": "Only synthetic latency fixtures found." if syn_found else "No markers.csv or e2e_latency_report.json found.",
        }

    errors: list[str] = []
    marker_count = 0
    updated_report: Optional[str] = None
    marker_map: dict[int, dict[str, float]] = {}

    if marker_csvs:
        try:
            marker_map = import_manual_marker_csv(marker_csvs[0])
            marker_count = len(marker_map)
            if marker_count == 0:
                errors.append(f"{marker_csvs[0].name} contains zero marker rows.")
        except Exception as exc:
            errors.append(f"Failed to parse {marker_csvs[0].name}: {exc}")

    if latency_reports:
        rep_src = latency_reports[0]
        if marker_csvs and not errors:
            # Copy report into out_dir if scanning an external input-dir so source is never mutated.
            target_rep = rep_src if rep_src.resolve().is_relative_to(out_dir.resolve()) else (out_dir / rep_src.name)
            if target_rep != rep_src:
                target_rep.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(rep_src, target_rep)
            try:
                upd = update_latency_report_with_markers(target_rep, marker_csvs[0])
                updated_report = target_rep.as_posix()
                if upd.get("e2e_latency_status") != "MEASURED_WITH_EXTERNAL_MARKER":
                    errors.append(f"Updated report status is {upd.get('e2e_latency_status')!r}.")
            except Exception as exc:
                errors.append(f"Failed to update latency report: {exc}")
        else:
            rep_data = _try_load_json(rep_src)
            if not isinstance(rep_data, dict):
                errors.append(f"Invalid JSON in {rep_src.name}.")
            elif not marker_csvs:
                errors.append("e2e_latency_report.json present without external markers.csv.")

    ok = not errors and marker_count > 0
    return {
        "experiment": "Deney 11 — External Marker E2E Latency",
        "status": "VERIFIED_REAL" if ok else "FAILED_VALIDATION",
        "marker_csv": marker_csvs[0].relative_to(root_dir).as_posix() if marker_csvs else None,
        "marker_count": marker_count,
        "updated_report": updated_report,
        "errors": errors,
        "details": "; ".join(errors) if errors else f"Parsed {marker_count} external marker rows.",
    }


def _validate_exp12(root_dir: Path, by_rel: dict[str, dict[str, Any]]) -> dict[str, Any]:
    real_manifests: list[Path] = []
    syn_found = False

    for p in sorted(root_dir.rglob("*.json")):
        lower = p.name.lower()
        if "endurance" not in lower or "manifest" not in lower:
            continue
        if _is_file_synthetic(root_dir, p, by_rel):
            syn_found = True
            continue
        real_manifests.append(p)

    if not real_manifests:
        return {
            "experiment": "Deney 12 — Single-Session 30-Min Endurance",
            "status": "REJECTED_SYNTHETIC" if syn_found else "MISSING_IN_ZIP",
            "details": "Only synthetic endurance fixtures found." if syn_found else "No endurance_manifest.json found.",
        }

    results: list[dict[str, Any]] = []
    any_valid = False
    all_valid = True
    for mp in real_manifests:
        data = _try_load_json(mp)
        rel = mp.relative_to(root_dir).as_posix()
        if not isinstance(data, dict):
            all_valid = False
            results.append({"file": rel, "valid": False, "errors": ["Invalid JSON object."]})
            continue
        val = validate_endurance_manifest(data)
        results.append({"file": rel, **val})
        if val["valid"]:
            any_valid = True
        else:
            all_valid = False

    status = "VERIFIED_REAL" if (any_valid and all_valid) else "FAILED_VALIDATION"
    details = (
        f"Validated {len(results)} endurance manifest(s); all passed strict 86.4M/337.5k check."
        if status == "VERIFIED_REAL"
        else f"Endurance validation failed: {results[0].get('errors', [])}"
    )
    return {
        "experiment": "Deney 12 — Single-Session 30-Min Endurance",
        "status": status,
        "manifests": results,
        "details": details,
    }


def _has_confusion_entries(section: Any) -> bool:
    if not isinstance(section, dict):
        return False
    if REQUIRED_CONFUSION_KEYS.issubset(section.keys()):
        return True
    for val in section.values():
        if isinstance(val, dict) and REQUIRED_CONFUSION_KEYS.issubset(val.keys()):
            return True
    return False


def _validate_exp13(root_dir: Path, by_rel: dict[str, dict[str, Any]]) -> dict[str, Any]:
    real_files: list[Path] = []
    syn_found = False

    for p in sorted(root_dir.rglob("*.json")):
        lower = p.name.lower()
        if "quality_detection" not in lower:
            continue
        if _is_file_synthetic(root_dir, p, by_rel):
            syn_found = True
            continue
        real_files.append(p)

    if not real_files:
        return {
            "experiment": "Deney 13 — Quality & Artifact Detection Evaluation",
            "status": "REJECTED_SYNTHETIC" if syn_found else "MISSING_IN_ZIP",
            "details": "Only synthetic quality detection fixtures found." if syn_found else "No quality_detection.json found.",
        }

    p = real_files[0]
    rel = p.relative_to(root_dir).as_posix()
    data = _try_load_json(p)
    if not isinstance(data, dict):
        return {
            "experiment": "Deney 13 — Quality & Artifact Detection Evaluation",
            "status": "FAILED_VALIDATION",
            "file": rel,
            "details": "quality_detection JSON is not a valid object.",
        }

    digital_sec = data.get("digital_injected") or data.get("digital_injection") or data.get("digital")
    physical_sec = data.get("physical")
    has_digital = _has_confusion_entries(digital_sec)
    has_physical = _has_confusion_entries(physical_sec)
    has_classes = _has_confusion_entries(data.get("classes") or data.get("per_class"))

    if not (has_digital or has_physical or has_classes):
        return {
            "experiment": "Deney 13 — Quality & Artifact Detection Evaluation",
            "status": "FAILED_VALIDATION",
            "file": rel,
            "details": "Missing TP/FN/FP/TN confusion tables separated into digital/physical sections.",
        }

    return {
        "experiment": "Deney 13 — Quality & Artifact Detection Evaluation",
        "status": "VERIFIED_REAL",
        "file": rel,
        "has_digital_table": has_digital,
        "has_physical_table": has_physical,
        "details": f"Schema valid (digital_table={has_digital}, physical_table={has_physical}).",
    }


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# AuscultaForge — Final Evidence Ingestion & Verification Report",
        "",
        f"- **Generated (UTC):** `{report['generated_at_utc']}`",
        f"- **Source:** `{report['source']}`",
        f"- **Output Directory:** `{report['out_dir']}`",
        f"- **Total Files Scanned:** `{report['file_count']}`",
        f"- **Rejected Synthetic Files:** `{report['synthetic_file_count']}`",
        f"- **Privacy-Excluded Files (GitHub):** `{report['privacy_flagged_count']}`",
        "",
        "## Experiment Verification Summary",
        "",
        "| Experiment | Status | Details |",
        "|---|---|---|",
    ]
    for exp in report["experiments"]:
        lines.append(f"| {exp['experiment']} | **{exp['status']}** | {exp.get('details', '')} |")

    if report.get("thesis_results_built"):
        tr = report["thesis_results"]
        lines.extend([
            "",
            "## Thesis Results Builder",
            "",
            f"- Master CSV: `{tr.get('master_csv')}`",
            f"- Master MD: `{tr.get('master_md')}`",
            f"- Figures generated: `{len(tr.get('figures', []))}`",
        ])

    if report["privacy_flagged_files"]:
        lines.extend([
            "",
            "## Privacy-Excluded Files (DO NOT COMMIT / SHARE)",
            "",
        ])
        for fp in report["privacy_flagged_files"]:
            lines.append(f"- `{fp}`")

    if report["synthetic_files"]:
        lines.extend([
            "",
            "## Rejected Synthetic Fixtures (NOT Real Physical Evidence)",
            "",
        ])
        for fp in report["synthetic_files"]:
            lines.append(f"- `{fp}`")

    lines.append("")
    return "\n".join(lines)


def ingest_evidence(
    *,
    zip_path: Optional[Path] = None,
    input_dir: Optional[Path] = None,
    out_dir: Path = DEFAULT_OUT_DIR,
    report_out: Optional[Path] = None,
    fresh: bool = False,
) -> dict[str, Any]:
    """Run full extraction/scan, SHA-256 manifest, flag checks, and experiment validators."""
    if bool(zip_path) == bool(input_dir):
        raise ValueError("Specify exactly one of zip_path or input_dir.")

    out_dir = Path(out_dir).resolve()
    if zip_path is not None:
        safe_extract_zip(zip_path, out_dir, fresh=fresh)
        scan_root = out_dir
        source_label = str(Path(zip_path).resolve())
    else:
        scan_root = Path(input_dir).resolve()  # type: ignore[arg-type]
        if not scan_root.is_dir():
            raise FileNotFoundError(f"Input directory not found: {scan_root}")
        out_dir.mkdir(parents=True, exist_ok=True)
        source_label = str(scan_root)

    manifest_entries, by_rel = _scan_files_and_flags(scan_root)
    manifest_path = out_dir / "sha256_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "source": source_label,
                "file_count": len(manifest_entries),
                "files": manifest_entries,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    experiments = [
        _validate_exp06(scan_root, by_rel),
        _validate_exp07_08(scan_root, out_dir, by_rel),
        _validate_exp11(scan_root, out_dir, by_rel),
        _validate_exp12(scan_root, by_rel),
        _validate_exp13(scan_root, by_rel),
    ]

    # Run build_thesis_results if a non-synthetic campaign_state.json exists.
    thesis_results_built = False
    thesis_results_summary: dict[str, Any] = {}
    for cs in sorted(scan_root.rglob("campaign_state.json")):
        if not _is_file_synthetic(scan_root, cs, by_rel):
            thesis_results_summary = build_thesis_results(cs.parent, out_dir=out_dir / "thesis_results")
            thesis_results_built = True
            break

    synthetic_files = [e["path"] for e in manifest_entries if e["is_synthetic"]]
    privacy_files = [e["path"] for e in manifest_entries if e["is_privacy_flagged"]]

    report: dict[str, Any] = {
        "schema_version": "1.0.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": source_label,
        "out_dir": str(out_dir),
        "sha256_manifest": str(manifest_path),
        "file_count": len(manifest_entries),
        "synthetic_file_count": len(synthetic_files),
        "synthetic_files": synthetic_files,
        "privacy_flagged_count": len(privacy_files),
        "privacy_flagged_files": privacy_files,
        "experiments": experiments,
        "thesis_results_built": thesis_results_built,
        "thesis_results": thesis_results_summary,
    }

    report_json_path = out_dir / "INGESTION_VERIFICATION_REPORT.json"
    report_md_path = Path(report_out).resolve() if report_out is not None else (out_dir / "INGESTION_VERIFICATION_REPORT.md")
    report_md_path.parent.mkdir(parents=True, exist_ok=True)
    report_json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report_md_path.write_text(_render_markdown(report), encoding="utf-8")
    report["report_json"] = str(report_json_path)
    report["report_md"] = str(report_md_path)
    return report


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Safely ingest and verify a final lab evidence ZIP (Deney 06, 07-08, 11, 12, 13)."
    )
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--zip", dest="zip_path", type=Path, help="Path to evidence ZIP archive.")
    src.add_argument("--input-dir", dest="input_dir", type=Path, help="Path to already-extracted evidence directory.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Extraction/output directory.")
    parser.add_argument("--report-out", type=Path, default=None, help="Markdown report output path.")
    parser.add_argument("--fresh", action="store_true", help="Allow overwriting a non-empty --out-dir.")
    args = parser.parse_args(argv)

    try:
        report = ingest_evidence(
            zip_path=args.zip_path,
            input_dir=args.input_dir,
            out_dir=args.out_dir,
            report_out=args.report_out,
            fresh=args.fresh,
        )
    except (FileExistsError, FileNotFoundError, ValueError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(f"Report written: {report['report_md']}")
    for exp in report["experiments"]:
        print(f"  [{exp['status']}] {exp['experiment']}: {exp.get('details', '')}")

    has_issues = any(
        exp["status"] in {"FAILED_VALIDATION", "REJECTED_SYNTHETIC"}
        for exp in report["experiments"]
    )
    return 1 if has_issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
