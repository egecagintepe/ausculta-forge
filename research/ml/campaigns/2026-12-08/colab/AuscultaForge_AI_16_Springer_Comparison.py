"""S16: same-split Springer reference-profile vs frozen HeartSeg; development only."""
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
START=time.monotonic()
if not Path('/content/drive/MyDrive').is_dir(): drive.mount('/content/drive')
D=Path('/content/drive/MyDrive/AuscultaForge_AI'); M=D/'manifests'; R=D/'runs/heartseg_springer_comparison_v1';R.mkdir(parents=True,exist_ok=True)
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

import sys, subprocess, platform
from collections import defaultdict
from threadpoolctl import threadpool_limits
torch.set_num_threads(2)
COMMIT='c48b41c4c156f499e4c0fd347dc8deeadb93ea18'
REPO=Path('/content/auscultaforge_s16_pinned')
def git(*args):
 return subprocess.check_output(['git','-C',str(REPO),*args],text=True).strip()
if not (REPO/'.git').is_dir():
 REPO.mkdir(parents=True,exist_ok=True)
 subprocess.run(['git','init',str(REPO)],check=True)
 git('remote','add','origin','https://github.com/egecagintepe/ausculta-forge.git')
 git('fetch','--depth=1','origin',COMMIT)
 git('checkout','--detach',COMMIT)
assert git('rev-parse','HEAD')==COMMIT and not git('diff','HEAD','--','software/pcg_core')
sys.path.insert(0,str(REPO/'software'))
from pcg_core.segmentation import (SPRINGER_PHYSIONET_REFERENCE_V1,
    run_springer_preprocessing, extract_springer_features,
    train_springer_model_from_features, segment_pcg_springer,
    SpringerSegmentationModel, SegmentationStatus)
CFG=SPRINGER_PHYSIONET_REFERENCE_V1
M1=D/'runs/heartseg_tcn_pilot_v1'
a1=json.loads((M1/'pilot_summary.json').read_text())
mp=M1/'heartseg_tcn_cpu.pt'
assert a1['status']=='PILOT_VALIDATION_COMPLETE' and not a1['test_evaluated']
assert a1['split_sha256']==sha(S) and a1['index_sha256']==sha(I)
assert sha(mp)==a1['cpu_export_sha256']=='aac59025048e729ae42ede5b3e8fac77fe27f2be9948ec9c365ca6bd50e48115'
train=[r for r in index['records'] if r['split']=='train' and r['annotation_status']=='eligible']
val=[r for r in index['records'] if r['split']=='val' and r['annotation_status']=='eligible']
assert len(train)==2096 and len(val)==468
source=R/'training_source.py'
if source.exists():assert source.read_bytes()==Path(__file__).read_bytes()
else:source.write_bytes(Path(__file__).read_bytes())
SIG={'repo_commit':COMMIT,'profile':CFG.profile_id,'feature_names':CFG.feature_names,'train_seed':42,'split_sha256':sha(S),'index_sha256':sha(I),'archive_sha256':ah,'heartseg_sha256':sha(mp),'source_sha256':sha(source),'torch':str(torch.__version__),'numpy':str(np.__version__),'scipy':__import__('scipy').__version__,'test_evaluated':False}
if (R/'signature.json').exists():assert json.loads((R/'signature.json').read_text())==SIG
else:js(R/'signature.json',SIG)
def read_wave(r):
 assert r['split'] in ('train','val')
 a,sr=sf.read(DATA/r['wav'],dtype='float32',always_2d=True)
 assert sr==4000 and a.shape[1]==1 and np.isfinite(a).all()
 return a[:,0]
def labels(r,n,hz):
 centers=(np.arange(n)+.5)/hz
 y=np.full(n,-100,np.int64)
 for line in (DATA/r['tsv']).read_text(encoding='utf-8-sig').splitlines():
  if not line.strip() or line.lstrip().startswith('#'):continue
  l,h,st=map(float,line.split()[:3]);st=int(st)
  if st in (1,2,3,4):y[(centers>=l)&(centers<h)]=st-1
 return y
modelpath=R/'springer_model.json'; trainpath=R/'training_audit.json'
if modelpath.exists() and trainpath.exists():
 tr=json.loads(trainpath.read_text());assert tr['signature']==SIG and tr['model_sha256']==sha(modelpath)
 model=SpringerSegmentationModel.from_dict(json.loads(modelpath.read_text()))
else:
 xx=[];yy=[];empty=0
 for j,r in enumerate(train):
  a=read_wave(r)
  x,_=run_springer_preprocessing(a.astype(np.float64),sample_rate_hz=4000.,config=CFG)
  f=np.asarray(extract_springer_features(x,config=CFG,original_fs=4000.).feature_matrix,dtype=np.float64)
  assert f.ndim==2 and f.shape[1]==len(CFG.feature_names) and np.isfinite(f).all()
  y=labels(r,len(f),50);m=y>=0
  if m.any():xx.append(f[m]);yy.append(y[m]+1)
  else:empty+=1
  if (j+1)%200==0 or j+1==len(train):print('Springer train features',j+1,'/',len(train),flush=True)
 X=np.concatenate(xx);Y=np.concatenate(yy);del xx,yy
 assert set(np.unique(Y))=={1,2,3,4}
 with threadpool_limits(limits=2):
  model=train_springer_model_from_features(X,Y,'af_s16_springer_ref_v1',feature_profile_id=CFG.profile_id,feature_names=CFG.feature_names,random_seed=42,training_metadata={'split_sha256':sha(S),'records':len(train),'research_only':True})
 model.git_commit_sha=COMMIT
 js(modelpath,model.to_dict())
 tr={'signature':SIG,'records':len(train),'records_without_50hz_labels':empty,'annotated_frames':len(Y),'class_counts':np.bincount(Y,minlength=5)[1:].tolist(),'model_sha256':sha(modelpath)}
 js(trainpath,tr);del X,Y
print('Springer trained/verified',tr['annotated_frames'],'frames',flush=True)
DEVICE=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
tcn=torch.jit.load(str(mp),map_location=DEVICE).eval()
def onset(a,s,m):
 return np.flatnonzero((a[1:]==s)&(a[:-1]!=s)&m[1:]&m[:-1])+1
def match(r,p):
 i=j=0;errors=[]
 while i<len(r) and j<len(p):
  d=int(p[j]-r[i])
  if abs(d)<=5:errors.append(d*10);i+=1;j+=1
  elif d<0:j+=1
  else:i+=1
 return [len(errors),len(p)-len(errors),len(r)-len(errors)],errors
def tally(y,p):
 assert y.shape==p.shape and ((p>=0)&(p<=4)).all()
 m=y>=0
 cm=np.bincount(5*y[m]+p[m],minlength=20).reshape(4,5)
 ev=[];err=[]
 for s in (0,2):
  c,e=match(onset(y,s,m),onset(p,s,m));ev.append(c);err.append([len(e),sum(abs(v) for v in e)])
 return {'cm':cm.tolist(),'ev':ev,'err':err}
def event_f1(e):
 e=np.asarray(e);return float(np.mean(2*e[:,0]/np.maximum(1,2*e[:,0]+e[:,1]+e[:,2])))
def aggregate(rows,key):
 cm=np.sum([r[key]['cm'] for r in rows],axis=0);ev=np.sum([r[key]['ev'] for r in rows],axis=0);err=np.sum([r[key]['err'] for r in rows],axis=0)
 d=np.diag(cm[:,:4]);den=cm.sum(1)+cm[:,:4].sum(0)
 return {'records':len(rows),'frame_macro_f1':float(np.mean(2*d/np.maximum(1,den))),'frame_confusion_with_abstention':cm.tolist(),'event_f1_mean':event_f1(ev),'event_counts':ev.tolist(),'matched_event_onset_mae_ms':[float(x[1]/x[0]) if x[0] else None for x in err],'annotated_frame_coverage':float(cm[:,:4].sum()/max(1,cm.sum()))}
# Private per-record tallies allow continuation without reading the held-out test.
private=R/'private_record_tallies.json'
rows=json.loads(private.read_text()) if private.exists() else []
assert len(rows)<=len(val)
for j,row in enumerate(rows):
 assert row['record_id']==val[j]['record_id'] and row['group_id']==split['group_mapping'][val[j]['patient_id']]
 assert row['signature_source_sha256']==SIG['source_sha256'] and row['springer_model_sha256']==tr['model_sha256']
for j,r in enumerate(val[len(rows):],start=len(rows)):
 a=read_wave(r)
 x=signal.resample_poly(a,1,4).astype(np.float32)
 x=x-np.mean(x,dtype=np.float64);x=x/max(float(np.sqrt(np.mean(x*x,dtype=np.float64))),1e-6)
 n=len(x)//10;x=x[:n*10].astype(np.float32);y=labels(r,n,100)
 assert (y>=0).any()
 with torch.inference_mode():p=tcn(torch.from_numpy(x[None,None]).to(DEVICE)).argmax(1)[0].cpu().numpy()
 assert p.shape==y.shape
 # Do not fabricate labels for Springer failures; count them as abstentions.
 res=segment_pcg_springer(a.astype(np.float64),4000.,model=model,config=CFG)
 sp=np.full(n,4,np.int64)
 if res.status==SegmentationStatus.SUCCESS:
  seq=np.asarray(res.state_sequence_50hz,dtype=np.int64)
  assert len(seq)>0 and ((seq>=1)&(seq<=4)).all()
  ix=np.arange(n)//2;ok=ix<len(seq);sp[ok]=seq[ix[ok]]-1
 status=res.status.value if hasattr(res.status,'value') else str(res.status)
 rows.append({'record_id':r['record_id'],'group_id':split['group_mapping'][r['patient_id']],'status':status,'signature_source_sha256':SIG['source_sha256'],'springer_model_sha256':tr['model_sha256'],'tcn':tally(y,p),'springer':tally(y,sp)})
 if (j+1)%20==0 or j+1==len(val):
  js(private,rows);print('validation',j+1,'/',len(val),'statuses',dict(Counter(x['status'] for x in rows)),flush=True)
assert len(rows)==468
all_metrics={k:aggregate(rows,k) for k in ('tcn','springer')}
old_f1=a1['validation']['event_f1_mean'];replay_delta=all_metrics['tcn']['event_f1_mean']-old_f1
assert abs(replay_delta)<=.002,('HeartSeg replay differs; investigate before comparison',replay_delta)
matched=[r for r in rows if r['status']=='SUCCESS']
matched_metrics={k:aggregate(matched,k) for k in ('tcn','springer')} if matched else None
bygroup=defaultdict(list)
for r in rows:bygroup[r['group_id']].append(r)
ev=np.array([[np.sum([r[k]['ev'] for r in rr],axis=0) for k in ('tcn','springer')] for rr in bygroup.values()])
rng=np.random.default_rng(1616);boot=[]
for _ in range(2000):
 e=ev[rng.integers(0,len(ev),len(ev))].sum(0);boot.append(event_f1(e[0])-event_f1(e[1]))
audit={'status':'S16_SPRINGER_COMPARISON_VALIDATION_COMPLETE','research_only':True,'test_evaluated':False,'training_records':len(train),'validation_records':len(val),'validation_linked_groups':len(ev),'springer_status_counts':dict(Counter(r['status'] for r in rows)),'training_audit':tr,'all_record_metrics':all_metrics,'springer_success_subset_metrics':matched_metrics,'heartseg_original_event_f1':old_f1,'heartseg_replay_delta':replay_delta,'paired_group_bootstrap_tcn_minus_springer_event_f1':{'delta':all_metrics['tcn']['event_f1_mean']-all_metrics['springer']['event_f1_mean'],'ci95':np.quantile(boot,[.025,.975]).tolist(),'replicates':len(boot)},'private_tallies_sha256':sha(private),'signature':SIG,'device':str(DEVICE),'session_seconds':time.monotonic()-START,'limitations':['Development validation only; previous HeartSeg model selected on same validation data','Repository Python Springer reference-derived three-feature profile, not numerically certified against original MATLAB oracle or four-feature paper profile','50 Hz state sequence expanded to common 100 Hz grid; resolution differs','Abstentions counted as missing predictions in all-record metrics; success-only comparison secondary','Linked-group intervals conditional on fitted models; not external clinical evidence','No test scoring, no physical validation']}
js(R/'audit.json',audit)
print('\n=== FINAL S16 SPRINGER COMPARISON AUDIT ===\n'+json.dumps(audit,indent=2),flush=True)
print('Saved:',R,flush=True)
