"""Derive a total-dependent chart from a replacement model, independent of B22."""
from functools import cache
from pathlib import Path
import csv,json

ROOT = Path(__file__).resolve().parent
CARDS = tuple(range(1,11))
PROB = {x:(4 if x==10 else 1)/13 for x in CARDS}

def advance(total,soft,rank):
    low=total-10*soft+rank
    ace=(soft or rank==1) and low<=11
    return low+10*ace,ace

@cache
def finish(t,soft):
    if t>=17:
        return tuple(float(k==min(22,t)) for k in range(17,23))
    return tuple(sum(PROB[c]*finish(*advance(t,soft,c))[i] for c in CARDS) for i in range(6))

def derive(up,rule):
    # Under strict OBO the one-unit charge on BJ is constant at the box level.
    # Under ALL every final stake is separately charged, including doubles.
    dealer=[0.]*6
    p=0.
    for c in CARDS:
        state=advance(*advance(0,False,up),c)
        if state[0]==21:
            p+=PROB[c]
        else:
            for i,w in enumerate(finish(*state)):
                dealer[i]+=w*PROB[c]
    assert abs(sum(dealer)+p-1)<1e-12
    charge=p if rule=='ALL' else 0.
    def stand(t):
        if t>21: return -(1-p)-charge
        return dealer[-1]+sum(w*((t>k)-(t<k)) for k,w in enumerate(dealer[:5],17))-charge
    @cache
    def after_hit(t,s):
        if t>=21: return stand(t)
        return max(stand(t),sum(PROB[c]*after_hit(*advance(t,s,c)) for c in CARDS))
    def options(t,s):
        return dict(S=stand(t),H=sum(PROB[c]*after_hit(*advance(t,s,c)) for c in CARDS),
                    D=2*sum(PROB[c]*stand(advance(t,s,c)[0]) for c in CARDS))
    def choose(q):
        best=max(q,key=q.get)
        return 'd' if best=='D' and q['S']>q['H'] else best
    rows=[]
    for soft,lo in [(False,4),(True,12)]:
        for t in range(lo,21):
            q=options(t,soft)
            rows.append(('S' if soft else 'H',t,choose(q),q))
    for rank in CARDS:
        # Fixed pair rule: split whenever legal vs never split this pair.
        # Sum across pending children, sharing a cap of four final hands.
        @cache
        def pending(n,leaves):
            if not n: return 0.
            value=0.
            for c in CARDS:
                if c==rank and rank!=1 and leaves<4:
                    z=pending(n+1,leaves+1)
                else:
                    t,s=advance(*advance(0,False,rank),c)
                    payoff=stand(t) if rank==1 or t==21 else max(options(t,s).values())
                    z=payoff+pending(n-1,leaves)
                value+=PROB[c]*z
            return value
        q=options(*advance(*advance(0,False,rank),rank))
        q['P']=pending(2,2)
        rows.append(('P',rank,'P' if max(q,key=q.get)=='P' else '-',q))
    for kind,t,a,q in rows:
        if rule=='OBO': q={key:v-p for key,v in q.items()}
        yield dict(rule=rule,kind=kind,total_or_rank=t,up=up,code=a,**q)

def build(dest=ROOT):
    rows=[r for rule in ('ALL','OBO') for up in CARDS for r in derive(up,rule)]
    with (dest/'policy_values.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['rule','kind','total_or_rank','up','code','S','H','D','P'])
        w.writeheader()
        w.writerows(rows)
    policies={}
    for rule in ('ALL','OBO'):
        d={}
        for r in rows:
            if r['rule']==rule:
                d.setdefault(r['kind']+str(r['total_or_rank']),'')
                d[r['kind']+str(r['total_or_rank'])]+=r['code']
        policies[rule]=d
    (dest/'policies.json').write_text(json.dumps(dict(upcards=CARDS,policies=policies),indent=2)+'\n')
    for k,v in policies['ALL'].items():
        for up,a,b in zip(CARDS,v,policies['OBO'][k]):
            if a!=b: print(k,up,a,b)
    return policies
if __name__=='__main__': build()
