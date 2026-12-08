"""M4 stability development follow-up: paired frozen/LoRA arms, reduced learning rates, deterministic warmup and cosine decay. No test scoring or clinical claims."""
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
D=Path('/content/drive/MyDrive/AuscultaForge_AI'); M=D/'manifests'; R=D/'runs/heartresearch_wav2vec2_lora_stability_v3';R.mkdir(parents=True,exist_ok=True)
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
from transformers import AutoModel, __version__ as transformers_version
from huggingface_hub import model_info
from sklearn.metrics import roc_auc_score, average_precision_score, balanced_accuracy_score, f1_score
BASE='facebook/wav2vec2-base'
CFG={'seeds':[51,73,97],'epochs':12,'batch_patients':4,'clips_per_patient':4,'clip_seconds':4,'fs':16000,'rank':8,'alpha':16,'head_lr':0.0003,'lora_lr':0.00005,'max_session_seconds':2400,'patience':5,'min_delta':0.0001,'warmup_fraction':0.1,'minimum_lr_fraction':0.1,'grad_clip':1.0,'weight_decay':0.001}
START=time.monotonic()
DEV=torch.device('cuda'); torch.set_float32_matmul_precision('high')
if (R/'signature.json').exists(): revision=json.loads((R/'signature.json').read_text())['base_revision']
else: revision='0b5b8e868dd84f03fd87d01f9c4ff0f080fecfe8'
assert revision and len(revision)==40
SIG={'config':CFG,'base':BASE,'base_revision':revision,'split_sha256':sha(S),'index_sha256':sha(I),'archive_sha256':ah,'transformers':transformers_version,'torch':str(torch.__version__)}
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
print('M4 patient bags:',{p:len(v) for p,v in bags.items()},'base revision:',revision,'GPU:',torch.cuda.get_device_name(),flush=True)
class Bags(Dataset):
 def __init__(self,rows): self.rows=rows
 def __len__(self):return len(self.rows)
 def __getitem__(self,i):
  _,x,y=self.rows[i];return torch.from_numpy(x),torch.tensor(y,dtype=torch.float32)
class LoRALinear(nn.Module):
 def __init__(self,base,r=8,alpha=16):
  super().__init__();self.base=base;self.scale=alpha/r
  for p in base.parameters():p.requires_grad=False
  self.A=nn.Parameter(torch.empty(r,base.in_features));self.B=nn.Parameter(torch.zeros(base.out_features,r));nn.init.kaiming_uniform_(self.A,a=math.sqrt(5))
 def forward(self,x):
  return self.base(x)+torch.nn.functional.linear(torch.nn.functional.linear(x,self.A),self.B)*self.scale
class BagModel(nn.Module):
 def __init__(self,arm):
  super().__init__();self.arm=arm
  self.encoder=AutoModel.from_pretrained(BASE,revision=revision,trust_remote_code=False)
  self.encoder.requires_grad_(False);self.encoder.eval();self.targets=[]
  if arm=='lora':
   for name,mod in list(self.encoder.named_modules()):
    if isinstance(mod,nn.Linear) and name.endswith(('.q_proj','.v_proj')):
     parent,attr=name.rsplit('.',1);setattr(self.encoder.get_submodule(parent),attr,LoRALinear(mod,CFG['rank'],CFG['alpha']));self.targets.append(name)
   assert len(self.targets)==2*self.encoder.config.num_hidden_layers, self.targets
  seed(run_seed);h=self.encoder.config.hidden_size
  self.head=nn.Sequential(nn.LayerNorm(h),nn.Linear(h,128),nn.GELU(),nn.Dropout(.1),nn.Linear(128,1))
 def forward(self,x):
  b,k,t=x.shape;self.encoder.eval()
  with torch.set_grad_enabled(torch.is_grad_enabled() and self.arm=='lora'):
   z=self.encoder(input_values=x.reshape(b*k,t)).last_hidden_state.mean(1)
  return self.head(z.float().reshape(b,k,-1).mean(1)).squeeze(-1)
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
def val(model, return_predictions=False):
 model.eval();ps=[];ys=[]
 with torch.no_grad():
  for x,y in DataLoader(Bags(bags['val']),batch_size=CFG['batch_patients']):
   with torch.autocast('cuda',dtype=torch.bfloat16,enabled=torch.cuda.is_bf16_supported()): logits=model(x.to(DEV))
   ps.extend(torch.sigmoid(logits.float()).cpu().tolist());ys.extend(y.tolist())
 return (metrics(np.array(ys),np.array(ps)),np.array(ys),np.array(ps)) if return_predictions else metrics(np.array(ys),np.array(ps))
results={}
for run_seed in CFG['seeds']:
 results[str(run_seed)]={}
 for arm in ('frozen','lora'):
  dest=R/f'seed_{run_seed}'/arm;dest.mkdir(parents=True,exist_ok=True);done=dest/'summary.json';last=dest/'last.pt';bestfile=dest/'best_trainable.pt';predfile=dest/'validation_predictions.json'
  if done.exists() and predfile.exists():
   result=json.loads(done.read_text());assert sha(bestfile)==result['checkpoint_sha256'];assert sha(predfile)==result['predictions_sha256'];results[str(run_seed)][arm]=result;continue
  seed(run_seed);model=BagModel(arm).to(DEV);total=sum(p.numel() for p in model.parameters());ntrain=sum(p.numel() for p in model.parameters() if p.requires_grad)
  hp=list(model.head.parameters());ap=[p for p in model.encoder.parameters() if p.requires_grad]
  opt=torch.optim.AdamW([{'params':hp,'lr':CFG['head_lr']}]+([{'params':ap,'lr':CFG['lora_lr']}] if ap else []),weight_decay=CFG['weight_decay'])
  base_lrs=[g['lr'] for g in opt.param_groups]; steps_per_epoch=math.ceil(len(bags['train'])/CFG['batch_patients'])
  pos=sum(y for _,_,y in bags['train']);lossfn=nn.BCEWithLogitsLoss(pos_weight=torch.tensor((len(bags['train'])-pos)/pos,device=DEV))
  hist=[];start_epoch=1;best=-1.;best_epoch=0;bad=0
  if last.exists():
   c=torch.load(last,map_location='cpu',weights_only=True);assert c['signature']==SIG and c['arm']==arm and c['seed']==run_seed
   restore_trainable(model,c['trainable']);opt.load_state_dict(c['optimizer']);hist=c['history'];start_epoch=c['epoch']+1;best=c['best'];best_epoch=c['best_epoch'];bad=c['bad']
  print('seed',run_seed,arm,'trainable',ntrain,'targets',len(model.targets),flush=True)
  stop='early_stopping' if bad>=CFG['patience'] else 'epoch_limit'
  if bad<CFG['patience']:
   for ep in range(start_epoch,CFG['epochs']+1):
    seed(run_seed+ep);model.train();model.encoder.eval();g=torch.Generator().manual_seed(run_seed+ep);loss_sum=0.;count=0
    for batch_no,(x,y) in enumerate(DataLoader(Bags(bags['train']),batch_size=CFG['batch_patients'],shuffle=True,generator=g)):
     factor=lr_factor((ep-1)*steps_per_epoch+batch_no,CFG['epochs']*steps_per_epoch)
     for pg,base_lr in zip(opt.param_groups,base_lrs):pg['lr']=base_lr*factor
     if time.monotonic()-START>CFG['max_session_seconds']:raise SystemExit('Session cap reached. Completed epochs saved; rerun this same script to resume.')
     opt.zero_grad(set_to_none=True)
     with torch.autocast('cuda',dtype=torch.bfloat16,enabled=torch.cuda.is_bf16_supported()): logits=model(x.to(DEV));loss=lossfn(logits.float(),y.to(DEV))
     assert torch.isfinite(loss);loss.backward();nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],CFG['grad_clip'],error_if_nonfinite=True);opt.step();loss_sum+=loss.item()*len(y);count+=len(y)
    m=val(model);hist.append({'epoch':ep,'train_loss':loss_sum/count,'validation':m});print(f'{run_seed} {arm} epoch {ep}: loss {loss_sum/count:.4f}, AUROC {m["auroc"]:.4f}, AP {m["average_precision"]:.4f}, positive@0.5 {m["predicted_positives_at_0_5"]}/{len(bags["val"])}',flush=True)
    if m['auroc']>best+CFG['min_delta']:
     best=m['auroc'];best_epoch=ep;bad=0;pt(bestfile,{'signature':SIG,'arm':arm,'seed':run_seed,'epoch':ep,'trainable':trainable_state(model),'targets':model.targets})
    else:bad+=1
    pt(last,{'signature':SIG,'arm':arm,'seed':run_seed,'epoch':ep,'trainable':trainable_state(model),'optimizer':opt.state_dict(),'history':hist,'best':best,'best_epoch':best_epoch,'bad':bad});js(dest/'history.json',hist)
    if bad>=CFG['patience']:stop='early_stopping';break
  ck=torch.load(bestfile,map_location='cpu',weights_only=True);assert ck['signature']==SIG and ck['seed']==run_seed and ck['arm']==arm
  restore_trainable(model,ck['trainable']);bestmetrics,y,p=val(model,True)
  assert len(y)==len(bags['val']) and np.isfinite(p).all()
  js(predfile,[{'patient_id':sid,'group_id':split['group_mapping'][sid],'label':int(yi),'probability':float(pi)} for (sid,_,_),yi,pi in zip(bags['val'],y,p)])
  result={'arm':arm,'seed':run_seed,'total_parameters':total,'trainable_parameters':ntrain,'lora_targets':model.targets,'best_epoch':best_epoch,'validation':bestmetrics,'checkpoint_sha256':sha(bestfile),'predictions_sha256':sha(predfile),'completed_epochs':len(hist),'stop_reason':stop};js(done,result);results[str(run_seed)][arm]=result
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
audit={'status':'M4_STABILITY_VALIDATION_COMPLETE','research_only':True,'test_evaluated':False,'train_patients':len(bags['train']),'validation_patients':len(bags['val']),'validation_linked_groups':len(unique),'summary':summary,'paired_auroc_delta_per_seed':deltas,'paired_auroc_delta_mean':float(np.mean(deltas)),'paired_linked_group_bootstrap_95pct_ci':np.quantile(boot,[.025,.975]).tolist(),'bootstrap_valid_replicates':len(boot),'gpu':torch.cuda.get_device_name(),'session_seconds':time.monotonic()-START,'signature':SIG,'training_source_sha256':sha(source_file),'limitations':['Validation-only comparison; selection bias remains','Four deterministic 4s clips per patient; not complete recordings','Speech pretrained; no physical or clinical validation','Same validation used for epoch selection and analysis; test locked','Development follow-up motivated by v2 seed instability; not confirmatory. Compare paired arms within v3; do not select only the best seed.']}
js(R/'audit.json',audit);print('\n=== FINAL M4 STABILITY AUDIT ===\n'+json.dumps(audit,indent=2),flush=True);print('Saved:',R,flush=True)
