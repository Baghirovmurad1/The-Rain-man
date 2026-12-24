"""Restricted heads-up river. Chips, pot 2, zero-sum from previous contributions."""
from pathlib import Path
import numpy as np
from pokerkit import StandardHighHand as Hand

RESULTS_DIR = str(Path(__file__).resolve().parents[2] / 'results' / 'baseline')
Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
board='2c7d9hJsQc'
L='AsAd QhQs JcJd Td8d AcKc 6h5h'.split()
R='AhKh QhJh KdTc 9s9d As7s 8c6c'.split()
def cards(s):return set(s[i:i+2] for i in range(0,len(s),2))
def matr(b=board,left=L,right=R):
 def valid(h):return len(cards(b+h))==7
 assert all(valid(h) for h in left+right)
 x=[Hand.from_game(h,b) for h in left];y=[Hand.from_game(h,b) for h in right]
 M=np.array([[(a>c)-(a<c) for c in y] for a in x],float)
 W=np.array([[len(cards(a+c+b))==9 for c in right] for a in left],float)
 return M,W/W.sum()
def normalize(a):
 a=a.clip(0);s=a.sum(axis=-1,keepdims=True)
 return np.divide(a,s,out=np.full_like(a,.5),where=s!=0)
class River:
 def __init__(self,bet,method='CFR'):
  self.M,self.W=matr();self.C=(1+bet)*self.M
  self.b=bet;self.t=0;self.m=method
  self.reg=np.zeros((4,len(L),2));self.acc=np.zeros_like(self.reg)
 def values(self,p):
  x,a,y,d=p[:,:,1];x=x[:,None];a=a[:,None]
  V=self.M;C=self.C;W=self.W
  # Player 0 in rows. P0 after check-bet, P0 root, P1 after check, P1 facing bet.
  F=(W*y*(-1)).sum(1);A=(W*y*C).sum(1)
  Q=(W*(1-y)*V).sum(1);T=(W*((1-d)+d*C)).sum(1)
  H=Q+(1-a[:,0])*F+a[:,0]*A
  Y=(-(1-x)*W*V).sum(0);Z=(-(1-x)*W*(a*C-(1-a))).sum(0)
  D=(-x*W).sum(0);E=(-x*W*C).sum(0)
  br0=np.maximum(Q+np.maximum(F,A),T).sum()
  br1=(np.maximum(Y,Z)+np.maximum(D,E)).sum()
  u=((1-x[:,0])*H+x[:,0]*T).sum()
  return np.stack([H,T,F,A,Y,Z,D,E]).reshape(4,2,-1).transpose(0,2,1),(br0+br1)/2,u,br0,br1
 def step(self):
  self.t+=1;t=self.t;m=self.m
  for k in [0,2]:
   p=normalize(self.reg)
   v=self.values(p)[0][k:k+2]
   q=p[k:k+2]
   r=self.reg[k:k+2];delta=v-(q*v).sum(-1,keepdims=True)
   add=q.copy()
   if k==0:add[1]*=q[0,:,0,None]
   self.acc[k:k+2]+=add*({'CFR':1,'CFR+':t,'DCFR':t*t}[m])
   if m=='DCFR' and t>1:
    w=(t-1)**1.5;r*=np.where(r>0,w/(1+w),.5)
   r+=delta
   if m=='CFR+':np.maximum(r,0,out=r)
 def measure(self):return self.values(normalize(self.acc))[1:]
def lp(b):
 # Each private hand chooses a distribution over three or four complete plans.
 from scipy.optimize import linprog
 m,w=matr()
 A=np.zeros((6,3,6,4))
 for i in range(6):
  for j in range(6):
   for action in range(3): # check-fold, check-call, bet
    for resp in range(4): # bet after check, call vs bet
     value=m[i,j];called=value*(1+b)
     if action==2:val=called if resp%2 else 1
     elif resp//2:val=called if action==1 else -1
     else:val=value
     A[i,action,j,resp]=w[i,j]*val
 def side(a):
  n,h,k,l=a.shape
  result=linprog(np.r_[np.zeros(n*h),-np.ones(k)],A_ub=np.c_[-a.reshape(n*h,k*l).T,np.repeat(np.eye(k),l,0)],b_ub=np.zeros(k*l),A_eq=np.c_[np.repeat(np.eye(n),h,axis=1),np.zeros((n,k))],b_eq=np.ones(n),bounds=[(0,1)]*(n*h)+[(None,None)]*k,method='highs')
  assert result.success
  return -result.fun
 low=side(A);high=-side(-A.transpose(2,3,0,1));assert abs(low-high)<1e-9
 return float(low)
def check():
 import itertools,json
 from pathlib import Path
 v,w=matr();assert w[0,4]==w[1,1]==0 and abs(w.sum()-1)<1e-12
 for perm in itertools.permutations('cdhs'):
  change=lambda s:s.translate(str.maketrans('cdhs',''.join(perm)))
  v2,w2=matr(change(board),list(map(change,L)),list(map(change,R)))
  assert np.array_equal(w,w2) and np.array_equal(w*v,w2*v2)
 try:matr(left=['2cAs']+L[1:])
 except AssertionError:pass
 else:raise AssertionError('board blocker')
 out=dict(board=board,left=L,right=R,valid=int(np.count_nonzero(w)),suit_permutations=24,results=[])
 for b in [1,2]:
  val=lp(b)
  for m in ['CFR','CFR+','DCFR']:
   r=River(b,m)
   for t in range(2000):r.step()
   err,u,v0,v1=r.measure()
   assert -v1-1e-9<=val<=v0+1e-9
   assert np.allclose(normalize(r.acc).sum(axis=-1),1)
   out['results'].append(dict(bet=b,method=m,call_threshold=b/(2+2*b),lp=val,steps=2000,ev=u,error=err,br0=v0,br1=v1,bet0=normalize(r.acc)[0,:,1].tolist()))
 Path(RESULTS_DIR + '/river.json').write_text(json.dumps(out,indent=2))
if __name__=='__main__':check()
