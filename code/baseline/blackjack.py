"""Conditional finite-shoe recursion for initial hard 12 against 4 and split controls."""
from functools import lru_cache
from math import sqrt
from pathlib import Path
import json, random

RESULTS_DIR = str(Path(__file__).resolve().parents[2] / 'results' / 'baseline')
Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
shoe=(24,)*9+(96,)
def remove(c,k):
 assert c[k-1]>0
 return c[:k-1]+(c[k-1]-1,)+c[k:]
def discard(c,*cards):
 for k in cards:c=remove(c,k)
 return c
def draws(c):
 n=sum(c)
 for k,x in enumerate(c,1):
  if x:yield k,x/n,remove(c,k)
@lru_cache(maxsize=160000)
def dealer(c,low,ace,h17):
 soft=ace and low<=11
 v=low+10*soft
 if v>21:return (0.,0.,0.,0.,0.,1.)
 if v>17 or (v==17 and not(soft and h17)):return tuple(float(i==v) for i in range(17,23))
 p=[0.]*6
 for k,w,rest in draws(c):
  d=dealer(rest,low+k,ace or k==1,h17)
  for i in range(6):p[i]+=w*d[i]
 return tuple(p)
def stand(c,v,h17=False,up=4):
 if v>21:return -1.
 d=dealer(c,up,up==1,h17)
 return d[5]+sum(p*((v>i)-(v<i)) for i,p in enumerate(d[:5],17))
@lru_cache(None)
def decision(c,v,h17):
 assert 12<=v<=21
 s=stand(c,v,h17)
 h=0.;one=0.
 for k,w,r in draws(c):
  if k+v>21:h-=w;one-=w
  else:
   st,hit,_=decision(r,v+k,h17)
   one+=w*st;h+=w*max(st,hit)
 return s,h,2*one
def solve(hand,h17):
 c=discard(shoe,4,*hand);d=dealer(c,4,False,h17)
 assert abs(sum(d)-1)<1e-12
 s,h,db=decision(c,12,h17)
 return dict(hand=hand,rule='H17' if h17 else 'S17',dealer=d,stand=s,hit=h,double=db,gap=h-s,action='hit' if h>s else 'stand')
def pair99():
 c=discard(shoe,9,9,6)
 def v(k):return 20 if k==1 else 9+k
 return sum(p*q*(stand(rr,v(i),up=6)+stand(rr,v(j),up=6)) for i,p,r in draws(c) for j,q,rr in draws(r))
def mc(pair=False,n=500000):
 # Independent physical draws: first deal hole card, then play user hands and dealer.
 seed=52341+int(pair);rng=random.Random(seed)
 deck=[i for i,x in enumerate(shoe,1) for _ in range(x)]
 for v in ([9,9,6] if pair else [10,2,4]):deck.remove(v)
 def val(a):
  x=sum(a);return x+10 if x<=11 and 1 in a else x
 def score(t,d):return 1 if d>21 or t>d else -int(t<d)
 count={};s=0;ss=0
 for _ in range(n):
  # Partial Fisher-Yates on a fresh random permutation prefix, restored in reverse.
  swaps=[]
  def draw():
   i=len(swaps);j=rng.randrange(i,len(deck));swaps.append(j)
   deck[i],deck[j]=deck[j],deck[i];return deck[i]
  d=[6 if pair else 4,draw()]
  hands=[val([9,draw()]),val([9,draw()])] if pair else [12]
  while val(d)<17:d.append(draw())
  u=sum(score(x,val(d)) for x in hands)
  count[u]=count.get(u,0)+1;s+=u;ss+=u*u
  for i in range(len(swaps)-1,-1,-1):
   j=swaps[i];deck[i],deck[j]=deck[j],deck[i]
 mean=s/n;se=sqrt((ss/n-mean**2)/(n-1));ref=pair99() if pair else stand(discard(shoe,10,2,4),12)
 return dict(seed=seed,n=n,freq=count,mean=mean,se=se,ci95=[mean-1.96*se,mean+1.96*se],exact=ref,z=(mean-ref)/se)
if __name__=='__main__':
 out=[solve(cards,h) for h in [False,True] for cards in [(10,2),(9,3)]]
 data={'B1':out,'mc_stand':mc(False,1000000),'mc_pair':mc(True)}
 print(data)
 Path(RESULTS_DIR + '/blackjack.json').write_text(json.dumps(data,indent=2))
