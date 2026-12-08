import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Download,
  FileAudio,
  HardDrive,
  Info,
  Play,
  RefreshCw,
  ShieldAlert,
  Square,
  Trash2,
  Volume2,
} from 'lucide-react';
import { bridgeClient, SessionItem } from '../api/bridgeClient';
import {
  ResearchAIJobResponse,
  ResearchAIStatus,
  ResearchAISyntheticVerificationResult,
  ResearchModelInfo,
} from '../types';
import {
  RESEARCH_AI_MANDATORY_LABELS,
  formatProcessingModeLabel,
  getSourceDistinctionBanner,
} from './researchAiLabels';

interface ResearchDualBranchPanelProps {
  backendConnected: boolean;
  models: ResearchModelInfo[];
  onRefreshModels: () => void;
  addToast?: (message: string, type?: 'info' | 'success' | 'warning' | 'error') => void;
}

const DEFAULT_ZIP_PATH = 'C:\\Dev\\AuscultaForge_Artifacts\\auscultaforge_research_models_v1.zip';

export const ResearchDualBranchPanel: React.FC<ResearchDualBranchPanelProps> = ({
  backendConnected,
  models,
  onRefreshModels,
  addToast,
}) => {
  const [status, setStatus] = useState<ResearchAIStatus | null>(null);
  const [loadingStatus, setLoadingStatus] = useState<boolean>(false);
  const [togglingFlag, setTogglingFlag] = useState<boolean>(false);
  const [zipPathInput, setZipPathInput] = useState<string>(DEFAULT_ZIP_PATH);
  const [importingBundle, setImportingBundle] = useState<boolean>(false);

  // Job inputs
  const [inputMode, setInputMode] = useState<'synthetic_fixture' | 'wav_files' | 'session'>('synthetic_fixture');
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [selectedSessionId, setSelectedSessionId] = useState<string>('');
  const [wavPathInput, setWavPathInput] = useState<string>('');
  const [wavPaths, setWavPaths] = useState<string[]>([]);
  const [sameSubjectAttestation, setSameSubjectAttestation] = useState<boolean>(false);
  const [runAst, setRunAst] = useState<boolean>(false);
  const [numThreads, setNumThreads] = useState<number>(2);

  // Active job & results
  const [activeJob, setActiveJob] = useState<ResearchAIJobResponse | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);
  const [parityResult, setParityResult] = useState<ResearchAISyntheticVerificationResult | null>(null);
  const [verifyingParity, setVerifyingParity] = useState<boolean>(false);

  // Audio comparison URLs
  const [rawAudioUrl, setRawAudioUrl] = useState<string | null>(null);
  const [processedAudioUrl, setProcessedAudioUrl] = useState<string | null>(null);
  const waveformCanvasRef = useRef<HTMLCanvasElement | null>(null);

  const bundleModelIds = [
    'af_heartqc_v1',
    'af_heartclean_v1',
    'af_heartseg_tcn_v1',
    'af_ast_research_seed51_v1',
  ];
  const bundleModels = models.filter((m) => bundleModelIds.includes(m.model_id));

  const refreshStatus = async () => {
    if (!backendConnected) return;
    setLoadingStatus(true);
    try {
      const s = await bridgeClient.getResearchAIStatus();
      setStatus(s);
    } catch (err) {
      console.error('Failed to fetch Research AI status', err);
    } finally {
      setLoadingStatus(false);
    }
  };

  useEffect(() => {
    if (!backendConnected) return;
    refreshStatus();
    bridgeClient.fetchSessions().then((list) => {
      setSessions(list);
      if (list.length > 0 && !selectedSessionId) {
        setSelectedSessionId(list[0].session_id);
      }
    });
  }, [backendConnected]);

  // Poll running/queued job
  useEffect(() => {
    if (!activeJob || (activeJob.status !== 'QUEUED' && activeJob.status !== 'RUNNING')) {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const updated = await bridgeClient.getResearchAIJob(activeJob.job_id);
        setActiveJob(updated);
        if (updated.status !== 'QUEUED' && updated.status !== 'RUNNING') {
          window.clearInterval(timer);
          refreshStatus();
        }
      } catch (err) {
        console.error('Job polling failed', err);
      }
    }, 350);
    return () => window.clearInterval(timer);
  }, [activeJob?.job_id, activeJob?.status]);

  // Fetch temporary raw & processed WAV blobs when job completes
  useEffect(() => {
    let cancelled = false;
    let localRawUrl: string | null = null;
    let localProcUrl: string | null = null;

    const cleanupUrls = () => {
      if (localRawUrl) URL.revokeObjectURL(localRawUrl);
      if (localProcUrl) URL.revokeObjectURL(localProcUrl);
    };

    if (activeJob?.status === 'COMPLETED' && activeJob.has_audio_comparison) {
      (async () => {
        const [rawBlob, procBlob] = await Promise.all([
          bridgeClient.getResearchAIJobAudioBlob(activeJob.job_id, 'raw'),
          bridgeClient.getResearchAIJobAudioBlob(activeJob.job_id, 'processed'),
        ]);
        if (cancelled) return;
        if (rawBlob) {
          localRawUrl = URL.createObjectURL(rawBlob);
          setRawAudioUrl(localRawUrl);
        } else {
          setRawAudioUrl(null);
        }
        if (procBlob) {
          localProcUrl = URL.createObjectURL(procBlob);
          setProcessedAudioUrl(localProcUrl);
        } else {
          setProcessedAudioUrl(null);
        }
      })();
    } else {
      setRawAudioUrl(null);
      setProcessedAudioUrl(null);
    }

    return () => {
      cancelled = true;
      cleanupUrls();
    };
  }, [activeJob?.job_id, activeJob?.status, activeJob?.has_audio_comparison]);

  // Draw distinct Raw vs Processed waveforms with S1/S2 timestamp overlays
  useEffect(() => {
    const canvas = waveformCanvasRef.current;
    const res = activeJob?.result;
    if (!canvas || !res) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const width = canvas.width;
    const height = canvas.height;
    ctx.clearRect(0, 0, width, height);

    // Background
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(0, 0, width, height);

    const duration = Math.max(res.summary.duration_s, 0.1);
    const toX = (t: number) => (t / duration) * width;

    // Draw S1 (emerald) & S2 (amber) timestamp overlay bands across both tracks
    for (const iv of res.segmentation_intervals) {
      if (iv.state_name !== 'S1' && iv.state_name !== 'S2') continue;
      const x0 = toX(iv.start_s);
      const x1 = Math.max(x0 + 1, toX(iv.end_s));
      ctx.fillStyle = iv.state_name === 'S1' ? 'rgba(16, 185, 129, 0.18)' : 'rgba(245, 158, 11, 0.18)';
      ctx.fillRect(x0, 0, x1 - x0, height);
    }

    // Center divider between Raw (top) and Processed (bottom)
    const midY = height / 2;
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.35)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, midY);
    ctx.lineTo(width, midY);
    ctx.stroke();

    const drawTrack = (
      points: { time_s: number[]; amplitude: number[] },
      centerY: number,
      trackHalfH: number,
      strokeColor: string
    ) => {
      const times = points.time_s;
      const amps = points.amplitude;
      if (!times.length) return;
      let maxAbs = 1e-6;
      for (let i = 0; i < amps.length; i++) {
        const v = Math.abs(amps[i]);
        if (v > maxAbs) maxAbs = v;
      }
      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      for (let i = 0; i < times.length; i++) {
        const x = toX(times[i]);
        const y = centerY - (amps[i] / maxAbs) * (trackHalfH * 0.85);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    };

    drawTrack(res.waveforms.raw, height * 0.25, height * 0.22, '#60a5fa');
    drawTrack(res.waveforms.processed, height * 0.75, height * 0.22, '#34d399');

    // Track labels
    ctx.font = '11px monospace';
    ctx.fillStyle = '#93c5fd';
    ctx.fillText('RAW 2 kHz (Original Preserved)', 10, 16);
    ctx.fillStyle = '#6ee7b7';
    ctx.fillText('PROCESSED / QC-ROUTED 2 kHz', 10, midY + 16);
  }, [activeJob?.result]);

  const handleToggleFeatureFlag = async (next: boolean) => {
    setTogglingFlag(true);
    setJobError(null);
    try {
      const updated = await bridgeClient.setResearchAIFeatureFlag(next);
      setStatus(updated);
      addToast?.(
        next ? 'Research AI feature enabled for this session (Non-Clinical).' : 'Research AI feature disabled.',
        'info'
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setJobError(msg);
    } finally {
      setTogglingFlag(false);
    }
  };

  const handleImportBundle = async () => {
    if (!zipPathInput.trim()) return;
    setImportingBundle(true);
    setJobError(null);
    try {
      await bridgeClient.importResearchAIBundle(zipPathInput.trim());
      await refreshStatus();
      onRefreshModels();
      addToast?.('Private research model bundle verified and imported offline.', 'success');
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setJobError(msg);
      addToast?.(`Bundle import failed: ${msg}`, 'error');
    } finally {
      setImportingBundle(false);
    }
  };

  const handleRunJob = async () => {
    setJobError(null);
    try {
      const req =
        inputMode === 'synthetic_fixture'
          ? { input_mode: 'synthetic_fixture' as const, run_ast: runAst, num_threads: numThreads }
          : inputMode === 'session'
          ? {
              input_mode: 'session' as const,
              session_id: selectedSessionId,
              run_ast: runAst,
              num_threads: numThreads,
              same_subject_attestation: sameSubjectAttestation,
            }
          : {
              input_mode: 'wav_files' as const,
              file_paths: wavPaths,
              run_ast: runAst,
              num_threads: numThreads,
              same_subject_attestation: sameSubjectAttestation,
            };
      const job = await bridgeClient.submitResearchAIJob(req);
      setActiveJob(job);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setJobError(msg);
      addToast?.(msg, 'error');
    }
  };

  const handleCancelJob = async () => {
    if (!activeJob) return;
    try {
      const updated = await bridgeClient.cancelResearchAIJob(activeJob.job_id);
      setActiveJob(updated);
      addToast?.('Cancellation requested for Research AI job.', 'warning');
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setJobError(msg);
    }
  };

  const handleVerifySynthetic = async () => {
    setVerifyingParity(true);
    setJobError(null);
    try {
      const res = await bridgeClient.verifyResearchAISynthetic(numThreads);
      setParityResult(res);
      await refreshStatus();
      addToast?.(
        res.passed ? 'Synthetic fixture parity check PASSED.' : 'Synthetic fixture parity check FAILED.',
        res.passed ? 'success' : 'error'
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setJobError(msg);
    } finally {
      setVerifyingParity(false);
    }
  };

  const handleUnloadAst = async () => {
    try {
      await bridgeClient.unloadResearchAIAst();
      await refreshStatus();
      addToast?.('AST encoder unloaded from memory.', 'info');
    } catch (err) {
      console.error('Unload failed', err);
    }
  };

  const addWavPath = () => {
    const trimmed = wavPathInput.trim();
    if (!trimmed) return;
    if (wavPaths.length >= 8) return;
    setWavPaths([...wavPaths, trimmed]);
    setWavPathInput('');
  };

  const isRunning = activeJob?.status === 'QUEUED' || activeJob?.status === 'RUNNING';
  const result = activeJob?.result ?? null;
  const sourceBanner = result ? getSourceDistinctionBanner(result.is_synthetic_fixture) : null;

  return (
    <div className="flex flex-col gap-5">
      {/* Feature Flag Status & Opt-In Banner */}
      <div
        className="rounded-xl border p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        style={{
          backgroundColor: 'var(--surface-card)',
          borderColor: status?.feature_enabled ? 'var(--status-success)' : 'var(--border-strong)',
        }}
      >
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2 font-mono-code text-xs font-bold">
            <Cpu size={15} className="text-[var(--accent-oxblood)]" />
            <span>
              {status?.feature_enabled
                ? 'M11B Offline Research AI Enabled (Non-Clinical)'
                : RESEARCH_AI_MANDATORY_LABELS.FEATURE_FLAG_OFF_TITLE}
            </span>
            <span className="px-2 py-0.5 rounded text-[10px] border border-[var(--border-subtle)] bg-[var(--surface-muted)]">
              Default: OFF
            </span>
          </div>
          <p className="text-xs text-[var(--on-surface-variant)]">
            Development-only CPU models (HeartQC, HeartClean, HeartSeg, optional AST Seed 51). Preserves original
            WAVs and isolates execution from live capture.
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            id="btn-toggle-research-ai-flag"
            disabled={!backendConnected || togglingFlag}
            onClick={() => handleToggleFeatureFlag(!status?.feature_enabled)}
            className={`px-3.5 py-2 rounded-lg font-mono-code text-xs font-bold cursor-pointer border transition-colors ${
              status?.feature_enabled
                ? 'bg-[var(--surface-muted)] text-[var(--on-surface)] border-[var(--border-strong)] hover:opacity-85'
                : 'bg-[var(--accent-oxblood)] text-white border-[var(--accent-oxblood)] hover:opacity-90'
            } disabled:opacity-50`}
          >
            {status?.feature_enabled ? 'Disable Research AI' : 'Enable Research AI'}
          </button>
          <button
            onClick={refreshStatus}
            disabled={!backendConnected || loadingStatus}
            className="p-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-muted)] cursor-pointer hover:opacity-80"
            title="Refresh Research AI Status"
          >
            <RefreshCw size={14} className={loadingStatus ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {/* Bundle Provenance & Dependency Status Card */}
      <div
        className="rounded-xl border p-4 flex flex-col gap-3"
        style={{ backgroundColor: 'var(--surface-card)', borderColor: 'var(--border-subtle)' }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <HardDrive size={15} className="text-[var(--accent-metal)]" />
            <h3 className="font-serif-display text-base font-semibold text-[var(--on-surface)]">
              Private Offline Bundle &amp; Model Status
            </h3>
          </div>
          <div className="flex items-center gap-2 font-mono-code text-[11px]">
            <span
              className={`px-2 py-0.5 rounded border font-bold ${
                status?.bundle_verified
                  ? 'bg-[var(--status-success)]/15 text-[var(--status-success)] border-[var(--status-success)]/40'
                  : 'bg-[var(--status-warning)]/15 text-[var(--status-warning)] border-[var(--status-warning)]/40'
              }`}
            >
              {status?.bundle_verified ? 'SHA-256 VERIFIED OFFLINE' : 'BUNDLE MISSING OR UNVERIFIED'}
            </span>
            {status?.ast_loaded && (
              <button
                onClick={handleUnloadAst}
                className="px-2.5 py-0.5 rounded border border-[var(--border-strong)] bg-[var(--surface-muted)] text-[var(--on-surface)] hover:opacity-80 flex items-center gap-1 cursor-pointer"
                title="Free ~345 MB AST weights from memory"
              >
                <Trash2 size={11} />
                <span>Unload AST RAM</span>
              </button>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2 font-mono-code text-[11px] p-2.5 rounded-lg bg-[var(--surface-muted)] border border-[var(--border-subtle)]">
          <div>
            <span className="text-[var(--on-surface-variant)]">Bundle Version: </span>
            <strong className="text-[var(--on-surface)]">{status?.bundle_version || 'Not installed'}</strong>
          </div>
          <div>
            <span className="text-[var(--on-surface-variant)]">Manifest SHA-256: </span>
            <strong className="text-[var(--on-surface)]">
              {status?.manifest_sha256 ? `${status.manifest_sha256.slice(0, 16)}...` : 'N/A'}
            </strong>
          </div>
          <div className="truncate">
            <span className="text-[var(--on-surface-variant)]">Storage Path: </span>
            <span className="text-[var(--on-surface)]">{status?.bundle_dir || 'Unavailable'}</span>
          </div>
          <div>
            <span className="text-[var(--on-surface-variant)]">Dependencies: </span>
            <strong className={status?.dependencies.ready ? 'text-[var(--status-success)]' : 'text-[var(--status-danger)]'}>
              {status?.dependencies.ready
                ? `torch ${status.dependencies.versions.torch ?? ''} · transformers ${status.dependencies.versions.transformers ?? ''}`
                : `Missing: ${status?.dependencies.missing.join(', ') || 'Unknown'}`}
            </strong>
          </div>
        </div>

        {status?.bundle_error && (
          <div className="p-2.5 rounded-lg border border-[var(--status-warning)]/40 bg-[var(--status-warning)]/10 text-xs font-mono-code text-[var(--status-warning)] flex items-center gap-2">
            <AlertTriangle size={14} className="shrink-0" />
            <span>{status.bundle_error}</span>
          </div>
        )}

        {/* Per-model availability pills */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 font-mono-code text-[11px]">
          {bundleModels.map((m) => (
            <div
              key={m.model_id}
              className="p-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-muted)] flex flex-col gap-1"
            >
              <div className="flex items-center justify-between gap-1">
                <strong className="truncate text-[var(--on-surface)]">{m.model_id}</strong>
                <span
                  className={`px-1.5 py-0.2 rounded text-[9px] font-bold ${
                    m.status === 'AVAILABLE'
                      ? 'bg-[var(--status-success)]/15 text-[var(--status-success)]'
                      : 'bg-[var(--status-warning)]/15 text-[var(--status-warning)]'
                  }`}
                >
                  {m.status}
                </span>
              </div>
              <span className="text-[10px] text-[var(--on-surface-variant)] truncate">{m.name}</span>
            </div>
          ))}
        </div>

        {/* Local Authorized ZIP Import */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 pt-1">
          <input
            type="text"
            value={zipPathInput}
            onChange={(e) => setZipPathInput(e.target.value)}
            placeholder="Authorized local zip path (auscultaforge_research_models_v1.zip)"
            className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--surface-muted)] border border-[var(--border-strong)] text-xs font-mono-code text-[var(--on-surface)]"
          />
          <button
            onClick={handleImportBundle}
            disabled={!backendConnected || importingBundle || !zipPathInput.trim()}
            className="px-3 py-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--surface-muted)] text-xs font-mono-code font-bold text-[var(--on-surface)] hover:opacity-85 flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <Download size={13} />
            <span>{importingBundle ? 'Verifying & Importing...' : 'Verify & Import Local ZIP'}</span>
          </button>
        </div>
      </div>

      {/* Analysis Input & Background Job Controls */}
      <div
        className="rounded-xl border p-4 flex flex-col gap-4"
        style={{ backgroundColor: 'var(--surface-card)', borderColor: 'var(--border-subtle)' }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Activity size={16} className="text-[var(--accent-oxblood)]" />
            <h3 className="font-serif-display text-base font-semibold text-[var(--on-surface)]">
              Dual-Branch Offline Analysis Queue
            </h3>
          </div>
          <div className="flex items-center gap-2 font-mono-code text-xs">
            <button
              onClick={() => setInputMode('synthetic_fixture')}
              className={`px-2.5 py-1 rounded border cursor-pointer ${
                inputMode === 'synthetic_fixture'
                  ? 'bg-[var(--accent-oxblood)] text-white border-[var(--accent-oxblood)] font-bold'
                  : 'bg-[var(--surface-muted)] text-[var(--on-surface)] border-[var(--border-subtle)]'
              }`}
            >
              Synthetic Fixture
            </button>
            <button
              onClick={() => setInputMode('session')}
              className={`px-2.5 py-1 rounded border cursor-pointer ${
                inputMode === 'session'
                  ? 'bg-[var(--accent-oxblood)] text-white border-[var(--accent-oxblood)] font-bold'
                  : 'bg-[var(--surface-muted)] text-[var(--on-surface)] border-[var(--border-subtle)]'
              }`}
            >
              Recorded Session
            </button>
            <button
              onClick={() => setInputMode('wav_files')}
              className={`px-2.5 py-1 rounded border cursor-pointer ${
                inputMode === 'wav_files'
                  ? 'bg-[var(--accent-oxblood)] text-white border-[var(--accent-oxblood)] font-bold'
                  : 'bg-[var(--surface-muted)] text-[var(--on-surface)] border-[var(--border-subtle)]'
              }`}
            >
              Local WAV Paths
            </button>
          </div>
        </div>

        {inputMode === 'synthetic_fixture' && (
          <div className="p-3 rounded-lg border border-[var(--status-warning)]/40 bg-[var(--status-warning)]/10 text-xs font-mono-code text-[var(--on-surface)]">
            <strong>{RESEARCH_AI_MANDATORY_LABELS.SYNTHETIC_SOURCE_BADGE}:</strong> Uses bundled{' '}
            <code>synthetic_2khz_bag.npy</code> (4×4 s synthetic heart-like pulses) for offline pipeline verification
            only. Not a physical recording; no clinical or accuracy meaning.
          </div>
        )}

        {inputMode === 'session' && (
          <div className="flex flex-col gap-2 font-mono-code text-xs">
            <label className="text-[11px] text-[var(--on-surface-variant)]">SELECT RECORDED SESSION</label>
            <select
              value={selectedSessionId}
              onChange={(e) => setSelectedSessionId(e.target.value)}
              className="px-3 py-2 rounded-lg bg-[var(--surface-muted)] border border-[var(--border-strong)] text-[var(--on-surface)]"
            >
              {sessions.length === 0 && <option value="">No recorded sessions found</option>}
              {sessions.map((s) => (
                <option key={s.session_id} value={s.session_id}>
                  {s.session_id} ({s.duration_s.toFixed(1)}s @ {s.sample_rate_hz} Hz)
                </option>
              ))}
            </select>
          </div>
        )}

        {inputMode === 'wav_files' && (
          <div className="flex flex-col gap-2 font-mono-code text-xs">
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={wavPathInput}
                onChange={(e) => setWavPathInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && addWavPath()}
                placeholder="Enter authorized local WAV path (min 4.0s)"
                className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--surface-muted)] border border-[var(--border-strong)] text-[var(--on-surface)]"
              />
              <button
                onClick={addWavPath}
                disabled={!wavPathInput.trim()}
                className="px-3 py-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--surface-muted)] cursor-pointer disabled:opacity-50"
              >
                Add WAV
              </button>
            </div>
            {wavPaths.map((p, idx) => (
              <div
                key={idx}
                className="flex items-center justify-between px-2.5 py-1.5 rounded bg-[var(--surface-muted)] border border-[var(--border-subtle)]"
              >
                <span className="truncate flex items-center gap-1.5">
                  <FileAudio size={13} />
                  {p}
                </span>
                <button
                  onClick={() => setWavPaths(wavPaths.filter((_, i) => i !== idx))}
                  className="text-[var(--status-danger)] text-[10px] cursor-pointer"
                >
                  Remove
                </button>
              </div>
            ))}
          </div>
        )}

        {inputMode !== 'synthetic_fixture' && (
          <label className="flex items-start gap-2 text-xs p-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-muted)] cursor-pointer">
            <input
              type="checkbox"
              checked={sameSubjectAttestation}
              onChange={(e) => setSameSubjectAttestation(e.target.checked)}
              className="mt-0.5 accent-[var(--accent-oxblood)]"
            />
            <span>
              <strong>Same-Subject Attestation:</strong> I confirm all selected recordings originate from the same
              individual (required when enabling optional 4-clip AST evaluation on non-CirCor audio).
            </span>
          </label>
        )}

        {/* Options & Action Buttons */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[var(--border-subtle)]">
          <div className="flex flex-wrap items-center gap-4 text-xs font-mono-code">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={runAst}
                onChange={(e) => setRunAst(e.target.checked)}
                className="accent-[var(--accent-oxblood)]"
              />
              <span>Run Optional AST Seed 51 Branch (Lazy-loads ~345 MB)</span>
            </label>
            <label className="flex items-center gap-1.5">
              <span className="text-[var(--on-surface-variant)]">CPU Threads:</span>
              <select
                value={numThreads}
                onChange={(e) => setNumThreads(Number(e.target.value))}
                className="px-2 py-1 rounded bg-[var(--surface-muted)] border border-[var(--border-subtle)]"
              >
                <option value={1}>1</option>
                <option value={2}>2 (Balanced)</option>
                <option value={4}>4</option>
              </select>
            </label>
          </div>

          <div className="flex items-center gap-2">
            <button
              id="btn-verify-synthetic-parity"
              onClick={handleVerifySynthetic}
              disabled={!backendConnected || !status?.feature_enabled || !status?.bundle_verified || verifyingParity}
              className="px-3 py-2 rounded-lg border border-[var(--border-strong)] bg-[var(--surface-muted)] font-mono-code text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              {verifyingParity ? 'Verifying Parity...' : 'Verify Synthetic Parity'}
            </button>

            {isRunning ? (
              <button
                id="btn-cancel-research-ai-job"
                onClick={handleCancelJob}
                className="px-4 py-2 rounded-lg bg-[var(--status-danger)] text-white font-mono-code text-xs font-bold flex items-center gap-1.5 cursor-pointer"
              >
                <Square size={12} />
                <span>Cancel Job</span>
              </button>
            ) : (
              <button
                id="btn-run-research-ai-job"
                onClick={handleRunJob}
                disabled={
                  !backendConnected ||
                  !status?.feature_enabled ||
                  !status?.bundle_verified ||
                  (inputMode === 'session' && !selectedSessionId) ||
                  (inputMode === 'wav_files' && wavPaths.length === 0)
                }
                className="px-4 py-2 rounded-lg bg-[var(--accent-oxblood)] text-white font-mono-code text-xs font-bold flex items-center gap-1.5 cursor-pointer disabled:opacity-45"
              >
                <Play size={13} />
                <span>Run Dual-Branch AI</span>
              </button>
            )}
          </div>
        </div>

        {/* Active Job Progress */}
        {activeJob && (
          <div className="p-3 rounded-lg bg-[var(--surface-muted)] border border-[var(--border-subtle)] font-mono-code text-xs flex flex-col gap-1.5">
            <div className="flex items-center justify-between">
              <span>
                Job <code>{activeJob.job_id}</code> · Stage: <strong>{activeJob.stage}</strong>
              </span>
              <span className="font-bold">{activeJob.status}</span>
            </div>
            <div className="w-full h-2 rounded-full bg-[var(--surface-card)] overflow-hidden">
              <div
                className="h-full bg-[var(--accent-oxblood)] transition-all duration-300"
                style={{ width: `${Math.round((activeJob.progress || 0) * 100)}%` }}
              />
            </div>
          </div>
        )}

        {jobError && (
          <div className="p-3 rounded-lg bg-[var(--status-danger)]/10 border border-[var(--status-danger)]/40 text-xs font-mono-code text-[var(--status-danger)] flex items-center gap-2">
            <ShieldAlert size={14} className="shrink-0" />
            <span>{jobError}</span>
          </div>
        )}
      </div>

      {/* Synthetic Parity Result Card */}
      {parityResult && (
        <div
          className="rounded-xl border p-4 flex flex-col gap-2 font-mono-code text-xs"
          style={{ backgroundColor: 'var(--surface-card)', borderColor: 'var(--border-subtle)' }}
        >
          <div className="flex items-center justify-between">
            <span className="font-bold flex items-center gap-1.5">
              <CheckCircle2
                size={14}
                className={parityResult.passed ? 'text-[var(--status-success)]' : 'text-[var(--status-danger)]'}
              />
              Synthetic Fixture Numerical Parity: {parityResult.passed ? 'PASS' : 'FAIL'}
            </span>
            <span>Tolerance ≤ {parityResult.tolerance}</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 p-2.5 rounded bg-[var(--surface-muted)]">
            <div>
              AST Expected: <strong>{parityResult.ast_expected_score.toFixed(8)}</strong>
            </div>
            <div>
              AST Observed: <strong>{parityResult.ast_observed_score.toFixed(8)}</strong>
            </div>
            <div>
              Abs Diff: <strong>{parityResult.ast_abs_diff.toExponential(3)}</strong>
            </div>
            <div>
              QC Logits Max Diff: <strong>{parityResult.qc_logits_max_abs_diff.toExponential(3)}</strong>
            </div>
            <div>
              Clean Shape: <strong>[{parityResult.clean_shape.join(', ')}]</strong>
            </div>
            <div>
              Seg Shape: <strong>[{parityResult.seg_shape.join(', ')}]</strong>
            </div>
          </div>
        </div>
      )}

      {/* Dual-Branch Results Panel */}
      {result && sourceBanner && (
        <div
          className="rounded-xl border p-5 flex flex-col gap-4"
          style={{ backgroundColor: 'var(--surface-card)', borderColor: 'var(--border-subtle)' }}
        >
          {/* Source Distinction Banner */}
          <div
            className={`p-3 rounded-lg border text-xs font-mono-code flex flex-col gap-1 ${
              result.is_synthetic_fixture
                ? 'border-[var(--status-warning)]/50 bg-[var(--status-warning)]/10'
                : 'border-[var(--accent-metal)]/50 bg-[var(--surface-muted)]'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <strong className="text-[var(--on-surface)]">{sourceBanner.badge}</strong>
              <span className="px-2 py-0.5 rounded bg-[var(--accent-oxblood)]/15 text-[var(--accent-oxblood)] font-bold">
                {RESEARCH_AI_MANDATORY_LABELS.NONCLINICAL_BADGE}
              </span>
            </div>
            <span className="text-[11px] text-[var(--on-surface-variant)]">{sourceBanner.detail}</span>
          </div>

          {/* Summary & Timings Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2 p-3 rounded-lg bg-[var(--surface-muted)] border border-[var(--border-subtle)] font-mono-code text-xs">
            <div>
              <span className="text-[10px] text-[var(--on-surface-variant)] block">DURATION</span>
              <strong>{result.summary.duration_s.toFixed(1)} s</strong>
            </div>
            <div>
              <span className="text-[10px] text-[var(--on-surface-variant)] block">ROUTED / BYPASSED</span>
              <strong>
                {result.summary.routed_to_heartclean_count} / {result.summary.bypassed_count}
              </strong>
            </div>
            <div>
              <span className="text-[10px] text-[var(--on-surface-variant)] block">AUTO-REJECTED</span>
              <strong>0 (Never Rejected)</strong>
            </div>
            <div>
              <span className="text-[10px] text-[var(--on-surface-variant)] block">S1 / S2 EVENTS</span>
              <strong>
                {result.summary.s1_event_count} / {result.summary.s2_event_count}
              </strong>
            </div>
            <div>
              <span className="text-[10px] text-[var(--on-surface-variant)] block">BRANCH A (QC+CL+SEG)</span>
              <strong>
                {(
                  result.timings_ms.heartqc_total_ms +
                  result.timings_ms.heartclean_total_ms +
                  result.timings_ms.heartseg_total_ms
                ).toFixed(1)}{' '}
                ms
              </strong>
            </div>
            <div>
              <span className="text-[10px] text-[var(--on-surface-variant)] block">TOTAL JOB WALL</span>
              <strong>{(result.timings_ms.end_to_end_job_ms ?? result.timings_ms.total_wall_ms).toFixed(1)} ms</strong>
            </div>
          </div>

          {/* Separate Raw vs Processed Waveform & S1/S2 Timestamp Overlay */}
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono-code">
              <span className="font-bold text-[var(--on-surface)]">
                Separate Raw vs Processed Waveform &amp; 100 Hz HeartSeg S1/S2 Overlay
              </span>
              <div className="flex items-center gap-3 text-[11px]">
                <span className="flex items-center gap-1">
                  <span className="inline-block w-2.5 h-2.5 rounded-xs bg-emerald-500/60" /> S1
                </span>
                <span className="flex items-center gap-1">
                  <span className="inline-block w-2.5 h-2.5 rounded-xs bg-amber-500/60" /> S2
                </span>
                <span>Threads: {result.timings_ms.num_threads}</span>
              </div>
            </div>

            <canvas
              ref={waveformCanvasRef}
              width={920}
              height={220}
              className="w-full h-52 rounded-lg border border-[var(--border-subtle)]"
            />

            {/* Independent Raw & Processed Audio Audition */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
              <div className="p-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-muted)] flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-[11px] font-mono-code">
                  <span className="flex items-center gap-1.5 font-bold text-blue-400">
                    <Volume2 size={13} /> Original Raw Audio (2 kHz Comparison)
                  </span>
                  <span>RMS {result.waveforms.raw_rms.toFixed(4)}</span>
                </div>
                {rawAudioUrl ? (
                  <audio controls src={rawAudioUrl} className="w-full h-8" />
                ) : (
                  <span className="text-[11px] font-mono-code text-[var(--on-surface-variant)]">
                    Audio buffer loading...
                  </span>
                )}
              </div>

              <div className="p-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-muted)] flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-[11px] font-mono-code">
                  <span className="flex items-center gap-1.5 font-bold text-emerald-400">
                    <Volume2 size={13} /> QC-Routed Processed Audio (2 kHz)
                  </span>
                  <span>RMS {result.waveforms.processed_rms.toFixed(4)}</span>
                </div>
                {processedAudioUrl ? (
                  <audio controls src={processedAudioUrl} className="w-full h-8" />
                ) : (
                  <span className="text-[11px] font-mono-code text-[var(--on-surface-variant)]">
                    Audio buffer loading...
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* Window-by-Window HeartQC Advisory & Routing Table */}
          <div className="flex flex-col gap-2 font-mono-code text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold uppercase tracking-wider text-[11px] text-[var(--on-surface-variant)]">
                HeartQC Signal Quality Advisory &amp; Conditional Routing
              </span>
              <span className="text-[10px] text-[var(--on-surface-variant)]">
                {RESEARCH_AI_MANDATORY_LABELS.QC_ADVISORY_NOTICE}
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-[11px]">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] text-[10px] text-[var(--on-surface-variant)]">
                    <th className="py-1.5 pr-2">WINDOW</th>
                    <th className="py-1.5 pr-2">TIME</th>
                    <th className="py-1.5 pr-2">QC ADVISORY CLASS</th>
                    <th className="py-1.5 pr-2">PROCESSING MODE</th>
                    <th className="py-1.5 text-right">TIMINGS (QC / CL / SEG)</th>
                  </tr>
                </thead>
                <tbody>
                  {result.windows.map((w, i) => {
                    const modeMeta = formatProcessingModeLabel(w.processing_mode);
                    const topProb = w.qc_probabilities[w.qc_predicted_class] ?? 0;
                    return (
                      <tr key={i} className="border-b border-[var(--border-subtle)]/40">
                        <td className="py-1.5 pr-2 font-semibold">
                          {w.recording_id} #{w.window_index + 1}
                        </td>
                        <td className="py-1.5 pr-2 text-[var(--on-surface-variant)]">
                          {w.start_s.toFixed(1)}–{w.end_s.toFixed(1)}s
                        </td>
                        <td className="py-1.5 pr-2">
                          <span className="font-bold text-[var(--on-surface)]">{w.qc_predicted_class}</span>{' '}
                          <span className="text-[10px] text-[var(--on-surface-variant)]">
                            ({(topProb * 100).toFixed(1)}%)
                          </span>
                        </td>
                        <td className="py-1.5 pr-2">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                              modeMeta.tone === 'routed'
                                ? 'bg-emerald-500/15 text-emerald-400'
                                : modeMeta.tone === 'advisory'
                                ? 'bg-amber-500/15 text-amber-400'
                                : 'bg-[var(--surface-muted)] text-[var(--on-surface-variant)]'
                            }`}
                          >
                            {modeMeta.label}
                          </span>
                        </td>
                        <td className="py-1.5 text-right text-[var(--on-surface-variant)]">
                          {w.timings_ms.heartqc.toFixed(1)} / {w.timings_ms.heartclean.toFixed(1)} /{' '}
                          {w.timings_ms.heartseg.toFixed(1)} ms
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Optional Independent AST Seed 51 Research Score */}
          {result.ast_research_branch && (
            <div className="p-4 rounded-xl border border-[var(--accent-oxblood)]/40 bg-[var(--accent-oxblood)]/5 flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 font-mono-code text-xs">
                  <span className="px-2 py-0.5 rounded bg-[var(--accent-oxblood)] text-white font-bold text-[10px]">
                    {RESEARCH_AI_MANDATORY_LABELS.NONCLINICAL_BADGE}
                  </span>
                  <span className="px-2 py-0.5 rounded border border-[var(--accent-oxblood)]/40 text-[var(--accent-oxblood)] font-bold text-[10px]">
                    {RESEARCH_AI_MANDATORY_LABELS.SINGLE_SEED_BADGE}
                  </span>
                </div>
                <div className="font-mono-code text-lg font-bold text-[var(--on-surface)]">
                  Uncalibrated AST Score: {result.ast_research_branch.uncalibrated_research_score.toFixed(6)}
                </div>
              </div>

              <div className="text-xs font-mono-code text-[var(--on-surface)] flex flex-col gap-1">
                <span>{RESEARCH_AI_MANDATORY_LABELS.UNCALIBRATED_SCORE_NOTICE}</span>
                <span className="text-[var(--accent-oxblood)] font-semibold">
                  {RESEARCH_AI_MANDATORY_LABELS.NO_91_ACCURACY_NOTICE}
                </span>
                <span className="text-[11px] text-[var(--on-surface-variant)]">
                  Recipe: <code>{result.ast_research_branch.selection.selection_recipe}</code> · Matches M6 Validation:{' '}
                  <strong>{String(result.ast_research_branch.selection.recipe_matches_m6_validation)}</strong> —{' '}
                  {result.ast_research_branch.selection.recipe_note}
                </span>
                <span className="text-[11px] text-[var(--on-surface-variant)]">
                  AST Timings: Load {result.timings_ms.ast_load_ms.toFixed(1)} ms · DSP+Prep{' '}
                  {result.timings_ms.ast_dsp_preprocess_ms.toFixed(1)} ms · Forward{' '}
                  {result.timings_ms.ast_forward_ms.toFixed(1)} ms
                </span>
              </div>
            </div>
          )}

          {/* Provenance Footer */}
          <div className="p-2.5 rounded-lg bg-[var(--surface-muted)] border border-[var(--border-subtle)] text-[10px] font-mono-code text-[var(--on-surface-variant)] flex items-start gap-2">
            <Info size={13} className="shrink-0 mt-0.5" />
            <span>
              Bundle <code>{result.bundle_provenance.bundle_version}</code> · Manifest{' '}
              <code>{result.bundle_provenance.manifest_sha256.slice(0, 16)}...</code> · {result.policy_notice}
            </span>
          </div>
        </div>
      )}
    </div>
  );
};
