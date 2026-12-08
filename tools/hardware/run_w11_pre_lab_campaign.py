"""Rehberli Week 11 laboratuvar kampanyası. Varsayılan mod çevrimdışı önizleme."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import os
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "software")]

from pcg_app.wednesday_orchestrator import record_g2_session, run_hello_handshake
from pcg_core.metrology.w11_suite import analyze_test02_quiet_floor, load_wav_float, sha256_file
from pcg_core.scientific.signal_quality import assess_signal_quality
from tools.hardware.run_endurance_session import run_endurance_session
from tools.hardware.run_phantom_pcg_experiment import PlaybackController, run_quiet_baseline_session
from tools.hardware.run_dec02_final_campaign import _analyze_bounded_sweep, _generate_bounded_chirp
from tools.hardware.run_usb_backpressure_test import run_backpressure_suite


STEPS = {
    "preflight": "Kaan ve Ozan, gerçek fixtürü, cihazı, USB veri kablosunu ve INMP441 3,3 V bağlantısını doğrulayın.",
    "g2_reference": "Düzeneği sabit ve sessiz tutun. Ege, G2 ile 10 saniye referans kaydı alır.",
    "usb": "Ozan, G2 geri dönüş imajını hazır tut. Ege, CDC portunu doğrula ve G2 USB stresini çalıştır.",
    "g3": "Ozan, onaylı G3 imajını elle yükle. Kurtarma ve G2 geri dönüş kontrolünü elle yap. Kurtarma sonrası G3 CDC portunu doğrula.",
    "endurance": "Ege, tek 30 dakikalık oturumu başlat. Ozan, UART kuyruk ve bellek kaydını sakla.",
    "latency": "Kaan ve Ozan, aynı saat tabanında DAC/AUX darbesi ve I2S verisini kaydet. "
               "PAM8403 BTL çıkışına topraklı prob BAĞLAMA. Hesaplanan süre AUX-I2S içindir.",
    "q01": "Kaan, sessiz OFF ve ON koşullarını ayrı ayrı doğrular. Her koşulda üç kesintisiz 30 s kayıt alınır.",
    "sweep": "Kaan, sabit kuplajı ve güvenli oynatma düzeyini doğrular. Ege, 20–500 Hz göreli tarama uygular.",
    "p01": "Kaan, fantom kuplajını ve güvenli oynatma seviyesini doğrula. "
           "Ege, eşleşen sessiz taban kaydını al ve P01'i çalıştır.",
    "contact": "Kaan, 3–5 s arası hafif temas kaybı uygula ve teması geri getir. Ege, işaretli aralığı kaydet.",
    "mains": "Kaan, gerekiyorsa aynı koşullarda iki sessiz 50 Hz karşılaştırma kaydını yönet. "
             "Kablolama ve amplifikatör işlemleri yalnızca operatör tarafından yapılır.",
}


def run(output: Path, port: str | None, live: bool, resume: bool = False) -> int:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with (output / ".campaign.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _run_locked(output, port, live, resume)


def _run_locked(folder: Path, port: str | None, live: bool, resume: bool) -> int:
    state_path = folder / "campaign.json"
    initial = {key: {"status": "NOT_EXECUTED", "instruction": msg} for key, msg in STEPS.items()}
    if resume:
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if not live or state.get("mode") != "PHYSICAL_OPERATOR_GUIDED":
            raise ValueError("Yalnız fiziksel kampanya, fiziksel komutla devam ettirilebilir.")
        for key, step in initial.items():
            state["steps"].setdefault(key, step)
    else:
        state = {"mode": "PHYSICAL_OPERATOR_GUIDED" if live else "OFFLINE_PREVIEW", "steps": initial}
        with state_path.open("x", encoding="utf-8") as file:
            json.dump(state, file, ensure_ascii=False, indent=2)

    attempts = Path("attempts") / uuid4().hex
    output = folder / attempts

    def persist() -> None:
        temp = state_path.with_suffix(".tmp")
        temp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(state_path)

    def save(key: str, status: str, **evidence) -> None:
        previous = state["steps"][key]
        current = {"status": status, "instruction": STEPS[key], "attempt_dir": attempts.as_posix(),
                   "timestamp_utc": datetime.now(timezone.utc).isoformat(), **evidence}
        if previous["status"] != "NOT_EXECUTED":
            history = previous.get("history", []) + [{k: v for k, v in previous.items() if k != "history"}]
            current["history"] = history
        state["steps"][key] = current
        persist()

    def eligible(key: str) -> bool:
        return state["steps"][key]["status"] in {
            "NOT_EXECUTED", "RUNNING", "ERROR", "INTERRUPTED", "INTERRUPTED_PARTIAL_PRESERVED",
        }

    def ask(key: str, prompt: str = "Hazırsanız EVET yazın. ") -> bool:
        print(STEPS[key], flush=True)
        return input(prompt).strip().upper() == "EVET"

    for message in STEPS.values():
        print(message)
    if not live:
        return 0

    active = "preflight" if eligible("preflight") else "resume_check"
    try:
        if not ask("preflight", "Fiziksel kurulum tekrar doğrulandıysa EVET yazın. "):
            return 1
        verified = run_hello_handshake(port)
        g3_done = state["steps"]["g3"]["status"] == "HELLO_VERIFIED_OPERATOR_ATTESTED_RECOVERY"
        if active == "preflight":
            fixture = input("Fixtür ve bağlantı kimliği > ").strip()
            operator = input("Operatör(ler) > ").strip()
            if not fixture or not operator:
                raise ValueError("Fixtür, bağlantı ve operatör bilgisi gerekli.")
            if not verified["firmware_version"].startswith("1.1."):
                raise RuntimeError(f"G2 HELLO 1.1.x bekleniyor. Bildirilen sürüm {verified['firmware_version']}.")
            save(active, "OPERATOR_SETUP_ATTESTED_HELLO_VERIFIED", fixture=fixture, operator=operator,
                 identity=verified)
        preflight = state["steps"]["preflight"]
        g2, operator = preflight["identity"], preflight["operator"]
        if verified["device_uid_low"] != g2["device_uid_low"]:
            raise RuntimeError("Önceki deney kaydındaki cihaz UID eşleşmiyor.")
        usb_ready = state["steps"]["usb"].get("clean_recovery", False)
        if g3_done and not verified["firmware_version"].startswith("1.2."):
            raise RuntimeError("Devam etmek için doğrulanmış G3 sürümü gerekli.")
        if (eligible("g2_reference") or not usb_ready) and not verified["firmware_version"].startswith("1.1."):
            raise RuntimeError("G2 referansı ve temiz USB toparlanması G2 sürümüyle tamamlanmalı.")
        output.mkdir(parents=True, exist_ok=False)

        active = "g2_reference"
        if eligible(active):
            if not ask(active):
                return 1
            save(active, "RUNNING")
            g2_reference = run_quiet_baseline_session(port, output / "g2_reference", operator=operator)
            save(active, "REFERENCE_RECORDED", evidence=g2_reference)

        active = "usb"
        if not usb_ready:
            if not ask(active):
                return 1
            save(active, "RUNNING")
            usb = run_backpressure_suite(port, output_json=output / "g2_usb.json")
            usb_ready = bool(usb["recovery"] and usb["recovery"]["status"] == "PASS")
            save(active, usb["status"], identity=g2, report="g2_usb.json", clean_recovery=usb_ready)
            if not usb_ready:
                return 1

        active = "g3"
        if not g3_done:
            if not ask(active, "Yetkili manuel işlem ve geri dönüş kontrolü bittiyse EVET yazın. "):
                return 1
            port = input(f"G3 CDC portu [{port}] > ").strip() or port
            g3 = run_hello_handshake(port)
            if not g3["firmware_version"].startswith("1.2.") or g3["device_uid_low"] != g2["device_uid_low"]:
                raise RuntimeError("Beklenen G3 sürümü ve aynı cihaz UID doğrulanamadı.")
            save(active, "HELLO_VERIFIED_OPERATOR_ATTESTED_RECOVERY", identity=g3)

        active = "endurance"
        if eligible(active):
            if not ask(active):
                return 1
            save(active, "RUNNING")
            endurance = run_endurance_session(output / "g3_endurance", port=port, operator=operator)
            save(active, endurance["status"], report="g3_endurance/endurance_manifest.json")

        active = "latency"
        if eligible(active) and ask(active, "Ortak zaman tabanı verisi hazırsa EVET yazın. "):
            save(active, "RUNNING")
            source = Path(input("AUX-I2S CSV yolu (delay_ms sütunu) > ").strip()).resolve(strict=True)
            data = np.genfromtxt(source, delimiter=",", names=True)
            values = np.atleast_1d(data["delay_ms"])
            uncertainty = float(input("Zaman tabanı ve işaretleme belirsizliği (ms) > "))
            if len(values) < 3 or not np.isfinite(values).all() or np.any(values < 0):
                raise ValueError("En az üç geçerli AUX-I2S ölçümü girin.")
            if not np.isfinite(uncertainty) or uncertainty <= 0:
                raise ValueError("Pozitif ölçüm belirsizliği girin.")
            save(active, "OPERATOR_SCOPE_DATA_IMPORTED", source=str(source), sha256=sha256_file(source),
                 endpoint="AUX-to-I2S", count=len(values), median_ms=float(np.median(values)),
                 p95_ms=float(np.percentile(values, 95)), max_ms=float(np.max(values)),
                 uncertainty_ms=uncertainty)

        active = "q01"
        if eligible(active) and ask(active):
            save(active, "RUNNING")
            conditions = {}
            for condition in ("OFF", "ON"):
                note = input(f"Kaan, sessiz {condition} koşulunu doğrulayıp ölçüm notunu yazın > ").strip()
                if not note:
                    raise ValueError("Sessiz ölçüm koşulu kaydedilmeli.")
                captures = [
                    run_quiet_baseline_session(port, output / "q01" / condition / str(i + 1),
                                               operator=operator, notes=note, target_duration_s=30.0)
                    for i in range(3)
                ]
                conditions[condition] = analyze_test02_quiet_floor(
                    [Path(capture["raw_wav_path"]) for capture in captures], condition,
                )
            save(active, "PASS" if all(value["verdict"] == "PASS" for value in conditions.values())
                 else "CRITERIA_NOT_MET", conditions=conditions)

        active = "sweep"
        if eligible(active) and ask(active):
            save(active, "RUNNING")
            stimulus = output / "sweep" / "stimulus.wav"
            stimulus_info = _generate_bounded_chirp(stimulus)
            runs = []
            for i in range(3):
                player = PlaybackController(stimulus)
                try:
                    capture = record_g2_session(root=ROOT, port=port, role=f"relative_sweep_{i+1}",
                                                target_samples=480000, capture_timeout_s=25.0,
                                                sessions_dir=output / "sweep" / str(i+1),
                                                on_capture_started=player.start)
                finally:
                    player.stop()
                if player.playback_error:
                    raise RuntimeError(player.playback_error)
                wav = Path(capture["raw_wav_path"])
                runs.append({"wav": str(wav), "sha256": sha256_file(wav),
                             "metrics": _analyze_bounded_sweep(wav, stimulus)})
            save(active, "RELATIVE_RESPONSE_RECORDED", stimulus=stimulus_info, runs=runs)

        active = "p01"
        if eligible(active) and ask(active):
            save(active, "RUNNING")
            quiet = run_quiet_baseline_session(port, output / "p01_quiet")
            result = subprocess.run(
                [sys.executable, str(ROOT / "tools/hardware/run_phantom_pcg_experiment.py"),
                 "--port", port, "--output-dir", str(output / "p01"),
                 "--quiet-session", quiet["session_json_path"], "--play-audio", "--verify-audio-routing"],
                cwd=ROOT, check=False,
            )
            save(active, {0: "PASS", 1: "CRITERIA_NOT_MET"}.get(result.returncode, "ERROR"),
                 quiet=quiet, artifact_dir="p01")

        active = "contact"
        if eligible(active) and ask(active):
            save(active, "RUNNING")
            result = subprocess.run(
                [sys.executable, str(ROOT / "tools/hardware/run_contact_loss_guided.py"),
                 "--port", port, "--out-dir", str(output / "contact")], cwd=ROOT, check=False,
            )
            contact_path = output / "contact/contact_loss_report.json"
            if result.returncode == 0:
                contact = json.loads(contact_path.read_text(encoding="utf-8"))
                loss = contact["evaluation"]
                integrity = contact["crc_failures"] == contact["in_stream_dropped_samples"] == 0
                candidate_detected = loss["offline_calibrated_intersects_cue"]
                independently_observed = loss["contact_drop_observed"]
                status = "CUE_ALIGNED_DROP_OBSERVED" if integrity and independently_observed and candidate_detected else "CAPTURE_REVIEW_REQUIRED"
            else:
                status = "ERROR"
            save(active, status, report="contact/contact_loss_report.json")

        active = "mains"
        if eligible(active) and ask(active):
            save(active, "RUNNING")
            runs = {}
            for role in ("baseline", "comparison"):
                input(f"Kaan, {role} koşulu sessiz ve güvenliyse Enter tuşuna basın. ")
                note = input("Ölçüm koşulu > ").strip()
                if not note:
                    raise ValueError("Ölçüm koşulunu kaydedin.")
                evidence = run_quiet_baseline_session(port, output / "mains" / role, notes=note)
                rate, samples = load_wav_float(Path(evidence["raw_wav_path"]))
                q = assess_signal_quality(samples, rate)
                runs[role] = {"session": evidence, "spectral": q.spectral_contamination}
            save(active, "COMPARISON_RECORDED", captures=runs)
    except (KeyboardInterrupt, EOFError):
        if active != "resume_check":
            save(active, "INTERRUPTED")
        return 1
    except Exception as exc:
        if active == "resume_check":
            state["last_resume_error"] = str(exc)
            persist()
        else:
            save(active, "ERROR", error=str(exc))
        print(str(exc), file=sys.stderr)
        return 1

    required = ("preflight", "g2_reference", "usb", "g3", "endurance", "latency", "q01", "sweep", "p01", "contact")
    pending = {"NOT_EXECUTED", "RUNNING", "ERROR", "FAIL", "FAILED", "CRITERIA_NOT_MET", "INTERRUPTED",
               "INTERRUPTED_PARTIAL_PRESERVED", "CAPTURE_REVIEW_REQUIRED"}
    return int(any(state["steps"][step]["status"] in pending for step in required))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.resume and not args.live:
        parser.error("--resume için --live gerekli.")
    if args.live and (not args.port or args.port.upper() in {"SIMULATED", "SIMULATED_ESP32_S3", "LOOPBACK"}):
        parser.error("--live için fiziksel CDC portu gerekli.")
    return run(**vars(args))


if __name__ == "__main__":
    raise SystemExit(main())
