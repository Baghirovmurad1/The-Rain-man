"""Reconstruct the earliest diverging event on actual main batch-zero shoes."""
from itertools import zip_longest
from pathlib import Path
from collections import Counter
import json,subprocess
from reference import run,ARMS,ROOT
from analysis import plan
from checks import save

def trace(path,b,out,exe,charts):
    decklist=path.read_text().splitlines()
    assert len(decklist)==256 and all(Counter(d)==Counter('A23456789TTTT'*24) for d in decklist)
    rows=[]
    for pair in plan['primary']+['F-E','X-C','D-X','Y-B','B-A']:
        a,c=pair.split('-')
        if pair in ('D-E','Y-B'):
            rows.append(dict(pair=pair,reason='identical effective charts, timing and settlement',event=None))
            continue
        found=False
        for shoe,deck in enumerate(decklist):
            pos=[0,0];r=0
            while max(pos)<234:
                left=run(deck[pos[0]:],a,b)
                right=run(deck[pos[1]:],c,b)
                diff=next((i for i,(x,y) in enumerate(zip_longest(left['events'],right['events'])) if x!=y),None)
                if diff is not None or left['ledger']!=right['ledger'] or left['bj']!=right['bj']:
                    item=dict(pair=pair,batch=0,shoe=shoe,round=r,positions=pos.copy(),deck=deck,
                              reason='decision' if diff is not None else 'settlement',event=diff,
                              left=left,right=right)
                    rows.append(item)
                    found=True
                    break
                pos[0]+=len(left['cards']);pos[1]+=len(right['cards']);r+=1
            if found: break
        assert found,pair
    for row in rows:
        if 'deck' not in row: continue
        for a,p,name in zip(row['pair'].split('-'),row['positions'],['left','right']):
            line=f"{a} {b} {row['deck'][p:]}\n"
            observed=json.loads(subprocess.check_output([str(exe),str(charts),'test'],input=line,text=True))
            assert observed==row[name]
    save(out/f'divergence{b}.json',dict(seed=plan['main']['seed_by_boxes'][b-1],boxes=b,
            indexing='zero based: batch, shoe, round, positions, event. left minus right',pairs=rows))
