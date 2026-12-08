"""M11b offline model bundle export and reload parity. Research only; no test scoring."""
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
D=Path('/content/drive/MyDrive/AuscultaForge_AI'); M=D/'manifests'; R=D/'runs/heartresearch_desktop_bundle_v1';R.mkdir(parents=True,exist_ok=True)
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
revision='f826b80d28226b62986cc218e5cec390b1096902'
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




import platform, resource
M9=D/'runs/heartresearch_murmur_preservation_v1'
M10=D/'runs/heartresearch_dual_branch_v1'
a9=read(M9/'audit.json');a10=read(M10/'audit.json')
assert a10['status']=='M10_DUAL_BRANCH_VALIDATION_COMPLETE' and not a10['test_evaluated']
assert a9['status']=='M9_MURMUR_PRESERVATION_VALIDATION_COMPLETE' and not a9['test_evaluated']
assert sha(M9/'audit.json')==a10['signature']['m9_audit_sha256']
assert sha(M9/'private_predictions.json')==a9['private_predictions_sha256']
assert a10['signature']['m6_signature']==sig6
mp1=D/'runs/heartseg_tcn_pilot_v1/heartseg_tcn_cpu.pt'
mp3=D/'runs/heartqc_sim_pilot_v1/heartqc_cpu.pt'
for path,key in [(mp1,'m1_model_sha256'),(mp,'m2_model_sha256'),(mp3,'m3_model_sha256')]:
 assert sha(path)==a10['signature'][key],key
SEED=51  # fixed first seed, not the highest-scoring seed
dest=M6/f'seed_{SEED}'/'lora';summ=read(dest/'summary.json')
ckpath=dest/'best_trainable.pt'
assert sha(ckpath)==summ['checkpoint_sha256']
assert sha(dest/'validation_predictions.json')==summ['predictions_sha256']
ck=torch.load(ckpath,map_location='cpu',weights_only=True)
assert ck['signature']==sig6 and ck['seed']==SEED and ck['arm']=='lora'
stored=read(M9/'private_predictions.json')
ids=sorted(str(r['patient_id']) for r in stored)
assert len(ids)==133 and len(set(ids))==133 and set(ids)<=set(split['splits']['val'])
selected=[ids[i] for i in np.linspace(0,len(ids)-1,8,dtype=int)]
records={sid:[] for sid in selected}
for row in index['records']:
 if row['patient_id'] in records:records[row['patient_id']].append(row)
assert all(records.values())
def normalize(x):
 x=np.asarray(x,np.float32)
 return ((x-x.mean())/max(float(x.std()),1e-6)).astype(np.float32)
bags=[]
for sid in selected:
 rr=sorted(records[sid],key=lambda x:x['record_id']);clips=[]
 for j in range(4):
  row=rr[int(j*(len(rr)-1)/3)]
  a,sr=sf.read(DATA/row['wav'],dtype='float32')
  assert sr==4000 and a.ndim==1 and np.isfinite(a).all()
  if len(a)<16000:a=np.pad(a,(0,16000-len(a)))
  off=int((len(a)-16000)*(.2+.6*j/3))
  clips.append(normalize(signal.resample_poly(a[off:off+16000],1,2)))
 bags.append(np.stack(clips))
bags=np.stack(bags);assert bags.shape==(8,4,8000)
# Same fixed DSP path as M9/M10, exact selected patient bags.
waves=np.stack([normalize(signal.resample_poly(dsp(x,dsp_cfg),8,1)) for x in bags.reshape(-1,8000)]).reshape(8,4,64000)
extractor=AutoFeatureExtractor.from_pretrained(BASE,revision=revision,trust_remote_code=False)
specs=[extractor(list(w),sampling_rate=16000,return_tensors='pt')['input_values'][None] for w in waves]
assert all(x.shape==(1,4,1024,128) for x in specs)
source=R/'training_source.py'
if source.exists():assert source.read_bytes()==Path(__file__).read_bytes()
else:source.write_bytes(Path(__file__).read_bytes())
SIG={'m10_audit_sha256':sha(M10/'audit.json'),'m9_audit_sha256':sha(M9/'audit.json'),'ast_checkpoint_sha256':sha(ckpath),'ast_seed':SEED,'m1_model_sha256':sha(mp1),'m2_model_sha256':sha(mp),'m3_model_sha256':sha(mp3),'base_revision':revision,'selection':'8 evenly spaced sorted validation patient IDs, no label filtering beyond original M9','thread_counts':[1,2],'source_sha256':sha(source),'test_evaluated':False}
if (R/'signature.json').exists():assert read(R/'signature.json')==SIG
else:js(R/'signature.json',SIG)
# Fixed subset replay on GPU, then CPU float32.
model=BagModel('lora',SEED).to(DEV);restore_trainable(model,ck['trainable']);model.eval()
assert model.targets==ck['targets']
model.requires_grad_(False)
@torch.inference_mode()
def scores(model,inputs):
 return np.array([float(torch.sigmoid(model(x)).item()) for x in inputs])
gpu=scores(model,[x.to(DEV) for x in specs])
lookup={str(r['patient_id']):r for r in stored}
expected=np.array([lookup[s]['scores']['reference_2k_dsp'][str(SEED)] for s in selected])
gpu_error=float(np.max(np.abs(gpu-expected)))
assert gpu_error<=.02,gpu_error
print('GPU replay max probability error',gpu_error,flush=True)
model=model.cpu().eval();gc.collect();torch.cuda.empty_cache()
torch.set_num_threads(2)
torch.set_float32_matmul_precision('highest')
# CPU inference uses identical architecture but disables CUDA autocast.
@torch.inference_mode()
def cpu_forward(m,x):
 b,k,t,f=x.shape
 z=m.encoder(input_values=x.reshape(b*k,t,f),return_dict=True).pooler_output
 return m.head(z.float().reshape(b,k,768).mean(1)).squeeze(-1)
@torch.inference_mode()
def cpu_scores(m):
 return np.array([float(torch.sigmoid(cpu_forward(m,x)).item()) for x in specs])
unmerged=cpu_scores(model)
assert np.isfinite(unmerged).all()

# Algebraic adapter merge: W + alpha/r * B @ A; no training, retain originals.
merged_count=0
with torch.no_grad():
 for name,mod in list(model.encoder.named_modules()):
  if isinstance(mod,LoRALinear):
   base=mod.base
   base.weight.add_((mod.B.float()@mod.A.float()).to(base.weight.dtype)*mod.scale)
   parent,attr=name.rsplit('.',1);setattr(model.encoder.get_submodule(parent),attr,base)
   merged_count+=1
assert merged_count==24
assert not any(isinstance(m,LoRALinear) for m in model.modules())
merged=cpu_scores(model)
merge_error=float(np.max(np.abs(merged-unmerged)))
assert np.isfinite(merged).all() and merge_error<=1e-4,merge_error
print('CPU merged/unmerged max probability error',merge_error,flush=True)


import shutil, zipfile
from safetensors.torch import save_file, load_file
M11=D/'runs/heartresearch_cpu_feasibility_v1'
a11=read(M11/'audit.json')
assert a11['status']=='M11_CPU_FEASIBILITY_COMPLETE' and a11['test_evaluated'] is False
assert sha(M11/'training_source.py')==a11['signature']['source_sha256']
assert a11['signature']['ast_checkpoint_sha256']==sha(ckpath)
assert a11['signature']['m10_audit_sha256']==sha(M10/'audit.json')
assert a11['ast_seed']==SEED and a11['merged_lora_modules']==merged_count
B=R/'bundle'
B.mkdir(exist_ok=True)
assert not (R/'audit.json').exists(), 'Bundle already completed; use original audit, do not overwrite'
for name,src in [('heartqc_cpu.pt',mp3),('heartclean_cpu.pt',mp),('heartseg_tcn_cpu.pt',mp1)]:
 shutil.copyfile(src,B/name);assert sha(B/name)==sha(src)
# Export CPU float32 merged encoder in standard HF safetensors format, separate head.
model.encoder.save_pretrained(B/'ast_encoder',safe_serialization=True)
extractor.save_pretrained(B/'ast_encoder')
save_file({k:v.detach().cpu().contiguous() for k,v in model.head.state_dict().items()},str(B/'ast_head.safetensors'))
# Keep fixture synthetic, not a patient recording, and include no patient IDs or scores.
t=np.arange(8000,dtype=np.float64)/2000
rng=np.random.default_rng(1108)
def fixture(k):
 a=np.zeros_like(t)
 for center in np.arange(.2,4,.78):
  for delay,hz,amp in [(0,70,1),(.29,105,.65)]:
   z=t-center-delay
   a+=amp*np.sin(2*np.pi*hz*z)*np.exp(-.5*(z/.035)**2)
 a+=.02*rng.standard_normal(len(t))+.03*np.sin(2*np.pi*(50+k)*t)
 return normalize(a)
fx=np.stack([fixture(k) for k in range(4)])
np.save(B/'synthetic_2khz_bag.npy',fx,allow_pickle=False)
def ast_input(bag,ex):
 return ex([normalize(signal.resample_poly(dsp(x,dsp_cfg),8,1)) for x in bag],sampling_rate=16000,return_tensors='pt')['input_values'][None]
with torch.inference_mode():
 fixture_score=float(torch.sigmoid(cpu_forward(model,ast_input(fx,extractor))).item())
# Fresh local-only reload; no network or remote code for the packaged AST.
class Reloaded(nn.Module):
 def __init__(self):
  super().__init__()
  self.encoder=AutoModel.from_pretrained(B/'ast_encoder',local_files_only=True,trust_remote_code=False,attn_implementation='sdpa')
  self.head=nn.Sequential(nn.LayerNorm(768),nn.Linear(768,128),nn.GELU(),nn.Dropout(.1),nn.Linear(128,1))
  self.head.load_state_dict(load_file(str(B/'ast_head.safetensors'),device='cpu'),strict=True)
reload_model=Reloaded().cpu().eval()
reload_extractor=AutoFeatureExtractor.from_pretrained(B/'ast_encoder',local_files_only=True,trust_remote_code=False)
with torch.inference_mode():
 reloaded=cpu_scores(reload_model)
 reload_fixture=float(torch.sigmoid(cpu_forward(reload_model,ast_input(fx,reload_extractor))).item())
reload_error=float(np.max(np.abs(reloaded-merged)))
assert reload_error<=1e-5 and abs(reload_fixture-fixture_score)<=1e-5
qc=torch.jit.load(str(B/'heartqc_cpu.pt'),map_location='cpu').eval()
cl=torch.jit.load(str(B/'heartclean_cpu.pt'),map_location='cpu').eval()
sg=torch.jit.load(str(B/'heartseg_tcn_cpu.pt'),map_location='cpu').eval()
with torch.inference_mode():
 z=torch.from_numpy(fx[:1,None])
 q=qc(z);c=cl(z)
 s=sg(torch.from_numpy(normalize(signal.resample_poly(c.numpy()[0,0],1,2))[None,None]))
assert list(q.shape)==[1,8] and list(c.shape)==[1,1,8000] and list(s.shape)==[1,4,400]
assert all(torch.isfinite(x).all() for x in (q,c,s))
js(B/'synthetic_expected.json',{'fixture':'synthetic only; no accuracy meaning','ast_probability_like_score':fixture_score,'qc_logits':q.numpy().tolist(),'clean_output_shape':list(c.shape),'seg_output_shape':list(s.shape),'ast_reload_tolerance':1e-5})
contract={'bundle_version':'auscultaforge-research-2026-12-08-v1','research_only':True,'test_evaluated':False,'ast_seed':51,'ast_base':BASE,'ast_revision':revision,'ast_dtype':'float32','ast_input':'4 x 4 seconds, 2000 Hz normalized, fixed DSP, resample 8x to 16000 Hz, DC/std normalize, local AST feature extractor -> [1,4,1024,128]','ast_head':'LayerNorm(768), Linear(768,128), GELU, Dropout(.1) disabled in eval, Linear(128,1), sigmoid on mean pooler embedding across four clips','dsp_config':dsp_cfg,'qc_input':'[B,1,8000] normalized 2 kHz float32','qc_classes':['unmodified','white','colored','hum','motion','mixed','contact_loss','clipping'],'clean_input':'[B,1,8000] normalized 2 kHz float32','seg_input':'[B,1,4000] normalized 1 kHz float32','seg_classes':['S1','systole','S2','diastole'],'seg_output':'[B,4,400] logits, 100 Hz','policy':'Preserve original WAV. QC advisory only. Clean only predicted additive classes for display and segmentation; independent fixed DSP/AST path. Never use scores for diagnosis.','dependencies':{'torch':str(torch.__version__),'transformers':str(transformers_version),'numpy':str(np.__version__)},'provenance':{'m11_audit_sha256':sha(M11/'audit.json'),'m6_seed51_checkpoint_sha256':sha(ckpath),'m1_sha256':sha(mp1),'m2_sha256':sha(mp),'m3_sha256':sha(mp3)},'limitations':['Single seed 51, not M10 three-seed ensemble','Offline CPU package, not target Windows tested','No license redistribution audit completed; retain private','No clinical, physical, streaming or independent test claim']}
js(B/'MODEL_CONTRACT.json',contract)
(B/'README.md').write_text('# AuscultaForge research model bundle\nPrivate engineering handoff only. Verify manifest hashes before loading trusted files. Read MODEL_CONTRACT.json. Original clinical recordings, patient identifiers, validation predictions and training data are not included. No automated diagnostic decisions. Target Windows dependency installation and application integration are pending.\n',encoding='utf-8')
files={str(p.relative_to(B)): {'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(B.rglob('*')) if p.is_file() and p.name!='MANIFEST.json'}
js(B/'MANIFEST.json',{'files':files,'research_only':True})
out=R/'auscultaforge_research_models_v1.zip'
tmp=out.with_suffix('.zip.partial')
with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_STORED) as z:
 for p in sorted(B.rglob('*')):
  if p.is_file():z.write(p,p.relative_to(B))
with zipfile.ZipFile(tmp) as z:
 assert z.testzip() is None
 assert set(z.namelist())==set(files)|{'MANIFEST.json'}
os.replace(tmp,out)
audit={'status':'M11B_DESKTOP_BUNDLE_EXPORT_COMPLETE','research_only':True,'test_evaluated':False,'training_performed':False,'ast_seed':51,'merged_modules':merged_count,'cpu_merge_max_probability_error':merge_error,'local_reload_max_probability_error':reload_error,'synthetic_fixture_reload_error':abs(reload_fixture-fixture_score),'gpu_replay_max_probability_error':gpu_error,'bundle_zip':out.name,'bundle_zip_sha256':sha(out),'bundle_zip_bytes':out.stat().st_size,'bundle_file_count':len(files)+1,'manifest_sha256':sha(B/'MANIFEST.json'),'signature':SIG,'session_seconds':time.monotonic()-START,'limitations':contract['limitations']}
js(R/'audit.json',audit)
print('\n=== FINAL M11B DESKTOP BUNDLE AUDIT ===\n'+json.dumps(audit,indent=2),flush=True)
print('Saved:',out,flush=True)
