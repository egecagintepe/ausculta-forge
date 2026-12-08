"""M7: fixed-weight validation-only fusion of saved M4 v3 and M6 LoRA predictions.

No training, no test audio, no threshold optimization. Patient-level inputs stay private.
"""
from pathlib import Path
import hashlib
import json
import os
import time
import numpy as np
from sklearn.metrics import (
    roc_auc_score, average_precision_score, balanced_accuracy_score,
    f1_score, confusion_matrix, brier_score_loss,
)

START = time.monotonic()
D = Path('/content/drive/MyDrive/AuscultaForge_AI')
if not D.is_dir():
    from google.colab import drive
    drive.mount('/content/drive')
assert D.is_dir(), 'Drive research directory unavailable'
R = D/'runs'/'heartresearch_fixed_fusion_v1'
R.mkdir(parents=True, exist_ok=True)
SEEDS = [51, 73, 97]
SPLIT_SHA = 'ae205909261cc49a19f484d3a9617548629537d1765121a128e6358cf89ea475'
INDEX_SHA = '5d892db427b7be721398ad37b0edc07a75c91d8adcbc820d4bc17cb131771ed5'
ARCHIVE_SHA = '2a845d84fe29d3929140b38f3cd16c762a3bb113f30cb7cea52a3249a572c381'
RUNS = {
    'wav2vec2': ('heartresearch_wav2vec2_lora_stability_v3',
                 'M4_STABILITY_VALIDATION_COMPLETE',
                 '0b5b8e868dd84f03fd87d01f9c4ff0f080fecfe8'),
    'ast': ('heartresearch_ast_lora_pilot_v1',
            'M6_AST_LORA_VALIDATION_COMPLETE',
            'f826b80d28226b62986cc218e5cec390b1096902'),
}
def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()

def read(p):
    return json.loads(p.read_text(encoding='utf-8'))

def write(p, value):
    tmp = p.with_name(p.name+'.partial')
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(tmp, p)

def freeze(p, value):
    if p.exists():
        assert read(p) == value, f'Existing artifact differs: {p.name}'
    else:
        write(p, value)

sp = D/'manifests'/'circor_linked_split_research_v1.json'
assert sha(sp) == SPLIT_SHA
split = read(sp)
val_ids = set(split['splits']['val'])
assert len(val_ids) == 143
pred = {}
input_manifest = {}
reference = None
for name, (dirname, status, revision) in RUNS.items():
    run = D/'runs'/dirname
    audit = read(run/'audit.json')
    sig = read(run/'signature.json')
    assert audit['status'] == status and audit['research_only']
    assert audit['test_evaluated'] is False
    assert audit['train_patients'] == 607 and audit['validation_patients'] == 133
    assert sig == audit['signature']
    assert sig['split_sha256'] == SPLIT_SHA and sig['index_sha256'] == INDEX_SHA
    assert sig['archive_sha256'] == ARCHIVE_SHA and sig['base_revision'] == revision
    assert sig['config']['seeds'] == SEEDS and sig['config']['clips_per_patient'] == 4
    assert sig['config']['clip_seconds'] == 4 and sig['config']['fs'] == 16000
    assert sha(run/'training_source.py') == audit['training_source_sha256']
    input_manifest[name] = {'run': dirname, 'audit_sha256': sha(run/'audit.json'),
                            'source_sha256': audit['training_source_sha256'], 'seeds': {}}
    for j, seed in enumerate(SEEDS):
        folder = run/f'seed_{seed}'/'lora'
        summary = read(folder/'summary.json')
        path = folder/'validation_predictions.json'
        assert summary['seed'] == seed and summary['arm'] == 'lora'
        assert sha(path) == summary['predictions_sha256']
        assert sha(folder/'best_trainable.pt') == summary['checkpoint_sha256']
        rows = read(path)
        ids = [(str(r['patient_id']), str(r['group_id']), int(r['label'])) for r in rows]
        assert len(ids) == 133 and len({r[0] for r in ids}) == 133
        assert all(s in val_ids and str(split['group_mapping'][s]) == g and y in (0,1)
                   for s,g,y in ids)
        if reference is None:
            reference = ids
        assert ids == reference, 'Validation row alignment mismatch'
        p = np.array([r['probability'] for r in rows], dtype=np.float64)
        assert np.isfinite(p).all() and ((p >= 0) & (p <= 1)).all()
        y = np.array([r[2] for r in ids])
        auroc = roc_auc_score(y,p)
        assert np.isclose(auroc, summary['validation']['auroc'], rtol=0, atol=1e-10)
        assert np.isclose(auroc, audit['summary']['lora']['auroc']['per_seed'][j], rtol=0, atol=1e-10)
        pred[name,seed] = p
        input_manifest[name]['seeds'][str(seed)] = {
            'predictions_sha256': summary['predictions_sha256'],
            'checkpoint_sha256': summary['checkpoint_sha256'],
            'best_epoch': summary['best_epoch'],
        }
    print('Verified', name, 'all three seeds', flush=True)

source_file = R/'training_source.py'
source_bytes = Path(__file__).read_bytes()
if source_file.exists():
    assert source_file.read_bytes() == source_bytes, 'Source changed; use new run directory'
else:
    source_file.write_bytes(source_bytes)
signature = {'split_sha256': SPLIT_SHA, 'index_sha256': INDEX_SHA,
             'archive_sha256': ARCHIVE_SHA, 'inputs': input_manifest,
             'seed_ids': SEEDS, 'fusion_weights': {'wav2vec2': .5, 'ast': .5},
             'threshold': .5, 'bootstrap_replicates': 2000, 'bootstrap_seed': 719,
             'training_source_sha256': sha(source_file), 'test_evaluated': False}
freeze(R/'signature.json', signature)

y = np.array([r[2] for r in reference])
groups = np.array([r[1] for r in reference])
assert int(y.sum()) == 28 and len(np.unique(groups)) == 123
gi = [np.flatnonzero(groups == g) for g in np.unique(groups)]

def metrics(p):
    d = p >= .5
    tn,fp,fn,tp = confusion_matrix(y,d,labels=[0,1]).ravel()
    return {'auroc': float(roc_auc_score(y,p)),
            'average_precision': float(average_precision_score(y,p)),
            'balanced_accuracy_at_0_5': float(balanced_accuracy_score(y,d)),
            'f1_at_0_5': float(f1_score(y,d,zero_division=0)),
            'sensitivity_at_0_5': float(tp/(tp+fn)),
            'specificity_at_0_5': float(tn/(tn+fp)),
            'brier_score': float(brier_score_loss(y,p)),
            'confusion_matrix_tn_fp_fn_tp': [int(tn),int(fp),int(fn),int(tp)]}

for seed in SEEDS:
    pred['fusion',seed] = .5*(pred['ast',seed]+pred['wav2vec2',seed])
models = ['wav2vec2','ast','fusion']
by_seed = {m: {str(s): metrics(pred[m,s]) for s in SEEDS} for m in models}
mean_seed_metrics = {}
for m in models:
    mean_seed_metrics[m] = {}
    for k,v in by_seed[m][str(SEEDS[0])].items():
        if isinstance(v,list):
            continue
        arr = [by_seed[m][str(s)][k] for s in SEEDS]
        mean_seed_metrics[m][k] = {'mean': float(np.mean(arr)),
            'sd_across_seeds': float(np.std(arr,ddof=1)), 'per_seed': arr}
ens = {m: np.mean([pred[m,s] for s in SEEDS],axis=0) for m in models}
ens_metrics = {m: metrics(p) for m,p in ens.items()}

# Fixed comparisons, no best-seed or weight selection.
rng = np.random.default_rng(719)
boot = {m: [] for m in models}
deltas = {f'{a}_minus_{b}': [] for a,b in [('fusion','ast'),('fusion','wav2vec2'),('ast','wav2vec2')]}
for _ in range(2000):
    ix = np.concatenate([gi[j] for j in rng.integers(0,len(gi),len(gi))])
    yy = y[ix]
    if np.unique(yy).size < 2:
        continue
    scores = {m: roc_auc_score(yy,ens[m][ix]) for m in models}
    for m in models:
        boot[m].append(float(scores[m]))
    for a,b in [('fusion','ast'),('fusion','wav2vec2'),('ast','wav2vec2')]:
        deltas[f'{a}_minus_{b}'].append(float(scores[a]-scores[b]))
assert len(boot['ast']) >= 1900
def ci(values):
    return np.quantile(values,[.025,.975]).tolist()
comparisons = {}
for a,b in [('fusion','ast'),('fusion','wav2vec2'),('ast','wav2vec2')]:
    k=f'{a}_minus_{b}'
    comparisons[k]={'auroc_delta':ens_metrics[a]['auroc']-ens_metrics[b]['auroc'],
                    'paired_group_bootstrap_95pct_ci':ci(deltas[k])}

aw = ens['ast'] >= .5
ww = ens['wav2vec2'] >= .5
ac = aw == y
wc = ww == y
agreement = {'both_correct':int((ac & wc).sum()),
             'ast_only_correct':int((ac & ~wc).sum()),
             'wav2vec2_only_correct':int((~ac & wc).sum()),
             'both_wrong':int((~ac & ~wc).sum()),
             'prediction_disagreement':int((aw != ww).sum()),
             'probability_pearson_r':float(np.corrcoef(ens['ast'],ens['wav2vec2'])[0,1])}
audit = {'status':'M7_FIXED_FUSION_VALIDATION_COMPLETE','research_only':True,
         'test_evaluated':False,'training_performed':False,'validation_patients':len(y),
         'validation_linked_groups':len(gi),'validation_positive_patients':int(y.sum()),
         'mean_seed_metrics':mean_seed_metrics,'by_seed':by_seed,
         'three_seed_ensemble_metrics':ens_metrics,
         'ensemble_group_bootstrap_95pct_auroc_ci':{m:ci(boot[m]) for m in models},
         'paired_ensemble_comparisons':comparisons,'error_complementarity_at_0_5':agreement,
         'bootstrap_valid_replicates':len(boot['ast']),'signature':signature,
         'session_seconds':time.monotonic()-START,
         'limitations':['Development validation only, reused for prior model selection',
             'Fixed equal weights chosen as an exploratory recipe, not optimized here',
             'Weighted-BCE model outputs are not necessarily calibrated probabilities',
             'Seed ensembles and mean individual-seed metrics are distinct estimands',
             'Intervals are conditional on saved trained models and sampled linked validation groups; not training-seed population uncertainty or adjusted for multiple comparisons',
             'Six-model fusion may be costly for desktop deployment',
             'No clinical or physical sensor claims; held-out test remains locked']}
write(R/'audit.json',audit)
print('\n=== FINAL M7 FIXED FUSION AUDIT ===\n'+json.dumps(audit,indent=2),flush=True)
print('Saved:',R,flush=True)
