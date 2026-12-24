"""Validate saved calculations. Targets enter only after the independent computations."""
import math,json,sys,csv
from fractions import Fraction as F
from pathlib import Path
from collections import Counter
def data(k):return json.loads(Path('results/'+k+'.json').read_text())
def save(k,v):Path('results/'+k+'.json').write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def exact_path(p,f,h):
 # Dynamic programming by time and number of wins; remove paths at first crossing.
 a=[1.]
 for t in range(1,h+1):
  b=[0.]*(t+1)
  for j,w in enumerate(a):
   b[j]+=w*(1-p);b[j+1]+=w*p
  for j in range(t+1):
   if j*math.log1p(f)+(t-j)*math.log1p(-f)<math.log(.5):b[j]=0.
  a=b
 return 1-sum(a)
def controls():
 poker=data('poker');r=data('risk');bj=data('blackjack')
 p=poker['P1'];u=p['uniform'];k=r['K1']
 solved={'P1':p['kuhn']+[float(F(s)) for s in [u['ev'],*u['br'],u['nash'],u['exploitability'],p['certificate']['ev']]],'P2':[v for a in poker['P2'] for v in a.values()],'B1':[a[key] for a in bj['B1'][:2] for key in ('stand','hit')],'B2':r['B2'],'K1':[k['full'],k['half'],k['true'],*k['misspecified']],'K2':list(r['K2'].values())}
 save('answers',solved)
 ref={'P1':[30,12,1/8,1/2,5/12,11/12,11/24,-1/18],'P2':[.06,.02,.06,.04],'B1':[-.211115,-.210364,-.208039,-.215390],'B2':[7/150,.02],'K1':[.10,.05,.02,-.00301846,-.00025073],'K2':[.02,.30,3.6]}
 checks={}
 for key,t in ref.items():
  tol={'B1':1e-6,'K1':5e-9}.get(key,1e-12)
  e=max(abs(a-b) for a,b in zip(solved[key],t,strict=True))
  checks[key]=dict(target=t,max_delta=e,tol=tol,passed=e<=tol)
 assert all(a['passed'] for a in checks.values())
 save('comparison',checks)
 assert len(data('regress'))==8 and all(v['passed'] for v in data('regress'))
 assert len(data('bench'))==21
 for x in data('river')['results']:
  assert -x['br1']-1e-9<=x['lp']<=x['br0']+1e-9
 dp=[]
 for a in r['paths']['values']:
  target=exact_path(.51,a['f'],500)
  z=(a['p_half']-target)/a['se_half'];assert abs(z)<4
  dp.append(dict(f=a['f'],exact=target,MC=a['p_half'],z=z))
 save('barrier',dp)
 print('Controls 6/6; groups 8/8; barrier',dp)
def corpus():
 _req=['knowledge.jsonl','progress.jsonl','fragments.jsonl','results/indices.csv']
 _miss=[n for n in _req if not Path(n).exists()]
 if _miss:
  print('SKIP corpus(): отсутствуют',_miss,'— корпусная проверка пропущена (файлы не входят в загрузку, см. README); controls() при этом уже выполнен')
  return
 read=lambda n:[json.loads(x) for x in Path(n+'.jsonl').read_text().splitlines()]
 cards=read('knowledge');p=read('progress');fr=read('fragments');ids={x['id'] for x in cards};ns={x['line'] for x in fr}
 assert len(ids)==len(cards) and len(set(x['block'] for x in p))==29
 assert all(x['id'] not in x['depends_on'] and set(x['depends_on'])<=ids and set(x['corpus_lines'])<=ns for x in cards)
 assert {x['block'] for x in cards}=={x['block'] for x in p}=={x['block'] for x in fr}
 assert len(ns)==data('kit')['rows']['read_in_order'] and data('kit')['sha256_verified']
 with open('results/indices.csv') as f:
  a=list(csv.DictReader(f));assert len(a)==60698
  for r in a:assert r['chosen'] in 'SHDPNI' and r[r['chosen']]!=''
 out=dict(blocks=len(p),cards=len(ids),statuses=Counter(x['status'] for x in cards),lines=len(ns),cited_lines=len({n for c in cards for n in c['corpus_lines']}),fragments=len(fr),numeric_fragments=sum(bool(x['numeric_tokens']) for x in fr),index_rows=len(a),index_changes=sum(r['neutral']!=r['chosen'] for r in a))
 save('coverage',out);print(out)
if __name__=='__main__':controls();corpus()
