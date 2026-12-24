"""K07/K15–K17: finite path risk under a controlled dependence stress test.

Synthetic binary returns. The latent state is redrawn at each block, so paths
are independent and rounds within a path are correlated. Risk is a first
crossing relative to initial wealth, not a drawdown from a running maximum.
"""
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.stats import beta as beta_law
from robust_kelly import risk_constrained_fraction, growth

ALPHA, BETA, P = .5,.1,.51
LENGTH=10
T=1000


def crossing(f, biases, length=LENGTH, horizon=T, alpha=ALPHA):
    """Absorb on first strict crossing. After t rounds only win count matters."""
    if not 0<=f<1 or not biases or min(biases)<0 or max(biases)>1 or length<1:
        raise ValueError('invalid process')
    up,down=math.log1p(f),math.log1p(-f)
    combined=np.ones(1)
    for start in range(0,horizon,length):
        merged=np.zeros(start+min(length,horizon-start)+1)
        for prob in biases:
            alive=combined
            for t in range(start+1,min(horizon,start+length)+1):
                nxt=np.zeros(t+1)
                nxt[:-1]=(1-prob)*alive
                nxt[1:]+=prob*alive
                wins=np.arange(t+1)
                nxt[wins*up+(t-wins)*down<math.log(alpha)]=0
                alive=nxt
            merged+=alive/len(biases)
        combined=merged
    return min(1.,max(0.,1.-float(combined.sum())))


def upper_cp(hits, paths):
    if hits==paths:
        return 1.
    return float(beta_law.ppf(.95,hits+1,paths-hits))


def evaluate(biases,paths,seed):
    probs=np.array([P,1-P])
    base,_,_=risk_constrained_fraction([1.,-1.],probs,ALPHA,BETA)
    full=2*P-1
    grid=[]
    for i in range(1,21):
        f=full*i/20
        grid.append(dict(f=f,exact_risk=crossing(f,biases),
                         expected_log_growth=growth(f,[1.,-1.],probs)))
    chosen=max((x for x in grid if x['exact_risk']<=BETA),key=lambda x:x['expected_log_growth'])
    rules=dict(iid_rck=base,half=full/2,grid=chosen['f'])
    rng=np.random.default_rng(seed)
    data={name:[] for name in rules}
    hits={name:0 for name in rules}
    for first in range(0,paths,1000):
        n=min(paths-first,1000)
        p=rng.choice(biases,size=(n,T//LENGTH,1))
        won=(rng.random((n,T//LENGTH,LENGTH))<p).reshape(n,T)
        wins=np.cumsum(won,axis=1,dtype=np.int32)
        losses=np.arange(1,T+1,dtype=np.int32)-wins
        for name,f in rules.items():
            logw=wins*math.log1p(f)+losses*math.log1p(-f)
            hits[name]+=int((logw.min(axis=1)<math.log(ALPHA)).sum())
            data[name].append(logw[:,-1]/T)
    summary={}
    for name,f in rules.items():
        data[name]=np.concatenate(data[name])
        upper=upper_cp(hits[name],paths)
        risk=crossing(f,biases)
        summary[name]=dict(f=f,exact_risk=risk,breaches=hits[name],empirical_risk=hits[name]/paths,
                           cp95_upper=upper,within_budget=bool(upper<=BETA and risk<=BETA),
                           expected_log_growth=growth(f,[1.,-1.],probs),
                           sample_log_growth=float(data[name].mean()))
    diff=data['grid']-data['iid_rck']
    mean,se=float(diff.mean()),float(diff.std(ddof=1)/math.sqrt(paths))
    return dict(seed=seed,paths=paths,block_length=LENGTH,biases=biases,horizon=T,
                alpha=ALPHA,beta=BETA,grid=grid,rules=summary,
                paired_grid_minus_iid_rck=dict(mean=mean,se=se,ci95=[mean-1.96*se,mean+1.96*se]))


def run():
    return dict(model='synthetic binary blocks, fair state coin, risk vs initial wealth',
                smoke=evaluate((.31,.71),2000,713),
                iid=evaluate((.51,),60000,718),dependent=evaluate((.31,.71),60000,719))


if __name__=='__main__':
    Path(sys.argv[1]).write_text(json.dumps(run(),allow_nan=False,indent=2)+'\n',encoding='utf8')
