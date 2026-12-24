"""Run in a clean sibling directory and preserve the supplied measurements."""
import os,sys,shutil,subprocess,tempfile
from pathlib import Path
p=Path(__file__).resolve().parents[1]
out=Path(tempfile.mkdtemp(prefix='replay_',dir=p.parent))
print('Output',out,flush=True)
_missing=[n for n in ['knowledge.jsonl','fragments.jsonl','progress.jsonl','origin.jsonl','sources.md'] if not (p/n).exists()]
if not (p/'results/kit.json').exists(): _missing.append('results/kit.json')
if _missing:
 print('ОТСУТСТВУЮТ ВХОДЫ:',_missing,file=sys.stderr)
 print('run_all.py требует корпус исходной базы (knowledge/fragments/progress/origin/sources + results/kit.json) в корне рабочей копии. В текущей загрузке этих файлов нет — см. README, раздел «Отсутствующие входы».',file=sys.stderr)
 raise SystemExit(2)
for name in ['knowledge.jsonl','fragments.jsonl','progress.jsonl','origin.jsonl','sources.md']:
 shutil.copy(p/name,out/name)
(out/'results').mkdir()
shutil.copy(p/'results/kit.json',out/'results/kit.json')
for k in 'OPENBLAS_NUM_THREADS OMP_NUM_THREADS MKL_NUM_THREADS NUMEXPR_NUM_THREADS'.split():os.environ[k]='1'
os.environ['PYTHONUTF8']='1'
def run(name,*args):
 print('Running',name,flush=True)
 with (out/'results'/(name+'.log')).open('w') as log:
  subprocess.run([sys.executable,*args],check=True,cwd=out,stdout=log,stderr=subprocess.STDOUT)
for name in 'poker river bench blackjack pair shoe trace sensitivity counts indices risk regress tables validate database'.split():
 run(name,str(p/'code'/(name+'.py')))
run('tests-open','-m','open_spiel.python.algorithms.cfr_test')
run('tests-pokerkit','-m','unittest','pokerkit.tests.test_lookups')
print(out,flush=True)
