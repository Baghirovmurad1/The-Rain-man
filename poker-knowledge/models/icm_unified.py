"""PS18–21. Prize EV for positive integer stacks, fixed nonincreasing prizes.

The permutation oracle and subset DP use rational arithmetic. The ruin chain
and the symmetric regression use the existing three-player floating solvers.
The fair-bet checks concern changes before play resumes, with everyone alive.
"""
from fractions import Fraction as F
from functools import lru_cache
from itertools import combinations_with_replacement, permutations, product
import json
from pathlib import Path
import sys

import gambler_ruin_sparse as gr
from gr_symmetry import predict


def validate(stacks, prizes):
    s=tuple(stacks)
    if not s or any(type(x) is not int or x<=0 for x in s):
        raise ValueError('positive integer stacks required')
    p=tuple(F(x) for x in prizes)
    if not 1<=len(p)<=len(s) or any(x<0 for x in p) or any(a<b for a,b in zip(p,p[1:])):
        raise ValueError('use 1..n nonincreasing nonnegative prizes')
    return s,p+(F(0),)*(len(s)-len(p))


def permutation_oracle(s,p):
    """Finish order starts at the winner. Independent exact reference."""
    values=[F(0)]*len(s)
    for order in permutations(range(len(s))):
        w,left=F(1),sum(s)
        for i in order:
            w*=F(s[i],left)
            left-=s[i]
        for i,prize in zip(order,p,strict=True):
            values[i]+=w*prize
    return tuple(values)


@lru_cache(maxsize=4096)
def rank_distribution(stacks):
    """Mass of every unordered prefix, accumulated over all orders in it."""
    n=len(stacks)
    mass=[F(0)]*(1<<n)
    mass[0]=F(1)
    dist=[[F(0)]*n for _ in stacks]
    for mask in range((1<<n)-1):
        rank=mask.bit_count()
        alive=[i for i in range(n) if not (mask>>i)&1]
        total=sum(stacks[i] for i in alive)
        for i in alive:
            w=mass[mask]*F(stacks[i],total)
            dist[i][rank]+=w
            mass[mask | (1<<i)]+=w
    if mass[-1]!=1 or any(sum(row)!=1 for row in dist):
        raise ArithmeticError('incomplete probability mass')
    return tuple(map(tuple,dist))


@lru_cache(maxsize=1)
def fit():
    return gr.fit_regression(*gr.solve_all_starts(60),60)


@lru_cache(maxsize=2)
def ruin(n):
    states,probs=gr.solve_all_starts(n)
    return {s:tuple(map(float,row)) for s,row in zip(states,probs,strict=True)}


def values(stacks, prizes, method='pl'):
    s,p=validate(stacks,prizes)
    if method=='permutations':
        return permutation_oracle(s,p)
    if method=='pl':
        return tuple(sum(a*b for a,b in zip(row,p,strict=True)) for row in rank_distribution(s))
    if len(s)!=3 or method not in ('gr','adjusted','icm_orders'):
        raise ValueError('three stacks required for gr, adjusted or icm_orders')
    if method=='gr':
        probs=dict(zip(gr.ORDERS,ruin(sum(s))[s],strict=True))
    elif method=='adjusted':
        probs=predict(fit(),s)
    else:
        probs=gr.icm_orders(s)
    if abs(sum(probs.values())-1)>1e-10 or min(probs.values()) < -1e-12:
        raise ArithmeticError('invalid elimination distribution')
    # gr.ORDERS starts with the first elimination, opposite to the prize scale.
    return tuple(sum(float(p[2-order.index(i)])*w for order,w in probs.items()) for i in range(3))


def fair_change(stacks,prizes,outcomes,method='pl'):
    """A finite distribution of stack increments, including bystanders."""
    s,p=validate(stacks,prizes)
    paths=[(F(w),tuple(change)) for w,change in outcomes]
    if any(w<=0 or len(d)!=len(s) or sum(d)!=0 for w,d in paths) or sum(w for w,d in paths)!=1:
        raise ValueError('outcomes must conserve chips with probability one')
    if any(sum(w*d[i] for w,d in paths)!=0 for i in range(len(s))):
        raise ValueError('bet must be chip-fair for every player')
    before=values(s,p,method)
    change=[-x for x in before]
    for w,d in paths:
        after=values(tuple(x+y for x,y in zip(s,d,strict=True)),p,method)
        for i,v in enumerate(after):
            change[i]+=w*v
    return tuple(change)


def asymmetric_grid(max_stack):
    """Canonical pair 0,1. Independent of player naming by exchangeability."""
    checked=0
    largest=None
    smallest=None
    triples=0
    for n in range(3,6):
        for others in combinations_with_replacement(range(1,max_stack+1),n-2):
            for a,b in product(range(2,max_stack+1),repeat=2):
                s=(a,b)+others
                for x,y in product(range(1,a),range(1,b)):
                    if x==y:
                        continue
                    # Player 0 contributes x and player 1 contributes y.
                    # The winner takes the pool with probability stake/pool.
                    plus=(y,-y)+(0,)*(n-2)
                    minus=(-x,x)+(0,)*(n-2)
                    outcomes=[(F(x,x+y),plus),(F(y,x+y),minus)]
                    triples+=1
                    for k in range(2,n):
                        delta=fair_change(s,[1]*k,outcomes)
                        if sum(delta)!=0 or max(delta[:2])>=0 or min(delta[2:])<=0:
                            raise AssertionError((s,x,y,k,delta))
                        largest=max(delta[:2]) if largest is None else max(largest,*delta[:2])
                        smallest=min(delta[2:]) if smallest is None else min(smallest,*delta[2:])
                        checked+=1
    return dict(max_stack=max_stack, bets=triples, prize_cases=checked,
                largest_participant_delta=str(largest), smallest_bystander_delta=str(smallest),
                strict_sign_violations=0)


def witness():
    s=(2,2,15,10)
    p=(1,1,1,0)
    paths=[(F(1,2),(1,1,-2,0)),(F(1,2),(-1,-1,2,0))]
    delta=fair_change(s,p,paths)
    if delta!=fair_change(s,p,paths,'permutations') or not (delta[0]>0 and delta[3]<0):
        raise AssertionError('witness mismatch')
    return dict(stacks=s,prizes=p,participants=[0,1,2],bystander=3,
                outcomes=[dict(probability=str(w),increment=d) for w,d in paths],
                before=list(map(str,values(s,p))),delta=list(map(str,delta)),
                decimal=list(map(float,delta)))


def run():
    examples=[]
    for s in ((1,1,10),(10,20,30),(20,20,20),(15,30,45)):
        p=(70,30,0)
        sample={m:list(map(float,values(s,p,m))) for m in
                ('permutations','pl','icm_orders','gr','adjusted')}
        examples.append(dict(stacks=s,prizes=p,estimates=sample))
    return dict(arithmetic='fractions for permutations and subset DP, float64 for GR and adjustment',
                smoke=asymmetric_grid(3),full=asymmetric_grid(5),three_way=witness(),examples=examples)


if __name__=='__main__':
    Path(sys.argv[1]).write_text(json.dumps(run(),indent=2,allow_nan=False)+'\n',encoding='utf8')
