"""M9 frozen AST murmur-label preservation probe after HeartClean and DSP. Development only."""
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
D=Path('/content/drive/MyDrive/AuscultaForge_AI'); M=D/'manifests'; R=D/'runs/heartresearch_murmur_preservation_v1';R.mkdir(parents=True,exist_ok=True)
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

def seed(s):
 random.seed(s);np.random.seed(s);torch.manual_seed(s);torch.cuda.manual_seed_all(s)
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
def restore_trainable(model,state):
 d=dict(model.named_parameters());assert set(state)=={k for k,v in d.items() if v.requires_grad}
 with torch.no_grad():
  for k,v in state.items():d[k].copy_(v)
def metrics(y,p):
 return {'auroc':float(roc_auc_score(y,p)), 'average_precision':float(average_precision_score(y,p)), 'balanced_accuracy_at_0_5':float(balanced_accuracy_score(y,p>=.5)), 'f1_at_0_5':float(f1_score(y,p>=.5,zero_division=0)), 'confusion_matrix_tn_fp_fn_tp':confusion_matrix(y,p>=.5,labels=[0,1]).ravel().tolist(), 'predicted_positives_at_0_5':int(np.sum(p>=.5)), 'probability_min':float(p.min()),'probability_max':float(p.max())}


def noise(rng,kind):
 t=np.arange(N,dtype=np.float32)/FS
 w=rng.normal(size=N).astype(np.float32)
 if kind=='white':z=w
 elif kind=='colored':z=signal.sosfilt(signal.butter(2,120,fs=FS,output='sos'),w)
 elif kind=='hum':
  hz=float(rng.choice([50,60]));z=sum(np.sin(2*np.pi*hz*k*t+rng.uniform(0,2*np.pi))/k for k in (1,2,3))
 elif kind=='motion':
  z=signal.sosfilt(signal.butter(2,90,fs=FS,output='sos'),w); env=np.zeros(N)
  for _ in range(int(rng.integers(1,4))):
   center=rng.integers(0,N);width=rng.uniform(.035,.22)*FS;env+=np.exp(-.5*((np.arange(N)-center)/width)**2)
  z=z*env
 elif kind=='mixed':
  z=sum(noise(rng,k) for k in ('white','hum','motion'))
 else:raise ValueError(kind)
 z=np.asarray(z,dtype=np.float32);z-=np.float32(z.mean());return z/np.float32(max(rms(z),EPS))
def corrupt(c,rng,kind,snr):
 z=noise(rng,kind)*np.float32(rms(c)*10**(-snr/20));return (c+z).astype(np.float32)

def dsp(x,cfg):
 family=cfg['family']
 if family in ('bandpass','notch_bandpass'):
  z=x.astype(np.float64)
  if family=='notch_bandpass':
   for hz in (50,60,100,120,150,180):
    b,a=signal.iirnotch(hz,30,fs=FS)
    z=signal.filtfilt(b,a,z)
  sos=signal.butter(cfg['order'],[cfg['low'],cfg['high']],btype='bandpass',fs=FS,output='sos')
  return signal.sosfiltfilt(sos,z).astype(np.float32)
 if family=='spectral_subtraction':
  n=cfg['nfft'];_,_,Z=signal.stft(x,fs=FS,nperseg=n,noverlap=3*n//4,boundary='zeros',padded=True)
  power=np.abs(Z)**2
  noise_power=np.quantile(power,cfg['quantile'],axis=1,keepdims=True)
  gain=np.sqrt(np.maximum(cfg['floor']**2,1-cfg['strength']*noise_power/np.maximum(power,1e-12)))
  _,z=signal.istft(Z*gain,fs=FS,nperseg=n,noverlap=3*n//4,boundary=True)
  return z[:len(x)].astype(np.float32)
 raise ValueError(family)



M6=D/'runs/heartresearch_ast_lora_pilot_v1'
M8=D/'runs/heartclean_dsp_benchmark_v1'
M2=D/'runs/heartclean_resunet_pilot_v1'
def read(p):return json.loads(p.read_text())
a6=read(M6/'audit.json'); a8=read(M8/'audit.json'); a2=read(M2/'pilot_summary.json')
sig6=read(M6/'signature.json')
assert a6['status']=='M6_AST_LORA_VALIDATION_COMPLETE' and a8['status']=='M8_DSP_BENCHMARK_VALIDATION_COMPLETE' and a2['status']=='M2_PILOT_VALIDATION_COMPLETE'
assert all(a['test_evaluated'] is False and a['research_only'] for a in (a6,a8,a2))
assert sig6==a6['signature'] and sig6['base_revision']==revision and sig6['config']==CFG
assert sha(M6/'training_source.py')==a6['training_source_sha256']
for k in ('split_sha256','index_sha256','archive_sha256'):
 assert sig6[k]==SIG[k]==a8['signature'][k],k
assert sig6['transformers']==SIG['transformers'] and sig6['torch']==SIG['torch']
mp=M2/'heartclean_cpu.pt'
assert sha(mp)==a2['cpu_export_sha256']==a8['signature']['m2_export_sha256']
assert sha(M2/'pilot_summary.json')==a8['signature']['m2_audit_sha256']
dsp_cfg=a8['train_selected_config']
assert dsp_cfg=={'family':'spectral_subtraction','nfft':256,'quantile':0.2,'strength':2.0,'floor':0.1}
SEEDS=CFG['seeds']; FS=2000; N=8000; EPS=1e-8
KINDS=['white','colored','hum','motion','mixed']
LEVELS=[0,10]
ARMS=['original_4k','reference_2k','reference_2k_dsp','reference_2k_learned']+[f'{m}_{db}db' for db in LEVELS for m in ('noisy','dsp','learned')]
def rms(x):return float(np.sqrt(np.mean(np.asarray(x,dtype=np.float64)**2)))
def norm(x):
 x=np.asarray(x,dtype=np.float32);return ((x-x.mean())/max(float(x.std()),1e-6)).astype(np.float32)
def up(x,factor):return norm(signal.resample_poly(x,factor,1).astype(np.float32))
SIG={'m6_signature':sig6,'m6_audit_sha256':sha(M6/'audit.json'),'m8_audit_sha256':sha(M8/'audit.json'),'m2_model_sha256':sha(mp),'dsp_config':dsp_cfg,'noise_kinds':KINDS,'noise_seed':903000,'snr_db':LEVELS,'arms':ARMS,'primary_contrast':'learned minus train-selected DSP at 0 dB on three-seed mean scores','test_evaluated':False}
source=R/'training_source.py'
if source.exists():assert source.read_bytes()==Path(__file__).read_bytes()
else:source.write_bytes(Path(__file__).read_bytes())
SIG['source_sha256']=sha(source)
if (R/'signature.json').exists():assert read(R/'signature.json')==SIG
else:js(R/'signature.json',SIG)

# Preserve exact M6 clip selection, but read validation WAVs only.
labels={}
with (DATA/'training_data.csv').open(newline='',encoding='utf-8-sig') as f:
 for row in csv.DictReader(f):
  sid=str(int(row['Patient ID']));tag=row['Murmur'].strip()
  if patients[sid]=='val' and tag in ('Present','Absent'):labels[sid]=int(tag=='Present')
records={sid:[] for sid in labels}
for row in index['records']:
 if row['patient_id'] in records:records[row['patient_id']].append(row)
ids=sorted(labels);y=np.array([labels[s] for s in ids])
groups=np.array([split['group_mapping'][s] for s in ids])
assert len(ids)==133 and y.sum()==28 and len(np.unique(groups))==123 and all(records.values())
ref=np.empty((len(ids),4,16000),np.float32)
for i,sid in enumerate(ids):
 rr=sorted(records[sid],key=lambda x:x['record_id'])
 for j in range(4):
  row=rr[int(j*(len(rr)-1)/3)]
  a,sr=sf.read(DATA/row['wav'],dtype='float32')
  assert sr==4000 and a.ndim==1 and np.isfinite(a).all()
  if len(a)<16000:a=np.pad(a,(0,16000-len(a)))
  off=int((len(a)-16000)*(.2+.6*j/3))
  ref[i,j]=a[off:off+16000]
clean=torch.jit.load(str(mp),map_location=DEV).eval()
@torch.inference_mode()
def clean_batch(x):
 out=[]
 for j in range(0,len(x),24):
  out.append(clean(torch.from_numpy(x[j:j+24,None]).to(DEV)).cpu().numpy()[:,0])
 z=np.concatenate(out);assert z.shape==x.shape and np.isfinite(z).all()
 return z

# Original path exactly as M6. Separate 2 kHz reference quantifies bandwidth loss.
flat=ref.reshape(-1,16000)
c2=np.stack([norm(signal.resample_poly(x,1,2)) for x in flat])
assert c2.shape==(532,8000)
wave={'original_4k':np.stack([up(x,4) for x in flat]),
      'reference_2k':np.stack([up(x,8) for x in c2]),
      'reference_2k_dsp':np.stack([up(dsp(x,dsp_cfg),8) for x in c2]),
      'reference_2k_learned':np.stack([up(x,8) for x in clean_batch(c2)])}
for db in LEVELS:
 # Same normalized noise waveform at both strengths; no label-dependent assignment.
 noisy=np.stack([corrupt(c,np.random.default_rng(903000+i),KINDS[i%len(KINDS)],db) for i,c in enumerate(c2)])
 wave[f'noisy_{db}db']=np.stack([up(x,8) for x in noisy])
 wave[f'dsp_{db}db']=np.stack([up(dsp(x,dsp_cfg),8) for x in noisy])
 wave[f'learned_{db}db']=np.stack([up(x,8) for x in clean_batch(noisy)])
del clean,flat,ref,c2,noisy;gc.collect();torch.cuda.empty_cache()
extractor=AutoFeatureExtractor.from_pretrained(BASE,revision=revision,trust_remote_code=False)
# Process one arm at a time to keep RAM bounded; one patient per forward.
pred={};replay={}
models={}
for s in SEEDS:
 dest=M6/f'seed_{s}'/'lora';summ=read(dest/'summary.json')
 assert sha(dest/'best_trainable.pt')==summ['checkpoint_sha256']
 assert sha(dest/'validation_predictions.json')==summ['predictions_sha256']
 rows=read(dest/'validation_predictions.json')
 assert [(str(r['patient_id']),str(r['group_id']),int(r['label'])) for r in rows]==[(sid,str(g),int(yi)) for sid,g,yi in zip(ids,groups,y)]
 replay[s]=np.array([r['probability'] for r in rows])
 ck=torch.load(dest/'best_trainable.pt',map_location='cpu',weights_only=True)
 assert ck['signature']==sig6 and ck['seed']==s and ck['arm']=='lora'
 model=BagModel('lora',s).to(DEV)
 restore_trainable(model,ck['trainable']);model.eval();model.requires_grad_(False)
 models[s]=model
 del ck
for arm in ARMS:
 ps={s:[] for s in SEEDS}
 for i in range(len(ids)):
  inputs=extractor(list(wave[arm][4*i:4*i+4]),sampling_rate=16000,return_tensors='pt')['input_values']
  assert inputs.shape==(4,1024,128)
  x=inputs[None].to(DEV)
  with torch.inference_mode():
   for s,model in models.items():ps[s].append(float(torch.sigmoid(model(x)).item()))
 for s in SEEDS:
  p=np.asarray(ps[s]);assert np.isfinite(p).all()
  pred[arm,s]=p
  if arm=='original_4k':
   err=float(np.max(np.abs(p-replay[s])))
   delta=float(abs(roc_auc_score(y,p)-roc_auc_score(y,replay[s])))
   print('Original replay',s,'max probability difference',err,'AUROC difference',delta,flush=True)
   assert err<=.02 and delta<=.005,'M6 replay failed; stop before interpreting processed inputs'
 print(arm, {s:round(roc_auc_score(y,pred[arm,s]),4) for s in SEEDS},flush=True)
 del wave[arm]
# Private patient-level evidence, never publish these rows.
js(R/'private_predictions.json',[{'patient_id':sid,'group_id':str(groups[i]),'label':int(y[i]),'scores':{arm:{str(s):float(pred[arm,s][i]) for s in SEEDS} for arm in ARMS}} for i,sid in enumerate(ids)])
ensemble={arm:np.mean([pred[arm,s] for s in SEEDS],axis=0) for arm in ARMS}
summary={arm:{'ensemble':metrics(y,ensemble[arm]),'per_seed':{str(s):metrics(y,pred[arm,s]) for s in SEEDS}} for arm in ARMS}
pairs=[('reference_2k','original_4k'),('reference_2k_learned','reference_2k'),('reference_2k_dsp','reference_2k')]
for db in LEVELS:pairs.extend([(f'learned_{db}db',f'dsp_{db}db'),(f'learned_{db}db',f'noisy_{db}db'),(f'learned_{db}db','reference_2k')])
gi=[np.flatnonzero(groups==g) for g in np.unique(groups)]
rng=np.random.default_rng(904);boot={f'{a}_minus_{b}':[] for a,b in pairs}
for _ in range(2000):
 ix=np.concatenate([gi[k] for k in rng.integers(0,len(gi),len(gi))])
 if len(np.unique(y[ix]))<2:continue
 for a,b in pairs:boot[f'{a}_minus_{b}'].append(float(roc_auc_score(y[ix],ensemble[a][ix])-roc_auc_score(y[ix],ensemble[b][ix])))
contrasts={}
for a,b in pairs:
 k=f'{a}_minus_{b}';contrasts[k]={'auroc_delta':float(roc_auc_score(y,ensemble[a])-roc_auc_score(y,ensemble[b])),'paired_group_bootstrap_95pct_ci':np.quantile(boot[k],[.025,.975]).tolist(),'bootstrap_valid_replicates':len(boot[k]),'mean_absolute_score_change':float(np.mean(np.abs(ensemble[a]-ensemble[b]))),'positive_to_negative_at_0_5':int(((ensemble[b]>=.5)&(ensemble[a]<.5)&(y==1)).sum()),'negative_to_positive_at_0_5':int(((ensemble[b]<.5)&(ensemble[a]>=.5)&(y==1)).sum())}
audit={'status':'M9_MURMUR_PRESERVATION_VALIDATION_COMPLETE','research_only':True,'test_evaluated':False,'training_performed':False,'validation_patients':len(ids),'validation_linked_groups':len(gi),'summary':summary,'contrasts':contrasts,'original_replay':{str(s):{'max_probability_error':float(np.max(np.abs(pred['original_4k',s]-replay[s]))),'auroc_delta':float(roc_auc_score(y,pred['original_4k',s])-roc_auc_score(y,replay[s]))} for s in SEEDS},'private_predictions_sha256':sha(R/'private_predictions.json'),'signature':SIG,'session_seconds':time.monotonic()-START,'limitations':['Development-only reused validation cohort; no independent inference','Patient-level murmur labels and classifier score proxy cannot establish clinical murmur preservation or local waveform integrity','Synthetic additive noise only; four deterministic clips per patient; noise type cycles by clip ordinal','2 kHz bandwidth loss and per-clip normalization may affect classifier behavior; separate bandwidth control','Fixed threshold 0.5 is not a validated clinical operating point; scores uncalibrated','Bootstrap conditional on trained models; secondary contrasts exploratory, not multiplicity adjusted','No real hardware or clinical claims']}
js(R/'audit.json',audit)
print('\n=== FINAL M9 MURMUR PRESERVATION AUDIT ===\n'+json.dumps(audit,indent=2),flush=True)
print('Saved:',R,flush=True)
