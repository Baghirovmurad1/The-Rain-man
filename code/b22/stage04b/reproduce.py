"""Offline reproduction. Source tree is read-only. Use a new output directory."""
from pathlib import Path
import argparse,contextlib,hashlib,io,json,os,shutil,subprocess,sys,tempfile
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import replay,policy,reference,checks,analysis,historical,traces,conditional
import exact_cut

ROOT=Path(__file__).resolve().parent
SRC=ROOT/'pinned/code/b22/b22_engine.cpp'
PLAN=analysis.plan
def run(*cmd,**options):
    subprocess.run([str(s) for s in cmd],check=True,**options)

def build(tmp,name,src):
    exe=tmp/(name+('.exe' if os.name=='nt' else ''))
    run('g++','-O3','-std=c++17','-pthread','-I',tmp/'code/b22',src,'-o',exe)
    return exe

def norm(path):
    return path.read_bytes().replace(b'\r\n',b'\n')
def same(a,b):
    if norm(a)!=norm(b): raise RuntimeError(f'Difference: {a.name}')
def verify():
    for line in (ROOT/'SHA256SUMS.txt').read_text().splitlines():
        digest,rel=line.split('  ',1)
        if hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()!=digest: raise ValueError(rel)
    print('SHA-256 OK')

def tests(tmp,out):
    buf=io.StringIO()
    with contextlib.redirect_stdout(buf): replay.run()
    (out/'pinned_replay.txt').write_text(buf.getvalue())
    print(buf.getvalue(),end='')
    policy.build(tmp)
    for name in ('policies.json','policy_values.csv'): same(tmp/name,ROOT/name)
    with (tmp/'charts.txt').open('w') as f:
        for i,p in enumerate(reference.tables().values()):
            for k,v in p.items(): print(i,k[0],k[1:],v,file=f)
    same(tmp/'charts.txt',ROOT/'charts.txt')
    (tmp/'code/b22').mkdir(parents=True)
    shutil.copyfile(SRC,tmp/'code/b22/b22_engine.cpp')
    run('git','apply','--check',ROOT/'stage04b.patch',cwd=tmp)
    run('git','apply',ROOT/'stage04b.patch',cwd=tmp)
    exe=build(tmp,'sim',ROOT/'experiment.cpp')
    checks.check(exe,tmp/'charts.txt',out)
    exact_cut.verify(out)
    return exe

def main():
    if not __debug__: raise RuntimeError('Run with Python assertions enabled')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['verify','tests','analysis','historical','full'],nargs='?',default='tests')
    p.add_argument('--threads',type=int,default=min(6,os.cpu_count() or 1))
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.threads<1: p.error('threads must be positive')
    if args.mode=='verify': verify();return
    if args.out:
        out=args.out.resolve()
        out.mkdir(parents=True,exist_ok=False)
    else: out=Path(tempfile.mkdtemp(prefix='stage04b_results_'))
    print('Output',out,flush=True)
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        if args.mode in ('full','tests','historical'): exe=tests(tmp,out)
        if args.mode in ('full','historical'):
            historical.run(build(tmp,'b22',SRC),out,args.threads)
        if args.mode=='full':
            for phase in ('pilot','main'):
                cfg=PLAN[phase]
                for b in (1,2):
                    print('Generating',phase,b,flush=True)
                    run(exe,tmp/'charts.txt',b,cfg['batches'],cfg['shoes_per_batch'],
                        cfg['seed_by_boxes'][b-1],args.threads,out/f'{phase}{b}.csv',tmp/f'{phase}{b}.txt')
                    if phase=='main': traces.trace(tmp/f'main{b}.txt',b,out,exe,tmp/'charts.txt')
                if phase=='pilot': analysis.pilot(out)
            run(build(tmp,'cond',ROOT/'conditional.cpp'),tmp/'charts.txt',out/'conditional_batches.csv',args.threads)
        if args.mode=='analysis':
            for name in ['pilot1.csv','pilot2.csv','main1.csv','main2.csv','conditional_batches.csv']:
                shutil.copyfile(ROOT/'results'/name,out/name)
        if args.mode in ('full','analysis'):
            analysis.analyze(out)
            conditional.summarize(out)
        for path in sorted(out.iterdir()):
            if path.suffix in ('.json','.txt') or path.name in ('pilot1.csv','pilot2.csv','main1.csv','main2.csv','conditional_batches.csv'):
                if path.name.startswith('historical_'): continue # Thread count may vary.
                same(path,ROOT/'results'/path.name)
        print('Verified replay and/or available integer outputs. Summary CSV in',out)

if __name__=='__main__': main()
