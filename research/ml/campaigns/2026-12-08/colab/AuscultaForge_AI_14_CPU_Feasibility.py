"""M11 CPU feasibility and LoRA merge parity; fixed validation subset, no training or held-out test."""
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
D=Path('/content/drive/MyDrive/AuscultaForge_AI'); M=D/'manifests'; R=D/'runs/heartresearch_cpu_feasibility_v1';R.mkdir(parents=True,exist_ok=True)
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
def timing(fn,items,warmup=2):
 for x in items[:warmup]:fn(x)
 ms=[]
 for x in items:
  t=time.perf_counter();fn(x);ms.append(1000*(time.perf_counter()-t))
 return {'n':len(ms),'median_ms':float(np.median(ms)),'p95_ms':float(np.quantile(ms,.95)),'min_ms':min(ms),'max_ms':max(ms)}
timings={}
for threads in (1,2):
 torch.set_num_threads(threads)
 timings[str(threads)]={'ast_unmerged_forward':timing(lambda x:cpu_forward(model,x),specs)}
 print('CPU',threads,'threads AST unmerged median ms',timings[str(threads)]['ast_unmerged_forward']['median_ms'],flush=True)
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
qc=torch.jit.load(str(mp3),map_location='cpu').eval()
seg=torch.jit.load(str(mp1),map_location='cpu').eval()
clean=torch.jit.load(str(mp),map_location='cpu').eval()
clips=[normalize(x) for x in bags.reshape(-1,8000)]
@torch.inference_mode()
def display_path(x):
 z=torch.from_numpy(x[None,None])
 label=int(qc(z).argmax(1).item())
 if 1<=label<=5:z=clean(z)
 a=normalize(signal.resample_poly(z.numpy()[0,0],1,2))
 p=seg(torch.from_numpy(a[None,None]))
 return label,p
@torch.inference_mode()
def full_research(bag):
 wave=[normalize(signal.resample_poly(dsp(x,dsp_cfg),8,1)) for x in bag]
 inp=extractor(wave,sampling_rate=16000,return_tensors='pt')['input_values'][None]
 return cpu_forward(model,inp)
@torch.inference_mode()
def full_pipeline(bag):
 for x in bag:display_path(x)
 return full_research(bag)
@torch.inference_mode()
def qc_fn(x):return qc(torch.from_numpy(x[None,None]))
@torch.inference_mode()
def clean_fn(x):return clean(torch.from_numpy(x[None,None]))
@torch.inference_mode()
def seg_fn(x):return seg(torch.from_numpy(x[None,None]))
clips1=[normalize(signal.resample_poly(x,1,2)) for x in clips]
for threads in (1,2):
 torch.set_num_threads(threads)
 timings[str(threads)].update({
 'ast_merged_forward':timing(lambda x:cpu_forward(model,x),specs),
 'qc_4s_clip':timing(qc_fn,clips),
 'clean_4s_clip':timing(clean_fn,clips),
 'seg_4s_clip':timing(seg_fn,clips1),
 'display_path_4s_clip':timing(display_path,clips),
 'research_path_4clip_bag':timing(full_research,list(bags)),
 'full_dual_branch_4clip_bag':timing(full_pipeline,list(bags))})
 print('CPU',threads,'threads full bag median ms',timings[str(threads)]['full_dual_branch_4clip_bag']['median_ms'],flush=True)
# Record process high-water RSS, not model-only or per-path memory.
cpu_name='unknown'
if Path('/proc/cpuinfo').exists():
 for line in Path('/proc/cpuinfo').read_text().splitlines():
  if line.startswith('model name'):cpu_name=line.split(':',1)[1].strip();break
audit={'status':'M11_CPU_FEASIBILITY_COMPLETE','research_only':True,'test_evaluated':False,'training_performed':False,'subset_patients':8,'subset_clips':32,'ast_seed':SEED,'merged_lora_modules':merged_count,'gpu_replay_max_probability_error':gpu_error,'cpu_unmerged_vs_gpu_max_probability_error':float(np.max(np.abs(unmerged-gpu))),'cpu_merged_vs_unmerged_max_probability_error':merge_error,'cpu_merged_vs_gpu_max_probability_error':float(np.max(np.abs(merged-gpu))),'cpu_merged_vs_gpu_threshold_disagreements':int(((merged>=.5)!=(gpu>=.5)).sum()),'cpu_merged_parameter_bytes':sum(p.numel()*p.element_size() for p in model.parameters()),'small_model_artifact_bytes':{'qc':mp3.stat().st_size,'clean':mp.stat().st_size,'seg':mp1.stat().st_size},'timings':timings,'environment':{'cpu':cpu_name,'logical_cpus':os.cpu_count(),'cpu_affinity_count':len(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None,'platform':platform.platform(),'torch':str(torch.__version__),'process_peak_rss_mib_linux':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024},'signature':SIG,'session_seconds':time.monotonic()-START,'limitations':['Eight fixed validation bags, no accuracy/generalization claim','Single fixed AST seed 51, not three-seed ensemble equivalence','CPU float32 versus GPU bf16 autocast can alter scores','Timing is Colab Linux CPU, not target Windows or HP hardware','p95 on eight bags is descriptive only; no sustained streaming or UI latency test','Merged model evaluated in RAM only; no serialized desktop release, quantization or app integration yet','Offline 4-second clips; no clinical or physical validation']}
js(R/'audit.json',audit)
print('\n=== FINAL M11 CPU FEASIBILITY AUDIT ===\n'+json.dumps(audit,indent=2),flush=True)
print('Saved:',R,flush=True)
