"""Secondary, stratified paired estimate of adaptation in a single fresh 6D deal."""
import csv
from collections import Counter
from fractions import Fraction
from analysis import np,write,ROOT
from reference import action
def summarize(out):
    with (out/'conditional_batches.csv').open() as f:
        records=list(csv.DictReader(f))
    deck=Counter('A23456789TTTT'*24)
    def frequency(key):
        c=deck.copy();p=Fraction(1)
        for rank in key:
            p*=Fraction(c[rank],c.total())
            c[rank]-=1
        return p*(1 if key[0]==key[2] else 2)
    keys=sorted(set(r['prefix'] for r in records))
    assert set(keys)=={'8A8','AAA','8T8','2T9','3T8','4T7','5T6'}
    rng=np.random.default_rng(41045001)
    rows=[];combined=np.zeros((100001,2))
    def summary(label,draws,p,values):
        row=dict(prefix=label,draws=draws,p_initial=float(p))
        for j,c in enumerate(('C_minus_B','E_minus_X')):
            est=values[0,j]
            lo,hi=np.quantile(values[1:,j],[.025,.975])
            row.update({c+'_pp':est,c+'_lo':lo,c+'_hi':hi,c+'_contribution_pp':est*float(p)})
        rows.append(row)
    for key in keys:
        data=[r for r in records if r['prefix']==key]
        assert len(data)==200 and {int(r['batch']) for r in data}==set(range(200))
        arr=np.array([[int(r['net2_'+a]) for a in 'BCEX']+[int(r['draws'])] for r in data],dtype=float)
        values=[arr.sum(0,keepdims=True)]
        for i in range(50): values.append(rng.multinomial(200,[.005]*200,size=2000)@arr)
        v=np.vstack(values)
        gains=50.*(v[:,[1,2]]-v[:,[0,3]])/v[:,4:5]
        p=frequency(key)
        combined+=float(p)*gains
        summary(key,int(v[0,-1]),p,gains)
    # Other starting hands have identical first and subsequent actions. For
    # capped split descendants all changed decisions descend from these roots.
    summary('whole_fresh_round',sum(r['draws'] for r in rows),1,combined)
    write(out/'conditional.csv',rows)
if __name__=='__main__': summarize(ROOT/'results')
