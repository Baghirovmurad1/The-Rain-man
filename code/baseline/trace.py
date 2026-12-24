"""First decision diverging under the two local policies, before aggregating."""
import random,json
from pathlib import Path
import shoe
RESULTS_DIR = shoe.RESULTS_DIR
from sensitivity import base,alt
def one(deck,func):
 events=[];cards=[]
 def draw():
  x=deck.pop();cards.append(x);return x
 def watch(a,u,split,n):
  act=func(a,u,split,n)
  events.append(dict(hand=a.copy(),up=u,split=split,action=act));return act
 shoe.action=watch
 try:values=shoe.round2(draw)
 finally:shoe.action=base
 return {'cards':cards,'events':events,'net':values}
def first():
 rng=random.Random(62026)
 for i in range(30000):
  deck=(list(range(1,10))+[10]*4)*24;rng.shuffle(deck);j=0
  while len(deck)>78:
   j+=1;x=one(deck.copy(),base);y=one(deck,alt)
   if x!=y:return dict(shoe=i+1,round=j,base=x,alt=y)
 raise AssertionError
if __name__=='__main__':
 r=first();print(r)
 Path(RESULTS_DIR + '/first_difference.json').write_text(json.dumps(r,indent=2))
