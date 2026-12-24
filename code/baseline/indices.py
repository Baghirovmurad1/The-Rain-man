"""Model-only tables: conditional mean remaining deck, replacement approximation.
The entire observed prefix including exposed hand is summarized by its score.
"""
from functools import lru_cache
from pathlib import Path
import csv, numpy as np
from counts import scaled,tags

RESULTS_DIR = str(Path(__file__).resolve().parents[2] / 'results' / 'baseline')
Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
def calc(freq,up):
 def add(t,s,k):
  t+=k
  if k==1 and t<=11:t+=10;s=True
  if s and t>21:t-=10;s=False
  return t,s
 @lru_cache(None)
 def dealer(v,soft):
  if v>=17:return np.eye(6)[min(v,22)-17]
  return sum(p*dealer(*add(v,soft,k)) for k,p in enumerate(freq,1))
 holes=freq.copy()
 if up in (1,10):
  holes[9 if up==1 else 0]=0;holes/=holes.sum()
 d=sum(p*dealer(*add(11 if up==1 else up,up==1,k)) for k,p in enumerate(holes,1))
 assert abs(d.sum()-1)<1e-9
 def stand(t):
  if t>21:return -1.
  return d[-1]+sum(p*(int(t>k)-int(t<k)) for k,p in enumerate(d[:-1],17))
 @lru_cache(None)
 def play(t,s):
  if t>=21:return {'S':stand(t)}
  moves=[add(t,s,k) for k in range(1,11)]
  hit=sum(p*max(x['H'],x['S']) if 'H' in x else p*x['S'] for p,x in ((p,play(*a)) for a,p in zip(moves,freq)))
  return {'S':stand(t),'H':hit,'D':2*sum(p*stand(a[0]) for a,p in zip(moves,freq))}
 def pair(k):
  total=add(11 if k==1 else k,k==1,k)
  s=play(*total).copy()
  nxt=[add(11 if k==1 else k,k==1,h) for h in range(1,11)]
  s['P']=2*sum(p*(stand(t) if k==1 else max(play(t,soft).values())) for (t,soft),p in zip(nxt,freq))
  return s
 ans={**{'H'+str(t):play(t,False) for t in range(5,21)},**{'S'+str(t):play(t,True) for t in range(13,21)},**{'P'+str(k):pair(k) for k in range(1,11)}}
 if up==1:ans['insurance']={'N':0.,'I':3*freq[9]-1}
 return ans
def generate():
 rng=np.random.default_rng(3135);seen=156;n=200000
 initial=np.array([24]*9+[96]);obs=rng.multivariate_hypergeometric(initial,seen,size=n)
 base={u:calc(initial/312,u) for u in range(1,11)}
 total=0
 with open(RESULTS_DIR + '/indices.csv','w',newline='') as f:
  w=csv.writer(f);w.writerow(['system','score','observations','freq','hand','dealer','neutral','chosen','delta_vs_neutral','gap_to_second','S','H','D','P','N','I'])
  for name in tags:
   sc=scaled(obs,name,312-seen)
   for z in np.unique(sc):
    ix=sc==z;k=int(sum(ix))
    if k<200:continue
    freq=(initial-obs[ix].mean(0))/(312-seen)
    for u in range(1,11):
     for h,a in calc(freq,u).items():
      b=base[u][h];neutral=max(b,key=b.get);best=max(a,key=a.get);gap=sorted(a.values())[-1]-sorted(a.values())[-2]
      w.writerow([name,z,k,k/n,h,u,neutral,best,round(a[best]-a[neutral],8),round(gap,8)]+[round(a[t],8) if t in a else '' for t in 'SHDPNI']);total+=1
 print(total)
if __name__=='__main__':generate()
