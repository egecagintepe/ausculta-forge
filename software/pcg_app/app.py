"""AuscultaForge — Local Desktop Application FastAPI & WebSocket Server.

Provides the local bridge between Python's pcg_core signal processing pipeline,
device runtime foundation, and the React frontend desktop client.
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Optional
import time

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, File, UploadFile, Response
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pcg_core.recording import (
    list_sessions,
    get_session,
    validate_session_id,
    verify_session_integrity,
    export_session_manifest,
    delete_session,
    SessionCorruptedError,
)
from pcg_core.scientific import SystemIdConfig
from pcg_core.scientific_config import list_analysis_profiles
from .canonical.codec import g2_post_target_drain
from .state import StreamManager
from .device_runtime import DeviceRuntime, DeviceState
from .analysis_service import AnalysisService
from .virtual_bench import VirtualBenchRunner
from .lab_campaign import campaign_steps, export_campaign, list_attempts, run_attempt
from .protocol import (
    make_hello_message,
    make_stream_state_message,
    make_recording_state_message,
    make_device_state_message,
    make_device_event_message,
    make_device_stats_message,
    make_error_message,
)
from .diagnostics.fault_catalog import list_all_faults, get_fault_definition
from .diagnostics.event_model import DiagnosticEvent, Severity, Subsystem, EvidenceOrigin
from .diagnostics.flight_recorder import get_flight_recorder
from .diagnostics.usb_doctor import UsbDiscoveryDoctor
from .diagnostics.correlation_engine import RootCauseCorrelationEngine
from .diagnostics.support_bundle import DiagnosticsSupportBundleExporter
from .diagnostics.fault_injection_lab import FaultInjectionLab
from .ml import (
    BundleVerificationError,
    FeatureDisabledError,
    JobNotFoundError,
    QueueFullError,
    ResearchAIJobRunner,
    ResearchModelRegistry,
    ResearchInferenceService,
    AudioValidationError,
    SignalInputError,
    SubjectIntegrityError,
    UnauthorizedPathError,
    ModelUnavailableError,
)

DEFAULT_ALLOWED_ORIGINS = [

    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "tauri://localhost",
    "https://tauri.localhost",
    "http://tauri.localhost",
]


def create_app(
    sessions_dir: str | Path = "experiments/sessions",
    allowed_origins: Optional[list[str]] = None,
    device_runtime: Optional[DeviceRuntime] = None,
    assets_dir: str | Path = "experiments/analysis-assets",
    analysis_dir: str | Path = "experiments/analysis",
    analysis_service: Optional[AnalysisService] = None,
    auth_token: Optional[str] = None,
) -> FastAPI:
    manager = StreamManager(sessions_dir=sessions_dir, device_runtime=device_runtime)
    analysis = analysis_service or AnalysisService(
        assets_dir=assets_dir,
        analysis_dir=analysis_dir,
        sessions_dir=sessions_dir,
    )
    origins = list(allowed_origins) if allowed_origins is not None else list(DEFAULT_ALLOWED_ORIGINS)
    research_ai_runner = ResearchAIJobRunner()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Startup
        await manager.start_streaming_task()
        yield
        # Shutdown
        research_ai_runner.shutdown()
        engine = manager.device_runtime.canonical_engine
        if engine and engine.is_running:
            await asyncio.wrap_future(engine.disconnect())
        manager.handle_device_disconnect("Application shutdown")
        await manager.stop_streaming_task()

    app = FastAPI(
        title="AuscultaForge Local Desktop Bridge",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.stream_manager = manager
    app.state.analysis_service = analysis
    app.state.research_ai_runner = research_ai_runner

    # Permit strictly local frontend origins (loopback only)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    if auth_token:
        from starlette.middleware.base import BaseHTTPMiddleware
        from starlette.responses import JSONResponse

        class DesktopAuthMiddleware(BaseHTTPMiddleware):
            async def dispatch(self, request, call_next):
                if request.method == "OPTIONS" or request.url.path in (
                    "/api/health",
                    "/docs",
                    "/openapi.json",
                    "/favicon.ico",
                ):
                    return await call_next(request)

                header_token = request.headers.get("X-AuscultaForge-Auth")
                if not header_token:
                    auth_header = request.headers.get("Authorization", "")
                    if auth_header.startswith("Bearer "):
                        header_token = auth_header[7:]

                if header_token != auth_token:
                    return JSONResponse(
                        status_code=403,
                        content={
                            "detail": "Unauthorized: Invalid or missing AuscultaForge desktop authentication token"
                        },
                    )
                return await call_next(request)

        app.add_middleware(DesktopAuthMiddleware)

    # Store manager and analysis service in state
    app.state.manager = manager
    app.state.analysis = analysis

    # Request models
    class FilterRequest(BaseModel):
        preset: Optional[str] = None
        low_hz: Optional[float] = None
        high_hz: Optional[float] = None

    class SourceRequest(BaseModel):
        source_type: str
        path: Optional[str] = None
        session_id: Optional[str] = None

    class RecordingStartRequest(BaseModel):
        source: Optional[str] = None
        experiment_type: Optional[str] = None
        notes: Optional[str] = None

    class LabRecord10sStartRequest(BaseModel):
        experiment_type: str = "MIC_DIAGNOSTIC"
        notes: Optional[str] = None
        target_samples: int = 480000
        source_mode: int = 0
        play_reference: bool = False
        reference_path: Optional[str] = "data/raw/week6_real_pcg_20261026/circor/40058_AV.wav"

    class LabImportCliSessionRequest(BaseModel):
        session_dir: str
        experiment_type: Optional[str] = None

    class CompareRequest(BaseModel):
        asset_id: str
        session_id: str
        max_points: Optional[int] = 600

    class ScientificAnalyzeRequest(BaseModel):
        profile_id: Optional[str] = "GENERAL_PCG_V1"
        welch_nperseg: Optional[int] = 2048
        welch_noverlap: Optional[int] = None
        max_display_points: Optional[int] = 600

    class SystemIdRequest(BaseModel):
        asset_id: str
        session_id: str
        nperseg: Optional[int] = 1024
        noverlap: Optional[int] = 512
        window: Optional[str] = "hann"
        excited_band_min_hz: Optional[float] = 20.0
        excited_band_max_hz: Optional[float] = 1000.0
        energy_threshold_db_rel_max: Optional[float] = -30.0
        max_display_points: Optional[int] = 300

    class SegmentationSegmentRequest(BaseModel):
        session_id: str
        model_id: Optional[str] = None
        profile_id: Optional[str] = "SPRINGER_PHYSIONET_REFERENCE_V1"
        max_display_points: Optional[int] = 600

    class BenchRunRequest(BaseModel):
        scenario_id: Optional[str] = "all"
        seed: Optional[int] = 42

    class PhantomStimulusGenerateRequest(BaseModel):
        stimulus_type: str
        duration_s: Optional[float] = 5.0
        sample_rate_hz: Optional[int] = 48000
        amplitude_fs: Optional[float] = 0.8
        save_as_asset: Optional[bool] = True
        custom_params: Optional[dict[str, Any]] = None

    class PhantomCharacterizeRequest(BaseModel):
        asset_id: str
        session_id: str
        template_id: Optional[str] = "PHANTOM_LOG_SWEEP_20_500HZ_V1"
        trial_id: Optional[str] = None
        output_gain_dbfs: Optional[float] = -6.0
        operator_notes: Optional[str] = ""
        hardware_status: Optional[str] = "PENDING_PHYSICAL_MEASUREMENT"
        pipeline_buffer_delay_ms: Optional[float] = 30.0
        max_display_points: Optional[int] = 300

    class MetrologyRunRequest(BaseModel):
        config: dict[str, Any]

    class FaultInjectRequest(BaseModel):
        scenario_id: str

    class FaultResolveRequest(BaseModel):
        fault_code: str
        resolution_message: Optional[str] = None

    class UsbConnectRequest(BaseModel):
        port: str
        baudrate: Optional[int] = 115200
        timeout_s: Optional[float] = 3.0

    class UsbStartRequest(BaseModel):
        source_mode: Optional[int] = 1
        target_samples: Optional[int] = 480000
        sample_rate_hz: Optional[int] = 48000
        encoding: Optional[int] = 1
        channels: Optional[int] = 1
        timeout_s: Optional[float] = 3.0

    def enforce_firmware_target(engine, source_mode: int, target_samples: int) -> None:
        if engine.is_simulated:
            return
        caps = engine.session.device_capabilities
        is_g3 = caps is not None and (caps.firmware_version_major, caps.firmware_version_minor) == (1, 2)
        ceiling = 345600000 if is_g3 else 480000
        if not 0 < target_samples <= ceiling:
            raise HTTPException(status_code=400, detail=f"Requested sample count exceeds firmware limit ({ceiling}).")
        if source_mode == 0 and target_samples % 256:
            raise HTTPException(status_code=400, detail="Live acquisition requires a multiple of 256 samples.")

    class ResearchPredictRequest(BaseModel):
        file_paths: list[str] = Field(..., min_length=1, max_length=4, description="1 to 4 PCG WAV recordings belonging to the patient")
        model_id: Optional[str] = Field(default="af_murmur_mil_1.0", description="ID of the research model")
        patient_identifier: Optional[str] = Field(default=None, description="Optional patient/subject identifier")
        same_subject_attestation: Optional[bool] = Field(default=False, description="User attestation that all recordings belong to the same person")

    class ResearchAIFeatureFlagRequest(BaseModel):
        enabled: bool

    class ResearchAIImportBundleRequest(BaseModel):
        zip_path: str
        target_root: Optional[str] = None

    class ResearchAIJobRequest(BaseModel):
        input_mode: str = Field(..., description="synthetic_fixture | wav_files | session")
        file_paths: Optional[list[str]] = None
        session_id: Optional[str] = None
        run_ast: bool = False
        num_threads: int = Field(default=2, ge=1, le=8)
        same_subject_attestation: bool = False
        recording_metadata: Optional[list[dict[str, Any]]] = None

    class ResearchAISyntheticVerifyRequest(BaseModel):
        num_threads: int = Field(default=2, ge=1, le=8)



    # REST Endpoints
    @app.get("/api/health")
    def get_health() -> dict[str, Any]:
        return {
            "status": "ok",
            "app": "AuscultaForge",
            "version": "0.1.0-alpha.1",
        }

    @app.get("/api/status")
    def get_status() -> dict[str, Any]:
        return {
            "capabilities": manager.get_capabilities(),
            "state": manager.get_state_dict(),
            "device": manager.device_runtime.get_state_dict(),
        }

    @app.get("/api/device/state")
    def get_device_state() -> dict[str, Any]:
        return manager.device_runtime.get_state_dict()

    @app.get("/api/device/events")
    def get_device_events(limit: int = 50) -> list[dict[str, Any]]:
        return manager.device_runtime.event_log.get_recent(limit=limit)

    @app.get("/api/device/stats")
    def get_device_stats() -> dict[str, Any]:
        return manager.device_runtime.stats.to_dict()

    @app.post("/api/device/poll")
    async def api_poll_device() -> dict[str, Any]:
        candidates = manager.device_runtime.discovery_provider.poll_candidates()
        manager.device_runtime.event_log.log(
            "DEVICE_SCAN_EXECUTED",
            f"Hardware discovery scan executed ({len(candidates)} candidate devices detected)",
            severity="info",
            metadata={"candidate_count": len(candidates)},
        )
        st = manager.device_runtime.get_state_dict()
        await manager.broadcast(make_device_state_message(st))
        return {
            "candidates": [c.to_dict() for c in candidates],
            "state": st,
        }

    @app.post("/api/device/disconnect")
    async def api_disconnect_device() -> dict[str, Any]:
        if manager.device_runtime.state in (DeviceState.READY, DeviceState.STREAMING):
            manager.handle_device_disconnect("User requested device disconnect via API")
            await manager.broadcast(make_device_state_message(manager.device_runtime.get_state_dict()))
        return manager.device_runtime.get_state_dict()

    # Authoritative Production USB CDC-ACM Device Endpoints
    @app.get("/api/device/usb/ports")
    def api_get_usb_ports() -> list[dict[str, Any]]:
        doctor = UsbDiscoveryDoctor()
        ports = doctor.scan_ports()
        result = [p.to_dict() for p in ports]
        result.append({
            "port_name": "SIMULATED_ESP32_S3",
            "description": "Simulated ESP32-S3 Endpoint (Loopback CI)",
            "hwid": "VIRTUAL_LOOPBACK_ENDPOINT",
            "vid_hex": "0x303A",
            "pid_hex": "0x0002",
            "is_espressif_candidate": True,
            "candidate_reason": "In-memory canonical hardware simulator (Deterministic G1 & Acoustic)",
        })
        return result

    @app.post("/api/device/usb/connect")
    async def api_connect_usb_device(req: UsbConnectRequest) -> dict[str, Any]:
        from .canonical.engine import CanonicalSessionEngine
        from .device_runtime import DeviceCapabilities, DeviceSamplePacket
        from .diagnostics.flight_recorder import get_flight_recorder

        if manager.recorder.is_recording:
            raise HTTPException(status_code=409, detail="Stop the active recording before changing USB devices.")
        # If an engine is currently running, disconnect it first
        if manager.device_runtime.canonical_engine and manager.device_runtime.canonical_engine.is_running:
            try:
                manager.device_runtime.canonical_engine.disconnect(timeout_s=1.0).result(timeout=1.0)
            except Exception as exc:
                raise HTTPException(status_code=409, detail=f"Previous USB owner has not closed: {exc}. Retry after disconnect.")

        loop = asyncio.get_running_loop()

        def _on_audio(pkt):
            dsp = DeviceSamplePacket(
                sequence=pkt.sequence_id,
                timestamp_s=float(pkt.timestamp_us) / 1_000_000.0,
                raw_samples=pkt.raw_samples,
                flags=pkt.flags,
                crc_ok=pkt.crc_ok,
                meaningful_bits=24,
                sample_rate_hz=pkt.sample_rate_hz or 48000,
            )
            return manager.ingest_device_packet_sync(dsp)

        def _on_state(state):
            # ACK may be followed by AUDIO in the same read, before the REST coroutine resumes.
            if state.value == "STREAMING":
                manager.display_aggregator.reset()
                manager.source_type = "hardware"
                manager.active_source_name = ("SOFTWARE SIMULATION: " if engine.is_simulated else "Physical USB: ") + str(engine.port_name)
                manager.is_streaming = True
                manager.is_paused = False
                manager.sample_rate_hz = engine.session.active_start_config.sample_rate_hz
                manager.device_runtime._state = DeviceState.STREAMING

        def _on_disc(reason: str):
            manager.handle_device_disconnect(reason)
            st = manager.device_runtime.get_state_dict()
            try:
                if loop.is_running():
                    asyncio.run_coroutine_threadsafe(manager.broadcast(make_device_state_message(st)), loop)
            except Exception:
                pass

        engine = CanonicalSessionEngine(
            diagnostic_journal=get_flight_recorder(),
            on_audio_packet=_on_audio,
            on_disconnect=_on_disc,
            on_state_change=_on_state,
        )
        manager.device_runtime.canonical_engine = engine

        # Authoritative device lifecycle transition: (ABSENT | INTERRUPTED | ERROR) -> DETECTED -> OPENING
        if manager.device_runtime.state in (DeviceState.ABSENT, DeviceState.INTERRUPTED, DeviceState.ERROR):
            manager.device_runtime.transition_to(DeviceState.DETECTED)
        if manager.device_runtime.state == DeviceState.DETECTED:
            manager.device_runtime.transition_to(DeviceState.OPENING)

        try:
            fut = engine.connect(
                port=req.port,
                baudrate=req.baudrate or 115200,
                timeout_s=req.timeout_s or 3.0,
            )
            caps_ack = await asyncio.wrap_future(fut)
        except Exception as e:
            try:
                await asyncio.wrap_future(engine.disconnect(timeout_s=1.0))
            except Exception:
                pass
            if manager.device_runtime.state == DeviceState.OPENING:
                manager.device_runtime.transition_to(DeviceState.ERROR, error_msg=str(e))
            else:
                manager.device_runtime._last_error = str(e)
                manager.device_runtime._state = DeviceState.ERROR
            st = manager.device_runtime.get_state_dict()
            await manager.broadcast(make_device_state_message(st))
            raise HTTPException(status_code=400, detail=f"Failed to connect to '{req.port}': {e}")

        # Authoritative lifecycle transition: OPENING -> HANDSHAKING -> READY
        manager.device_runtime.transition_to(DeviceState.HANDSHAKING)

        # Update DeviceRuntime state & capabilities
        fw_ver = f"{caps_ack.firmware_version_major}.{caps_ack.firmware_version_minor}.{caps_ack.firmware_version_patch}"
        dev_id = f"ESP32-S3 (UID: 0x{caps_ack.device_uid_low:08x})" if not engine.is_simulated else "Simulated ESP32-S3"
        dev_caps = DeviceCapabilities(
            protocol_version="1.0",
            firmware_version=fw_ver,
            device_id=dev_id,
            sample_rate_hz=caps_ack.hardware_sample_rate_hz,
            sample_format="signed_pcm",
            channels=1,
            max_block_size=caps_ack.max_frame_samples,
            sample_container_bits=32,
            meaningful_data_bits=24,
        )
        manager.device_runtime._capabilities = dev_caps
        manager.device_runtime.transition_to(DeviceState.READY)
        manager.device_runtime.event_log.log(
            "DEVICE_CONNECTED",
            f"Connected to {dev_id} on {req.port} (FW {fw_ver})",
            severity="info",
            metadata={"port": req.port, "is_simulated": engine.is_simulated},
        )
        st = manager.device_runtime.get_state_dict()
        await manager.broadcast(make_device_state_message(st))

        return {
            "status": "connected",
            "port": req.port,
            "capabilities": dev_caps.to_dict(),
            "summary": engine.get_summary(),
        }

    @app.post("/api/device/usb/start")
    async def api_start_usb_acquisition(req: Optional[UsbStartRequest] = None) -> dict[str, Any]:
        engine = manager.device_runtime.canonical_engine
        if not engine or not engine.is_running or engine.state.value not in ("READY","COMPLETE"):
            raise HTTPException(status_code=400, detail="Device is not ready for acquisition. Connect and verify HELLO first.")

        p = req or UsbStartRequest()
        src_mode = p.source_mode if p.source_mode is not None else 1
        tgt_samples = p.target_samples if p.target_samples is not None else 480000
        rate = p.sample_rate_hz or 48000
        enforce_firmware_target(engine, src_mode, tgt_samples)

        try:
            fut = engine.start_acquisition(
                target_samples=tgt_samples,
                source_mode=src_mode,
                sample_rate_hz=rate,
                encoding=p.encoding or 1,
                channels=p.channels or 1,
                timeout_s=p.timeout_s or 3.0,
            )
            ack = await asyncio.wrap_future(fut)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to start acquisition: {e}")

        # Switch StreamManager to hardware source
        manager.source_type = "hardware"
        manager.active_source_name = ("SOFTWARE SIMULATION: " if engine.is_simulated else "Physical USB: ") + str(engine.port_name)
        manager.is_streaming = True
        manager.is_paused = False
        manager.sample_rate_hz = rate
        manager.device_runtime._state = DeviceState.STREAMING

        st = manager.device_runtime.get_state_dict()
        await manager.broadcast(make_device_state_message(st))
        await manager.broadcast(make_stream_state_message(manager.get_state_dict()))

        return {
            "status": "streaming",
            "session_id": f"0x{ack.session_id:08x}",
            "source_mode": src_mode,
            "target_samples": tgt_samples,
            "summary": engine.get_summary(),
        }

    @app.post("/api/device/usb/stop")
    async def api_stop_usb_acquisition() -> dict[str, Any]:
        engine = manager.device_runtime.canonical_engine
        if not engine or not engine.is_running:
            raise HTTPException(status_code=400, detail="No active device engine running.")

        try:
            fut = engine.stop_acquisition(timeout_s=4.0)
            telem = await asyncio.wrap_future(fut)
        except Exception as e:
            manager.handle_device_disconnect(f"STOP failed: {e}")
            try:
                await asyncio.wrap_future(engine.disconnect(timeout_s=1.0))
            except Exception:
                pass
            raise HTTPException(status_code=400, detail=f"Failed to stop acquisition: {e}")

        manager.device_runtime._state = DeviceState.READY
        manager.is_streaming = False
        if manager.recorder.is_recording:
            try:
                manager.stop_recording()
            except Exception as exc:
                manager.device_runtime.event_log.log("RECORDING_WRITE_ERROR", str(exc), severity="error")
                engine.host_ingestion_errors += 1
                engine._record_g1_evidence_if_applicable()
                raise HTTPException(status_code=500, detail=f"USB stopped; recording finalization failed: {exc}. Preserve the session directory.")
        st = manager.device_runtime.get_state_dict()
        await manager.broadcast(make_device_state_message(st))
        await manager.broadcast(make_stream_state_message(manager.get_state_dict()))

        return {
            "status": "stopped",
            "telemetry": {
                "generated_samples": telem.generated_samples,
                "dropped_samples": telem.dropped_samples,
                "stop_reason": telem.stop_reason,
            },
            "g1_evidence": engine.last_g1_evidence,
            "summary": engine.get_summary(),
        }

    @app.post("/api/device/usb/disconnect")
    async def api_disconnect_usb_device() -> dict[str, Any]:
        engine = manager.device_runtime.canonical_engine
        if engine and engine.is_running:
            try:
                fut = engine.disconnect(timeout_s=2.0)
                await asyncio.wrap_future(fut)
            except Exception:
                pass

        manager.handle_device_disconnect("User requested disconnect via USB API")
        st = manager.device_runtime.get_state_dict()
        await manager.broadcast(make_device_state_message(st))
        return {
            "status": "disconnected",
            "device": st,
            "summary": engine.get_summary() if engine else api_get_usb_session(),
        }

    @app.get("/api/device/usb/session")
    def api_get_usb_session() -> dict[str, Any]:
        engine = manager.device_runtime.canonical_engine
        if not engine:
            from .canonical.engine import CanonicalSessionEngine
            return CanonicalSessionEngine().get_summary()
        return engine.get_summary()

    @app.get("/api/device/usb/g1-evidence")
    def api_get_g1_evidence() -> dict[str, Any]:
        engine = manager.device_runtime.canonical_engine
        if not engine or not engine.last_g1_evidence:
            raise HTTPException(status_code=404, detail="No deterministic G1 evidence report found.")
        return engine.last_g1_evidence

    @app.post("/api/device/usb/g1-export")
    def api_export_g1_evidence() -> Response:
        import io
        import tempfile
        import zipfile
        from .hardware_workflow import export_evidence
        engine = manager.device_runtime.canonical_engine
        if not engine or not engine.last_g1_evidence:
            raise HTTPException(status_code=400, detail="Stop the G1 session before exporting evidence.")
        with tempfile.TemporaryDirectory(prefix="ausculta-g1-") as temporary:
            directory = export_evidence(engine, temporary)
            output = io.BytesIO()
            with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as archive:
                for path in directory.iterdir():
                    archive.write(path, path.name)
        return Response(output.getvalue(),media_type="application/zip",
            headers={"Content-Disposition":'attachment; filename="auscultaforge-g1-evidence.zip"'})

    @app.get("/api/lab/wednesday-status")
    def api_get_wednesday_status() -> dict[str, Any]:
        from .wednesday_orchestrator import get_wednesday_status_snapshot
        from .hardware_workflow import ROOT
        return get_wednesday_status_snapshot(ROOT)

    @app.post("/api/lab/pack-return")
    def api_pack_wednesday_return() -> dict[str, Any]:
        import importlib.util as _ilu
        from .hardware_workflow import ROOT
        mod_path = ROOT / "tools/hardware/pack_lab_return.py"
        spec = _ilu.spec_from_file_location("pack_lab_return", mod_path)
        if spec is None or spec.loader is None:
            raise HTTPException(status_code=500, detail="Return packager script unavailable.")
        mod = _ilu.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.create_lab_return_zip(
            root=ROOT,
            operator="Kaan_Ozan_UI",
            notes="Packaged from Device Center Lab Mode",
        )

    @app.post("/api/lab/record-10s/start")
    async def api_lab_record_10s_start(req: LabRecord10sStartRequest) -> dict[str, Any]:
        allowed_exp = {"MIC_DIAGNOSTIC", "STETHOSCOPE_COUPLING_DIAGNOSTIC", "QUIET_BASELINE", "PHYSICAL_PHANTOM"}
        if req.experiment_type not in allowed_exp:
            raise HTTPException(status_code=400, detail=f"Invalid experiment_type '{req.experiment_type}'.")

        engine = manager.device_runtime.canonical_engine
        if not engine or not engine.is_running or engine.state.value not in ("READY", "COMPLETE"):
            raise HTTPException(
                status_code=400,
                detail="Device is not connected/ready. Connect COM port (e.g. COM10) first.",
            )
        if manager.recorder.is_recording:
            raise HTTPException(status_code=409, detail="A recording session is already active.")

        enforce_firmware_target(engine, req.source_mode, req.target_samples)
        reference = None
        if req.experiment_type == "PHYSICAL_PHANTOM" and req.play_reference and not engine.is_simulated:
            from .hardware_workflow import ROOT

            reference = (ROOT / (req.reference_path or "data/raw/week6_real_pcg_20261026/circor/40058_AV.wav")).resolve()
            if reference.suffix.lower() != ".wav" or not reference.is_file() or not reference.is_relative_to(ROOT.resolve()):
                raise HTTPException(status_code=400, detail="Select a WAV playback reference inside the project.")
        rate = 48000
        manager.source_type = "hardware"
        manager.active_source_name = ("SOFTWARE SIMULATION: " if engine.is_simulated else "Physical USB: ") + str(engine.port_name)
        manager.is_streaming = True
        manager.is_paused = False
        manager.sample_rate_hz = rate

        try:
            sid = manager.start_recording(
                source_label=manager.active_source_name,
                experiment_type=req.experiment_type,
                notes=req.notes,
            )
        except Exception as e:
            manager.is_streaming = False
            raise HTTPException(status_code=400, detail=f"Failed to start session recorder: {e}")

        try:
            fut = engine.start_acquisition(
                target_samples=req.target_samples,
                source_mode=req.source_mode,
                sample_rate_hz=rate,
                encoding=1,
                channels=1,
                timeout_s=4.0,
            )
            ack = await asyncio.wrap_future(fut)
        except Exception as e:
            if manager.recorder.is_recording:
                try:
                    manager.stop_recording(termination_reason="start_failed")
                except Exception:
                    pass
            manager.is_streaming = False
            raise HTTPException(status_code=400, detail=f"Failed to start 10s hardware acquisition: {e}")

        ack_timestamp_utc = datetime.now(timezone.utc).isoformat()
        playback_active = False
        if reference is not None:
            try:
                import winsound
                winsound.PlaySound(str(reference), winsound.SND_FILENAME | winsound.SND_ASYNC)
                playback_active = True
            except Exception:
                playback_active = False

        manager.device_runtime._state = DeviceState.STREAMING

        await manager.broadcast(make_device_state_message(manager.device_runtime.get_state_dict()))
        await manager.broadcast(make_stream_state_message(manager.get_state_dict()))
        await manager.broadcast(
            make_recording_state_message(
                is_recording=True,
                session_id=sid,
                elapsed_seconds=0.0,
                samples_recorded=0,
                blocks_recorded=0,
                source=manager.active_source_name,
                sample_rate_hz=rate,
            )
        )

        async def _monitor_bounded_capture() -> None:
            term_reason = "capture_timeout"
            deadline = time.monotonic() + req.target_samples / rate + 15.0
            try:
                while time.monotonic() < deadline:
                    await asyncio.sleep(0.1)
                    if not manager.recorder.is_recording or manager.recorder.session_id != sid:
                        return
                    accepted = engine.session.host_samples_accepted
                    if accepted >= req.target_samples:
                        term_reason = "completed"
                        break
                    if engine.state.value not in ("STREAMING", "START_PENDING"):
                        term_reason = "incomplete_stream_ended"
                        break
            except Exception:
                term_reason = "error"

            if playback_active:
                try:
                    import winsound
                    winsound.PlaySound(None, winsound.SND_PURGE)
                except Exception:
                    pass

            if engine.is_running and engine.state.value == "STREAMING":
                try:
                    final = await asyncio.wrap_future(engine.stop_acquisition(timeout_s=4.0))
                    counters = engine.session
                    drain = g2_post_target_drain(final, counters.device_capabilities, req.target_samples) if (
                        final is not None and not engine.is_simulated and req.source_mode == 0
                    ) else 0
                    if term_reason == "completed" and (
                        final is None or final.error_code or final.dropped_samples != drain or final.dma_overflow_events
                        or final.ring_overflow_events or final.usb_timeout_events or final.usb_disconnect_events
                        or counters.decoder.total_frames_corrupted or counters.host_index_discontinuities
                        or final.generated_samples != req.target_samples + drain
                        or final.fully_queued_samples != req.target_samples
                        or manager.recorder.total_samples != req.target_samples
                    ):
                        term_reason = "integrity_error"
                except Exception:
                    term_reason = "stop_unconfirmed"
            elif term_reason == "completed":
                term_reason = "stop_unconfirmed"
            if reference is not None and not playback_active and term_reason == "completed":
                term_reason = "stimulus_unavailable"

            meta = None
            if manager.recorder.is_recording and manager.recorder.session_id == sid:
                try:
                    meta = manager.stop_recording(termination_reason=term_reason)
                except Exception:
                    meta = None

            manager.is_streaming = False
            if manager.device_runtime.state == DeviceState.STREAMING:
                manager.device_runtime._state = DeviceState.READY

            await manager.broadcast(make_device_state_message(manager.device_runtime.get_state_dict()))
            await manager.broadcast(make_stream_state_message(manager.get_state_dict()))
            if meta is not None:
                await manager.broadcast(
                    make_recording_state_message(
                        is_recording=False,
                        session_id=meta.session_id,
                        elapsed_seconds=meta.duration_s,
                        samples_recorded=meta.total_samples,
                        blocks_recorded=meta.total_blocks,
                        source=meta.source,
                        sample_rate_hz=meta.sample_rate_hz,
                    )
                )
                await manager.broadcast({
                    "type": "lab_capture_complete",
                    "session_id": meta.session_id,
                    "experiment_type": "SIMULATED" if engine.is_simulated else req.experiment_type,
                    "samples_recorded": meta.total_samples,
                    "target_samples": req.target_samples,
                    "termination_reason": meta.termination_reason,
                    "raw_wav_sha256": meta.raw_wav_sha256,
                    "is_simulated": engine.is_simulated,
                    "port": engine.port_name,
                    "ack_timestamp_utc": ack_timestamp_utc,
                    "playback_active": playback_active,
                })

        asyncio.create_task(_monitor_bounded_capture())
        return {
            "status": "recording_10s_started",
            "session_id": sid,
            "usb_session_id": f"0x{ack.session_id:08x}",
            "experiment_type": "SIMULATED" if engine.is_simulated else req.experiment_type,
            "target_samples": req.target_samples,
            "source_mode": req.source_mode,
            "is_simulated": engine.is_simulated,
            "port": engine.port_name,
            "ack_timestamp_utc": ack_timestamp_utc,
            "ack_session_reference_time_us": int(ack.session_reference_time_us),
            "playback_active": playback_active,
        }

    @app.post("/api/lab/record-10s/stop")
    async def api_lab_record_10s_stop() -> dict[str, Any]:
        try:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
        meta = None
        if manager.recorder.is_recording:
            meta = manager.stop_recording(termination_reason="operator_stopped")
        engine = manager.device_runtime.canonical_engine
        if engine and engine.is_running and engine.state.value == "STREAMING":
            try:
                await asyncio.wrap_future(engine.stop_acquisition(timeout_s=4.0))
            except Exception:
                pass
        manager.is_streaming = False
        if manager.device_runtime.state == DeviceState.STREAMING:
            manager.device_runtime._state = DeviceState.READY

        await manager.broadcast(make_device_state_message(manager.device_runtime.get_state_dict()))
        await manager.broadcast(make_stream_state_message(manager.get_state_dict()))
        if meta is not None:
            await manager.broadcast(
                make_recording_state_message(
                    is_recording=False,
                    session_id=meta.session_id,
                    elapsed_seconds=meta.duration_s,
                    samples_recorded=meta.total_samples,
                    blocks_recorded=meta.total_blocks,
                    source=meta.source,
                    sample_rate_hz=meta.sample_rate_hz,
                )
            )
            return meta.to_dict()
        return {"status": "stopped"}

    @app.get("/api/lab/session/{session_id}/diagnostic-metrics")
    def api_lab_session_diagnostic_metrics(session_id: str) -> dict[str, Any]:
        try:
            valid_id = validate_session_id(session_id, manager.sessions_dir)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session ID")
        sess = get_session(valid_id, manager.sessions_dir)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found")
        wav_path = Path(manager.sessions_dir).resolve() / valid_id / "raw.wav"
        if not wav_path.is_file():
            raise HTTPException(status_code=404, detail="Session WAV file not found")

        from scipy.io import wavfile as _wf
        from scipy.signal import butter as _butter, sosfiltfilt as _sosfiltfilt
        import numpy as _np

        sr, arr = _wf.read(str(wav_path))
        x = arr.astype(_np.float64)
        if x.ndim > 1:
            x = x[:, 0]
        n = int(len(x))
        rms_fs = float(_np.sqrt(_np.mean(x ** 2))) if n > 0 else 0.0
        peak_fs = float(_np.max(_np.abs(x))) if n > 0 else 0.0
        clip_count = int(_np.sum(_np.abs(x) > 0.98)) if n > 0 else 0
        clip_pct = round(clip_count / max(n, 1) * 100.0, 4)

        if n > 32 and sr > 1000:
            sos = _butter(4, [20.0, min(500.0, sr * 0.45)], btype="bandpass", fs=sr, output="sos")
            y = _sosfiltfilt(sos, x)
        else:
            y = x
        bp_rms = float(_np.sqrt(_np.mean(y ** 2))) if n > 0 else 0.0
        bp_peak = float(_np.max(_np.abs(y))) if n > 0 else 0.0

        # PSD top peaks in 20-500 Hz
        psd_peaks: list[dict[str, float]] = []
        if n >= 512:
            freqs = _np.fft.rfftfreq(n, 1.0 / sr)
            mag2 = _np.abs(_np.fft.rfft(y)) ** 2
            mask = (freqs >= 20.0) & (freqs <= 500.0)
            f_sub = freqs[mask]
            m_sub = mag2[mask]
            if len(f_sub) > 0:
                top_idx = _np.argsort(m_sub)[-5:][::-1]
                psd_peaks = [{"freq_hz": round(float(f_sub[i]), 2), "power": round(float(m_sub[i]), 2)} for i in top_idx]

        # Local transient tap-window analysis (2-3s, 4-5s, 6-7s vs silence windows)
        silence_segs = []
        silence_peaks = []
        for s0, s1 in [(0.5, 2.0), (3.0, 4.0), (5.0, 6.0), (7.0, 10.0)]:
            i0, i1 = min(n, int(s0 * sr)), min(n, int(s1 * sr))
            if i1 > i0:
                seg = y[i0:i1]
                silence_peaks.append(float(_np.max(_np.abs(seg))))
                w = max(1, sr // 4)
                for k in range(0, len(seg) - w + 1, w):
                    silence_segs.append(float(_np.sqrt(_np.mean(seg[k:k + w] ** 2))))
        silence_baseline_rms = float(_np.median(silence_segs)) if silence_segs else 0.0
        silence_max_peak = float(_np.max(silence_peaks)) if silence_peaks else 0.0

        tap_windows = []
        all_taps_detected = True
        for label, t0, t1 in [("TAP 1", 2.0, 3.0), ("TAP 2", 4.0, 5.0), ("TAP 3", 6.0, 7.0)]:
            i0, i1 = min(n, int(t0 * sr)), min(n, int(t1 * sr))
            if i1 > i0:
                seg = y[i0:i1]
                l_peak = float(_np.max(_np.abs(seg)))
                l_rms = float(_np.sqrt(_np.mean(seg ** 2)))
            else:
                l_peak, l_rms = 0.0, 0.0
            ratio = l_peak / max(silence_baseline_rms, 1e-9)
            vs_silence_peak = l_peak / max(silence_max_peak, 1e-9)
            detected = bool(ratio >= 4.0 and vs_silence_peak >= 2.0 and l_peak >= 0.02 and n >= int(t1 * sr))
            if not detected:
                all_taps_detected = False
            tap_windows.append({
                "label": label,
                "start_s": t0,
                "end_s": t1,
                "local_peak_fs": round(l_peak, 6),
                "local_rms_fs": round(l_rms, 6),
                "peak_to_baseline_ratio": round(ratio, 2),
                "detected": detected,
            })

        is_sim = sess.get("acquisition_mode") == "software_simulated"
        exp_type = sess.get("processing_profile", {}).get("experiment_type") or sess.get("processing_profile", {}).get("capture_role") or "UNKNOWN"
        is_healthy = bool(sess.get("stream_quality", {}).get("is_healthy", False))
        coupling_verified = bool(
            not is_sim
            and n >= 480000
            and is_healthy
            and all_taps_detected
            and silence_baseline_rms < 0.02
        )

        return {
            "session_id": valid_id,
            "experiment_type": exp_type,
            "is_simulated": is_sim,
            "sample_rate_hz": int(sr),
            "total_samples": n,
            "duration_s": round(float(n / sr), 4) if sr > 0 else 0.0,
            "rms_fs": round(rms_fs, 6),
            "peak_fs": round(peak_fs, 6),
            "clipping_count": clip_count,
            "clipping_pct": clip_pct,
            "band_20_500_rms_fs": round(bp_rms, 6),
            "band_20_500_peak_fs": round(bp_peak, 6),
            "silence_baseline_rms_fs": round(silence_baseline_rms, 6),
            "tap_windows": tap_windows,
            "coupling_verified": coupling_verified,
            "psd_top_peaks": psd_peaks,
            "stream_quality": sess.get("stream_quality", {}),
            "raw_wav_sha256": sess.get("raw_wav_sha256", ""),
            "started_at_utc": sess.get("started_at_utc", ""),
            "termination_reason": sess.get("termination_reason", ""),
        }

    @app.get("/api/lab/cli-sessions")
    def api_list_cli_sessions() -> list[dict[str, Any]]:
        import json as _json
        from .hardware_workflow import ROOT
        results: list[dict[str, Any]] = []
        qb_root = ROOT / "experiments" / "phantom" / "quiet_baselines"
        if qb_root.is_dir():
            for d in sorted(qb_root.glob("session_*"), reverse=True):
                sess_file = d / "session.json"
                wav_file = d / "raw.wav"
                if sess_file.is_file() and wav_file.is_file():
                    try:
                        meta = _json.loads(sess_file.read_text(encoding="utf-8"))
                        results.append({
                            "session_dir": str(d.relative_to(ROOT)).replace("\\", "/"),
                            "session_id": meta.get("session_id", d.name),
                            "experiment_type": meta.get("processing_profile", {}).get("capture_role", "QUIET_BASELINE"),
                            "source": meta.get("source", "CLI Recording"),
                            "samples": meta.get("total_samples", 0),
                            "duration_s": meta.get("duration_s", 0.0),
                            "sample_rate_hz": meta.get("sample_rate_hz", 48000),
                            "sha256": meta.get("raw_wav_sha256", ""),
                            "started_at_utc": meta.get("started_at_utc", ""),
                            "is_healthy": meta.get("stream_quality", {}).get("is_healthy", True),
                        })
                    except Exception:
                        pass
        trial_root = ROOT / "experiments" / "phantom"
        if trial_root.is_dir():
            for d in sorted(trial_root.glob("trial_*"), reverse=True):
                rep_file = d / "phantom_pcg_experiment_report.json"
                wav_file = d / "captured_pcg_48000hz.wav"
                if rep_file.is_file() and wav_file.is_file():
                    try:
                        rep = _json.loads(rep_file.read_text(encoding="utf-8"))
                        results.append({
                            "session_dir": str(d.relative_to(ROOT)).replace("\\", "/"),
                            "session_id": rep.get("trial_id", d.name),
                            "experiment_type": rep.get("execution_mode", "PHYSICAL_PHANTOM"),
                            "source": f"Phantom Trial ({rep.get('overall_gate', 'UNKNOWN')})",
                            "samples": rep.get("capture_samples", 480000),
                            "duration_s": 10.0,
                            "sample_rate_hz": 48000,
                            "sha256": rep.get("captured_wav_sha256", ""),
                            "started_at_utc": rep.get("timestamp_utc", ""),
                            "is_healthy": True,
                        })
                    except Exception:
                        pass
        return results

    @app.post("/api/lab/import-cli-session")
    def api_import_cli_session(req: LabImportCliSessionRequest) -> dict[str, Any]:
        import json as _json
        import shutil
        from .hardware_workflow import ROOT
        from pcg_core.experiment import compute_file_sha256

        src_dir = (ROOT / req.session_dir).resolve()
        exp_root = (ROOT / "experiments" / "phantom").resolve()
        if not src_dir.is_dir() or not str(src_dir).startswith(str(exp_root)):
            raise HTTPException(status_code=400, detail="Invalid CLI session directory.")

        raw_wav = src_dir / "raw.wav"
        if not raw_wav.is_file():
            raw_wav = src_dir / "captured_pcg_48000hz.wav"
        if not raw_wav.is_file():
            raise HTTPException(status_code=404, detail="No WAV file found in CLI session directory.")

        target_id = src_dir.name
        dest_dir = (Path(manager.sessions_dir).resolve() / target_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_wav = dest_dir / "raw.wav"
        shutil.copy2(raw_wav, dest_wav)

        src_sess = src_dir / "session.json"
        if src_sess.is_file():
            meta = _json.loads(src_sess.read_text(encoding="utf-8"))
            meta["session_id"] = target_id
            if req.experiment_type:
                meta.setdefault("processing_profile", {})["experiment_type"] = req.experiment_type
            (dest_dir / "session.json").write_text(_json.dumps(meta, indent=2), encoding="utf-8")
        else:
            sha = compute_file_sha256(dest_wav)
            from scipy.io import wavfile as _wf
            sr, arr = _wf.read(str(dest_wav))
            meta = {
                "session_id": target_id,
                "started_at_utc": datetime.now(timezone.utc).isoformat(),
                "ended_at_utc": datetime.now(timezone.utc).isoformat(),
                "source": f"Imported CLI ({src_dir.name})",
                "sample_rate_hz": int(sr),
                "total_blocks": int(len(arr) // 256),
                "total_samples": int(len(arr)),
                "duration_s": round(float(len(arr) / sr), 4),
                "raw_wav_relpath": "raw.wav",
                "raw_wav_sha256": sha,
                "stream_quality": {"is_healthy": True, "dropped_blocks": 0},
                "acquisition_mode": "hardware",
                "termination_reason": "completed",
                "processing_profile": {
                    "experiment_type": req.experiment_type or "CLI_IMPORT",
                    "imported_from": req.session_dir,
                },
                "status": "finalized",
            }
            (dest_dir / "session.json").write_text(_json.dumps(meta, indent=2), encoding="utf-8")

        src_manifest = src_dir / "manifest.json"
        if src_manifest.is_file():
            shutil.copy2(src_manifest, dest_dir / "manifest.json")

        return {"status": "imported", "session_id": target_id}

    # ML Research Lab Endpoints
    ml_registry = ResearchModelRegistry()
    ml_service = ResearchInferenceService(registry=ml_registry)
    ml_service.add_allowed_directory(Path(manager.sessions_dir).resolve())

    @app.get("/api/research/ml/models")
    def api_list_research_models() -> list[dict[str, Any]]:
        return [m.to_dict() for m in ml_registry.list_models()]

    @app.get("/api/research/ml/models/{model_id}")
    def api_get_research_model(model_id: str) -> dict[str, Any]:
        m = ml_registry.get_model(model_id)
        if not m:
            raise HTTPException(status_code=404, detail=f"Research model '{model_id}' not found.")
        return m.to_dict()

    @app.post("/api/research/ml/predict")
    async def api_predict_research(req: ResearchPredictRequest) -> dict[str, Any]:
        try:
            return await ml_service.run_patient_murmur_inference(
                file_paths=req.file_paths,
                model_id=req.model_id or "af_murmur_mil_1.0",
                patient_identifier=req.patient_identifier,
                same_subject_attestation=bool(req.same_subject_attestation),
            )
        except SubjectIntegrityError as sie:
            raise HTTPException(status_code=400, detail=str(sie))
        except UnauthorizedPathError as upe:
            raise HTTPException(status_code=400, detail=str(upe))
        except AudioValidationError as ave:
            raise HTTPException(status_code=400, detail=str(ave))
        except ModelUnavailableError as mue:
            raise HTTPException(status_code=503, detail=str(mue))
        except Exception as e:
            # Avoid leaking local drive paths in unexpected exception text
            sanitized = str(e).replace("\\", "/")
            raise HTTPException(status_code=500, detail=f"Research inference failed: {sanitized}")

    # M11B Offline Dual-Branch Research AI Endpoints (Feature Flag OFF by default)
    @app.get("/api/research/ai/status")
    def api_research_ai_status() -> dict[str, Any]:
        return research_ai_runner.get_status_summary()

    @app.post("/api/research/ai/feature-flag")
    def api_research_ai_feature_flag(req: ResearchAIFeatureFlagRequest) -> dict[str, Any]:
        research_ai_runner.set_enabled(req.enabled)
        return research_ai_runner.get_status_summary()

    @app.post("/api/research/ai/import-bundle")
    async def api_research_ai_import_bundle(req: ResearchAIImportBundleRequest) -> dict[str, Any]:
        if "\x00" in req.zip_path or (req.target_root and "\x00" in req.target_root):
            raise HTTPException(status_code=400, detail="Invalid path format: Null bytes detected.")
        try:
            return await asyncio.to_thread(
                research_ai_runner.import_bundle,
                req.zip_path,
                req.target_root,
            )
        except BundleVerificationError as bve:
            raise HTTPException(status_code=400, detail=f"{bve.code}: {bve.message}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Bundle import failed: {str(e).replace(chr(92), '/')}")

    @app.post("/api/research/ai/unload")
    def api_research_ai_unload() -> dict[str, Any]:
        return research_ai_runner.unload_ast()

    @app.post("/api/research/ai/verify-synthetic")
    async def api_research_ai_verify_synthetic(
        req: Optional[ResearchAISyntheticVerifyRequest] = None,
    ) -> dict[str, Any]:
        threads = req.num_threads if req else 2
        try:
            return await asyncio.to_thread(
                research_ai_runner.verify_synthetic_fixture,
                num_threads=threads,
            )
        except FeatureDisabledError as fde:
            raise HTTPException(status_code=403, detail=str(fde))
        except BundleVerificationError as bve:
            raise HTTPException(status_code=400, detail=f"{bve.code}: {bve.message}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Synthetic verification failed: {str(e).replace(chr(92), '/')}")

    @app.post("/api/research/ai/jobs")
    def api_research_ai_submit_job(req: ResearchAIJobRequest) -> dict[str, Any]:
        try:
            resolved_recordings: list[dict[str, Any]] = []
            if req.input_mode == "wav_files":
                paths = req.file_paths or []
                if not paths:
                    raise AudioValidationError("At least one WAV path must be provided for 'wav_files' mode.")
                validated = ml_service.validate_research_ai_paths(
                    paths,
                    same_subject_attestation=bool(req.same_subject_attestation),
                    require_subject_integrity=bool(req.run_ast),
                )
                meta_list = req.recording_metadata or []
                for idx, item in enumerate(validated):
                    meta = meta_list[idx] if idx < len(meta_list) and isinstance(meta_list[idx], dict) else {}
                    resolved_recordings.append(
                        {
                            "file_path": item["file_path"],
                            "recording_id": str(meta.get("recording_id") or item["file_name"]),
                            "auscultation_site": str(meta.get("auscultation_site") or "unspecified"),
                        }
                    )
            elif req.input_mode == "session":
                sid = (req.session_id or "").strip()
                if not sid or not validate_session_id(sid):
                    raise AudioValidationError("Valid session_id is required for 'session' mode.")
                sess_wav = (Path(manager.sessions_dir).resolve() / sid / "raw.wav").resolve()
                if not sess_wav.is_file():
                    raise AudioValidationError(f"Session '{sid}' raw.wav not found.")
                if req.run_ast and not req.same_subject_attestation:
                    raise SubjectIntegrityError(
                        "Explicit same-subject attestation is required when running AST on a recorded session."
                    )
                meta0 = (req.recording_metadata or [{}])[0] if req.recording_metadata else {}
                resolved_recordings.append(
                    {
                        "file_path": str(sess_wav),
                        "recording_id": sid,
                        "auscultation_site": str(meta0.get("auscultation_site") or "session_recording"),
                    }
                )

            rec = research_ai_runner.submit_job(
                input_mode=req.input_mode,
                resolved_recordings=resolved_recordings,
                run_ast=req.run_ast,
                num_threads=req.num_threads,
            )
            return rec.to_dict()
        except FeatureDisabledError as fde:
            raise HTTPException(status_code=403, detail=str(fde))
        except QueueFullError as qfe:
            raise HTTPException(status_code=429, detail=str(qfe))
        except (SubjectIntegrityError, UnauthorizedPathError, AudioValidationError, SignalInputError) as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        except BundleVerificationError as bve:
            raise HTTPException(status_code=400, detail=f"{bve.code}: {bve.message}")

    @app.get("/api/research/ai/jobs/{job_id}")
    def api_research_ai_get_job(job_id: str) -> dict[str, Any]:
        try:
            return research_ai_runner.get_job(job_id).to_dict()
        except JobNotFoundError as jnf:
            raise HTTPException(status_code=404, detail=str(jnf))

    @app.post("/api/research/ai/jobs/{job_id}/cancel")
    def api_research_ai_cancel_job(job_id: str) -> dict[str, Any]:
        try:
            return research_ai_runner.cancel_job(job_id)
        except JobNotFoundError as jnf:
            raise HTTPException(status_code=404, detail=str(jnf))

    @app.get("/api/research/ai/jobs/{job_id}/audio/{variant}")
    def api_research_ai_job_audio(job_id: str, variant: str):
        try:
            wav_path = research_ai_runner.get_job_audio_path(job_id, variant)
            return FileResponse(path=str(wav_path), media_type="audio/wav", filename=f"{job_id}_{variant}.wav")
        except JobNotFoundError as jnf:
            raise HTTPException(status_code=404, detail=str(jnf))
        except SignalInputError as sie:
            raise HTTPException(status_code=400, detail=str(sie))




    # Virtual Integration Bench Endpoints (Software-Only Known-Answer Testing)
    @app.get("/api/bench/scenarios")
    def api_list_bench_scenarios() -> list[dict[str, Any]]:
        runner = VirtualBenchRunner(output_dir="experiments/virtual-bench")
        return runner.list_scenarios()

    @app.post("/api/bench/run")
    def api_run_bench(req: Optional[BenchRunRequest] = None) -> dict[str, Any]:
        scen_id = (req.scenario_id if req else "all") or "all"
        seed = req.seed if req and req.seed is not None else 42
        runner = VirtualBenchRunner(output_dir="experiments/virtual-bench", seed=seed)
        if scen_id == "all":
            report = runner.run_all()
            return report.to_dict()
        else:
            try:
                res = runner.run_scenario(scen_id)
                return res.to_dict()
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))

    @app.get("/api/lab/campaign")
    def api_lab_campaign() -> dict[str, Any]:
        root = Path(manager.sessions_dir).resolve().parent / "lab-rehearsals"
        return {"steps": campaign_steps(), "attempts": list_attempts(root)}

    @app.post("/api/lab/campaign/{step}/rehearse")
    def api_lab_rehearse(step: str) -> dict[str, Any]:
        root = Path(manager.sessions_dir).resolve().parent / "lab-rehearsals"
        if step not in {entry["id"] for entry in campaign_steps()}:
            raise HTTPException(status_code=404, detail="Unknown laboratory step.")
        return run_attempt(root, step)

    @app.get("/api/lab/campaign/export")
    def api_lab_export() -> Response:
        root = Path(manager.sessions_dir).resolve().parent / "lab-rehearsals"
        return Response(export_campaign(root), media_type="application/zip", headers={
            "Content-Disposition": 'attachment; filename="auscultaforge-lab-rehearsal.zip"',
        })

    @app.get("/api/sessions")
    def api_list_sessions() -> list[dict[str, Any]]:
        return list_sessions(manager.sessions_dir)

    @app.get("/api/sessions/{session_id}")
    def api_get_session(session_id: str) -> dict[str, Any]:
        try:
            valid_id = validate_session_id(session_id, manager.sessions_dir)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session ID")
        sess = get_session(valid_id, manager.sessions_dir)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found")
        return sess

    @app.get("/api/sessions/{session_id}/wav")
    def api_get_session_wav(session_id: str):
        try:
            valid_id = validate_session_id(session_id, manager.sessions_dir)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session ID")
        root = Path(manager.sessions_dir).resolve()
        wav_path = root / valid_id / "raw.wav"
        if not wav_path.is_file():
            raise HTTPException(status_code=404, detail="Session audio file not found")
        return FileResponse(
            path=str(wav_path),
            media_type="audio/wav",
            filename=f"{valid_id}.wav",
        )


    @app.get("/api/sessions/{session_id}/verify")
    def api_verify_session(session_id: str) -> dict[str, Any]:
        try:
            valid_id = validate_session_id(session_id, manager.sessions_dir)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session ID")
        return verify_session_integrity(valid_id, manager.sessions_dir)

    @app.get("/api/sessions/{session_id}/manifest")
    def api_get_session_manifest(session_id: str) -> dict[str, Any]:
        try:
            valid_id = validate_session_id(session_id, manager.sessions_dir)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session ID")
        try:
            return export_session_manifest(valid_id, manager.sessions_dir)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="Session not found")

    @app.delete("/api/sessions/{session_id}")
    def api_delete_session(session_id: str) -> dict[str, Any]:
        try:
            valid_id = validate_session_id(session_id, manager.sessions_dir)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session ID")
        deleted = delete_session(valid_id, manager.sessions_dir)
        if not deleted:
            raise HTTPException(status_code=404, detail="Session not found")
        return {"status": "deleted", "session_id": valid_id}

    @app.post("/api/sessions/{session_id}/replay")
    async def api_replay_session(session_id: str) -> dict[str, Any]:
        try:
            valid_id = validate_session_id(session_id, manager.sessions_dir)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session ID")
        sess = get_session(valid_id, manager.sessions_dir)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found")
        try:
            new_state = manager.select_source("session", session_id=valid_id)
        except (ValueError, FileNotFoundError, SessionCorruptedError) as e:
            raise HTTPException(status_code=400, detail=str(e))
        manager.start_stream()
        await manager.broadcast(make_stream_state_message(new_state))
        return {"status": "replaying", "session_id": valid_id, "state": new_state}

    @app.get("/api/sessions/{session_id}/analysis-summary")
    def api_get_session_analysis_summary(session_id: str, max_points: int = 600) -> dict[str, Any]:
        try:
            return analysis.get_session_analysis_summary(session_id, max_waveform_points=max_points)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))

    # Reference Asset Endpoints
    @app.post("/api/analysis/assets", status_code=201)
    async def api_upload_reference_asset(file: UploadFile = File(...)) -> dict[str, Any]:
        try:
            content = await file.read()
            return analysis.import_reference_wav(content, original_filename=file.filename or "reference.wav")
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to process reference audio: {e}")

    @app.get("/api/analysis/assets")
    def api_list_reference_assets() -> list[dict[str, Any]]:
        return analysis.list_reference_assets()

    @app.get("/api/analysis/assets/{asset_id}")
    def api_get_reference_asset(asset_id: str) -> dict[str, Any]:
        asset = analysis.get_reference_asset(asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail=f"Reference asset not found: {asset_id}")
        return asset

    @app.delete("/api/analysis/assets/{asset_id}")
    def api_delete_reference_asset(asset_id: str) -> dict[str, Any]:
        try:
            removed = analysis.delete_reference_asset(asset_id)
            if not removed:
                raise HTTPException(status_code=404, detail=f"Reference asset not found: {asset_id}")
            return {"status": "deleted", "asset_id": asset_id}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    # Comparison Workbench Endpoints
    @app.post("/api/analysis/compare")
    def api_compare_reference_and_capture(req: CompareRequest) -> dict[str, Any]:
        try:
            return analysis.compare_reference_and_capture(
                asset_id=req.asset_id,
                session_id=req.session_id,
                max_waveform_points=req.max_points or 600,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))

    @app.get("/api/analysis/reports")
    def api_list_comparison_reports() -> list[dict[str, Any]]:
        return analysis.list_comparison_reports()

    @app.get("/api/analysis/{analysis_id}")
    def api_get_comparison_report(analysis_id: str) -> dict[str, Any]:
        try:
            report = analysis.get_comparison_report(analysis_id)
            if not report:
                raise HTTPException(status_code=404, detail=f"Comparison report not found: {analysis_id}")
            return report
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.get("/api/analysis/{analysis_id}/export")
    def api_export_comparison_report(analysis_id: str) -> Response:
        try:
            report = analysis.get_comparison_report(analysis_id)
            if not report:
                raise HTTPException(status_code=404, detail=f"Comparison report not found: {analysis_id}")
            content = json.dumps(report, indent=2)
            filename = f"comparison_{analysis_id}.json"
            return Response(
                content=content,
                media_type="application/json",
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"'
                },
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    # Scientific Analysis & System Identification Endpoints
    @app.get("/api/scientific/profiles")
    def api_list_scientific_profiles() -> list[dict[str, Any]]:
        return [p.to_dict() for p in list_analysis_profiles()]

    @app.post("/api/scientific/session/{session_id}/analyze")
    def api_analyze_session_scientific(
        session_id: str,
        req: Optional[ScientificAnalyzeRequest] = None,
    ) -> dict[str, Any]:
        payload = req or ScientificAnalyzeRequest()
        try:
            return analysis.analyze_session_scientific(
                session_id=session_id,
                profile_id=payload.profile_id or "GENERAL_PCG_V1",
                welch_nperseg=payload.welch_nperseg or 2048,
                welch_noverlap=payload.welch_noverlap,
                max_display_points=payload.max_display_points or 600,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))

    @app.post("/api/scientific/system-id")
    def api_run_system_id(req: SystemIdRequest) -> dict[str, Any]:
        cfg = SystemIdConfig(
            nperseg=req.nperseg or 1024,
            noverlap=req.noverlap,
            window=req.window or "hann",
            excited_band_hz=(req.excited_band_min_hz or 20.0, req.excited_band_max_hz or 1000.0),
            energy_threshold_db_rel_max=req.energy_threshold_db_rel_max if req.energy_threshold_db_rel_max is not None else -30.0,
        )
        try:
            return analysis.run_system_id(
                asset_id=req.asset_id,
                session_id=req.session_id,
                config=cfg,
                max_display_points=req.max_display_points or 300,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))

    @app.get("/api/scientific/system-id/reports")
    def api_list_system_id_reports() -> list[dict[str, Any]]:
        return analysis.list_system_id_reports()

    @app.get("/api/scientific/system-id/{analysis_id}")
    def api_get_system_id_report(analysis_id: str) -> dict[str, Any]:
        try:
            report = analysis.get_system_id_report(analysis_id)
            if not report:
                raise HTTPException(status_code=404, detail=f"System identification report not found: {analysis_id}")
            return report
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    # =========================================================================
    # Phantom Reference Playback & System Identification Endpoints
    # =========================================================================

    @app.get("/api/scientific/phantom/templates")
    def api_list_phantom_templates() -> list[dict[str, Any]]:
        return analysis.list_phantom_templates()

    @app.post("/api/scientific/phantom/stimulus/generate")
    def api_generate_phantom_stimulus(req: PhantomStimulusGenerateRequest) -> dict[str, Any]:
        try:
            return analysis.generate_phantom_stimulus(
                stimulus_type=req.stimulus_type,
                duration_s=req.duration_s or 5.0,
                sample_rate_hz=req.sample_rate_hz or 48000,
                amplitude_fs=req.amplitude_fs or 0.8,
                save_as_asset=True if req.save_as_asset is None else req.save_as_asset,
                custom_params=req.custom_params,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.post("/api/scientific/phantom/characterize")
    def api_characterize_phantom(req: PhantomCharacterizeRequest) -> dict[str, Any]:
        try:
            return analysis.characterize_phantom(
                asset_id=req.asset_id,
                session_id=req.session_id,
                template_id=req.template_id or "PHANTOM_LOG_SWEEP_20_500HZ_V1",
                trial_id=req.trial_id,
                output_gain_dbfs=req.output_gain_dbfs if req.output_gain_dbfs is not None else -6.0,
                operator_notes=req.operator_notes or "",
                hardware_status=req.hardware_status or "PENDING_PHYSICAL_MEASUREMENT",
                pipeline_buffer_delay_ms=req.pipeline_buffer_delay_ms if req.pipeline_buffer_delay_ms is not None else 30.0,
                max_display_points=req.max_display_points or 300,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))

    @app.get("/api/scientific/phantom/experiments")
    def api_list_phantom_experiments() -> list[dict[str, Any]]:
        return analysis.list_phantom_experiments()

    @app.get("/api/scientific/phantom/experiments/{trial_id}")
    def api_get_phantom_experiment(trial_id: str) -> dict[str, Any]:
        try:
            exp = analysis.get_phantom_experiment(trial_id)
            if not exp:
                raise HTTPException(status_code=404, detail=f"Phantom experiment not found: {trial_id}")
            return exp
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    # =========================================================================
    # Springer LR-HSMM Segmentation Endpoints
    # =========================================================================

    @app.get("/api/scientific/segmentation/models")
    def api_list_segmentation_models() -> list[dict[str, Any]]:
        return analysis.list_segmentation_models()

    @app.post("/api/scientific/segmentation/segment")
    def api_segment_session(req: SegmentationSegmentRequest) -> dict[str, Any]:
        try:
            return analysis.run_segmentation(
                session_id=req.session_id,
                model_id=req.model_id,
                profile_id=req.profile_id or "SPRINGER_PHYSIONET_REFERENCE_V1",
                max_display_points=req.max_display_points or 600,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))

    @app.get("/api/scientific/segmentation/reports")
    def api_list_segmentation_reports() -> list[dict[str, Any]]:
        return analysis.list_segmentation_reports()

    @app.get("/api/scientific/segmentation/{analysis_id}")
    def api_get_segmentation_report(analysis_id: str) -> dict[str, Any]:
        try:
            report = analysis.get_segmentation_report(analysis_id)
            if not report:
                raise HTTPException(status_code=404, detail=f"Segmentation report not found: {analysis_id}")
            return report
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.get("/api/scientific/validation/benchmarks")
    def api_list_validation_benchmarks() -> list[dict[str, Any]]:
        return analysis.list_validation_benchmarks()

    @app.get("/api/scientific/validation/benchmarks/{benchmark_id}")
    def api_get_validation_benchmark(benchmark_id: str) -> dict[str, Any]:
        try:
            report = analysis.get_validation_benchmark(benchmark_id)
            if not report:
                raise HTTPException(status_code=404, detail=f"Validation benchmark not found: {benchmark_id}")
            return report
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    # =========================================================================
    # Advisor Metrology Automation Endpoints (Sprint 08)
    # =========================================================================

    @app.get("/api/scientific/metrology/template")
    def api_get_metrology_template() -> dict[str, Any]:
        return analysis.get_metrology_template()

    @app.post("/api/scientific/metrology/run")
    def api_run_metrology_experiment(req: MetrologyRunRequest) -> dict[str, Any]:
        try:
            return analysis.run_metrology_experiment(req.config)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Metrology execution failed: {e}")

    @app.get("/api/scientific/metrology/reports")
    def api_list_metrology_reports() -> list[dict[str, Any]]:
        return analysis.list_metrology_reports()

    @app.get("/api/scientific/metrology/reports/{report_id}")
    def api_get_metrology_report(report_id: str) -> dict[str, Any]:
        try:
            report = analysis.get_metrology_report(report_id)
            if not report:
                raise HTTPException(status_code=404, detail=f"Metrology report not found: {report_id}")
            return report
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.get("/api/scientific/metrology/reports/{report_id}/csv")
    def api_get_metrology_csv(report_id: str) -> Response:
        try:
            csv_data = analysis.get_metrology_summary_csv(report_id)
            if csv_data is None:
                raise HTTPException(status_code=404, detail=f"CSV summary not found for report: {report_id}")
            return Response(content=csv_data, media_type="text/csv")
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.get("/api/scientific/metrology/reports/{report_id}/markdown")
    def api_get_metrology_markdown(report_id: str) -> Response:
        try:
            md_data = analysis.get_metrology_summary_markdown(report_id)
            if md_data is None:
                raise HTTPException(status_code=404, detail=f"Markdown report not found for: {report_id}")
            return Response(content=md_data, media_type="text/markdown")
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.post("/api/stream/start")
    async def api_start_stream() -> dict[str, Any]:
        manager.start_stream()
        st = manager.get_state_dict()
        await manager.broadcast(make_stream_state_message(st))
        return st

    @app.post("/api/stream/pause")
    async def api_pause_stream() -> dict[str, Any]:
        manager.pause_stream()
        st = manager.get_state_dict()
        await manager.broadcast(make_stream_state_message(st))
        return st

    @app.post("/api/stream/stop")
    async def api_stop_stream() -> dict[str, Any]:
        manager.stop_stream()
        st = manager.get_state_dict()
        await manager.broadcast(make_stream_state_message(st))
        return st

    @app.post("/api/stream/filter")
    async def api_set_filter(req: FilterRequest) -> dict[str, Any]:
        try:
            st = manager.set_filter(preset=req.preset, low_hz=req.low_hz, high_hz=req.high_hz)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        await manager.broadcast(make_stream_state_message(st))
        return st

    @app.post("/api/stream/source")
    async def api_set_source(req: SourceRequest) -> dict[str, Any]:
        try:
            st = manager.select_source(req.source_type, path=req.path, session_id=req.session_id)
        except (ValueError, FileNotFoundError) as e:
            raise HTTPException(status_code=400, detail=str(e))
        await manager.broadcast(make_stream_state_message(st))
        return st

    MAX_WAV_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB upper bound
    MAX_FILENAME_LENGTH = 255

    @app.post("/api/stream/upload_source_wav")
    async def api_upload_source_wav(file: UploadFile = File(...)) -> dict[str, Any]:
        """Upload a local PCG WAV file and select it as the active realtime_wav replay source.

        Preserves original sampling rate (e.g. 2 kHz, 4 kHz), exact byte content, and SHA-256 hash.
        Connects local audition files to the backend DSP streaming pipeline, live Welch spectrogram,
        and session recording.

        Enforces:
        - Bounded streaming read up to 50 MB (HTTP 413 if exceeded)
        - Clean filename sanitization (max 255 chars)
        - Strict validation of mono PCM16 or Float32 WAV encoding
        - Sample rate validity (100 Hz <= fs <= 192000 Hz)
        - Absence of NaN or Infinite values in floating-point audio
        - Atomic file staging with cleanup of temporary or corrupted files on failure
        """
        if not file.filename:
            raise HTTPException(status_code=400, detail="Filename missing")

        raw_filename = Path(file.filename).name.strip()
        if not raw_filename:
            raise HTTPException(status_code=400, detail="Filename cannot be empty")
        if len(raw_filename) > MAX_FILENAME_LENGTH:
            raise HTTPException(
                status_code=400,
                detail=f"Filename exceeds maximum length of {MAX_FILENAME_LENGTH} characters",
            )

        # Bounded read to avoid memory exhaustion
        content_buf = bytearray()
        chunk_size = 64 * 1024  # 64 KB chunks
        while True:
            chunk = await file.read(chunk_size)
            if not chunk:
                break
            content_buf.extend(chunk)
            if len(content_buf) > MAX_WAV_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"File exceeds maximum permitted size of {MAX_WAV_UPLOAD_BYTES // (1024 * 1024)} MB",
                )

        content = bytes(content_buf)
        if len(content) < 44:
            raise HTTPException(
                status_code=400,
                detail="Invalid WAV file: data empty or shorter than standard 44-byte RIFF/WAV header",
            )

        import io
        import math
        import re
        import uuid
        import numpy as np
        from scipy.io import wavfile

        try:
            buf = io.BytesIO(content)
            fs, data = wavfile.read(buf)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Corrupt or unsupported WAV format: {e}")

        if not (isinstance(fs, (int, float, np.integer, np.floating)) and math.isfinite(float(fs)) and 100 <= fs <= 192000):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid sample rate: {fs} Hz. Supported range is 100 Hz to 192000 Hz.",
            )

        # Enforce supported data encodings: mono PCM16 or Float32
        if data.dtype not in (np.int16, np.float32):
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported audio encoding: {data.dtype}. Only mono PCM 16-bit (int16) and 32-bit floating-point (float32) WAV files are supported.",
            )

        if data.ndim > 1:
            if data.ndim == 2 and data.shape[1] == 1:
                data = data.squeeze(axis=1)
            else:
                raise HTTPException(
                    status_code=400,
                    detail="Stereo or multichannel audio is not supported. Please provide a mono WAV file.",
                )

        # Floating-point signal sanity check (NaN / Inf)
        if np.issubdtype(data.dtype, np.floating):
            if not np.all(np.isfinite(data)):
                raise HTTPException(
                    status_code=400,
                    detail="Audio signal contains invalid NaN or Infinite values.",
                )

        if len(data) < 16:
            raise HTTPException(
                status_code=400,
                detail=f"Audio signal too short: {len(data)} samples (min 16 required)",
            )

        sha256_hash = hashlib.sha256(content).hexdigest()
        clean_name = re.sub(r"[^a-zA-Z0-9_.-]", "_", raw_filename)
        if not clean_name.lower().endswith(".wav"):
            clean_name += ".wav"

        # Staged atomic file write in assets_dir
        analysis.assets_dir.mkdir(parents=True, exist_ok=True)
        target_path = analysis.assets_dir / f"stream_{sha256_hash[:12]}_{clean_name}"
        temp_path = analysis.assets_dir / f"upload_tmp_{uuid.uuid4().hex[:12]}_{clean_name}"
        created_fresh = False

        if not target_path.exists():
            try:
                temp_path.write_bytes(content)
                temp_path.replace(target_path)
                created_fresh = True
            except Exception as e:
                if temp_path.exists():
                    try:
                        temp_path.unlink()
                    except Exception:
                        pass
                raise HTTPException(status_code=500, detail=f"Failed to save uploaded file: {e}")

        # Activate realtime_wav in stream manager
        try:
            st = manager.select_source("realtime_wav", path=str(target_path))
        except Exception as e:
            if created_fresh and target_path.exists():
                try:
                    target_path.unlink()
                except Exception:
                    pass
            raise HTTPException(status_code=500, detail=f"Failed to activate source: {e}")

        await manager.broadcast(make_stream_state_message(st))
        return {
            "status": "ok",
            "source_type": "realtime_wav",
            "path": str(target_path),
            "filename": clean_name,
            "sha256": sha256_hash,
            "sample_rate_hz": int(fs),
            "total_samples": int(len(data)),
            "duration_s": round(float(len(data) / fs), 4),
            "stream_state": st,
        }


    @app.post("/api/recording/start")
    async def api_start_recording(req: RecordingStartRequest) -> dict[str, Any]:
        try:
            sid = manager.start_recording(
                source_label=req.source,
                experiment_type=req.experiment_type,
                notes=req.notes,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        rec_msg = make_recording_state_message(
            is_recording=True,
            session_id=sid,
            elapsed_seconds=0.0,
            samples_recorded=0,
            blocks_recorded=0,
            source=manager.active_source_name,
            sample_rate_hz=manager.sample_rate_hz,
        )
        await manager.broadcast(rec_msg)
        return {"session_id": sid, "status": "recording_started"}

    @app.post("/api/recording/stop")
    async def api_stop_recording() -> dict[str, Any]:
        meta = manager.stop_recording()
        rec_msg = make_recording_state_message(
            is_recording=False,
            session_id=meta.session_id,
            elapsed_seconds=meta.duration_s,
            samples_recorded=meta.total_samples,
            blocks_recorded=meta.total_blocks,
            source=meta.source,
            sample_rate_hz=meta.sample_rate_hz,
        )
        await manager.broadcast(rec_msg)
        return meta.to_dict()

    # =========================================================================
    # Engineering Diagnostics & Flight Recorder Endpoints
    # =========================================================================

    @app.get("/api/diagnostics/catalog")
    def api_get_fault_catalog() -> list[dict[str, Any]]:
        return [f.to_dict() for f in list_all_faults()]

    @app.get("/api/diagnostics/events")
    def api_get_diagnostic_events(
        limit: int = 100,
        subsystem: Optional[str] = None,
        severity: Optional[str] = None,
        fault_code: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        fr = get_flight_recorder()
        sub_enum = None
        if subsystem:
            try:
                sub_enum = Subsystem(subsystem.upper())
            except ValueError:
                pass
        sev_enum = None
        if severity:
            try:
                sev_enum = Severity(severity.upper())
            except ValueError:
                pass

        events = fr.get_recent_events(
            limit=limit,
            subsystem=sub_enum,
            severity=sev_enum,
            fault_code=fault_code,
            session_id=session_id,
        )
        return [e.to_dict() for e in events]

    @app.get("/api/diagnostics/active-faults")
    def api_get_active_faults() -> list[dict[str, Any]]:
        fr = get_flight_recorder()
        return [e.to_dict() for e in fr.get_active_faults()]

    @app.get("/api/diagnostics/correlation")
    def api_get_correlation_report() -> dict[str, Any]:
        fr = get_flight_recorder()
        doctor = UsbDiscoveryDoctor(flight_recorder=fr)
        usb_ports = doctor.scan_ports()
        current_port = usb_ports[0].port_name if usb_ports else None
        engine = RootCauseCorrelationEngine(flight_recorder=fr)
        dev_state = manager.device_runtime.get_state_dict()
        is_conn = dev_state.get("state") in ("ready", "streaming")
        report = engine.evaluate_incidents(
            current_port=current_port,
            is_device_connected=is_conn,
            is_streaming=manager.is_streaming,
            is_recording=bool(manager.recorder.is_recording),
        )
        return report.to_dict()

    @app.get("/api/diagnostics/usb/scan")
    def api_scan_usb_ports() -> list[dict[str, Any]]:
        fr = get_flight_recorder()
        doctor = UsbDiscoveryDoctor(flight_recorder=fr)
        descriptors = doctor.scan_ports()
        return [d.to_dict() for d in descriptors]

    @app.post("/api/diagnostics/fault/inject")
    def api_inject_fault(req: FaultInjectRequest) -> dict[str, Any]:
        fr = get_flight_recorder()
        lab = FaultInjectionLab(journal=fr)
        try:
            res = lab.run_scenario(req.scenario_id)
            return {
                "scenario_id": res.scenario_id,
                "name": res.name,
                "target_fault_code": res.target_fault_code,
                "passed": res.passed,
                "diagnostic_message": res.diagnostic_message,
                "emitted_event_id": res.emitted_event_id,
                "severity": res.severity.value,
                "subsystem": res.subsystem.value,
            }
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.post("/api/diagnostics/fault/resolve")
    def api_resolve_fault(req: FaultResolveRequest) -> dict[str, Any]:
        fr = get_flight_recorder()
        resolved_count = fr.resolve_fault(req.fault_code, req.resolution_message)
        return {"fault_code": req.fault_code, "resolved_count": resolved_count}

    @app.post("/api/diagnostics/export")
    def api_export_diagnostics_bundle() -> FileResponse:
        fr = get_flight_recorder()
        doctor = UsbDiscoveryDoctor(flight_recorder=fr)
        ports = doctor.scan_ports()
        exporter = DiagnosticsSupportBundleExporter(flight_recorder=fr)
        export_dir = Path("experiments/diagnostics-bundles")
        export_dir.mkdir(parents=True, exist_ok=True)
        zip_path = exporter.create_bundle(
            output_dir=export_dir,
            device_runtime_state=manager.device_runtime.get_state_dict(),
            device_stats=manager.device_runtime.stats.to_dict(),
            usb_descriptors=[p.to_dict() for p in ports],
        )
        if not zip_path.exists():
            raise HTTPException(status_code=500, detail="Failed to create diagnostics bundle")
        return FileResponse(
            path=str(zip_path),
            filename=zip_path.name,
            media_type="application/zip",
        )

    # WebSocket Real-Time Ingestion & Command Endpoint
    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        origin = websocket.headers.get("origin")
        # Validate WebSocket Origin if present (allows test clients/headless tools while guarding browsers)
        if origin and origin not in origins:
            await websocket.close(code=1008)  # 1008: Policy Violation
            return

        if auth_token:
            token = websocket.query_params.get("token") or websocket.headers.get("x-auscultaforge-auth")
            if token != auth_token:
                await websocket.close(code=1008, reason="Unauthorized")
                return

        await websocket.accept()
        manager.register_client(websocket)

        try:
            # Send initial hello & state message
            hello = make_hello_message(
                capabilities=manager.get_capabilities(),
                state=manager.get_state_dict(),
                device_state=manager.device_runtime.get_state_dict(),
            )
            await websocket.send_json(hello)
            await websocket.send_json(make_device_state_message(manager.device_runtime.get_state_dict()))

            while True:
                data = await websocket.receive_json()
                action = data.get("action") or data.get("type")

                if action in ("start_stream", "resume_stream"):
                    manager.start_stream()
                    await manager.broadcast(make_stream_state_message(manager.get_state_dict()))

                elif action == "pause_stream":
                    manager.pause_stream()
                    await manager.broadcast(make_stream_state_message(manager.get_state_dict()))

                elif action == "stop_stream":
                    manager.stop_stream()
                    await manager.broadcast(make_stream_state_message(manager.get_state_dict()))

                elif action == "set_filter":
                    preset = data.get("preset")
                    low_hz = data.get("low_hz")
                    high_hz = data.get("high_hz")
                    st = manager.set_filter(preset=preset, low_hz=low_hz, high_hz=high_hz)
                    await manager.broadcast(make_stream_state_message(st))

                elif action == "select_source":
                    try:
                        st = manager.select_source(
                            source_type=data.get("source_type", "none"),
                            path=data.get("path"),
                            session_id=data.get("session_id"),
                        )
                        await manager.broadcast(make_stream_state_message(st))
                    except Exception as e:
                        await websocket.send_json(make_error_message(str(e), "SOURCE_SELECTION_FAILED"))

                elif action == "start_recording":
                    try:
                        source_label = data.get("source")
                        sid = manager.start_recording(
                            source_label=source_label,
                            experiment_type=data.get("experiment_type"),
                            notes=data.get("notes"),
                        )
                        rec_msg = make_recording_state_message(
                            is_recording=True,
                            session_id=sid,
                            elapsed_seconds=0.0,
                            samples_recorded=0,
                            blocks_recorded=0,
                            source=manager.active_source_name,
                            sample_rate_hz=manager.sample_rate_hz,
                        )
                        await manager.broadcast(rec_msg)
                    except Exception as e:
                        await websocket.send_json(make_error_message(str(e), "RECORDING_START_FAILED"))

                elif action == "stop_recording":
                    try:
                        meta = manager.stop_recording()
                        rec_msg = make_recording_state_message(
                            is_recording=False,
                            session_id=meta.session_id,
                            elapsed_seconds=meta.duration_s,
                            samples_recorded=meta.total_samples,
                            blocks_recorded=meta.total_blocks,
                            source=meta.source,
                            sample_rate_hz=meta.sample_rate_hz,
                        )
                        await manager.broadcast(rec_msg)
                    except Exception as e:
                        await websocket.send_json(make_error_message(str(e), "RECORDING_STOP_FAILED"))

                elif action == "get_device_state":
                    await websocket.send_json(make_device_state_message(manager.device_runtime.get_state_dict()))

                elif action == "get_device_stats":
                    await websocket.send_json(make_device_stats_message(manager.device_runtime.stats.to_dict()))

                elif action == "get_device_events":
                    limit = data.get("limit", 50)
                    events = manager.device_runtime.event_log.get_recent(limit=limit)
                    await websocket.send_json({"type": "device_events", "events": events})

                elif action == "poll_device":
                    candidates = manager.device_runtime.discovery_provider.poll_candidates()
                    manager.device_runtime.event_log.log(
                        "DEVICE_SCAN_EXECUTED",
                        f"Hardware discovery scan executed ({len(candidates)} candidate devices detected)",
                        severity="info",
                        metadata={"candidate_count": len(candidates)},
                    )
                    st = manager.device_runtime.get_state_dict()
                    await websocket.send_json(make_device_state_message(st))
                    await manager.broadcast(make_device_state_message(st))

                elif action == "disconnect_device":
                    if manager.device_runtime.state in (DeviceState.READY, DeviceState.STREAMING):
                        manager.handle_device_disconnect("User requested device disconnect via WebSocket")
                        await manager.broadcast(make_device_state_message(manager.device_runtime.get_state_dict()))
                    else:
                        await websocket.send_json(make_device_state_message(manager.device_runtime.get_state_dict()))

                elif action == "ping":
                    await websocket.send_json({"type": "pong", "time": time.time()})

        except WebSocketDisconnect:
            pass
        finally:
            manager.unregister_client(websocket)

    return app
