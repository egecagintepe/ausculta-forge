
import React, { useEffect, useState } from 'react';
import { ClipboardCheck, Download, FlaskConical, Play } from 'lucide-react';
import { bridgeClient, LabAttempt, LabStep } from '../api/bridgeClient';

export function LabCampaignView({ backendConnected }: { backendConnected: boolean }) {
  const [steps, setSteps] = useState<LabStep[]>([]);
  const [attempts, setAttempts] = useState<LabAttempt[]>([]);
  const [running, setRunning] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [turkish, setTurkish] = useState(false);
  const tr = (en: string, turkishText: string) => turkish ? turkishText : en;

  useEffect(() => {
    if (!backendConnected) return;
    let active = true;
    bridgeClient.getLabCampaign()
      .then(data => {
        if (active) {
          setSteps(data.steps);
          setAttempts(data.attempts);
        }
      })
      .catch(() => { if (active) setError('Campaign data unavailable / Kampanya verisine ulaşılamıyor.'); });
    return () => { active = false; };
  }, [backendConnected]);

  const rehearse = async (step: LabStep) => {
    setRunning(step.id);
    setError('');
    try {
      const result = await bridgeClient.rehearseLabStep(step.id);
      setAttempts(history => [...history, result]);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Rehearsal failed / Prova başarısız.');
    } finally {
      setRunning(null);
    }
  };

  const download = async () => {
    setError('');
    try {
      const url = URL.createObjectURL(await bridgeClient.exportLabCampaign());
      const a = document.createElement('a');
      a.href = url;
      a.download = 'auscultaforge-lab-rehearsal.zip';
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setError('Export unavailable / Dışa aktarma başarısız.');
    }
  };

  const completed = new Set(attempts.filter(attempt => attempt.status === 'VIRTUAL_PASS').map(attempt => attempt.step_id)).size;
  return (
    <section className="mx-auto w-full max-w-4xl space-y-5 p-5 md:p-8 text-[var(--on-surface)]">
      <header className="flex items-start justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <div className="flex items-center gap-2 text-sm text-[var(--on-surface-variant)]"><FlaskConical size={16} /> {tr('Virtual rehearsal', 'Sanal prova')}</div>
          <h1 className="mt-1 font-serif-display text-3xl font-semibold">{tr('Laboratory campaign', 'Laboratuvar kampanyası')}</h1>
          <p className="mt-1 max-w-prose text-sm text-[var(--on-surface-variant)]">
            {tr('Run local known-answer scenarios. Collect physical evidence with the guided lab command.', 'Beklenen sonucu bilinen yerel senaryoları çalıştırın. Fiziksel kanıtı rehberli laboratuvar komutuyla toplayın.')}
          </p>
        </div>
        <button type="button" onClick={() => setTurkish(!turkish)} className="rounded border border-[var(--border-strong)] px-3 py-1 text-sm">
          {turkish ? 'English' : 'Türkçe'}
        </button>
      </header>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />
          {tr('Use simulated inputs for this rehearsal', 'Bu provada simüle edilmiş girdiler kullan')}
        </label>
        <button type="button" disabled={!backendConnected || !attempts.length} onClick={download}
          className="flex items-center gap-2 rounded border border-[var(--border-strong)] px-3 py-2 text-sm disabled:opacity-50">
          <Download size={15} /> {tr('Export rehearsal ZIP', 'Prova ZIP dosyasını indir')}
        </button>
      </div>

      {!backendConnected && <p role="status">{tr('Backend offline. Reconnect to load the campaign.', 'Arka uç çevrimdışı. Kampanyayı yüklemek için yeniden bağlanın.')}</p>}
      {error && <p role="alert" className="text-[var(--accent-oxblood)]">{error}</p>}
      {steps.length > 0 && (
        <div className="flex items-center gap-2 text-sm" role="status">
          <ClipboardCheck size={17} /> {completed}/{steps.length} {tr('virtual checks passed', 'sanal kontrol geçti')}
        </div>
      )}
      <ol className="space-y-2" aria-label={tr('Rehearsal steps', 'Prova adımları')}>
        {steps.map(step => {
          const history = attempts.filter(attempt => attempt.step_id === step.id);
          const latest = history.at(-1);
          return (
            <li key={step.id} className="flex flex-wrap items-center justify-between gap-3 rounded border border-[var(--border-subtle)] bg-[var(--surface-card)] p-3">
              <div>
                <h2 className="text-sm font-semibold">{turkish ? step.label_tr : step.label}</h2>
                <p className="mt-1 text-xs text-[var(--on-surface-variant)]">
                  {running === step.id ? tr('Running', 'Çalışıyor') : latest?.status ?? tr('Awaiting rehearsal', 'Prova bekleniyor')}
                  {' · '}{tr('Physical evidence pending', 'Fiziksel kanıt bekleniyor')}
                  {history.length ? ` · ${history.length} ${tr(history.length === 1 ? 'attempt' : 'attempts', 'deneme')}` : ''}
                </p>
                <p className="mt-1 text-xs text-[var(--on-surface-variant)]">
                  {tr('Fixture', 'Sanal veri')}: {step.scenario.replaceAll('_', ' ')}
                </p>
              </div>
              <button type="button" disabled={!backendConnected || !confirmed || Boolean(running)} onClick={() => rehearse(step)}
                className="flex items-center gap-2 rounded bg-[var(--accent-oxblood)] px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">
                <Play size={14} /> {latest ? tr('Run new attempt', 'Yeni deneme') : tr('Rehearse', 'Prova yap')}
              </button>
            </li>
          );
        })}
      </ol>
      <details className="rounded border border-[var(--border-subtle)] p-3 text-sm">
        <summary className="cursor-pointer font-semibold">{tr('Physical lab instructions', 'Fiziksel laboratuvar talimatları')}</summary>
        <p className="mt-2">
          {tr('Run from the repository with the verified CDC port. Flashing and wiring are operator actions.',
              'Doğrulanmış CDC portuyla depo kökünden çalıştırın. Flash ve kablolama operatör işlemleridir.')}
        </p>
        <code className="mt-2 block break-all select-all">.venv/Scripts/python -X utf8 tools/hardware/run_w11_pre_lab_campaign.py --output experiments/sessions/w11_next --port COMx --live</code>
      </details>
    </section>
  );
}
