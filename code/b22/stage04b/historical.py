"""Re-run both exact seed-24 two-box rows with the original B22 binary."""
from pathlib import Path
import json, subprocess,sys
def run(exe,out,threads):
    root=Path(__file__).resolve().parent
    k=dict(decks=6,h17=0,das=1,ls=0,rsa=0,hsa=0,max_hands=4,boxes=2,cut_cards=78,csm=0,bj_pays=1.5,overrides="",seed=24)
    data=[r for r in map(json.loads,(root/'pinned/results/b22_raw/rows4.jsonl').read_text().splitlines())
          if all(r[a]==b for a,b in k.items())]
    assert len(data)==2 and {r['enhc'] for r in data}=={0,1}
    for r in data:
        args=['decks=6','h17=0','das=1','ls=0','rsa=0','hsa=0','maxh=4','boxes=2',
              'cut=78','csm=0','bj=1.5','split=seq','dealerall=0',f'threads={threads}']
        args+=[f'{a}={r[a]}' for a in ['seed','shoes','batches','enhc']]
        obs=json.loads(subprocess.check_output([str(exe)]+args))
        diff=[k for k in r.keys()|obs.keys() if r.get(k)!=obs.get(k)]
        (out/f"historical_{r['enhc']}.json").write_text(json.dumps(dict(args=args,diff=diff,result=obs),indent=2)+'\n')
        print('Historical',r['enhc'],obs['rounds'],obs['ev_per_box'],'different keys',diff,flush=True)
        assert not diff
if __name__=='__main__': run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]),int(sys.argv[3]))
