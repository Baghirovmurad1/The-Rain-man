"""Pooled returns. Resample batch IDs jointly, with replacement, for all windows and arms."""
from pathlib import Path
import csv,json,math
from statistics import NormalDist
import numpy as np

ROOT=Path(__file__).resolve().parent
plan=json.loads((ROOT/'plan.json').read_text())
arms=list(json.loads((ROOT/'rules.json').read_text())['arms'])
windows=plan['windows']
primary=plan['primary']
m=2*len(primary)
z=NormalDist().inv_cdf(1-0.025/m)
def write(path,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def read(out,phase,b):
    cfg=plan[phase]
    n=cfg['batches']
    keys=[(w,a) for w in windows for a in arms]
    data=np.zeros((n,len(keys),2),dtype=np.int64)
    seen=set()
    with (out/f'{phase}{b}.csv').open() as f:
        for row in csv.DictReader(f):
            w,a=row.pop('window'),row.pop('arm')
            v={k:int(x) for k,x in row.items()}
            i,j=v['batch'],keys.index((w,a))
            token=i,j,v['box']
            assert 0<=i<n and 1<=v['box']<=b and token not in seen
            seen.add(token)
            assert v['shoes']==cfg['shoes_per_batch'] and v['boxes']==b and v['seed']==cfg['seed_by_boxes'][b-1]
            assert v['initial']==v['rounds'] and v['net_2']==v['profit_2']-2*v['lost']
            assert v['initial']+v['split']+v['doubles']==v['lost']+v['returned']
            if w=='fixed': assert v['rounds']==v['shoes']*plan['fixed_rounds_by_boxes'][b-1]
            if w=='first': assert v['rounds']==v['shoes']
            if w in ('cut78','cut156'): assert v['cards']>=(312-int(w[3:]))*v['shoes']
            data[i,j]+=[v['net_2'],v['initial']]
    assert len(seen)==b*n*len(keys)
    for w in windows:
        t={a:data[:,keys.index((w,a))] for a in arms}
        assert np.array_equal(t['D'],t['E']) and np.array_equal(t['B'],t['Y'])
        for hi,lo in [('E','F'),('F','B'),('X','C')]:
            assert np.array_equal(t[hi][:,1],t[lo][:,1]) and np.all(t[hi][:,0]>=t[lo][:,0])
    return keys,data

def pilot(out):
    rows=[]
    for b in (1,2):
        keys,dat=read(out,'pilot',b)
        n=len(dat)
        y,x=dat[:,:,0]*50.,dat[:,:,1]
        theta=y.sum(0)/x.sum(0)
        scores=(y-theta*x)/x.mean(0)
        for c in primary:
            i,j=[keys.index(('cut78',a)) for a in c.split('-')]
            se=np.std(scores[:,i]-scores[:,j],ddof=1)/math.sqrt(n)
            scale=math.sqrt((n*plan['pilot']['shoes_per_batch'])/(plan['main']['batches']*plan['main']['shoes_per_batch']))
            rows.append(dict(boxes=b,contrast=c,pilot_pp=theta[i]-theta[j],pilot_se=se,projected_halfwidth=z*se*scale))
    write(out/'pilot_estimates.csv',rows)
    print('Max projected halfwidth',max(r['projected_halfwidth'] for r in rows),flush=True)

def analyze(out):
    pilot(out)
    levels=[]; contrasts=[]; controls=[]
    for b in (1,2):
        keys,dat=read(out,'main',b)
        n=len(dat); cols=len(keys); cfg=plan['bootstrap']
        rng=np.random.Generator(np.random.PCG64(cfg['seed_by_boxes'][b-1]))
        totals=dat.sum(0)
        assert np.all(totals[:,1]%b==0)
        point=50.*totals[:,0]/totals[:,1]
        shoes=n*plan['main']['shoes_per_batch']
        allvals=np.empty((cfg['reps']+1,cols))
        allvals[0]=point
        # Multiplicities of n resampled batch IDs. Same weights in every column.
        flat=dat.reshape(n,-1).astype(float)
        for k in range(0,cfg['reps'],2000):
            size=min(2000,cfg['reps']-k)
            counts=rng.multinomial(n,np.full(n,1/n),size=size)
            block=(counts@flat).reshape(size,cols,2)
            allvals[k+1:k+1+size]=50.*block[:,:,0]/block[:,:,1]
        def summary(v,mult=1):
            tail=.025/mult
            lo,hi=np.quantile(v[1:],[tail,1-tail],method='linear')
            radius=max(v[0]-lo,hi-v[0])
            return dict(estimate=v[0],se=v[1:].std(ddof=1),lower=lo,upper=hi,
                        confidence=1-2*tail,radius=radius)
        def get(a,w='cut78'): return allvals[:,keys.index((w,a))]
        def rounds(a,w='cut78'): return int(totals[keys.index((w,a)),1]//b)
        def contrast(c,w='cut78'):
            a,d=c.split('-')
            return get(a,w)-get(d,w)
        def secondary(label,values):
            controls.append(dict(boxes=b,shoes=shoes,comparison=label,**summary(values)))
        for w in windows:
            for a in arms:
                levels.append(dict(boxes=b,window=w,arm=a,shoes=shoes,rounds=rounds(a,w),
                                   stakes=b*rounds(a,w),**summary(get(a,w))))
            for c in primary+['B-A','E-A','F-E','F-B','X-C','X-E','Y-B','D-X','C-Y']:
                confirm=w=='cut78' and c in primary
                i,j=c.split('-')
                s=summary(contrast(c,w),m if confirm else 1)
                contrasts.append(dict(boxes=b,window=w,contrast=c,primary=int(confirm),shoes=shoes,
                                      rounds_left=rounds(i,w),rounds_right=rounds(j,w),**s,
                                      precision_met=int(s['radius']<=plan['target_halfwidth_pp']) if confirm else ''))
            secondary(w+' (X-C)-(E-B)',contrast('X-C',w)-contrast('E-B',w))
            assert np.max(np.abs(contrast('H-A',w)+contrast('B-H',w)+contrast('C-B',w)-contrast('C-A',w)))<1e-12
            assert np.max(np.abs(contrast('D-X',w)+contrast('X-C',w)-contrast('D-C',w)))<1e-12
        for w in ('fixed','cut156','first'):
            for a in ['A','H','B','C','E','B-H','C-A','H-A','C-B','E-B']:
                f=contrast if '-' in a else get
                secondary(a+' cut78-'+w,f(a)-f(a,w))
        print('Bootstrap complete',b,flush=True)
    write(out/'levels.csv',levels)
    write(out/'contrasts.csv',contrasts)
    write(out/'controls.csv',controls)
    write(out/'primary.csv',[r for r in contrasts if r['primary']])

if __name__=='__main__': analyze(ROOT/'results')
