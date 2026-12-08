"""M4 research pilot: frozen speech encoder versus native LoRA, patient-level murmur pattern classification. No test scoring or clinical claims."""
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
D=Path('/content/drive/MyDrive/AuscultaForge_AI'); M=D/'manifests'; R=D/'runs/heartresearch_wav2vec2_lora_pilot_v1';R.mkdir(parents=True,exist_ok=True)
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
CFG={'seed':51,'epochs':3,'batch_patients':6,'clips_per_patient':2,'clip_seconds':4,'fs':16000,'rank':8,'alpha':16,'head_lr':0.001,'lora_lr':0.0003,'max_session_seconds':1200}
START=time.monotonic()
DEV=torch.device('cuda'); torch.set_float32_matmul_precision('high')
if (R/'signature.json').exists(): revision=json.loads((R/'signature.json').read_text())['base_revision']
else: revision=model_info(BASE).sha
assert revision and len(revision)==40
SIG={'config':CFG,'base':BASE,'base_revision':revision,'split_sha256':sha(S),'index_sha256':sha(I),'archive_sha256':ah,'transformers':transformers_version,'torch':torch.__version__}
if (R/'signature.json').exists(): assert json.loads((R/'signature.json').read_text())==SIG, 'Run signature changed; preserve old run'
else: js(R/'signature.json',SIG)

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
# Precompute identical deterministic 2-clip bags for both arms; no test WAVs read.
bags={p:[] for p in ('train','val')}
for sid in sorted(labels):
 rr=sorted(records[sid],key=lambda x:x['record_id']); chosen=[]
 for j in range(CFG['clips_per_patient']):
  row=rr[int(j*(len(rr)-1)/max(1,CFG['clips_per_patient']-1))]
  a,sr=sf.read(DATA/row['wav'],dtype='float32');assert sr==ORIGINAL and a.ndim==1 and np.isfinite(a).all()
  if len(a)<L: a=np.pad(a,(0,L-len(a)))
  off=int((len(a)-L)*(.33 if j==0 else .67));a=a[off:off+L]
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
  seed(CFG['seed']);h=self.encoder.config.hidden_size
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
def metrics(y,p):
 return {'auroc':float(roc_auc_score(y,p)), 'average_precision':float(average_precision_score(y,p)), 'balanced_accuracy_at_0_5':float(balanced_accuracy_score(y,p>=.5)), 'f1_at_0_5':float(f1_score(y,p>=.5,zero_division=0)), 'confusion_matrix_tn_fp_fn_tp':confusion_matrix(y,p>=.5,labels=[0,1]).ravel().tolist()}
def val(model):
 model.eval();ps=[];ys=[]
 with torch.no_grad():
  for x,y in DataLoader(Bags(bags['val']),batch_size=CFG['batch_patients']):
   with torch.autocast('cuda',dtype=torch.bfloat16,enabled=torch.cuda.is_bf16_supported()): logits=model(x.to(DEV))
   ps.extend(torch.sigmoid(logits.float()).cpu().tolist());ys.extend(y.tolist())
 return metrics(np.array(ys),np.array(ps))
results={}
for arm in ('frozen','lora'):
 # Do not overwrite a completed arm. Resume only matching signatures.
 dest=R/arm;dest.mkdir(exist_ok=True);done=dest/'summary.json';last=dest/'last.pt';bestfile=dest/'best_trainable.pt'
 if done.exists():results[arm]=json.loads(done.read_text());continue
 seed(CFG['seed']);model=BagModel(arm).to(DEV);total=sum(p.numel() for p in model.parameters());ntrain=sum(p.numel() for p in model.parameters() if p.requires_grad)
 hp=list(model.head.parameters());ap=[p for p in model.encoder.parameters() if p.requires_grad]
 opt=torch.optim.AdamW([{'params':hp,'lr':CFG['head_lr']}]+([{'params':ap,'lr':CFG['lora_lr']}] if ap else []),weight_decay=.0001)
 pos=sum(y for _,_,y in bags['train']);lossfn=nn.BCEWithLogitsLoss(pos_weight=torch.tensor((len(bags['train'])-pos)/pos,device=DEV))
 hist=[];start_epoch=1;best=-1;best_epoch=0;bestmetrics=None
 if last.exists():
  c=torch.load(last,map_location='cpu',weights_only=True);assert c['signature']==SIG and c['arm']==arm
  restore_trainable(model,c['trainable']);opt.load_state_dict(c['optimizer']);hist=c['history'];start_epoch=c['epoch']+1;best=c['best'];best_epoch=c['best_epoch'];bestmetrics=c['bestmetrics']
 print(arm,'total',total,'trainable',ntrain,'LoRA targets',len(model.targets),flush=True)
 for ep in range(start_epoch,CFG['epochs']+1):
  seed(CFG['seed']+ep);model.train();model.encoder.eval();g=torch.Generator().manual_seed(CFG['seed']+ep);loss_sum=0.;count=0
  for x,y in DataLoader(Bags(bags['train']),batch_size=CFG['batch_patients'],shuffle=True,generator=g):
   if time.monotonic()-START>CFG['max_session_seconds']:raise SystemExit('Session time cap reached; completed epochs saved. Resume same script later.')
   opt.zero_grad(set_to_none=True)
   with torch.autocast('cuda',dtype=torch.bfloat16,enabled=torch.cuda.is_bf16_supported()): logits=model(x.to(DEV));loss=lossfn(logits.float(),y.to(DEV))
   assert torch.isfinite(loss);loss.backward();nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],5.);opt.step();loss_sum+=loss.item()*len(y);count+=len(y)
  m=val(model);hist.append({'epoch':ep,'train_loss':loss_sum/count,'validation':m});print(arm,'epoch',ep,'loss',round(loss_sum/count,4),'val AUROC',round(m['auroc'],4),flush=True)
  if m['auroc']>best:
   best=m['auroc'];best_epoch=ep;bestmetrics=m;pt(bestfile,{'signature':SIG,'arm':arm,'epoch':ep,'trainable':trainable_state(model),'targets':model.targets})
  pt(last,{'signature':SIG,'arm':arm,'epoch':ep,'trainable':trainable_state(model),'optimizer':opt.state_dict(),'history':hist,'best':best,'best_epoch':best_epoch,'bestmetrics':bestmetrics})
  js(dest/'history.json',hist)
 result={'arm':arm,'total_parameters':total,'trainable_parameters':ntrain,'lora_targets':model.targets,'best_epoch':best_epoch,'validation':bestmetrics,'checkpoint_sha256':sha(bestfile),'completed_epochs':len(hist)};js(done,result);results[arm]=result
 del model,opt;gc.collect();torch.cuda.empty_cache()
audit={'status':'M4_LORA_PILOT_VALIDATION_COMPLETE','research_only':True,'base_model':BASE,'base_revision':revision,'train_patients':len(bags['train']),'validation_patients':len(bags['val']),'test_evaluated':False,'arms':results,'validation_auroc_delta_lora_minus_frozen':results['lora']['validation']['auroc']-results['frozen']['validation']['auroc'],'gpu':torch.cuda.get_device_name(),'session_seconds':time.monotonic()-START,'signature':SIG,'limitations':['Speech-pretrained encoder; not PCG-specific; transfer benefit unknown','Two fixed 4-second clips per patient; may miss local murmur','Upsampling from 4kHz adds no acoustic information','New group-disjoint split; historical MurmurMIL scores not directly comparable','Single seed and validation-selected epoch; held-out test remains locked','No medical diagnosis or physical sensor validation']}
js(R/'audit.json',audit);print('\n=== FINAL M4 LORA PILOT AUDIT ===\n'+json.dumps(audit,indent=2),flush=True);print('Saved:',R,flush=True)
