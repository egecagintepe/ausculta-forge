"""M5: paired frozen Wav2Vec2 and Audio Spectrogram Transformer feature probes. Development validation only; no test audio read."""
from pathlib import Path
from collections import Counter
import hashlib, json, os, random, time, tarfile
import numpy as np
from scipy import signal
import soundfile as sf
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset
from sklearn.metrics import confusion_matrix, classification_report
from google.colab import drive
assert torch.cuda.is_available(), 'GPU required'
if not Path('/content/drive/MyDrive').is_dir(): drive.mount('/content/drive')
D=Path('/content/drive/MyDrive/AuscultaForge_AI'); M=D/'manifests'; R=D/'runs/heartresearch_encoder_comparison_v1';R.mkdir(parents=True,exist_ok=True)
ROOT=Path('/content/auscultaforge_ai/m2_restore'); DATA=ROOT/'circor_v1_0_3'
S=M/'circor_linked_split_research_v1.json'; I=M/'circor_record_index_v1.json'
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1048576),b''): h.update(b)
 return h.hexdigest()
def js(p,v):
 q=p.with_name(p.name+'.partial');q.write_text(json.dumps(v,indent=2,allow_nan=False));os.replace(q,p)
def pt(p,v):
 q=p.with_name(p.name+'.partial');torch.save(v,q);os.replace(q,p)
assert sha(S)=='ae205909261cc49a19f484d3a9617548629537d1765121a128e6358cf89ea475'
assert sha(I)=='5d892db427b7be721398ad37b0edc07a75c91d8adcbc820d4bc17cb131771ed5'
split=json.loads(S.read_text());index=json.loads(I.read_text())
assert json.loads((M/'circor_data_audit_v1.json').read_text())['status']=='DATA_READY'
owner={};patients={}
for part,ids in split['splits'].items():
 for sid in ids:
  assert sid not in patients;patients[sid]=part;g=split['group_mapping'][sid];assert g not in owner or owner[g]==part;owner[g]=part
assert len(patients)==942 and len(index['records'])==3163
assert all(patients[r['patient_id']]==r['split'] for r in index['records'])
ARCH=D/'datasets/circor_v1_0_3.tar'; ah=json.loads((M/'circor_archive_v1.json').read_text())['sha256']
marker=ROOT/'archive.sha256'
if not (DATA/'training_data').is_dir() or not marker.exists() or marker.read_text()!=ah:
 assert sha(ARCH)==ah;ROOT.mkdir(parents=True,exist_ok=True)
 with tarfile.open(ARCH) as tf:
  for m in tf.getmembers():
   p=Path(m.name);assert p.parts and p.parts[0]==DATA.name and not p.is_absolute() and '..' not in p.parts and (m.isfile() or m.isdir())
  tf.extractall(ROOT,filter='data')
 marker.write_text(ah)

import gc, math, csv
from transformers import AutoModel, AutoFeatureExtractor, __version__ as transformers_version
from huggingface_hub import model_info
from sklearn.metrics import roc_auc_score, average_precision_score, balanced_accuracy_score, f1_score
CFG={'seeds':[51,73,97],'epochs':12,'batch_patients':4,'clips_per_patient':4,'clip_seconds':4,'fs':16000,'head_lr':0.0003,'weight_decay':0.001,'warmup_fraction':0.1,'minimum_lr_fraction':0.1,'grad_clip':1.0,'patience':5,'min_delta':0.0001,'encoder_batch_clips':4,'max_session_seconds':2400}
START=time.monotonic()
DEV=torch.device('cuda')
torch.set_float32_matmul_precision('high')
BASES={'wav2vec2':'facebook/wav2vec2-base','ast':'MIT/ast-finetuned-audioset-10-10-0.4593'}
if (R/'signature.json').exists():
 revisions=json.loads((R/'signature.json').read_text())['revisions']
else:
 revisions={'wav2vec2':'0b5b8e868dd84f03fd87d01f9c4ff0f080fecfe8','ast':model_info(BASES['ast']).sha}
assert set(revisions)==set(BASES) and all(isinstance(x,str) and len(x)==40 for x in revisions.values())
SIG={'config':CFG,'models':BASES,'revisions':revisions,'split_sha256':sha(S),'index_sha256':sha(I),'archive_sha256':ah,'transformers':str(transformers_version),'torch':str(torch.__version__),'recipe':'paired_frozen_bag_mean_v1','ast_pooling':'official_pooler_output','wav2vec2_pooling':'mean_last_hidden_state'}
if (R/'signature.json').exists(): assert json.loads((R/'signature.json').read_text())==SIG, 'Signature changed; use a new run directory'
else: js(R/'signature.json',SIG)
# Preserve the original source and authorize only this documented AST API repair.
original_source=R/'training_source.py'
if original_source.exists():
 original_bytes=original_source.read_bytes()
 original_blob=hashlib.sha1(b'blob '+str(len(original_bytes)).encode()+b'\x00'+original_bytes).hexdigest()
 assert original_blob=='018386468927f55b527fc2fca382079246a6a8b4', 'Unexpected original source; do not reuse cached results'
else:
 raise RuntimeError('Original M5 run source missing; this repair is for resuming the existing campaign')
source_file=R/'training_source_ast_api_fix.py'
source_bytes=Path(__file__).read_bytes()
if source_file.exists(): assert source_file.read_bytes()==source_bytes, 'Repair source changed'
else: source_file.write_bytes(source_bytes)
js(R/'ast_api_repair.json',{'original_git_blob':original_blob,'repair_source_sha256':sha(source_file),'reason':'AST feature extractor/model use input_values, not input_features','wav2vec2_cache_policy':'unchanged signature and verified existing cache/checkpoints','test_evaluated':False})
def check_time():
 if time.monotonic()-START>CFG['max_session_seconds']: raise SystemExit('Session limit reached. Completed features and epochs saved; rerun identical script.')
def seed(s):
 random.seed(s);np.random.seed(s);torch.manual_seed(s);torch.cuda.manual_seed_all(s)
# All recordings can be used for patient-level labels, even if state TSV was invalid.
labels={}
with (DATA/'training_data.csv').open(newline='',encoding='utf-8-sig') as f:
 for row in csv.DictReader(f):
  sid=str(int(row['Patient ID'])); tag=row['Murmur'].strip()
  if patients[sid] in ('train','val') and tag in ('Present','Absent'): labels[sid]=int(tag=='Present')
records={sid:[] for sid in labels}
for row in index['records']:
 sid=row['patient_id']
 if sid in records: records[sid].append(row)
assert all(records.values())
N=CFG['fs']*CFG['clip_seconds']; ORIGINAL=4000; L=N//4
# Precompute identical deterministic four-clip bags for both arms and seeds; no test WAVs read.
bags={p:[] for p in ('train','val')}
for sid in sorted(labels):
 rr=sorted(records[sid],key=lambda x:x['record_id']); chosen=[]
 for j in range(CFG['clips_per_patient']):
  row=rr[int(j*(len(rr)-1)/max(1,CFG['clips_per_patient']-1))]
  a,sr=sf.read(DATA/row['wav'],dtype='float32');assert sr==ORIGINAL and a.ndim==1 and np.isfinite(a).all()
  if len(a)<L: a=np.pad(a,(0,L-len(a)))
  off=int((len(a)-L)*(.2+.6*j/max(1,CFG['clips_per_patient']-1)));a=a[off:off+L]
  a=signal.resample_poly(a,4,1).astype(np.float32);assert len(a)==N
  a=(a-a.mean())/max(float(a.std()),1e-6);chosen.append(a.astype(np.float32))
 bags[patients[sid]].append((sid,np.stack(chosen),labels[sid]))
assert len(bags['train'])==607 and len(bags['val'])==133
print('M5 patient bags:',{p:len(v) for p,v in bags.items()},'revisions:',revisions,'GPU:',torch.cuda.get_device_name(),flush=True)

# Encode identical four-clip bags; no held-out test WAVs are read.
# Cache only in the operator's private Drive. All public output is aggregate.
labels_by_part={part:torch.tensor([y for _,_,y in rows],dtype=torch.float32) for part,rows in bags.items()}
def get_features(kind):
 dest=R/kind;dest.mkdir(parents=True,exist_ok=True)
 features={}
 todo=[]
 for part in ('train','val'):
  f=dest/(part+'_features.pt');meta=dest/(part+'_features_manifest.json')
  if f.exists() and meta.exists():
   m=json.loads(meta.read_text());assert m['signature']==SIG and m['sha256']==sha(f)
   payload=torch.load(f,map_location='cpu',weights_only=True)
   assert payload['signature']==SIG and payload['part']==part
   assert payload['labels'].equal(labels_by_part[part])
   z=payload['features'];assert z.ndim==2 and len(z)==len(bags[part]) and torch.isfinite(z).all()
   features[part]=z
  else:todo.append(part)
 if not todo:return features
 model=AutoModel.from_pretrained(BASES[kind],revision=revisions[kind],trust_remote_code=False).to(DEV).eval()
 model.requires_grad_(False)
 extractor=AutoFeatureExtractor.from_pretrained(BASES[kind],revision=revisions[kind],trust_remote_code=False) if kind=='ast' else None
 assert int(model.config.hidden_size)==768,'Unexpected encoder size'
 print('Encoding',kind,'parameters',sum(p.numel() for p in model.parameters()),'revision',revisions[kind],flush=True)
 for part in todo:
  rows=bags[part];outputs=[]
  # Four clips per patient; retain the same averaging rule as M4 v3.
  for j,(_,clips,_) in enumerate(rows):
   check_time()
   with torch.inference_mode():
    with torch.autocast('cuda',dtype=torch.bfloat16,enabled=torch.cuda.is_bf16_supported()):
     if kind=='wav2vec2':
      z=model(input_values=torch.from_numpy(clips).to(DEV)).last_hidden_state.mean(1)
     else:
      v=extractor([np.asarray(a,dtype=np.float32) for a in clips],sampling_rate=CFG['fs'],return_tensors='pt')
      assert 'input_values' in v, f'Unexpected AST feature keys: {list(v.keys())}'
      z=model(input_values=v['input_values'].to(DEV),return_dict=True).pooler_output
     assert z is not None and z.shape==(CFG['clips_per_patient'],768)
     z=z.float().mean(0).cpu()
   outputs.append(z.clone())
   if (j+1)%100==0 or j+1==len(rows):print(kind,part,j+1,'/',len(rows),flush=True)
  zz=torch.stack(outputs);assert torch.isfinite(zz).all() and zz.shape==(len(rows),768)
  f=dest/(part+'_features.pt')
  pt(f,{'signature':SIG,'part':part,'features':zz,'labels':labels_by_part[part]})
  js(dest/(part+'_features_manifest.json'),{'signature':SIG,'sha256':sha(f),'shape':list(zz.shape),'dtype':str(zz.dtype)})
  features[part]=zz
 del model,extractor;gc.collect();torch.cuda.empty_cache()
 return features

def lr_factor(step,total):
 warm=max(1,round(total*CFG['warmup_fraction']))
 if step<warm:return (step+1)/warm
 progress=min(1.,max(0.,(step-warm)/max(1,total-warm-1)))
 floor=CFG['minimum_lr_fraction']
 return floor+(1-floor)*0.5*(1+math.cos(math.pi*progress))

def metrics(y,p):
 return {'auroc':float(roc_auc_score(y,p)),'average_precision':float(average_precision_score(y,p)),'balanced_accuracy_at_0_5':float(balanced_accuracy_score(y,p>=.5)),'f1_at_0_5':float(f1_score(y,p>=.5,zero_division=0)),'confusion_matrix_tn_fp_fn_tp':confusion_matrix(y,p>=.5,labels=[0,1]).ravel().tolist()}

def head_model():
 return nn.Sequential(nn.LayerNorm(768),nn.Linear(768,128),nn.GELU(),nn.Dropout(.1),nn.Linear(128,1))

def validate(head,feat):
 head.eval();p=[]
 with torch.no_grad():
  for x in feat['val'].split(64):
   p.extend(torch.sigmoid(head(x.to(DEV)).squeeze(-1)).cpu().tolist())
 p=np.asarray(p);y=labels_by_part['val'].numpy()
 assert np.isfinite(p).all()
 return metrics(y,p),p

results={};predictions={}
for kind in BASES:
 feat=get_features(kind)
 # Inference-mode outputs are copied into ordinary float32 tensors for head training.
 feat={k:v.detach().clone().float() for k,v in feat.items()}
 results[kind]={}
 for run_seed in CFG['seeds']:
  dest=R/kind/f'seed_{run_seed}';dest.mkdir(parents=True,exist_ok=True)
  done=dest/'summary.json';best=dest/'best_head.pt';last=dest/'last.pt';pred=dest/'validation_predictions.json'
  if done.exists() and pred.exists():
   m=json.loads(done.read_text());assert sha(best)==m['checkpoint_sha256'] and sha(pred)==m['predictions_sha256']
   rr=json.loads(pred.read_text());assert [r['patient_id'] for r in rr]==[sid for sid,_,_ in bags['val']]
   predictions[kind,run_seed]=np.asarray([r['probability'] for r in rr]);results[kind][str(run_seed)]=m
   continue
  seed(run_seed);head=head_model().to(DEV);opt=torch.optim.AdamW(head.parameters(),lr=CFG['head_lr'],weight_decay=CFG['weight_decay'])
  ytr=labels_by_part['train'];pos=float(ytr.sum());lossfn=nn.BCEWithLogitsLoss(pos_weight=torch.tensor((len(ytr)-pos)/pos,device=DEV))
  hist=[];start=1;score=-1.;best_ep=0;bad=0;steps=math.ceil(len(ytr)/CFG['batch_patients'])
  if last.exists():
   ck=torch.load(last,map_location='cpu',weights_only=True);assert ck['signature']==SIG and ck['kind']==kind and ck['seed']==run_seed
   head.load_state_dict(ck['head']);opt.load_state_dict(ck['optimizer']);hist=ck['history'];start=ck['epoch']+1;score=ck['score'];best_ep=ck['best_epoch'];bad=ck['bad']
  if bad<CFG['patience']:
   for ep in range(start,CFG['epochs']+1):
    seed(run_seed+ep);head.train();ix=torch.randperm(len(ytr),generator=torch.Generator().manual_seed(run_seed+ep))
    total_loss=0.
    for step,idx in enumerate(ix.split(CFG['batch_patients'])):
     check_time();opt.param_groups[0]['lr']=CFG['head_lr']*lr_factor((ep-1)*steps+step,steps*CFG['epochs'])
     opt.zero_grad(set_to_none=True)
     out=head(feat['train'][idx].to(DEV)).squeeze(-1);loss=lossfn(out,ytr[idx].to(DEV));assert torch.isfinite(loss)
     loss.backward();nn.utils.clip_grad_norm_(head.parameters(),CFG['grad_clip'],error_if_nonfinite=True);opt.step()
     total_loss+=float(loss.detach())*len(idx)
    m,_=validate(head,feat);hist.append({'epoch':ep,'loss':total_loss/len(ytr),'validation':m})
    print(f'{kind} seed {run_seed} epoch {ep}: AUROC {m["auroc"]:.4f} AP {m["average_precision"]:.4f}',flush=True)
    if m['auroc']>score+CFG['min_delta']:
     score=m['auroc'];best_ep=ep;bad=0;pt(best,{'signature':SIG,'kind':kind,'seed':run_seed,'epoch':ep,'head':head.state_dict()})
    else:bad+=1
    pt(last,{'signature':SIG,'kind':kind,'seed':run_seed,'epoch':ep,'head':head.state_dict(),'optimizer':opt.state_dict(),'history':hist,'score':score,'best_epoch':best_ep,'bad':bad})
    js(dest/'history.json',hist)
    if bad>=CFG['patience']:break
  ck=torch.load(best,map_location='cpu',weights_only=True);assert ck['signature']==SIG and ck['kind']==kind and ck['seed']==run_seed
  head.load_state_dict(ck['head']);m,p=validate(head,feat)
  js(pred,[{'patient_id':sid,'group_id':split['group_mapping'][sid],'label':int(yi),'probability':float(pi)} for (sid,_,yi),pi in zip(bags['val'],p)])
  result={'encoder':kind,'seed':run_seed,'best_epoch':best_ep,'completed_epochs':len(hist),'trainable_parameters':sum(p.numel() for p in head.parameters()),'validation':m,'checkpoint_sha256':sha(best),'predictions_sha256':sha(pred)}
  js(done,result);results[kind][str(run_seed)]=result;predictions[kind,run_seed]=p
  del head,opt,ck;gc.collect();torch.cuda.empty_cache()
 del feat;gc.collect()

summary={}
for kind in BASES:
 summary[kind]={}
 for metric in ('auroc','average_precision','balanced_accuracy_at_0_5','f1_at_0_5'):
  v=[results[kind][str(s)]['validation'][metric] for s in CFG['seeds']]
  summary[kind][metric]={'mean':float(np.mean(v)),'sd_across_seeds':float(np.std(v,ddof=1)),'per_seed':v}
y=labels_by_part['val'].numpy();groups=np.array([split['group_mapping'][sid] for sid,_,_ in bags['val']])
gi=[np.flatnonzero(groups==g) for g in np.unique(groups)]
rng=np.random.default_rng(718);boot=[]
for _ in range(1000):
 ix=np.concatenate([gi[k] for k in rng.integers(0,len(gi),len(gi))]);yy=y[ix]
 if len(np.unique(yy))<2:continue
 boot.append(float(np.mean([roc_auc_score(yy,predictions['ast',s][ix])-roc_auc_score(yy,predictions['wav2vec2',s][ix]) for s in CFG['seeds']])))
deltas=[results['ast'][str(s)]['validation']['auroc']-results['wav2vec2'][str(s)]['validation']['auroc'] for s in CFG['seeds']]
audit={'status':'M5_ENCODER_PROBE_VALIDATION_COMPLETE','research_only':True,'test_evaluated':False,'train_patients':len(bags['train']),'validation_patients':len(bags['val']),'validation_linked_groups':len(gi),'summary':summary,'paired_auroc_delta_ast_minus_wav2vec2_per_seed':deltas,'paired_auroc_delta_mean':float(np.mean(deltas)),'paired_linked_group_bootstrap_95pct_ci':np.quantile(boot,[.025,.975]).tolist(),'bootstrap_valid_replicates':len(boot),'gpu':torch.cuda.get_device_name(),'session_seconds':time.monotonic()-START,'signature':SIG,'training_source_sha256':sha(source_file),'limitations':['Development validation only; test remains locked','Frozen encoders only; AST LoRA not trained here','Same patient clips and head, different encoder-native preprocessing and pooling; comparison is of end-to-end frozen representation recipes, not architecture alone','Four deterministic 4s clips may miss local murmurs; AST pads clips to its pretrained spectrogram length','4 kHz original recordings upsampled to 16 kHz; no extra information','Pretraining corpora differ; overlap with public recordings has not been independently audited','Do not equate these head-only results with M4 v3 adapted LoRA','No clinical or physical sensor claims']}
js(R/'audit.json',audit)
print('\n=== FINAL M5 ENCODER PROBE AUDIT ===\n'+json.dumps(audit,indent=2),flush=True)
print('Saved:',R,flush=True)
