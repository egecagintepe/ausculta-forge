
import hashlib
import io
import json
import zipfile

from fastapi.testclient import TestClient

from pcg_app.app import create_app


def test_campaign_attempts_survive_reload_and_export_with_hashes(tmp_path):
    kwargs = {"sessions_dir": tmp_path / "sessions", "assets_dir": tmp_path / "assets",
              "analysis_dir": tmp_path / "analysis"}
    with TestClient(create_app(**kwargs)) as client:
        assert client.get("/api/lab/campaign").json()["attempts"] == []
        assert client.post("/api/lab/campaign/unknown/rehearse").status_code == 404
        first = client.post("/api/lab/campaign/endurance/rehearse").json()
        second = client.post("/api/lab/campaign/endurance/rehearse").json()
        assert first["status"] == second["status"] == "VIRTUAL_PASS"
        assert first["attempt_id"] != second["attempt_id"]
        assert first["physical_status"] == "NOT_EXECUTED"

    with TestClient(create_app(**kwargs)) as client:
        state = client.get("/api/lab/campaign").json()
        assert [row["attempt_id"] for row in state["attempts"]] == [first["attempt_id"], second["attempt_id"]]
        response = client.get("/api/lab/campaign/export")
        assert response.headers["Content-Type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            for line in archive.read("SHA256SUMS.txt").decode().splitlines():
                expected, name = line.split()
                assert hashlib.sha256(archive.read(name)).hexdigest() == expected
            manifest = json.loads(archive.read("campaign_manifest.json"))
            assert all(row["simulated"] for row in manifest["attempts"])
