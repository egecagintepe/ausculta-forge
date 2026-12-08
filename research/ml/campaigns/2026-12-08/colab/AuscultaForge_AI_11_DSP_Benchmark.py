"""M8: train-selected classical DSP versus frozen HeartClean on exact M2 validation pairs."""
from pathlib import Path
import json, hashlib, os, tarfile, time, random, math
from collections import defaultdict
import numpy as np
from scipy import signal
import soundfile as sf
import torch
from torch import nn
from torch.utils.data import Dataset, DataLoader
import matplotlib.pyplot as plt
from google.colab import drive
START=time.monotonic()
DEVICE=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
CFG=dict(seed=43,fs=2000,seconds=4,epochs=8,batch=24,draws=2,lr=0.001,patience=3,max_minutes=60,noise_types=['white','colored','hum','motion','mixed'],snr_db=[-5,0,5,10,15],model='ResidualUNet1D-v1',loss='wave_l1_plus_multires_spectral_v1',noise_version='controlled_corruption_v1')
RUN_ID='heartclean_dsp_benchmark_v1'
if not Path('/content/drive/MyDrive').is_dir(): drive.mount('/content/drive')
DRIVE=Path('/content/drive/MyDrive/AuscultaForge_AI'); MAN=DRIVE/'manifests'; RUN=DRIVE/'runs'/RUN_ID; RUN.mkdir(parents=True,exist_ok=True)
M1=DRIVE/'runs/heartseg_tcn_pilot_v1'; ROOT=Path('/content/auscultaforge_ai/m2_restore');ROOT.mkdir(parents=True,exist_ok=True)
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def savejson(p,obj):
 p=Path(p); q=p.with_name(p.name+'.partial');q.write_text(json.dumps(obj,indent=2,allow_nan=False,sort_keys=True));os.replace(q,p)
def savept(p,obj):
 q=p.with_name(p.name+'.partial');torch.save(obj,q);os.replace(q,p)
def seed(s):
 random.seed(s);np.random.seed(s);torch.manual_seed(s);torch.cuda.manual_seed_all(s)
seed(CFG['seed']);torch.backends.cudnn.benchmark=False
SPLIT=MAN/'circor_linked_split_research_v1.json'; INDEX=MAN/'circor_record_index_v1.json'; audit=json.loads((MAN/'circor_data_audit_v1.json').read_text()); split=json.loads(SPLIT.read_text());index=json.loads(INDEX.read_text())
assert audit['status']=='DATA_READY' and sha(SPLIT)==audit['split_sha256']=='ae205909261cc49a19f484d3a9617548629537d1765121a128e6358cf89ea475'
assert sha(INDEX)=='5d892db427b7be721398ad37b0edc07a75c91d8adcbc820d4bc17cb131771ed5'
assert index['dataset_csv_sha256']==split['csv_sha256']; ownership={}; pats={}
for part,ids in split['splits'].items():
 for sid in ids:
  assert sid not in pats;pats[sid]=part;g=split['group_mapping'][sid];assert g not in ownership or ownership[g]==part;ownership[g]=part
assert len(pats)==942
records=index['records']; assert len(records)==3163 and all(pats[r['patient_id']]==r['split'] for r in records)
ms=json.loads((M1/'pilot_summary.json').read_text()); mp=M1/'heartseg_tcn_cpu.pt';assert ms['split_sha256']==sha(SPLIT) and ms['index_sha256']==sha(INDEX) and not ms['test_evaluated'];assert sha(mp)==ms['cpu_export_sha256']=='aac59025048e729ae42ede5b3e8fac77fe27f2be9948ec9c365ca6bd50e48115'
ARCH=DRIVE/'datasets/circor_v1_0_3.tar'; ah=json.loads((MAN/'circor_archive_v1.json').read_text())['sha256'];assert sha(ARCH)==ah
DATA=ROOT/'circor_v1_0_3'; marker=ROOT/'archive.sha256'
if not marker.exists() or marker.read_text()!=ah or not (DATA/'training_data').is_dir():
 with tarfile.open(ARCH) as t:
  for m in t.getmembers():
   p=Path(m.name);assert p.parts and p.parts[0]==DATA.name and not p.is_absolute() and '..' not in p.parts and (m.isfile() or m.isdir())
  t.extractall(ROOT,filter='data')
 marker.write_text(ah)
print('Device:',DEVICE,'verified archive, split and M1 export; test locked.',flush=True)

# Reference proxy is original recorded PCG after anti-alias resampling and DC removal.
FS=CFG['fs']; N=FS*CFG['seconds']; HOP=FS//100; F=N//HOP
KINDS=CFG['noise_types']; EPS=1e-8
def rms(x):return float(np.sqrt(np.mean(np.asarray(x,dtype=np.float64)**2)))
def load(rec):
 x,sr=sf.read(DATA/rec['wav'],dtype='float32');assert sr==4000 and x.ndim==1 and np.isfinite(x).all()
 x=signal.resample_poly(x,1,2).astype(np.float32);x=(x-np.float32(x.mean())).astype(np.float32)
 return rec,x
train=[];val=[]
for part,rows in [('train',train),('val',val)]:
 selected=[r for r in records if r['split']==part and r['annotation_status']=='eligible']
 for r in selected:
  rr,x=load(r)
  if len(x)>=N and rms(x)>1e-6:rows.append((rr,x))
 print(part,'usable 4s recordings',len(rows),'excluded short/quiet',len(selected)-len(rows),flush=True)
assert train and val

def crop(row,rng):
 r,x=row; k=int(rng.integers(0,(len(x)-N)//HOP+1))*HOP
 c=x[k:k+N].copy(); c-=np.float32(c.mean()); c/=np.float32(max(rms(c),1e-6));return c,k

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
# Fixed validation corruption; no stochastic refresh between epochs.
V=[]
for i,row in enumerate(val):
 rng=np.random.default_rng(98231+i); c,k=crop(row,rng);kind=KINDS[i%len(KINDS)];snr=CFG['snr_db'][(i//len(KINDS))%len(CFG['snr_db'])];x=corrupt(c,rng,kind,snr);V.append((row[0],k,c,x,kind,snr))
VX=np.stack([v[3] for v in V]); VC=np.stack([v[2] for v in V]);
assert VX.dtype==VC.dtype==np.float32 and np.isfinite(VX).all()
print('Fixed validation pairs:',len(V),'test not decoded.',flush=True)

# Scale-dependent SNR and SI-SDR computed against fixed recorded reference proxy.
def snr(ref,x):return 10*np.log10(max(np.sum(ref.astype(np.float64)**2),EPS)/max(np.sum((ref.astype(np.float64)-x)**2),EPS))
def sisdr(ref,x):
 r=ref.astype(np.float64)-np.mean(ref,dtype=np.float64); a=x.astype(np.float64)-np.mean(x,dtype=np.float64);s=r*np.dot(a,r)/max(np.dot(r,r),EPS);return 10*np.log10(max(np.dot(s,s),EPS)/max(np.dot(a-s,a-s),EPS))


# M8: retain exactly the M2 development validation corruption; train-only DSP selection.
M2=DRIVE/'runs'/'heartclean_resunet_pilot_v1'
m2=json.loads((M2/'pilot_summary.json').read_text())
m2sig=json.loads((M2/'signature.json').read_text())
mp2=M2/'heartclean_cpu.pt'
assert m2['status']=='M2_PILOT_VALIDATION_COMPLETE' and not m2['test_evaluated']
assert m2['split_sha256']==sha(SPLIT) and m2['index_sha256']==sha(INDEX)
assert m2sig['config']==CFG and m2sig['archive_sha256']==ah
assert sha(mp2)==m2['cpu_export_sha256']=='cf1320e3596b8994abaaf9890be56c0642bc9d510b88f1633afc23e30d5d0fb4'
assert len(train)==2096 and len(V)==468
CANDIDATES=[]
for low,high in [(15,250),(20,400),(20,500),(25,600),(10,800)]:
 for order in (2,4):
  CANDIDATES.append({'family':'bandpass','low':low,'high':high,'order':order})
  CANDIDATES.append({'family':'notch_bandpass','low':low,'high':high,'order':order})
for nfft in (128,256,512):
 for q in (.1,.2):
  for strength in (1.,2.):
   CANDIDATES.append({'family':'spectral_subtraction','nfft':nfft,'quantile':q,'strength':strength,'floor':.1})
FIXED={'family':'bandpass','low':20,'high':500,'order':4}
SIG={'m2_signature':m2sig,'m2_export_sha256':sha(mp2),'m2_audit_sha256':sha(M2/'pilot_summary.json'),'split_sha256':sha(SPLIT),'index_sha256':sha(INDEX),'archive_sha256':ah,'m1_sha256':sha(mp),'training_selection_seed':803,'training_noise_seed_base':810000,'training_selection_count':400,'candidates':CANDIDATES,'selection_objective':'mean per-record SNR on fixed train corruption only','validation_recipe':'exact M2 v1','research_only':True,'test_evaluated':False}
source=RUN/'training_source.py'
source_bytes=Path(__file__).read_bytes()
if source.exists():assert source.read_bytes()==source_bytes,'Source changed; use a separate run directory'
else:source.write_bytes(source_bytes)
SIG['source_sha256']=sha(source)
if (RUN/'signature.json').exists():assert json.loads((RUN/'signature.json').read_text())==SIG
else:savejson(RUN/'signature.json',SIG)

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

def score(ref,arr):
 assert ref.shape==arr.shape and np.isfinite(arr).all()
 return {'mean_snr_db':float(np.mean([snr(c,x) for c,x in zip(ref,arr)])),
         'mean_si_sdr_db':float(np.mean([sisdr(c,x) for c,x in zip(ref,arr)])),
         'mean_rmse':float(np.mean([rms(c-x) for c,x in zip(ref,arr)]))}

# Exact baseline replay is a gate before reporting any expanded comparison.
base=np.stack([dsp(x,FIXED) for x in VX])
for name,arr in [('noisy',VX),('classical_bandpass',base)]:
 observed=score(VC,arr)
 for key,value in observed.items():
  assert abs(value-m2['metrics'][name][key])<1e-4,(name,key,value,m2['metrics'][name][key])
print('M2 noisy and fixed bandpass reproduced',flush=True)

rng=np.random.default_rng(803)
idx=rng.choice(len(train),400,replace=False)
TC=[];TX=[]
for i,j in enumerate(idx):
 rr=np.random.default_rng(810000+i)
 c,_=crop(train[int(j)],rr)
 kind=KINDS[i%len(KINDS)]
 db=CFG['snr_db'][(i//len(KINDS))%len(CFG['snr_db'])]
 TC.append(c);TX.append(corrupt(c,rr,kind,db))
TC=np.stack(TC);TX=np.stack(TX)
selection=[]
for i,cfg in enumerate(CANDIDATES):
 scores=score(TC,np.stack([dsp(x,cfg) for x in TX]))
 selection.append({'candidate_index':i,'config':cfg,'training_metrics':scores})
 print('DSP candidate',i+1,'/',len(CANDIDATES),cfg['family'],'train SNR',round(scores['mean_snr_db'],4),flush=True)
# Stable tie break; select within each family and one global comparator, without validation.
families=sorted({x['family'] for x in CANDIDATES})
chosen={f:max([r for r in selection if r['config']['family']==f],key=lambda r:r['training_metrics']['mean_snr_db']) for f in families}
overall=max(selection,key=lambda r:r['training_metrics']['mean_snr_db'])
savejson(RUN/'train_dsp_selection.json',{'all_candidates':selection,'family_winners':chosen,'overall_winner':overall})
clean_model=torch.jit.load(str(mp2),map_location=DEVICE).eval()
@torch.inference_mode()
def learned(arr):
 out=[]
 for i in range(0,len(arr),24):
  z=clean_model(torch.from_numpy(arr[i:i+24,None]).to(DEVICE))
  out.append(z.cpu().numpy()[:,0])
 return np.concatenate(out)
cleaned=learned(VX)
for key,value in score(VC,cleaned).items():
 assert abs(value-m2['metrics']['learned'][key])<.02,(key,value,m2['metrics']['learned'][key])
print('M2 learned export replay verified',flush=True)
arrays={'noisy':VX,'fixed_bandpass':base,'learned':cleaned}
identity={'learned':learned(VC),'fixed_bandpass':np.stack([dsp(x,FIXED) for x in VC])}
for f,r in chosen.items():
 name='tuned_'+f
 arrays[name]=np.stack([dsp(x,r['config']) for x in VX])
 identity[name]=np.stack([dsp(x,r['config']) for x in VC])
best_name='tuned_'+overall['config']['family']
assert chosen[overall['config']['family']]==overall
results={name:score(VC,arr) for name,arr in arrays.items()}
identity_results={name:score(VC,arr) for name,arr in identity.items()}

M1MODEL=torch.jit.load(str(mp),map_location=DEVICE).eval()
def labels(rec,k):
 y=np.full(F,-100,dtype=np.int64);centers=(np.arange(F)+.5)/100+k/FS
 for line in (DATA/rec['tsv']).read_text(encoding='utf-8-sig').splitlines():
  if not line.strip() or line.lstrip().startswith('#'):continue
  a,b,st=map(float,line.split()[:3]);st=int(st)
  if st in (1,2,3,4):y[(centers>=a)&(centers<b)]=st-1
 return y
Y=[labels(v[0],v[1]) for v in V]
def onset(a,s,m):return np.flatnonzero((a[1:]==s)&(a[:-1]!=s)&m[1:]&m[:-1])+1
def match(r,p):
 i=j=t=0
 while i<len(r) and j<len(p):
  d=int(p[j]-r[i])
  if abs(d)<=5:t+=1;i+=1;j+=1
  elif d<0:j+=1
  else:i+=1
 return np.array([t,len(p)-t,len(r)-t])
@torch.inference_mode()
def probe(arr):
 z=signal.resample_poly(arr,1,2,axis=1).astype(np.float32);z-=z.mean(axis=1,keepdims=True);z/=np.maximum(np.sqrt(np.mean(z*z,axis=1,keepdims=True)),1e-6)
 preds=[]
 for i in range(0,len(z),32):preds.extend(M1MODEL(torch.from_numpy(z[i:i+32,None]).to(DEVICE)).argmax(1).cpu().numpy())
 counts=np.zeros((2,3),np.int64);cm=np.zeros((4,4),np.int64)
 for y,p in zip(Y,preds):
  assert len(y)==len(p);m=y>=0;cm+=np.bincount(4*y[m]+p[m],minlength=16).reshape(4,4)
  for i,s in enumerate((0,2)):counts[i]+=match(onset(y,s,m),onset(p,s,m))
 f=[]
 for tp,fp,fn in counts:f.append(float(2*tp/max(1,2*tp+fp+fn)))
 d=np.diag(cm);den=cm.sum(0)+cm.sum(1);return {'s1_f1':f[0],'s2_f1':f[1],'event_f1_mean':float(np.mean(f)),'frame_macro_f1':float(np.mean(np.divide(2*d,den,out=np.zeros(4,float),where=den>0))),'event_counts':counts.tolist()}


probes={k:probe(v) for k,v in {'recorded_reference':VC,**arrays}.items()}
identity_probes={k:probe(v) for k,v in identity.items()}
per_noise={}
for kind in KINDS:
 ids=[i for i,v in enumerate(V) if v[4]==kind]
 per_noise[kind]={'n':len(ids), 'mean_snr_db':{k:float(np.mean([snr(VC[i],v[i]) for i in ids])) for k,v in arrays.items()}}
per_snr={}
for db in CFG['snr_db']:
 ids=[i for i,v in enumerate(V) if v[5]==db]
 per_snr[str(db)]={'n':len(ids), 'mean_snr_db':{k:float(np.mean([snr(VC[i],v[i]) for i in ids])) for k,v in arrays.items()}}
groups=defaultdict(list)
for i,v in enumerate(V):
 groups[split['group_mapping'][v[0]['patient_id']]].append(float(snr(VC[i],cleaned[i])-snr(VC[i],arrays[best_name][i])))
g=np.array([np.mean(x) for x in groups.values()])
rng=np.random.default_rng(804)
boot=rng.choice(g,(2000,len(g)),replace=True).mean(1)
audit={'status':'M8_DSP_BENCHMARK_VALIDATION_COMPLETE','research_only':True,'test_evaluated':False,'neural_training_performed':False,'validation_pairs':len(V),'training_selection_pairs':len(TC),'candidate_count':len(CANDIDATES),'train_selected_comparator':best_name,'train_selected_config':overall['config'],'validation_metrics':results,'frozen_m1_probes':probes,'unmodified_reference_distortion_metrics':identity_results,'unmodified_reference_m1_probes':identity_probes,'per_noise':per_noise,'per_input_snr':per_snr,'linked_group_learned_minus_selected_dsp_snr_db':{'groups':len(g),'mean':float(g.mean()),'bootstrap_95pct_ci':np.quantile(boot,[.025,.975]).tolist()},'signature':SIG,'device':str(DEVICE),'session_seconds':time.monotonic()-START,'limitations':['Development validation only; previous M2 selected on this same validation set','Recorded reference is an imperfect proxy, not ground truth clean cardiac signal','Synthetic additive noise, fixed 4-second clips, noncausal offline filtering','DSP grid selection uses train recordings only; finite candidate grid is not exhaustive','Unmodified-reference distortion tests compare to original recordings, not guaranteed clean','Frozen M1 probe not an independent clinical endpoint; murmur preservation is a separate future experiment','No physical or clinical validation; held-out test remains locked']}
savejson(RUN/'audit.json',audit)
print('\n=== FINAL M8 DSP BENCHMARK AUDIT ===\n'+json.dumps(audit,indent=2),flush=True)
print('Saved:',RUN,flush=True)
