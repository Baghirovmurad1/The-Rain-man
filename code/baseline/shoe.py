"""Two simultaneous boxes. 6D, S17, US peek, NDAS, no RSA or surrender."""
from pathlib import Path
import numpy as np, random, json

RESULTS_DIR = str(Path(__file__).resolve().parents[2] / 'results' / 'baseline')
Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
def val(a):
 s=sum(a);soft=1 in a and s<=11
 return s+10*soft,soft
def action(a,u,split,n):
 t,soft=val(a)
 if t>=21 or (split and a[0]==1):return 'S'
 if len(a)==2 and a[0]==a[1] and n<4:
  x=a[0]
  if x in (1,8) or x in (2,3) and 4<=u<=7 or x==6 and 3<=u<=6 or x==7 and 2<=u<=7 or x==9 and u in [2,3,4,5,6,8,9]:return 'P'
 double=len(a)==2 and not split
 if soft:
  if double and 13<=t<=18 and {13:5,14:5,15:4,16:4,17:3,18:3}[t]<=u<=6:return 'D'
  return 'S' if t>=19 or t==18 and 2<=u<=8 else 'H'
 if double and (t==9 and 3<=u<=6 or t==10 and 2<=u<=9 or t==11 and 2<=u<=10):return 'D'
 return 'S' if t>=17 or t==12 and 4<=u<=6 or 13<=t<=16 and 2<=u<=6 else 'H'
def settle(t,m,natural,d,bj):
 if bj:return 0 if natural else -m
 if natural:return 1.5
 if t>21:return -m
 return m*(1 if d>21 or t>d else -int(t<d))
def box(a,u,draw):
 stack=[a];hands=[];n=1
 while stack:
  b=stack.pop()
  if len(b)==1:b.append(draw())
  while True:
   ac=action(b,u,n>1,n)
   if ac=='P':
    n+=1;stack.extend([[b[1]],[b[0]]]);break
   if ac in ('D','H'):b.append(draw())
   if ac!='H':
    t=val(b)[0];hands.append((t,2 if ac=='D' else 1,n==1 and len(b)==2 and t==21));break
 return hands
def round2(draw):
 a,b,u=draw(),draw(),draw()
 x=[a,draw()];y=[b,draw()];d=[u,draw()]
 if val(d)[0]==21:return [0 if val(h)[0]==21 else -1 for h in (x,y)]
 h0,h1=box(x,u,draw),box(y,u,draw)
 if any(t<=21 and not bj for t,m,bj in h0+h1):
  while val(d)[0]<17:d.append(draw())
 v=val(d)[0]
 return [sum(settle(t,m,bj,v,False) for t,m,bj in h) for h in (h0,h1)]
def play(draw,left,cut):
 rows=[]
 while left()>cut:rows.append(round2(draw))
 return rows
def simulation(n=30000):
 rng=random.Random(62026);summaries=[];first=[]
 for _ in range(n):
  deck=(list(range(1,10))+[10]*4)*24;rng.shuffle(deck)
  rows=play(deck.pop,lambda:len(deck),78)
  first.append(rows[0]);a=np.array(rows,dtype=float);x,y=a.T
  summaries.append([len(x),x.sum(),y.sum(),x@x,y@y,x@y])
 a=np.array(summaries)
 def metrics(s):
  n,x,y,xx,yy,xy=s.T
  return np.array([(x+y)/(2*n),((xx+yy)/n-(x/n)**2-(y/n)**2)/2,xy/n-x*y/n**2])
 estimate=metrics(a.sum(0));b=np.random.default_rng(147)
 boots=np.stack([metrics(a[b.integers(0,n,n)].sum(0)) for i in range(800)])
 np.savez_compressed(RESULTS_DIR + '/shoes.npz',sums=a,first=np.array(first))
 return dict(seed=62026,n_shoes=n,rounds=int(a[:,0].sum()),boxes=2,metrics=['EV per box','variance per box','covariance'],observed=estimate.tolist(),ci=np.quantile(boots,[.025,.975],axis=0).tolist(),bootstrap=800,seed_bootstrap=147,first_round_ev=float(np.mean(first)),mean_shoe_rate=float(((a[:,1]+a[:,2])/(2*a[:,0])).mean()))
if __name__=='__main__':
 result=simulation();print(result);Path(RESULTS_DIR + '/shoe.json').write_text(json.dumps(result,indent=2))
