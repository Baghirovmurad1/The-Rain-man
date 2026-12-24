"""Eight regression groups, checks adapted from corpus line 405."""
from pathlib import Path
from itertools import permutations
from fractions import Fraction as F
import math,json
from shoe import play,box,settle,action,round2
from risk import kelly,ror
from counts import scaled
import numpy as np

RESULTS_DIR = str(Path(__file__).resolve().parents[2] / 'results' / 'baseline')
Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
def peek(cards,forbidden=10):
 valid=[x for x in cards if x!=forbidden];n=len(cards)
 return {x:F(cards.count(x),n-1)-F(valid.count(x),len(valid)*(n-1)) for x in set(cards)}
def insured(t,n,up_already_out=True):
 return F(t,n if up_already_out else n-1)
def checks():
 logs=[]
 def ok(i,v):logs.append({'test':i,'actual':v,'passed':True})
 # 1. First split hand consumes both draw cards before the next one plays.
 h=box([8,8],10,iter([2,8,10]).__next__)
 assert h==[(18,1,False),(18,1,False)]
 deck=[10,10,10,9,8,7,1];obs=play(lambda:deck.pop(0),lambda:len(deck),4)
 assert obs==[[1,1]] and deck==[1]
 ok(1,[h,obs,deck])
 # 2. Hidden card posterior versus direct enumeration of permutations.
 x=[10,10,2,3];a=peek(x);v=[p[1] for p in permutations(x) if p[0]!=10]
 assert a=={k:F(v.count(k),len(v)) for k in set(x)} and a[10]==F(2,3)
 assert settle(20,2,False,21,True)==-2 and round2(iter([5,10,1,6,1,10]).__next__)==[-1,0]
 ok(2,{k:str(v) for k,v in a.items()})
 # 3. Split aces: one card, ordinary 21, four hands cap.
 h=box([1,1],6,iter([10,3]).__next__)
 assert h==[(21,1,False),(14,1,False)] and settle(*h[0],19,False)==1 and settle(21,1,True,19,False)==1.5
 assert action([8,8],6,True,4)=='S' and action([8,8],6,True,3)=='P'
 ok(3,h)
 # 4. Two identical player totals and a common dealer either winning or losing.
 u=[round2(iter([10,10,10,8,8,k]).__next__) for k in (7,9)]
 assert u==[[1,1],[-1,-1]] and np.var(np.sum(u,axis=1))==4
 ok(4,u)
 # 5. Pre- and post- removal denominators; 4 tens among 12 after removing A.
 assert insured(4,13,False)==insured(4,12)==F(1,3) and 3*insured(4,12)-1==0
 ok(5,str(insured(4,12)))
 # 6. True outcome support and cut-card weighting.
 a=np.load(RESULTS_DIR + '/shoes.npz');s=a['sums'];n,x,y,xx,yy,xy=s.sum(0)
 var=(xx+yy)/(2*n)-(x*x+y*y)/(2*n*n)
 assert var>1 and abs((x+y)/(2*n)-a['first'].mean())>1e-7
 assert settle(22,2,False,20,False)==-2
 ok(6,[var,(x+y)/(2*n),float(a['first'].mean())])
 # 7. Three aces seen, two decks left. Nonpositive edge with and without participation.
 assert scaled(np.array([3]+[0]*9),'Hi-Lo',104)==-2 and math.trunc(-1.5)==-1
 assert all(kelly(p)==0 and ror(2*p-1,1,100)==1 for p in [.5,.49])
 ok(7,[-2,-1,0,1])
 # 8. Exact vs independent dealing; comparison with external moments logged separately.
 b=json.loads(Path(RESULTS_DIR + '/blackjack.json').read_text())
 assert all(abs(b[key]['z'])<3 for key in ['mc_stand','mc_pair'])
 pair=json.loads(Path(RESULTS_DIR + '/pair.json').read_text())[0]
 assert abs(pair['ev']-.4133)<.00005 and abs(pair['sd']-1.872)<.00005
 ok(8,[b['mc_stand']['z'],b['mc_pair']['z'],pair['ev'],pair['sd']])
 return logs
if __name__=='__main__':
 data=checks();print(len(data));Path(RESULTS_DIR + '/regress.json').write_text(json.dumps(data,indent=2))
