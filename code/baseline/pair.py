"""One split of 9,9 vs 6. Basic strategy after split: double hard 11 if DAS, stand all others."""
from blackjack import discard,draws,shoe,dealer
import math,json
from pathlib import Path

RESULTS_DIR = str(Path(__file__).resolve().parents[2] / 'results' / 'baseline')
Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
def hands(c,das):
 for x,p,r in draws(c):
  if x==2:
   for y,q,rr in draws(r):yield 11+y,(2 if das else 1),p*q,rr
  else:yield (20 if x==1 else x+9),1,p,r
def dist(decks=6,das=True):
 out={k:0. for k in range(-4,5)}
 c=discard(tuple(i*decks//6 for i in shoe),9,9,6)
 for x,m,p,r in hands(c,das):
  for y,n,q,rr in hands(r,das):
   for t,w in enumerate(dealer(rr,6,False,False),17):
    u=m*(1 if t>21 or x>t else -int(x<t))+n*(1 if t>21 or y>t else -int(y<t))
    out[u]+=p*q*w
 assert abs(sum(out.values())-1)<1e-10
 ev=sum(k*v for k,v in out.items());var=sum((k-ev)**2*v for k,v in out.items())
 return dict(decks=decks,DAS=das,pmf=out,ev=ev,var=var,sd=math.sqrt(var))
if __name__=='__main__':
 out=[dist(d) for d in (1,2,6,8)]+[dist(6,False)]
 Path(RESULTS_DIR + '/pair.json').write_text(json.dumps(out,indent=2))
 print([(a['decks'],a['DAS'],a['ev'],a['sd']) for a in out])
