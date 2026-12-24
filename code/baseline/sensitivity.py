"""Paired replay with identical initial deck orders. A policy sensitivity, not a fit."""
from pathlib import Path
import numpy as np,random,json
import shoe
RESULTS_DIR = shoe.RESULTS_DIR
base=shoe.action
def alt(a,u,split,n):
 if u==1 and len(a)==2 and sum(a)==11 and 1 not in a and not split:return 'D'
 return base(a,u,split,n)
def replay(seed=62026,n=30000):
 rng=random.Random(seed)
 def single(deck,fn):
  shoe.action=fn
  x,y=np.asarray(shoe.play(deck.pop,lambda:len(deck),78),float).T
  return [len(x),x.sum(),y.sum(),x@x,y@y,x@y]
 first=None;rows=[]
 for i in range(n):
  deck=(list(range(1,10))+[10]*4)*24;rng.shuffle(deck)
  left=single(deck.copy(),base);right=single(deck.copy(),alt)
  if not first and left!=right:first=dict(shoe=i+1,base=left,alt=right)
  rows.append((left,right))
 shoe.action=base
 a=np.array(rows,dtype=float);assert np.array_equal(a[:,0],np.load(RESULTS_DIR + '/shoes.npz')['sums'])
 def met(t):
  n,x,y,xx,yy,xy=t.T
  return np.array([(x+y)/(2*n),(xx+yy)/(2*n)-(x*x+y*y)/(2*n*n),xy/n-x*y/(n*n)]).T
 means=met(a.sum(0));rng=np.random.default_rng(99)
 boot=np.stack([np.diff(met(a[rng.integers(0,n,n)].sum(0)),axis=0)[0] for _ in range(400)])
 return dict(first=first,base=means[0].tolist(),alt=means[1].tolist(),paired_delta=(means[1]-means[0]).tolist(),ci_delta=np.quantile(boot,[.025,.975],axis=0).tolist(),n=n)
if __name__=='__main__':
 r=replay();print(r);Path(RESULTS_DIR + '/sensitivity.json').write_text(json.dumps(r,indent=2))
