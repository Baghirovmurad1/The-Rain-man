"""Independent finite-stream reference. Ranks in deal order, no card recycling."""
import json
from pathlib import Path
from itertools import permutations
from collections import Counter
from fractions import Fraction as Q
from functools import cache

ROOT=Path(__file__).resolve().parent
ARMS=json.loads((ROOT/'rules.json').read_text())['arms']
RANKS='-A23456789T'

def total(cards):
    t=sum(cards)
    soft=1 in cards and t<=11
    return t+10*soft,soft

def us(kind,t,u):
    if kind=='P':
        return 'P' if (t in (1,8) or t in (2,3,7) and 2<=u<=7 or
                       t==4 and u in (5,6) or t==6 and 2<=u<=6 or
                       t==9 and u in (2,3,4,5,6,8,9)) else '-'
    if kind=='S':
        if t>=19: return 'S'
        if t==18: return 'd' if 3<=u<=6 else 'S' if u in (2,7,8) else 'H'
        return 'D' if t>=13 and {13:5,14:5,15:4,16:4,17:3}[t]<=u<=6 else 'H'
    if t>=17 or (t>=13 and 2<=u<=6) or (t==12 and 4<=u<=6): return 'S'
    if t==11 and u!=1 or t==10 and 2<=u<=9 or t==9 and 3<=u<=6: return 'D'
    return 'H'

@cache
def tables():
    raw=json.loads((ROOT/'policies.json').read_text())['policies']
    return {p:{k:''.join(us(k[0],int(k[1:]),u) if p=='US' or u not in (1,10)
                        else raw['ALL' if p=='ENHC' else p][k][u-1] for u in range(1,11))
                 for k in raw['ALL']} for p in ('US','ENHC','OBO')}

def action(policy,up,cards,split,leaves):
    t,s=total(cards)
    if t>=21 or (split and cards[0]==1): return None
    table=tables()[policy]
    if len(cards)==2 and cards[0]==cards[1] and leaves<4 and table['P'+str(cards[0])][up-1]=='P':
        return 'P'
    a=table[('S' if s else 'H')+str(t)][up-1]
    if a in ('D','d'): return 'D' if len(cards)==2 else ('H' if a=='D' else 'S')
    return a

def run(stream,arm,boxes=1):
    timing,peek,settle,policy=ARMS[arm]
    consumed,events,allhands=[],[],[]
    it=iter(stream)
    def draw():
        c=next(it)
        consumed.append(c)
        return RANKS.index(c)
    start=[[draw()] for _ in range(boxes)]
    up=draw()
    for h in start: h.append(draw())
    dealer=[up]
    if timing=='hole': dealer.append(draw())
    early=peek=='peek' and total(dealer)[0]==21
    naturals=[total(h)[0]==21 for h in start]
    for b,original in enumerate(start):
        queue=[original.copy()]
        finals=[]
        while queue:
            h=queue.pop(0)
            if len(h)==1: h.append(draw())
            wager=1
            while True:
                split=bool(queue or finals)
                t,s=total(h)
                a=None if early else action(policy,up,h,split,len(queue)+len(finals)+1)
                if a: events.append([t,int(s),up,int(split),a])
                if a=='P':
                    queue[:0]=[[h[0]],[h[1]]]
                    break
                if a in ('D','H'):
                    h.append(draw())
                    if a=='H': continue
                    wager=2
                finals.append((total(h)[0],wager))
                break
        allhands.append(finals)
    if timing=='late': dealer.append(draw())
    bj=total(dealer)[0]==21
    live=any(not naturals[b] and t<=21 for b,hands in enumerate(allhands) for t,w in hands)
    while live and total(dealer)[0]<17: dealer.append(draw())
    dv=total(dealer)[0]
    ledgers=[]
    for nat,hands in zip(naturals,allhands):
        paid=sum(w for t,w in hands)
        bust=sum(w for t,w in hands if t>21)
        profit2=lost=0
        if nat: profit2=0 if bj else 3
        elif bj:
            lost={'ALL':paid,'OBO':1,'BB1':bust+int(any(t<=21 for t,w in hands))}[settle]
        else:
            for t,w in hands:
                if t>21 or t<dv<=21: lost+=w
                elif dv>21 or t>dv: profit2+=2*w
        ledgers.append(dict(initial=1,split=len(hands)-1,doubles=paid-len(hands),bust=bust,
                            returned=paid-lost,lost=lost,profit_2=profit2,net_2=profit2-2*lost))
    return dict(cards=''.join(consumed),events=events,bj=int(bj),ledger=ledgers)

def net(r): return [Q(x['net_2'],2) for x in r['ledger']]

def exact():
    rows=[]
    # Entire suffix is exchangeable conditional on the visible initial deal.
    for boxes,prefix,tail in [(1,'5T6','A678TT'),(1,'8A8','567TTTT'),(1,'T65','2347999'),
                              (2,'58T68','A567TTTTT'),(1,'A9A','234TTT')]:
        decks=sorted(set(''.join(t) for t in permutations(tail)))
        laws=[]
        for arm in 'HB':
            law=Counter()
            for deck in decks:
                r=run(prefix+deck,arm,boxes)
                law[(tuple(net(r)),len(r['cards']),tuple(sorted((prefix+deck)[len(r['cards']):])))]+=1
            laws.append(law)
        assert laws[0]==laws[1]
        value=sum(sum(k[0])*n for k,n in laws[0].items())/(boxes*len(decks))
        rows.append(dict(boxes=boxes,prefix=prefix,suffix=tail,permutations=len(decks),
                         joint_outcomes=len(laws[0]),EV_H=str(value),EV_B=str(value)))
    # Negative peek: conditional probability for the next player card.
    for up,blocked in [('A','T'),('T','A')]:
        tails=list(set(permutations(blocked*2+'23')))
        allowed=[d for d in tails if d[0]!=blocked]
        p=Q(sum(d[1]==blocked for d in allowed),len(allowed))
        assert p==Q(2,3)
        assert Q(sum(d[1]==blocked for d in tails),len(tails))==Q(1,2)
        rows.append(dict(up=up,excluded_hole=blocked,negative_peek_next=str(p),blind_next='1/2'))
    # Same cards, different order: pathwise equality fails.
    assert net(run('5T6T9','H'))!=net(run('5T6T9','B'))
    return rows

if __name__=='__main__': print(json.dumps(exact(),indent=2))
