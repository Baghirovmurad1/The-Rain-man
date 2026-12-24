"""Small-shoe laws, deterministic ledger fixtures and cross-engine replay."""
import json,random,subprocess
from itertools import permutations,product
from pathlib import Path
import reference as ref
from fixtures import fixtures

ROOT=Path(__file__).resolve().parent
def save(p,x): p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')

def check(exe,charts,out):
    cases=fixtures()
    exact=ref.exact()
    save(out/'ledger_fixtures.json',cases)
    save(out/'exact.json',exact)
    checks=[]
    for r in cases: checks.append((r['arm'],r['boxes'],r['stream'],r['observed']))
    for ex in exact[:5]:
        for tail in sorted(set(permutations(ex['suffix']))):
            deck=ex['prefix']+''.join(tail)
            for arm in ('H','B'):
                checks.append((arm,ex['boxes'],deck,ref.run(deck,arm,ex['boxes'])))
    # Peek-negative & blind action invariance while changing only the hidden card.
    hidden=0
    for up,x,y in product('AT',ref.RANKS[1:],ref.RANKS[1:]):
        for arm in ('A','H'):
            seen=set()
            for hole in ref.RANKS[1:]:
                if arm=='A' and set([up,hole])==set('AT'): continue
                deck=x+up+y+hole+'2379T4AT87T76543ATTTTTTTTTTT'
                r=ref.run(deck,arm)
                seen.add(str(r['events']))
                checks.append((arm,1,deck,r))
                hidden+=1
            assert len(seen)==1
    # Same totals may require different actions when legal choices differ.
    assert ref.action('US',10,[8,8],True,4)=='H'
    assert ref.action('US',10,[8,8],True,3)=='P'
    assert ref.action('US',10,[4,7],False,1)=='D'
    assert ref.action('US',10,[2,2,7],False,1)=='H'
    assert ref.action('US',4,[1,2,5],False,1)=='S'
    assert ref.action('US',4,[1,7],False,1)=='D'
    assert ref.action('US',4,[1,7],True,2) is None
    # Same player total vs 6. A known single ten after dealer ten forces a bust.
    assert ref.net(ref.run('T66TT','B'))==[1]
    assert ref.net(ref.run('T66TA','B'))==[-1]
    # Additional paired reference checks under all nine arms.
    rng=random.Random(41040000)
    for b in (1,2):
        for _ in range(1000):
            cards=list('A23456789TTTT'*24)
            rng.shuffle(cards)
            deck=''.join(cards[:80])
            for arm in ref.ARMS: checks.append((arm,b,deck,ref.run(deck,arm,b)))
    lines=''.join(f'{a} {b} {d}\n' for a,b,d,_ in checks)
    got=subprocess.check_output([str(exe),str(charts),'test'],input=lines,text=True).splitlines()
    assert len(got)==len(checks)
    for obs,expected in zip(got,checks):
        if json.loads(obs)!=expected[-1]: raise AssertionError((obs,expected))
    stats=dict(manual_ledgers=len(cases),suffix_permutations=sum(e['permutations'] for e in exact[:5]),
               hidden_replays=hidden,random_replays=18000,cpp_python_replays=len(got),mismatches=0)
    save(out/'checks.json',stats)
    print(stats,flush=True)

if __name__=='__main__':
    import sys
    check(Path(sys.argv[1]).resolve(),ROOT/'charts.txt',ROOT/'results')
