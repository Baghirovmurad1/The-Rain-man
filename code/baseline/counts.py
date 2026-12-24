"""Conditional experiment: upcard A, two visible player cards included among random observed cards."""
import json,math
import numpy as np
from pathlib import Path

RESULTS_DIR = str(Path(__file__).resolve().parents[2] / 'results' / 'baseline')
Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
tags={'Hi-Lo':[-1,1,1,1,1,1,0,0,0,-1],'REKO':[-1,1,1,1,1,1,1,0,0,-1],'KO':[-1,1,1,1,1,1,1,0,0,-1],'Zen':[-1,1,1,2,2,2,1,0,0,-2],'Halves':[-1,.5,1,1,1.5,1,.5,0,-.5,-1],'Hi-Opt II':[0,1,1,2,2,1,1,0,0,-2]}
def scaled(cards,name,n):
 v=cards@tags[name]
 if name in ['REKO','KO']:return (v-20).astype(int)
 return np.floor(v/(n/52)).astype(int)
def run():
 rng=np.random.default_rng(9342)
 out=[];table=[]
 for seen in [78,156,234]:
  init=np.array([24]*9+[96]);a=init.copy();a[0]-=1
  obs=rng.multivariate_hypergeometric(a,seen-1,size=120000);obs[:,0]+=1
  missed=rng.binomial(obs,.01)
  left=312-seen;net=(96-obs[:,9])*3/left-1
  for name in tags:
   z=scaled(obs,name,left);noisy=scaled(obs-missed,name,left)
   train=z[:60000];test=z[60000:];e=net[60000:]
   thresholds=np.arange(train.min(),train.max()+2)
   obj=np.array([np.mean(net[:60000]*(train>=i)) for i in thresholds])
   h=int(thresholds[obj.argmax()])
   for level in np.unique(test):
    c=e[test==level];nn=len(c)
    table.append([seen,name,int(level),nn,nn/60000,c.mean(),float(c.std(ddof=1)/math.sqrt(nn)) if nn>=2 else ''])
   for typ,t,cut in [('fit',test,h),('miss_1pct',noisy[60000:],h)]+([('book',test,3 if name=='Hi-Lo' else 2)] if name in ['Hi-Lo','REKO'] else []):
    yes=t>=cut;u=e*yes;se=u.std(ddof=1)/math.sqrt(len(u));p=yes.mean()
    out.append(dict(seen=seen,system=name,test=typ,threshold=cut,freq=p,se_freq=math.sqrt(p*(1-p)/len(u)),ev=u.mean(),se_ev=se,oracle=np.maximum(0,e).mean(),missed_decision_rate=np.mean(yes!=(e>0))))
 import csv
 with open(RESULTS_DIR + '/count_bins.csv','w',newline='') as f:
  w=csv.writer(f);w.writerow(['seen','system','score','n','frequency','conditional_EV_unit','se']);w.writerows(table)
 Path(RESULTS_DIR + '/counts.json').write_text(json.dumps(out,indent=2,ensure_ascii=False))
 for t in out:
  if t['seen']==234:print(t['system'],t['test'],t['threshold'],*[round(t[i],6) for i in ('freq','ev','se_ev','oracle')])
if __name__=='__main__':run()
