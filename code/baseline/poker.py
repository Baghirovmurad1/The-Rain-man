"""Independent Kuhn P1 and P2 control calculations and tournament value."""
import itertools, json, math
from fractions import Fraction as F
from pathlib import Path
import pyspiel, numpy as np
from scipy.optimize import linprog

RESULTS_DIR = str(Path(__file__).resolve().parents[2] / 'results' / 'baseline')
Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
def ev(a,b):
 s=0
 for i,j in itertools.permutations(range(3),2):
  u=1 if i>j else -1
  bet,call=a[i],a[i+3]; bluff,catch=b[j],b[j+3]
  s+=bet*((1-catch)+catch*2*u)+(1-bet)*((1-bluff)*u+bluff*(call*2*u-(1-call)))
 return F(s,6)
def icm(stacks,prizes):
 z=[F(0)]*len(stacks)
 for ix in itertools.permutations(range(len(stacks)),len(prizes)):
  total=sum(stacks);p=F(1)
  for j in ix:
   p*=F(stacks[j],total);total-=stacks[j]
  for j,val in zip(ix,prizes):z[j]+=p*val
 assert sum(z)==sum(prizes)
 return z
def sizes(game):
 info=set();count=0
 def walk(s):
  nonlocal count
  if s.is_terminal():count+=1;return
  if not s.is_chance_node():info.add((s.current_player(),s.information_state_string()))
  for a in s.legal_actions():walk(s.child(a))
 walk(game.new_initial_state())
 return [count,len(info)]
def solve():
 actions=list(itertools.product([0,1],repeat=6))
 h=[F(1,2)]*6
 def profile(a,b):
  u=ev(a,b);x=max(ev(i,b) for i in actions);y=max(-ev(a,j) for j in actions)
  return dict(ev=str(u),br=[str(x),str(y)],gains=[str(x-u),str(y+u)],nash=str(x+y),exploitability=str((x+y)/2))
 # Exact Nash certificate via the one-parameter equilibrium family, plus LP.
 A=np.array([[float(ev(i,j)) for j in actions] for i in actions])
 def lp(a):
  opt=linprog(np.r_[np.zeros(64),-1],A_ub=np.c_[-a.T,np.ones(64)],b_ub=np.zeros(64),A_eq=[np.r_[np.ones(64),0]],b_eq=[1],bounds=[(0,1)]*64+[(None,None)])
  assert opt.success
  return -opt.fun
 value=lp(A);assert abs(lp(-A.T)+value)<1e-10
 a=[0,0,0,0,F(1,3),1];b=[F(1,3),0,1,0,F(1,3),1]
 assert profile(a,b)['nash']=='0' and abs(value-float(ev(a,b)))<1e-10
 # Mix two full plans of P1 facing uniform P2, giving the minimax EV.
 x,y=actions[0],max(actions,key=lambda i:ev(i,h))
 weight=(ev(a,b)-ev(x,h))/(ev(y,h)-ev(x,h))
 assert 0<=weight<=1
 mix=[x[i]+(y[i]-x[i])*weight for i in range(3)]+[]
 for i in range(3):
  d=1-mix[i]
  mix.append(((1-weight)*(1-x[i])*x[i+3]+weight*(1-y[i])*y[i+3])/d if d else 0)
 assert ev(mix,h)==ev(a,b)
 g=pyspiel.load_game('kuhn_poker');l=pyspiel.load_game('leduc_poker')
 policy=pyspiel.UniformRandomPolicy(g)
 nc=pyspiel.nash_conv(g,policy);ex=pyspiel.exploitability(g,policy)
 assert abs(nc-float(F(profile(h,h)['nash'])))<1e-10 and abs(nc-2*ex)<1e-10
 return dict(P1=dict(kuhn=sizes(g),leduc=sizes(l),uniform=profile(h,h),lp=value,certificate=profile(a,b),example=profile(mix,h),example_p0=list(map(str,mix)),openspiel=[nc,ex]),P2=[{'sum':sum(t)/100,'max':max(t)/100} for t in [(2,2,2),(4,1,1)]],ICM=list(map(str,icm([50,30,20],[70,30]))))
if __name__=='__main__':
 out=solve();print(out)
 Path(RESULTS_DIR + '/poker.json').write_text(json.dumps(out,indent=2))
