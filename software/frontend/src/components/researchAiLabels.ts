export const RESEARCH_AI_MANDATORY_LABELS = {
  NONCLINICAL_BADGE: 'NON-CLINICAL RESEARCH ONLY',
  SINGLE_SEED_BADGE: 'SINGLE SEED 51 (NOT 3-SEED ENSEMBLE)',
  NO_91_ACCURACY_NOTICE: 'Do NOT interpret any single seed 51 score as 91% accuracy.',
  UNCALIBRATED_SCORE_NOTICE: 'Uncalibrated research score — NEVER use for diagnosis or patient triage.',
  SYNTHETIC_SOURCE_BADGE: 'SYNTHETIC DEMONSTRATION FIXTURE — NOT A PHYSICAL RECORDING',
  PHYSICAL_SOURCE_BADGE: 'LOCAL WAV RECORDING — UNVALIDATED ON PHYSICAL HARDWARE',
  QC_ADVISORY_NOTICE: 'QC advisory only — zero automatic recording rejections.',
  FEATURE_FLAG_OFF_TITLE: 'Research AI Feature Disabled by Default',
} as const;

export function formatProcessingModeLabel(mode: string): {
  label: string;
  tone: 'routed' | 'bypassed' | 'advisory';
} {
  if (mode === 'qc_routed_heartclean') {
    return { label: 'QC-Routed HeartClean (Additive Class 1–5)', tone: 'routed' };
  }
  if (mode === 'bypassed_severe_advisory') {
    return { label: 'Bypassed — Severe Advisory (Class 6–7)', tone: 'advisory' };
  }
  return { label: 'Bypassed — Unmodified (Class 0)', tone: 'bypassed' };
}

export function getSourceDistinctionBanner(isSyntheticFixture: boolean): {
  badge: string;
  detail: string;
} {
  if (isSyntheticFixture) {
    return {
      badge: RESEARCH_AI_MANDATORY_LABELS.SYNTHETIC_SOURCE_BADGE,
      detail: 'Bundled synthetic 2 kHz test bag only. Has zero clinical or accuracy meaning.',
    };
  }
  return {
    badge: RESEARCH_AI_MANDATORY_LABELS.PHYSICAL_SOURCE_BADGE,
    detail: 'Original WAV preserved untouched. Development-only weights; physical transducer transfer is unvalidated.',
  };
}
