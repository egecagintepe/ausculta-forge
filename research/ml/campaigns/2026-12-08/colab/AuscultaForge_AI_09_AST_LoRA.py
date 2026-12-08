"""M6 paired AST frozen vs rank-8 LoRA on identical patient bags. Development only; no held-out test scoring."""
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
D=Path('/content/drive/MyDrive/AuscultaForge_AI'); M=D/'manifests'; R=D/'runs/heartresearch_ast_lora_pilot_v1';R.mkdir(parents=True,exist_ok=True)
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
BASE='MIT/ast-finetuned-audioset-10-10-0.4593'
CFG={'seeds':[51,73,97],'epochs':8,'batch_patients':4,'microbatch_patients':1,'clips_per_patient':4,'clip_seconds':4,'fs':16000,'rank':8,'alpha':16,'head_lr':0.0003,'lora_lr':0.00005,'max_session_seconds':2400,'patience':5,'min_delta':0.0001,'warmup_fraction':0.1,'minimum_lr_fraction':0.1,'grad_clip':1.0,'weight_decay':0.001}
START=time.monotonic()
DEV=torch.device('cuda'); torch.set_float32_matmul_precision('high')
if (R/'signature.json').exists(): revision=json.loads((R/'signature.json').read_text())['base_revision']
else: revision='f826b80d28226b62986cc218e5cec390b1096902'
assert revision and len(revision)==40
SIG={'config':CFG,'base':BASE,'base_revision':revision,'split_sha256':sha(S),'index_sha256':sha(I),'archive_sha256':ah,'transformers':str(transformers_version),'torch':str(torch.__version__)}
M5=D/'runs/heartresearch_encoder_comparison_v1'
m5audit=json.loads((M5/'audit.json').read_text())
m5sig=json.loads((M5/'signature.json').read_text())
assert m5audit['status']=='M5_ENCODER_PROBE_VALIDATION_COMPLETE' and not m5audit['test_evaluated']
assert m5sig==m5audit['signature'] and m5sig['revisions']['ast']==revision
for key in ('split_sha256','index_sha256','archive_sha256','transformers','torch'):
 assert m5sig[key]==SIG[key],key
for key in ('clips_per_patient','clip_seconds','fs'):
 assert m5sig['config'][key]==CFG[key],key
SIG['frozen_feature_recipe']='M5 verified AST bag mean; same spectrogram input and pooler'
SIG['m5_audit_sha256']=sha(M5/'audit.json')
SIG['m5_source_sha256']=m5audit['training_source_sha256']
SIG['head_precision']='float32'
SIG['adapter_precision']='bf16_autocast'
SIG['m5_frozen_feature_sha256']={part:sha(M5/'ast'/(part+'_features.pt')) for part in ('train','val')}
if (R/'signature.json').exists(): assert json.loads((R/'signature.json').read_text())==SIG, 'Run signature changed; preserve old run'
else: js(R/'signature.json',SIG)
# Preserve exact source alongside the run; refuse mixing source variants.
source_file=R/'training_source.py'
source_bytes=Path(__file__).read_bytes()
if source_file.exists(): assert source_file.read_bytes()==source_bytes, 'Source changed: use a new run directory'
else: source_file.write_bytes(source_bytes)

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
print('M6 patient bags:',{p:len(v) for p,v in bags.items()},'base revision:',revision,'GPU:',torch.cuda.get_device_name(),flush=True)

# Build the same AST input tensors once in RAM; only train and validation.
extractor=AutoFeatureExtractor.from_pretrained(BASE,revision=revision,trust_remote_code=False)
specs={}; cached={}; labels_by_part={}
for part in ('train','val'):
 rows=bags[part];labels_by_part[part]=torch.tensor([y for _,_,y in rows],dtype=torch.float32)
 f=M5/'ast'/(part+'_features.pt')
 m=json.loads((M5/'ast'/(part+'_features_manifest.json')).read_text())
 assert m['signature']==m5sig and m['sha256']==sha(f)
 data=torch.load(f,map_location='cpu',weights_only=True)
 assert data['signature']==m5sig and data['part']==part and data['labels'].equal(labels_by_part[part])
 assert data['features'].shape==(len(rows),768) and torch.isfinite(data['features']).all()
 cached[part]=data['features'].float().clone()
 # CPU fbank once; no per-epoch extractor overhead.
 spec=np.empty((len(rows),CFG['clips_per_patient'],1024,128),dtype=np.float32)
 for j,(_,clips,_) in enumerate(rows):
  z=extractor([np.asarray(x,dtype=np.float32) for x in clips],sampling_rate=CFG['fs'],return_tensors='pt')['input_values']
  assert z.shape==(CFG['clips_per_patient'],1024,128) and torch.isfinite(z).all()
  spec[j]=z.numpy()
  if (j+1)%100==0 or j+1==len(rows): print('AST spectrograms',part,j+1,'/',len(rows),flush=True)
  if time.monotonic()-START>CFG['max_session_seconds']:raise SystemExit('Session cap during preparation; existing completed epochs retained.')
 specs[part]=spec
 bags[part]=[(sid,None,y) for sid,_,y in rows]
 del rows,data,z
gc.collect()
class LoRALinear(nn.Module):
 def __init__(self,base,r=8,alpha=16):
  super().__init__();self.base=base;self.scale=alpha/r
  for p in base.parameters():p.requires_grad=False
  self.A=nn.Parameter(torch.empty(r,base.in_features));self.B=nn.Parameter(torch.zeros(base.out_features,r));nn.init.kaiming_uniform_(self.A,a=math.sqrt(5))
 def forward(self,x):
  return self.base(x)+torch.nn.functional.linear(torch.nn.functional.linear(x,self.A),self.B)*self.scale

class BagModel(nn.Module):
 def __init__(self,arm,run_seed):
  super().__init__();self.arm=arm;self.targets=[];self.encoder=None
  if arm=='lora':
   self.encoder=AutoModel.from_pretrained(BASE,revision=revision,trust_remote_code=False,attn_implementation='sdpa')
   self.encoder.requires_grad_(False);self.encoder.eval()
   for name,mod in list(self.encoder.named_modules()):
    if isinstance(mod,nn.Linear) and name.endswith(('.q_proj','.v_proj','.query','.value')):
     parent,attr=name.rsplit('.',1);setattr(self.encoder.get_submodule(parent),attr,LoRALinear(mod,CFG['rank'],CFG['alpha']));self.targets.append(name)
   assert len(self.targets)==2*self.encoder.config.num_hidden_layers==24,self.targets
  seed(run_seed)
  self.head=nn.Sequential(nn.LayerNorm(768),nn.Linear(768,128),nn.GELU(),nn.Dropout(.1),nn.Linear(128,1))
 def forward(self,x):
  if self.encoder is None:z=x
  else:
   self.encoder.eval()
   b,k,t,f=x.shape
   with torch.autocast('cuda',dtype=torch.bfloat16,enabled=torch.cuda.is_bf16_supported()):
    z=self.encoder(input_values=x.reshape(b*k,t,f),return_dict=True).pooler_output
   assert z.shape==(b*k,768)
   z=z.float().reshape(b,k,768).mean(1)
  return self.head(z.float()).squeeze(-1)
def trainable_state(model):return {k:v.detach().cpu().clone() for k,v in model.named_parameters() if v.requires_grad}
def restore_trainable(model,state):
 d=dict(model.named_parameters());assert set(state)=={k for k,v in d.items() if v.requires_grad}
 with torch.no_grad():
  for k,v in state.items():d[k].copy_(v)
def lr_factor(step,total):
 warm=max(1,round(total*CFG['warmup_fraction']))
 if step<warm: return (step+1)/warm
 progress=min(1.,max(0.,(step-warm)/max(1,total-warm-1)))
 floor=CFG['minimum_lr_fraction']
 return floor+(1-floor)*0.5*(1+math.cos(math.pi*progress))
def metrics(y,p):
 return {'auroc':float(roc_auc_score(y,p)), 'average_precision':float(average_precision_score(y,p)), 'balanced_accuracy_at_0_5':float(balanced_accuracy_score(y,p>=.5)), 'f1_at_0_5':float(f1_score(y,p>=.5,zero_division=0)), 'confusion_matrix_tn_fp_fn_tp':confusion_matrix(y,p>=.5,labels=[0,1]).ravel().tolist(), 'predicted_positives_at_0_5':int(np.sum(p>=.5)), 'probability_min':float(p.min()),'probability_max':float(p.max())}

def batch(arm,part,ix):
 return (cached[part][ix] if arm=='frozen' else torch.from_numpy(specs[part][ix.numpy()])).to(DEV)
def val(model,return_predictions=False):
 model.eval();ps=[]
 with torch.no_grad():
  for ix in torch.arange(len(bags['val'])).split(CFG['microbatch_patients']):
   ps.extend(torch.sigmoid(model(batch(model.arm,'val',ix))).cpu().tolist())
 y=labels_by_part['val'].numpy();p=np.asarray(ps);assert np.isfinite(p).all()
 return (metrics(y,p),y,p) if return_predictions else metrics(y,p)
results={}
for run_seed in CFG['seeds']:
 results[str(run_seed)]={}
 for arm in ('frozen','lora'):
  dest=R/f'seed_{run_seed}'/arm;dest.mkdir(parents=True,exist_ok=True)
  done=dest/'summary.json';last=dest/'last.pt';bestfile=dest/'best_trainable.pt';predfile=dest/'validation_predictions.json'
  if done.exists() and predfile.exists():
   result=json.loads(done.read_text());assert sha(bestfile)==result['checkpoint_sha256'] and sha(predfile)==result['predictions_sha256']
   results[str(run_seed)][arm]=result;continue
  seed(run_seed);model=BagModel(arm,run_seed).to(DEV)
  ntrain=sum(p.numel() for p in model.parameters() if p.requires_grad)
  assert ntrain==(100097 if arm=='frozen' else 395009),ntrain
  hp=list(model.head.parameters());ap=[] if model.encoder is None else [p for p in model.encoder.parameters() if p.requires_grad]
  opt=torch.optim.AdamW([{'params':hp,'lr':CFG['head_lr']}]+([{'params':ap,'lr':CFG['lora_lr']}] if ap else []),weight_decay=CFG['weight_decay'])
  base_lrs=[g['lr'] for g in opt.param_groups];steps_per_epoch=math.ceil(len(bags['train'])/CFG['batch_patients'])
  ytr=labels_by_part['train'];pos=float(ytr.sum());lossfn=nn.BCEWithLogitsLoss(pos_weight=torch.tensor((len(ytr)-pos)/pos,device=DEV))
  hist=[];start_epoch=1;best=-1.;best_epoch=0;bad=0
  if last.exists():
   c=torch.load(last,map_location='cpu',weights_only=True);assert c['signature']==SIG and c['arm']==arm and c['seed']==run_seed
   restore_trainable(model,c['trainable']);opt.load_state_dict(c['optimizer']);hist=c['history'];start_epoch=c['epoch']+1;best=c['best'];best_epoch=c['best_epoch'];bad=c['bad']
  elif arm=='lora':
   # Zero-adapter initialization must preserve the frozen encoder representation.
   model.eval()
   with torch.no_grad(),torch.autocast('cuda',dtype=torch.bfloat16,enabled=torch.cuda.is_bf16_supported()):
    probe=model.encoder(input_values=batch('lora','val',torch.tensor([0])).reshape(-1,1024,128),return_dict=True).pooler_output.float().mean(0).cpu()
   error=float((probe-cached['val'][0]).abs().max())
   assert torch.allclose(probe,cached['val'][0],rtol=0.02,atol=0.03),f'Frozen cache mismatch: max abs {error}'
   print('AST zero-adapter cache parity max abs',error,flush=True)
   js(dest/'initial_parity.json',{'max_abs_error':error,'rtol':.02,'atol':.03})
  print('seed',run_seed,arm,'trainable',ntrain,'targets',len(model.targets),flush=True)
  stop='early_stopping' if bad>=CFG['patience'] else 'epoch_limit'
  if bad<CFG['patience']:
   for ep in range(start_epoch,CFG['epochs']+1):
    seed(run_seed+ep);model.train()
    if model.encoder is not None:model.encoder.eval()
    ix=torch.randperm(len(ytr),generator=torch.Generator().manual_seed(run_seed+ep));loss_sum=0.;count=0
    for batch_no,idx in enumerate(ix.split(CFG['batch_patients'])):
     if time.monotonic()-START>CFG['max_session_seconds']:raise SystemExit('Session cap reached. Completed epochs saved; rerun this same script.')
     factor=lr_factor((ep-1)*steps_per_epoch+batch_no,CFG['epochs']*steps_per_epoch)
     for pg,base_lr in zip(opt.param_groups,base_lrs):pg['lr']=base_lr*factor
     opt.zero_grad(set_to_none=True)
     for ii in idx.split(CFG['microbatch_patients']):
      logits=model(batch(arm,'train',ii));loss=lossfn(logits,ytr[ii].to(DEV));assert torch.isfinite(loss)
      (loss*len(ii)/len(idx)).backward();loss_sum+=float(loss.detach())*len(ii);count+=len(ii)
     nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],CFG['grad_clip'],error_if_nonfinite=True);opt.step()
    m=val(model);hist.append({'epoch':ep,'train_loss':loss_sum/count,'validation':m})
    print(f'{run_seed} {arm} epoch {ep}: loss {loss_sum/count:.4f}, AUROC {m["auroc"]:.4f}, AP {m["average_precision"]:.4f}',flush=True)
    if m['auroc']>best+CFG['min_delta']:
     best=m['auroc'];best_epoch=ep;bad=0;pt(bestfile,{'signature':SIG,'arm':arm,'seed':run_seed,'epoch':ep,'trainable':trainable_state(model),'targets':model.targets})
    else:bad+=1
    pt(last,{'signature':SIG,'arm':arm,'seed':run_seed,'epoch':ep,'trainable':trainable_state(model),'optimizer':opt.state_dict(),'history':hist,'best':best,'best_epoch':best_epoch,'bad':bad})
    js(dest/'history.json',hist)
    if bad>=CFG['patience']:stop='early_stopping';break
  ck=torch.load(bestfile,map_location='cpu',weights_only=True);assert ck['signature']==SIG and ck['seed']==run_seed and ck['arm']==arm
  restore_trainable(model,ck['trainable']);bestmetrics,y,p=val(model,True)
  assert len(y)==len(bags['val']) and np.isfinite(p).all()
  js(predfile,[{'patient_id':sid,'group_id':split['group_mapping'][sid],'label':int(yi),'probability':float(pi)} for (sid,_,_),yi,pi in zip(bags['val'],y,p)])
  result={'arm':arm,'seed':run_seed,'base_encoder_parameters':86187264,'trainable_parameters':ntrain,'lora_targets':model.targets,'best_epoch':best_epoch,'validation':bestmetrics,'checkpoint_sha256':sha(bestfile),'predictions_sha256':sha(predfile),'completed_epochs':len(hist),'stop_reason':stop}
  js(done,result);results[str(run_seed)][arm]=result
  del model,opt,ck;gc.collect();torch.cuda.empty_cache()
# Patient-linked paired bootstrap of the difference in seed-mean AUROC.
# This is development uncertainty, not a held-out significance claim.
seeds=CFG['seeds']; predictions={}; reference=None
for rs in seeds:
 for arm in ('frozen','lora'):
  rows=json.loads((R/f'seed_{rs}'/arm/'validation_predictions.json').read_text());ids=[(r['patient_id'],r['group_id'],r['label']) for r in rows]
  if reference is None:reference=ids
  assert ids==reference
  predictions[rs,arm]=np.array([r['probability'] for r in rows])
y=np.array([r[2] for r in reference]);groups=np.array([r[1] for r in reference]);unique=np.unique(groups);gi=[np.flatnonzero(groups==g) for g in unique]
rng=np.random.default_rng(718);boot=[]
for _ in range(1000):
 ix=np.concatenate([gi[k] for k in rng.integers(0,len(gi),len(gi))]); yy=y[ix]
 if len(np.unique(yy))<2:continue
 boot.append(float(np.mean([roc_auc_score(yy,predictions[rs,'lora'][ix])-roc_auc_score(yy,predictions[rs,'frozen'][ix]) for rs in seeds])))
summary={}
for arm in ('frozen','lora'):
 summary[arm]={}
 for key in ('auroc','average_precision','balanced_accuracy_at_0_5','f1_at_0_5'):
  vv=[results[str(rs)][arm]['validation'][key] for rs in seeds];summary[arm][key]={'mean':float(np.mean(vv)),'sd_across_seeds':float(np.std(vv,ddof=1)),'per_seed':vv}
deltas=[results[str(rs)]['lora']['validation']['auroc']-results[str(rs)]['frozen']['validation']['auroc'] for rs in seeds]
audit={'status':'M6_AST_LORA_VALIDATION_COMPLETE','research_only':True,'test_evaluated':False,'train_patients':len(bags['train']),'validation_patients':len(bags['val']),'validation_linked_groups':len(unique),'summary':summary,'paired_auroc_delta_per_seed':deltas,'paired_auroc_delta_mean':float(np.mean(deltas)),'paired_linked_group_bootstrap_95pct_ci':np.quantile(boot,[.025,.975]).tolist(),'bootstrap_valid_replicates':len(boot),'gpu':torch.cuda.get_device_name(),'session_seconds':time.monotonic()-START,'signature':SIG,'training_source_sha256':sha(source_file),'limitations':['Validation-only comparison; selection bias remains','Four deterministic 4s clips per patient; not complete recordings','AudioSet-pretrained AST; no physical or clinical validation','Same validation used for epoch selection and analysis; test locked','Development follow-up motivated by M5; not confirmatory. Both arms use same new 8-epoch head recipe; compare within M6, not directly against M5 or M4.' ,'Frozen features verified and reused from M5; LoRA recomputes AST embeddings. Zero-adapter parity is checked for one validation bag; numerical equivalence for all bags is not established.']}
js(R/'audit.json',audit);print('\n=== FINAL M6 AST LORA AUDIT ===\n'+json.dumps(audit,indent=2),flush=True);print('Saved:',R,flush=True)
