"""B15/K17 checks for The Rain Man c9ba1a07c91cb6551c2f18a449c390ac56fc93b0.
Run from a directory containing the documented inputs. Writes only named CSV outputs.
"""
from pathlib import Path
import csv
import hashlib
import json
import math
import numpy as np
from scipy.optimize import isotonic_regression

INPUTS = {
  "cnt_2d_h17_das_26.json": "d85a51724d68074100ea537ab83e3545e9782627253aa5a9128886c1faaa34fe",
  "cnt_6d_h17_das_78.json": "7065e939a7ee4345981eb404933c00253f9b42e80d105ff0d5d9cd73e0c8bf87",
  "cnt_6d_s17_das_52.json": "992e20bdb99d16d04b4e56b59248f24c210fa768bbdfc09fc8391ac54ea87d34",
  "cnt_6d_s17_das_78.json": "966bf9ccfa61e18cf7556a62211031b48f0466f87d2d015c279125984e968489",
  "cnt_8d_h17_das_104.json": "e3f0a118f314d0a1b6c5f9d64ce7aefd1cac4de25cfbdf252da464b1ded0cac7"
}

def output(path,rows):
    with open(path,'w',encoding='utf-8',newline='') as w:
        writer=csv.DictWriter(w,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def fit(hist,cap,skip):
    n,s,q=hist.T
    live=np.flatnonzero(n)
    levels=isotonic_regression(s[live]/n[live],weights=n[live]).x
    # Fill unobserved interior bins from the previous occupied bin.
    mu=levels[np.maximum(0,np.searchsorted(live,np.arange(len(n)),side='right')-1)]
    second=q.sum()/n.sum()
    ramp=np.clip((mu/second)[None,:]/np.geomspace(1e-4,.2,160)[:,None],1,cap)
    if skip:
        ramp[:,mu<=0]=0
    numer=(n*mu*ramp).sum(axis=1)
    denom=np.sqrt((n*second*ramp**2).sum(axis=1))
    criterion=numer/np.where(denom>0,denom,1)
    return ramp[criterion.argmax()] if max(numer)>0 else np.ones_like(n)

def score(test,policies):
    r=s=q=0.
    for i in range(2):
        n,win,sq=test[i].T
        b=policies[1-i]
        r+=n.sum()
        s+=(b*win).sum()
        q+=(b*b*sq).sum()
    mean=s/r
    variance=q/r-mean**2
    assert mean>0 and variance>0
    return 1e6*mean**2/variance

def estimates(a,cap,skip):
    # Keep odd/even splits stable. A deleted batch disappears from BOTH roles.
    folds=np.stack((a[::2].sum(0),a[1::2].sum(0)))
    b=[fit(t,cap,skip) for t in folds]
    value=score(folds,b)
    frozen,refit=[],[]
    for j,batch in enumerate(a):
        current=folds.copy()
        current[j%2]-=batch
        frozen.append(score(current,b))
        new=b.copy()
        new[j%2]=fit(current[j%2],cap,skip)
        refit.append(score(current,new))
    return value,np.array([frozen,refit])

def b15():
    with open('card_counting_comparison.csv',encoding='utf-8-sig') as f:
        archive={(r['scenario'],r['penetration'],r['spread'],r['system']):r for r in csv.DictReader(f)}
    rows=[]
    for path,digest in INPUTS.items():
        raw=Path(path).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==digest
        d=json.loads(raw)
        a=np.zeros((2,d['batches'],121,3))
        names=['Hi-Lo','Wong Halves']
        assert d['batches']==len(d['data'])==40
        for i,name in enumerate(names):
            for j,batch in enumerate(d['data']):
                for index,n,s,q in batch[d['systems'].index(name)]:
                    a[i,j,index-d['bin_offset']]=[n,s,q]
        assert np.all(a[0].sum(axis=1)==a[1].sum(axis=1))
        scenario=f"{d['decks']}D {'H17' if d['h17'] else 'S17'} DAS NS"
        pen=round(1-d['cut_cards']/52/d['decks'],4)
        for cap,skip in [(8,False),(12,False),(16,False),(12,True)]:
            spread='back-count 0/1-12' if skip else f'1-{cap}'
            orig=[archive[scenario,str(pen),spread,name] for name in names]
            h,ha=estimates(a[0],cap,skip)
            w,wa=estimates(a[1],cap,skip)
            diff=w-h
            frozen,refit=(wa-ha).std(axis=1)*math.sqrt(d['batches']-1)
            np.testing.assert_allclose([h,w,diff,frozen],
                [float(orig[0]['score_bet_only']),float(orig[1]['score_bet_only']),
                 float(orig[1]['diff_vs_hilo']),float(orig[1]['se_diff'])],atol=1e-9,rtol=0)
            rows.append(dict(scenario=scenario,cut_cards=d['cut_cards'],penetration=pen,spread=spread,
                score_hi_lo=h,score_halves=w,delta=diff,se_fixed=frozen,se_refitted=refit,
                change_se_percent=100*(refit/frozen-1),ratio_fixed=diff/frozen,ratio_refitted=diff/refit,
                batches=d['batches'],rounds=int(a[0,:,:,0].sum())))
    assert len(rows)==20
    output('B15_check.csv',rows)
    for key in ['delta','ratio_fixed','ratio_refitted','change_se_percent']:
        print(key,min(r[key] for r in rows),max(r[key] for r in rows))
    print('SE increased',sum(r['se_refitted']>r['se_fixed'] for r in rows))
    print('Below seven',sum(r['ratio_refitted']<7 for r in rows))

def max_drop_log(wealth):
    return np.max(np.maximum.accumulate(wealth)-wealth)

def k17():
    for p,target in [([100,80,100],.2),([100,150,90,120],.4),([100,110,120],0),
                     ([100,50,100],.5),([100,0],1.)]:
        with np.errstate(divide='ignore'):
            assert np.isclose(-np.expm1(-max_drop_log(np.log(p))),target)
    raw=np.memmap('path.bin',mode='r',dtype='<i2').reshape(-1,3)
    starts=np.flatnonzero(raw[:,0])
    assert len(starts)==200000 and starts[0]==0
    ref=json.loads(Path('kelly_sensitivity.json').read_text(encoding='utf-8'))['experiment2_dependent_shoe']
    split=starts[100000]
    train=raw[:split]
    tc=np.clip(train[:,1],-10,10)
    ramp=np.zeros(21)
    for t in range(-10,11):
        x=train[tc==t,2]/2.
        if len(x)>500:
            ramp[t+10]=max(0,x.mean())/x.var()
    test=raw[split:]
    y=test[:,2]/2.
    assert len(y)==ref['dependence']['rounds']
    k=ramp[np.clip(test[:,1],-10,10)+10]
    # Endpoints, with initial wealth included, reset at each 200-shoe boundary.
    edges=np.r_[starts[100000:]-split,len(y)]
    rows=[]
    pairs=[]
    for i,(name,fraction) in enumerate([('full',k),('half',k/2),('floor_0.001',np.maximum(k,.001)),('constant_0.01',.01)]):
        assert (fraction*y>-1).all()
        increments=np.log1p(fraction*y)
        pairs_for_rule=[]
        for j in range(0,100000,200):
            bounds=edges[j:j+201]
            c=np.r_[0.,np.cumsum(increments[bounds[0]:bounds[-1]])]
            by_round=max_drop_log(c)
            by_shoe=max_drop_log(c[bounds-bounds[0]])
            assert by_round+1e-12>=by_shoe
            pairs_for_rule.append((by_round,by_shoe))
            pairs.append(dict(policy=name,block=j//200,round_dd=-np.expm1(-by_round),shoe_dd=-np.expm1(-by_shoe)))
        log_round,log_shoe=np.array(pairs_for_rule).T
        old=ref['rules'][i]
        assert np.isclose(-np.expm1(-np.median(log_shoe)),old['max_drawdown_200shoes_median']['actual'],rtol=0,atol=1e-10)
        assert np.mean(log_shoe>-np.log(.8))==old['p_dd20_200shoes']['actual']
        fr,fs=-np.expm1(-log_round),-np.expm1(-log_shoe)
        rows.append(dict(policy=name,blocks=len(fr),rounds=len(y),median_dd_round=np.median(fr),
            median_dd_shoe=np.median(fs),archived_median_log_transform=old['max_drawdown_200shoes_median']['actual'],
            p95_round=np.quantile(fr,.95),p95_shoe=np.quantile(fs,.95),
            p_over20_round=np.mean(fr>.2),p_over20_shoe=np.mean(fs>.2),
            extra_crossings=int(np.sum((fr>.2)&(fs<=.2))),median_paired_delta=np.median(fr-fs)))
    output('K17_check.csv',rows)
    output('K17_pairs.csv',pairs)

if __name__=='__main__':
    b15()
    k17()
