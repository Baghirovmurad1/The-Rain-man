"""One new child per observation. Threshold evaluated on a grid. Single numerical thread."""
import os,sys,subprocess,json,time,statistics,platform
from pathlib import Path
for k in 'OPENBLAS_NUM_THREADS OMP_NUM_THREADS MKL_NUM_THREADS NUMEXPR_NUM_THREADS'.split():os.environ[k]='1'
from time import perf_counter as clock
def run(game,method):
 import psutil
 if game=='river':
  from river import River
  model=River(1,method)
  step=model.step
  measure=lambda:model.measure()[0]
  stride,budget,cap=10,0.04,5000
 else:
  import pyspiel as s
  g=s.load_game(game)
  model={'CFR':s.CFRSolver,'CFR+':s.CFRPlusSolver}[method](g)
  step=model.evaluate_and_update_policy
  measure=lambda:s.exploitability(g,model.average_policy())
  stride,budget,cap=(10,0.02,4000) if game=='kuhn_poker' else (10,0.50,1300)
 proc=psutil.Process()
 def rss():
  if os.name=='nt':return proc.memory_info().peak_wset/2**20
  import resource
  return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(2**20 if sys.platform=='darwin' else 1024)
 rows=[];first=None; fixed=None;n=0;elapsed=0.; start=clock()
 while n<cap:
  a=clock()
  for _ in range(stride):step()
  elapsed+=clock()-a;n+=stride
  err=measure()
  rec=dict(n=n,training_s=elapsed,total_s=clock()-start,exploitability=err)
  rows.append(rec)
  if first is None and err<=0.02:first=rec
  if elapsed<=budget:fixed=rec
  if first and elapsed>=budget:break
 return dict(game=game,method=method,first=first,at_budget=fixed,budget=budget,peak_MiB=rss(),grid=stride,curve=rows)
if __name__=='__main__':
 if len(sys.argv)>1:print(json.dumps(run(*sys.argv[1:])))
 else:
  out=Path(__file__).resolve().parents[2]/'results'/'baseline';out.mkdir(parents=True, exist_ok=True)
  allruns=[]
  for game in ['kuhn_poker','leduc_poker','river']:
   methods=['CFR','CFR+']+(['DCFR'] if game=='river' else [])
   for j in range(3):
    for m in methods[j%len(methods):]+methods[:j%len(methods)]:
     rec=json.loads(subprocess.check_output([sys.executable,__file__,game,m]))
     allruns.append(rec)
     (out/'bench.json').write_text(json.dumps(allruns,indent=1))
     print(game,m,j,rec['first'],rec['at_budget'],flush=True)
  lines=[]
  for g,m in dict.fromkeys((r['game'],r['method']) for r in allruns):
   a=[r for r in allruns if (r['game'],r['method'])==(g,m)]
   def med(k,sub=None,scale=1):
    v=[r[k][sub] if sub and r[k] else r[k] for r in a]
    return statistics.median(v)*scale if None not in v else None
   lines.append(dict(game=g,method=m,steps=med('first','n'),train_ms=med('first','training_s',1000),total_ms=med('first','total_s',1000),peak_MiB=med('peak_MiB'),budget_ms=med('budget',scale=1000),budget_steps=med('at_budget','n'),actual_ms=med('at_budget','training_s',1000),error=med('at_budget','exploitability')))
  (out/'medians.json').write_text(json.dumps(lines,indent=2))
