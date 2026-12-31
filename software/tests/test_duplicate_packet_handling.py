"""Regression tests for B-OPEN-01 duplicate packet rejection and 32-bit wraparound."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import wave

import numpy as np

from pcg_app.canonical.codec import (
    MSG_TYPE_AUDIO_DATA,
    DecodedPacket,
    build_profile_b_packet,
)
from pcg_app.canonical.engine import CanonicalSessionEngine
from pcg_app.canonical.session import HostProtocolSession, SessionState

REPO_ROOT = Path(__file__).resolve().parents[2]
_ENDURANCE_PATH = REPO_ROOT / "tools" / "hardware" / "run_endurance_session.py"


def _load_endurance_module():
    spec = importlib.util.spec_from_file_location("run_endurance_session_wp1", _ENDURANCE_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _wire_audio(seq: int, sample_index: int, *, ts_us: int = 0, sample_count: int = 256, value: int = 1000) -> bytes:
    samples = np.full(sample_count, value, dtype=np.int32)
    return build_profile_b_packet(
        sequence_id=seq & 0xFFFFFFFF,
        timestamp_us=ts_us,
        sample_index_start=sample_index,
        samples=samples,
        sample_rate_hz=48000,
        meaningful_bits=24,
        flags=1,
        encoding=1,
    )


def _decoded_audio(seq: int, sample_index: int, *, ts_us: int = 0, sample_count: int = 256, value: int = 1000) -> DecodedPacket:
    samples = np.full(sample_count, value, dtype=np.int32)
    return DecodedPacket(
        sequence_id=seq & 0xFFFFFFFF,
        timestamp_us=ts_us,
        sample_index_start=sample_index,
        sample_count=sample_count,
        sample_rate_hz=48000,
        meaningful_bits=24,
        flags=1,
        encoding=1,
        mcu_buffer_drops=0,
        is_profile_b=True,
        crc_ok=True,
        raw_samples=samples,
        normalized_samples=samples.astype(np.float32) / 8388608.0,
        msg_type=MSG_TYPE_AUDIO_DATA,
    )


def _streaming_session() -> HostProtocolSession:
    session = HostProtocolSession()
    session.state = SessionState.STREAMING
    return session


def test_normal_stream_accepts_all_frames():
    session = _streaming_session()
    for i in range(4):
        session.handle_incoming_bytes(_wire_audio(i, i * 256, ts_us=int(i * 256 * 1_000_000 / 48000)))

    assert session.host_audio_frames_accepted == 4
    assert session.host_samples_accepted == 1024
    assert session.host_duplicate_frames == 0
    assert session.last_packet_was_duplicate is False
    assert len(session.received_audio_frames) == 4
    assert session.host_index_discontinuities == 0


def test_single_duplicate_rejected_without_corrupting_counters():
    session = _streaming_session()
    p0 = _wire_audio(0, 0, ts_us=0, value=111)
    p1 = _wire_audio(1, 256, ts_us=5333, value=222)
    p2 = _wire_audio(2, 512, ts_us=10667, value=333)

    session.handle_incoming_bytes(p0)
    session.handle_incoming_bytes(p1)
    session.handle_incoming_bytes(p1)  # duplicate
    assert session.last_packet_was_duplicate is True
    session.handle_incoming_bytes(p2)
    assert session.last_packet_was_duplicate is False

    assert session.host_audio_frames_accepted == 3
    assert session.host_samples_accepted == 768
    assert session.host_duplicate_frames == 1
    assert [f.sequence_id for f in session.received_audio_frames] == [0, 1, 2]
    assert session.host_index_discontinuities == 0
    assert session.expected_next_sample_index == 768


def test_consecutive_duplicates_all_rejected():
    session = _streaming_session()
    p0 = _wire_audio(10, 0)
    p1 = _wire_audio(11, 256)
    session.handle_incoming_bytes(p0)
    for _ in range(3):
        session.handle_incoming_bytes(p0)
    session.handle_incoming_bytes(p1)

    assert session.host_audio_frames_accepted == 2
    assert session.host_samples_accepted == 512
    assert session.host_duplicate_frames == 3
    assert [f.sequence_id for f in session.received_audio_frames] == [10, 11]


def test_sequence_gap_records_warning_and_accepts_resumed_frame():
    session = _streaming_session()
    session.handle_incoming_bytes(_wire_audio(0, 0))
    session.handle_incoming_bytes(_wire_audio(3, 768))

    assert session.host_audio_frames_accepted == 2
    assert session.host_duplicate_frames == 0
    assert session.last_packet_was_duplicate is False
    assert session.host_index_discontinuities == 1


def test_32bit_sequence_wraparound_in_session_and_endurance():
    session = _streaming_session()
    session.handle_incoming_bytes(_wire_audio(0xFFFFFFFF, 0))
    session.handle_incoming_bytes(_wire_audio(0, 256))
    assert session.host_audio_frames_accepted == 2
    assert session.host_duplicate_frames == 0
    assert session.host_index_discontinuities == 0

    endurance = _load_endurance_module()
    counters = endurance.CaptureCounters()
    counters.next_sequence = 0xFFFFFFFF
    counters.last_sequence = 0xFFFFFFFE
    p_max = _decoded_audio(0xFFFFFFFF, 0, ts_us=0)
    p_zero = _decoded_audio(0, 256, ts_us=round(256 * 1_000_000 / 48000))
    p_dup = _decoded_audio(0, 256, ts_us=round(256 * 1_000_000 / 48000))
    assert counters.observe(p_max, strict_clock=False, simulated=True) is True
    assert counters.observe(p_zero, strict_clock=False, simulated=True) is True
    assert counters.observe(p_dup, strict_clock=False, simulated=True) is False
    assert counters.sequence_gaps == 0
    assert counters.duplicate_frames == 1
    assert counters.frames == 2
    assert counters.samples == 512


def test_wav_sample_length_invariant_under_duplicate_frames(tmp_path: Path):
    endurance = _load_endurance_module()
    counters = endurance.CaptureCounters()
    wav_path = tmp_path / "dup_test.wav"
    packets = [
        _decoded_audio(0, 0, ts_us=0, value=100),
        _decoded_audio(1, 256, ts_us=5333, value=200),
        _decoded_audio(1, 256, ts_us=5333, value=200),  # duplicate
        _decoded_audio(2, 512, ts_us=10667, value=300),
    ]
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(3)
        wf.setframerate(48000)
        for pkt in packets:
            if counters.observe(pkt, strict_clock=False, simulated=True):
                endurance._write_pcm24(wf, pkt.raw_samples)

    with wave.open(str(wav_path), "rb") as wf:
        assert wf.getnframes() == 768
    assert counters.frames == 3
    assert counters.samples == 768
    assert counters.duplicate_frames == 1


def test_engine_skips_callback_for_duplicate_audio_packet():
    session = _streaming_session()
    seen: list[int] = []

    def cb(pkt: DecodedPacket) -> bool:
        seen.append(pkt.sequence_id)
        return True

    engine = CanonicalSessionEngine(on_audio_packet=cb)
    engine.session = session

    for raw in (_wire_audio(5, 0), _wire_audio(5, 0), _wire_audio(6, 256)):
        for pkt in engine.session.handle_incoming_bytes(raw):
            if (
                pkt.msg_type == MSG_TYPE_AUDIO_DATA
                and engine.on_audio_packet
                and engine.session.state in (SessionState.STREAMING, SessionState.STOPPING)
                and not engine.session.last_packet_was_duplicate
            ):
                cb(pkt)

    assert seen == [5, 6]
    assert engine.session.host_duplicate_frames == 1
    assert engine.session.host_samples_accepted == 512
