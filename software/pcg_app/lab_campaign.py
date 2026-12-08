
"""Reproducible virtual laboratory rehearsal and local campaign evidence."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
from html import escape
import io
import json
from pathlib import Path
import platform
from uuid import uuid4
import zipfile

from pcg_core.experiment import get_git_commit_sha
from .virtual_bench import VirtualBenchRunner


# Each offline test exercises the same measured property where there is a known-answer fixture.
STEPS = {
    "usb": ("USB stress", "USB stres testi", "injected_gaps_duplicates"),
    "g3": ("Firmware and recovery", "Firmware ve toparlanma", "lifecycle_interruption_reconnect"),
    "endurance": ("Continuous acquisition", "Sürekli kayıt", "ascending_sample_counter"),
    "latency": ("Shared-clock latency", "Ortak saatli gecikme", "timestamp_regression"),
    "p01": ("Phantom reference", "Fantom referansı", "sine_100hz_48k"),
    "contact": ("Contact-loss evidence", "Temas kaybı kanıtı", "clipped_and_impulse"),
    "mains": ("Quiet baseline", "Sessiz taban", "boundary_conditions"),
}


def campaign_steps() -> list[dict]:
    return [{"id": name, "label": labels[0], "label_tr": labels[1], "scenario": labels[2],
             "physical_status": "NOT_EXECUTED"} for name, labels in STEPS.items()]


def run_attempt(root: Path, step: str) -> dict:
    if step not in STEPS:
        raise ValueError(f"Unknown laboratory step: {step}")
    attempt = uuid4().hex
    directory = root / attempt
    directory.mkdir(parents=True, exist_ok=False)
    started = datetime.now(timezone.utc).isoformat()
    scenario = STEPS[step][2]
    result = VirtualBenchRunner(output_dir=directory / "bench").run_scenario(scenario).to_dict()
    result.pop("artifacts", None)  # Keep the exported public index independent of host paths.
    report = {
        "attempt_id": attempt, "step_id": step, "status": "VIRTUAL_PASS" if result["passed"] else "VIRTUAL_FAIL",
        "physical_status": "NOT_EXECUTED", "simulated": True, "source_type": "SOFTWARE_KNOWN_ANSWER",
        "dataset_id": scenario, "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(),
        "device_uid": None, "git_sha": get_git_commit_sha(),
        "environment": {"os": platform.platform(), "python": platform.python_version()}, "result": result,
    }
    tmp = directory / "attempt.tmp"
    tmp.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(directory / "attempt.json")
    return report


def list_attempts(root: Path) -> list[dict]:
    reports = []
    for path in root.glob("*/attempt.json"):
        if path.is_symlink() or path.parent.is_symlink() or path.stat().st_size > 256 * 1024:
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            if report["attempt_id"] == path.parent.name and report["step_id"] in STEPS and report["simulated"] is True:
                reports.append(report)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(reports, key=lambda report: report["started_utc"])


def export_campaign(root: Path) -> bytes:
    attempts = list_attempts(root)
    csv_text = io.StringIO(newline="")
    fields = ("step_id", "attempt_id", "status", "physical_status", "started_utc", "dataset_id")
    writer = csv.DictWriter(csv_text, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(attempts)
    report = ["# AuscultaForge laboratory rehearsal", "", "Physical status for each step is NOT_EXECUTED.", ""]
    report.extend(f"- {row['step_id']} · {row['status']} · {row['attempt_id']}" for row in attempts)
    markdown = "\n".join(report) + "\n"
    manifest = {"schema": 1, "source_type": "SOFTWARE_KNOWN_ANSWER",
                "steps": campaign_steps(), "attempts": attempts}
    files = {
        "campaign_manifest.json": json.dumps(manifest, indent=2, allow_nan=False).encode(),
        "run_index.csv": csv_text.getvalue().encode(),
        "report.md": markdown.encode(),
        "report.html": ("<!doctype html><meta charset=utf-8><title>AuscultaForge rehearsal</title><pre>"
                        + escape(markdown) + "</pre>").encode(),
    }
    files["SHA256SUMS.txt"] = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                                    for name, data in files.items()).encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return output.getvalue()
