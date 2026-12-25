#!/usr/bin/env python3
"""Dump the engine's effective action for every (hand, upcard) cell by replaying
one round per cell, so the candidate list uses the true chart actions."""
import json, os, subprocess, sys, tempfile
HERE=os.path.dirname(os.path.abspath(__file__)); EXE=os.path.join(os.path.dirname(HERE), "code", "b22", "b22_engine")
import random
def first_action(kind, value, up, arm="A"):
    """kind 1 hard, 2 soft, 3 pair of `value`; returns the engine's first action code."""
    rnd=random.Random(hash((kind,value,up))&0xffff)
    for _ in range(4000):
        cards=[]
        if kind==1:  # hard total from two cards
            lo=max(2,value-10); hi=value-lo
            if not (1<=lo<=10 and 1<=hi<=10): continue
            if lo==hi and lo!=1: continue      # avoid accidental pair
            hand=[lo,hi]
        elif kind==2:
            x=value-11
            if not (1<=x<=9): continue
            hand=[1,x]
        else:
            hand=[value,value]
        # build a stream: player card1, dealer up, player card2, then filler
        f="".join(rnd.choice("A23456789TTTT") for _ in range(24))
        s=f"{sym(hand[0])}{sym(up)}{sym(hand[1])}{f}"
        p=os.path.join(HERE,"_chart_tmp.txt"); open(p,"w").write(s)
        out=subprocess.check_output([EXE,"mode=replay","boxes=1","decks=6","das=1","hsa=0","rounds=1",f"arm={arm}",f"stream={p}"],text=True)
        r=json.loads(out)[0]
        if r["events"]:
            e=r["events"][0]
            k=3 if e["action"]=="P" else (2 if e["soft"] else 1)
            if k==kind and e["total"]==value and e["up"]==up:
                return e["action"]
            if kind==3 and e["action"]!="P":
                return "N"   # pair not split: falls through to hard total
    return "?"
def sym(c): return "A" if c==1 else ("T" if c==10 else str(c))
res={}
for kind,vals in ((1,range(4,22)),(2,range(12,22)),(3,range(1,11))):
    for v in vals:
        for up in range(1,11):
            res[f"{['','H','S','P'][kind]}{v}v{'A' if up==1 else up}"]=first_action(kind,v,up)
json.dump(res, open(os.path.join(HERE,"chart_effective.json"),"w"), indent=1)
for k in ["H11v10","H11vA","H12v10","H13v10","H14v10","H15v10","H16v10","H13vA","H16vA","S18v10","S18vA","P1v10","P1vA","P8v10","P8vA","P9v10","P9vA","P7vA","P2v10"]:
    print(k, res.get(k))
