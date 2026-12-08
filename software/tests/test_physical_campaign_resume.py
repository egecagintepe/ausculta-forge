
import json
from pathlib import Path

from tools.hardware import run_w11_pre_lab_campaign as campaign


def test_resume_verifies_board_before_retry_and_preserves_partial_attempt(tmp_path, monkeypatch):
    cfg = tmp_path / "campaign.json"
    old = "attempts/old/g3_endurance/endurance_manifest.json"
    partial = tmp_path / old
    partial.parent.mkdir(parents=True)
    partial.write_text('{"status":"INTERRUPTED_PARTIAL_PRESERVED"}', encoding="utf-8")
    initial = {
        "mode": "PHYSICAL_OPERATOR_GUIDED",
        "steps": {
            "preflight": {"status": "OPERATOR_SETUP_ATTESTED_HELLO_VERIFIED", "operator": "Ege",
                          "identity": {"firmware_version": "1.1.0", "device_uid_low": "0x12"}},
            "g2_reference": {"status": "REFERENCE_RECORDED", "raw_wav_sha256": "g2_reference_hash"},
            "usb": {"status": "PASS", "clean_recovery": True},
            "g3": {"status": "HELLO_VERIFIED_OPERATOR_ATTESTED_RECOVERY"},
            "endurance": {"status": "INTERRUPTED_PARTIAL_PRESERVED", "report": old},
        },
    }
    cfg.write_text(json.dumps(initial), encoding="utf-8")
    monkeypatch.setattr("builtins.input", lambda _: "EVET")
    monkeypatch.setattr(campaign, "run_hello_handshake",
                        lambda _: {"firmware_version": "1.2.0", "device_uid_low": "0x99"})

    def unexpected(*args, **kwargs):
        raise AssertionError("The recorder must stay idle with a mismatched device")

    monkeypatch.setattr(campaign, "run_quiet_baseline_session", unexpected)
    monkeypatch.setattr(campaign, "run_endurance_session", unexpected)
    assert campaign.run(tmp_path, "COM99", live=True, resume=True) == 1
    rejected = json.loads(cfg.read_text(encoding="utf-8"))
    assert rejected["steps"]["preflight"] == initial["steps"]["preflight"]
    assert rejected["steps"]["endurance"] == initial["steps"]["endurance"]
    assert "UID" in rejected["last_resume_error"]

    monkeypatch.setattr(campaign, "run_hello_handshake",
                        lambda _: {"firmware_version": "1.2.0", "device_uid_low": "0x12"})
    answers = iter(("EVET", "EVET", "skip", "skip", "skip", "skip", "skip", "skip"))
    monkeypatch.setattr("builtins.input", lambda _: next(answers))

    def retry(output: Path, *, port: str, operator: str):
        assert port == "COM99" and operator == "Ege"
        output.mkdir()
        (output / "endurance_manifest.json").write_text('{"status":"PASSED"}')
        return {"status": "PASSED"}

    monkeypatch.setattr(campaign, "run_endurance_session", retry)
    assert campaign.run(tmp_path, "COM99", live=True, resume=True) == 1
    report = json.loads(cfg.read_text(encoding="utf-8"))
    step = report["steps"]["endurance"]
    assert step["status"] == "PASSED"
    assert (tmp_path / step["attempt_dir"] / step["report"]).is_file()
    assert step["history"][0]["report"] == old
    assert partial.read_text(encoding="utf-8") == '{"status":"INTERRUPTED_PARTIAL_PRESERVED"}'
    assert report["steps"]["g2_reference"] == initial["steps"]["g2_reference"]
