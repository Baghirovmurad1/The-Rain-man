"""Whole-shoe finite enumeration checking both timing and stopping."""
from itertools import combinations
from collections import Counter
from fractions import Fraction
from reference import run,net,ROOT
from checks import save

def verify(out):
    laws=[]
    for arm in 'HB':
        law=Counter()
        for sevens in combinations(range(14),2):
            for nines in combinations([i for i in range(14) if i not in sevens],2):
                d=''.join('7' if i in sevens else '9' if i in nines else 'T' for i in range(14))
                path=[]
                while len(d)>5:
                    r=run(d,arm)
                    path.append(net(r)[0]);d=d[len(r['cards']):]
                law[tuple(path),d]+=1
        laws.append(law)
    assert laws[0]==laws[1]
    size=sum(law.values())
    rounds=sum(len(path)*n for (path,rest),n in law.items())
    fixed=sum(sum(path[:2])*n for (path,rest),n in law.items())/(size*2)
    cut=sum(sum(path)*n for (path,rest),n in law.items())/rounds
    assert size==6006 and fixed==Fraction(-2,3003) and cut==Fraction(-2,2787)
    save(out/'exact_cut.json',dict(deck='7799TTTTTTTTTT',cut=5,arms=['H','B'],orders=size,
         full_law_equal=True,distinct_paths_with_tail=len(law),fixed_rounds=size*2,cut_rounds=rounds,
         fixed_ev=str(fixed),cut_ev=str(cut),cut_minus_fixed_pp=float(100*(cut-fixed))))
if __name__=='__main__': verify(ROOT/'results')
