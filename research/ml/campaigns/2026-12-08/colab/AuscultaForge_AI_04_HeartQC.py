"""HeartQC M3 development pilot. Run in existing Colab GPU runtime; no test evaluation.
Classifies controlled simulated artefacts; unmodified recordings are not proven clean.
"""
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
D=Path('/content/drive/MyDrive/AuscultaForge_AI'); M=D/'manifests'; R=D/'runs/heartqc_sim_pilot_v1';R.mkdir(parents=True,exist_ok=True)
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
CLASSES=['unmodified','white','colored','hum','motion','mixed','contact_loss','clipping']
CFG={'seed':44,'fs':2000,'seconds':4,'epochs':8,'draws':4,'batch':64,'lr':.001,'patience':3,'classes':CLASSES,'version':'qc_wave_spectrum_v1'}
SIG={'config':CFG,'split_sha256':sha(S),'index_sha256':sha(I),'archive_sha256':ah}
if (R/'signature.json').exists():assert json.loads((R/'signature.json').read_text())==SIG
else:js(R/'signature.json',SIG)
FS=2000;N=8000;DEV=torch.device('cuda');EPS=1e-8
def seed(s):
 random.seed(s);np.random.seed(s);torch.manual_seed(s);torch.cuda.manual_seed_all(s)
seed(44)
def rms(x):return float(np.sqrt(np.mean(np.asarray(x,dtype=np.float64)**2)))
def normalized(x):
 x=np.asarray(x,dtype=np.float32); x=x-np.float32(x.mean());return (x/np.float32(max(rms(x),1e-6))).astype(np.float32)
rows={p:[] for p in ('train','val')}
for r in index['records']:
 if r['split'] not in rows or r['annotation_status']!='eligible':continue
 x,sr=sf.read(DATA/r['wav'],dtype='float32');assert sr==4000 and x.ndim==1 and np.isfinite(x).all()
 x=signal.resample_poly(x,1,2).astype(np.float32)
 if len(x)>=N and rms(x)>1e-6:rows[r['split']].append((r,x))
assert rows['train'] and rows['val']
T=np.arange(N,dtype=np.float32)/FS; SOS=signal.butter(2,120,fs=FS,output='sos')
def noise(rng,k):
 w=rng.normal(size=N).astype(np.float32)
 if k=='white':z=w
 elif k=='colored':z=signal.sosfilt(SOS,w)
 elif k=='hum':
  hz=rng.uniform(49.5,50.5) if rng.random()<.5 else rng.uniform(59.5,60.5)
  z=sum(np.sin(2*np.pi*hz*j*T+rng.uniform(0,2*np.pi))/j for j in (1,2,3))
 elif k=='motion':
  z=signal.sosfilt(SOS,w);env=np.zeros(N)
  for _ in range(int(rng.integers(1,4))):env+=np.exp(-.5*((T-rng.uniform(0,4))/rng.uniform(.035,.25))**2)
  z*=env
 elif k=='mixed':z=noise(rng,'white')+noise(rng,'hum')+noise(rng,'motion')
 else:raise ValueError(k)
 return normalized(z)
def make(row,rng,k):
 _,a=row;offset=int(rng.integers(0,len(a)-N+1));x=normalized(a[offset:offset+N]);y=x.copy()
 if k in CLASSES[1:6]:y+=np.float32(10**(-rng.uniform(-5,15)/20))*noise(rng,k)
 elif k=='contact_loss':
  length=int(rng.uniform(.35,1.4)*FS);start=int(rng.integers(0,N-length+1));gain=rng.uniform(0,.08);y[start:start+length]*=gain
  # Avoid an artificially perfect zero interval and abrupt edge shortcuts.
  y[start:start+length]+=rng.normal(0,.012,length).astype(np.float32)
 elif k=='clipping':
  level=float(np.quantile(np.abs(x),rng.uniform(.68,.94)));y=np.clip(y,-max(level,.03),max(level,.03))
 # All classes get the same amplitude normalization, to avoid global gain shortcuts.
 return normalized(y)
class QCDataset(Dataset):
 def __init__(self,rows,ep,draws):self.rows=rows;self.ep=ep;self.draws=draws
 def __len__(self):return len(self.rows)*self.draws
 def __getitem__(self,i):
  rng=np.random.default_rng(44+1000003*self.ep+i);k=(i+self.ep)%len(CLASSES);x=make(self.rows[i//self.draws],rng,CLASSES[k]);return torch.from_numpy(x[None]),k
# Each validation recording receives every corruption class once, with same seed schedule fixed across epochs.
V=[];Y=[];G=[]
for i,row in enumerate(rows['val']):
 for k,kind in enumerate(CLASSES):
  V.append(make(row,np.random.default_rng(900000+i*len(CLASSES)+k),kind));Y.append(k);G.append(split['group_mapping'][row[0]['patient_id']])
V=np.stack(V).astype(np.float32);Y=np.asarray(Y,np.int64)
class QCNet(nn.Module):
 def __init__(self):
  super().__init__();self.wave=nn.Sequential(nn.Conv1d(1,24,31,stride=4,padding=15),nn.GroupNorm(4,24),nn.SiLU(),nn.Conv1d(24,48,15,stride=4,padding=7),nn.GroupNorm(8,48),nn.SiLU(),nn.Conv1d(48,64,9,stride=2,padding=4),nn.GroupNorm(8,64),nn.SiLU(),nn.Conv1d(64,96,7,stride=2,padding=3),nn.GroupNorm(8,96),nn.SiLU());self.head=nn.Sequential(nn.Linear(192,96),nn.SiLU(),nn.Dropout(.1),nn.Linear(96,8))
 def forward(self,x):
  z=self.wave(x);return self.head(torch.cat([z.mean(-1),z.amax(-1)],dim=1))
model=QCNet().to(DEV);opt=torch.optim.AdamW(model.parameters(),lr=CFG['lr'],weight_decay=1e-4);lossfn=nn.CrossEntropyLoss()
@torch.inference_mode()
def pred():
 model.eval();return np.concatenate([model(torch.from_numpy(V[i:i+64,None]).to(DEV)).argmax(1).cpu().numpy() for i in range(0,len(V),64)])
def scores(p):
 cm=confusion_matrix(Y,p,labels=list(range(8)));rep=classification_report(Y,p,labels=list(range(8)),target_names=CLASSES,output_dict=True,zero_division=0);return {'macro_f1':rep['macro avg']['f1-score'],'accuracy':rep['accuracy'],'per_class':{k:rep[k] for k in CLASSES},'confusion_matrix':cm.tolist()}
last=R/'checkpoint_last.pt';bestp=R/'checkpoint_best.pt';history=[];best=-1.;bad=0;start=1
if last.exists():
 c=torch.load(last,map_location='cpu',weights_only=True);assert c['signature']==SIG;model.load_state_dict(c['model']);opt.load_state_dict(c['optimizer']);history=c['history'];best=c['best'];bad=c['bad'];start=c['epoch']+1
print('GPU',torch.cuda.get_device_name(0),'training recordings',len(rows['train']),'validation examples',len(V),flush=True)
t0=time.monotonic();reason='epoch_limit'
for ep in range(start,CFG['epochs']+1):
 if bad>=CFG['patience']:reason='early_stopping';break
 seed(44+ep);model.train();losses=[];t=time.monotonic()
 for x,y in DataLoader(QCDataset(rows['train'],ep,CFG['draws']),batch_size=CFG['batch'],shuffle=True,num_workers=0,pin_memory=True):
  opt.zero_grad(set_to_none=True);loss=lossfn(model(x.to(DEV)),y.to(DEV));assert torch.isfinite(loss);loss.backward();nn.utils.clip_grad_norm_(model.parameters(),5.);opt.step();losses.append(float(loss.detach()))
 sc=scores(pred());improved=sc['macro_f1']>best+1e-5
 if improved:best=sc['macro_f1'];bad=0
 else:bad+=1
 history.append({'epoch':ep,'loss':float(np.mean(losses)),'val_macro_f1':sc['macro_f1'],'seconds':time.monotonic()-t})
 c={'signature':SIG,'epoch':ep,'model':model.state_dict(),'optimizer':opt.state_dict(),'history':history,'best':best,'bad':bad}
 if improved:pt(bestp,c)
 pt(last,c);js(R/'history.json',history);print('epoch',ep,'loss',round(history[-1]['loss'],4),'macro F1',round(sc['macro_f1'],4),flush=True)
assert bestp.exists();c=torch.load(bestp,map_location='cpu',weights_only=True);model.load_state_dict(c['model']);sc=scores(pred());cpu=QCNet().eval();cpu.load_state_dict(c['model']);e=torch.from_numpy(V[:2,None]);j=torch.jit.trace(cpu,e);torch.testing.assert_close(cpu(e),j(e));p=R/'heartqc_cpu.pt';tmp=p.with_suffix('.pt.partial');j.save(str(tmp));os.replace(tmp,p)
summary={'status':'M3_SIMULATED_QC_PILOT_COMPLETE','research_only':True,'model':'QCNet-v1','classes':CLASSES,'parameters':sum(p.numel() for p in cpu.parameters()),'train_records':len(rows['train']),'validation_records':len(rows['val']),'validation_examples':len(V),'linked_validation_groups':len(set(G)),'test_evaluated':False,'best_epoch':c['epoch'],'completed_epochs':history[-1]['epoch'],'stop_reason':reason,'validation':sc,'gpu':torch.cuda.get_device_name(0),'session_seconds':time.monotonic()-t0,'cpu_export_sha256':sha(p),'split_sha256':sha(S),'index_sha256':sha(I),'limitations':['Synthetic single-label corruption classification only; real recordings may have multiple simultaneous artefacts.','Unmodified CirCor is not guaranteed clean; no clinical or physical validation.','Contact loss/clipping simulated; model flags whole 4-second clips, not exact onset.','Validation only; test remains locked.','Not suitable for automatic rejection or waveform reconstruction.']}
js(R/'pilot_summary.json',summary)
(R/'MODEL_CARD.md').write_text('# HeartQC v1\nResearch-only 4 s / 2 kHz synthetic artefact classification. See pilot_summary.json. Not physical validation.\n')
print('=== FINAL M3 PILOT AUDIT ===\n'+json.dumps(summary,indent=2));print('Saved:',R)
