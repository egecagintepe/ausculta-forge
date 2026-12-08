import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  RESEARCH_AI_MANDATORY_LABELS,
  formatProcessingModeLabel,
  getSourceDistinctionBanner,
} from '../components/researchAiLabels';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// 1. Non-clinical & single-seed mandatory labels
assert.ok(RESEARCH_AI_MANDATORY_LABELS.NONCLINICAL_BADGE.includes('NON-CLINICAL'));
assert.ok(RESEARCH_AI_MANDATORY_LABELS.SINGLE_SEED_BADGE.includes('SEED 51'));
assert.ok(RESEARCH_AI_MANDATORY_LABELS.SINGLE_SEED_BADGE.includes('NOT 3-SEED'));
assert.ok(RESEARCH_AI_MANDATORY_LABELS.NO_91_ACCURACY_NOTICE.includes('91%'));
assert.ok(RESEARCH_AI_MANDATORY_LABELS.UNCALIBRATED_SCORE_NOTICE.toLowerCase().includes('never use for diagnosis'));
assert.ok(RESEARCH_AI_MANDATORY_LABELS.QC_ADVISORY_NOTICE.toLowerCase().includes('zero automatic'));
assert.ok(RESEARCH_AI_MANDATORY_LABELS.FEATURE_FLAG_OFF_TITLE.toLowerCase().includes('disabled by default'));

// 2. Processing mode formatting preserves conditional routing vs bypass distinction
const routed = formatProcessingModeLabel('qc_routed_heartclean');
assert.equal(routed.tone, 'routed');
assert.ok(routed.label.includes('HeartClean'));

const severe = formatProcessingModeLabel('bypassed_severe_advisory');
assert.equal(severe.tone, 'advisory');
assert.ok(severe.label.includes('Bypassed'));

const unmod = formatProcessingModeLabel('bypassed_unmodified');
assert.equal(unmod.tone, 'bypassed');
assert.ok(unmod.label.includes('Unmodified'));

// 3. Synthetic fixture vs physical/local WAV distinction
const synthBanner = getSourceDistinctionBanner(true);
assert.ok(synthBanner.badge.includes('SYNTHETIC'));
assert.ok(synthBanner.badge.includes('NOT A PHYSICAL RECORDING'));
assert.ok(synthBanner.detail.toLowerCase().includes('zero clinical'));

const physBanner = getSourceDistinctionBanner(false);
assert.ok(physBanner.badge.includes('UNVALIDATED ON PHYSICAL HARDWARE'));
assert.ok(physBanner.detail.includes('Original WAV preserved'));

// 4. Component source check: no automatic disease diagnosis labels or 91% claim
const panelPath = path.resolve(__dirname, '../components/ResearchDualBranchPanel.tsx');
const panelSrc = fs.readFileSync(panelPath, 'utf-8');
assert.ok(panelSrc.includes('Default: OFF'));
assert.ok(panelSrc.includes('getResearchAIJobAudioBlob'));
assert.ok(!panelSrc.includes('91% Accuracy'));
assert.ok(!panelSrc.includes('Healthy / Sick'));

console.log('research_ai_ui_contract.test.ts: PASS');
