"""Tests for WP8 thesis results builder."""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path
import sys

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
    by_exp = {r["experiment"]: r for r in rows}
    assert by_exp["Endurance_30min_SingleSession"]["status"] == "NOT_MEASURED"
    assert by_exp["E2E_Latency"]["measured"] == "NOT_MEASURED"

    # Both PNG and SVG exported
    assert any(p.endswith(".png") and Path(p).stat().st_size > 1000 for p in res["figures"])
    assert any(p.endswith(".svg") and "SIMULATED" in Path(p).read_text(encoding="utf-8") for p in res["figures"])
