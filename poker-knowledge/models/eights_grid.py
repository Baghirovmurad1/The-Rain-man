"""Additional finite-shoe roots, with prerecording of every capped run or replay.

The first 1D up-6 result motivated a separate, longer replication. It remains
in the output. Pointwise normal intervals here describe Monte Carlo error only.
"""
import argparse
import json
from pathlib import Path
import tempfile
from blackjack_experiment import compile_dp, rows, eights, stats

CAP = 30000000
RUNS = ((1,6,3000000,20261231), (2,10,3000000,20270101),
        (2,6,3000000,20270102), (1,6,15000000,81733))


def parse(result, d, up, n, seed, cap=CAP):
    status, *_, player, dealer=result[0]
    if status=='capped':
        if len(result)!=1 or max(int(player),int(dealer))!=cap:
            raise ValueError('invalid boundary record')
        return dict(status=status, decks=d, pair=8, up=up, cap_per_cache=cap,
                    player_entries=int(player),dealer_entries=int(dealer),n=0)
    sample=eights(result,n,seed)
    sample.update(status='solved',decks=d,up=up,cap_per_cache=cap)
    return sample


def report(data):
    first, repeat=data[0],data[-1]
    if first['dp']!=repeat['dp'] or first['seed']==repeat['seed']:
        raise ValueError('paired replications must agree on DP and use independent streams')
    aggregate={}
    n=first['n']+repeat['n']
    for k in ('table','best','delta'):
        sums=[sum(r['paired_mc'][k][f] for r in (first,repeat)) for f in ('total','squares')]
        aggregate[k]=stats(n,sums,first['dp'][k])
    return dict(scope='8,8, condition on upcard before peek, one box, new shoe',
                cases=data,combined_1d_up6=dict(n=n, paired_mc=aggregate,
                purpose='descriptive only, repeat requested after inspecting first sample'))


def main(out):
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        binary=Path(tmp)/'dp'
        compile_dp(binary)
        records=[]
        for d,up,n,seed in RUNS:
            raw=rows(binary,'eights',d,up,n,seed,CAP)
            r=parse(raw,d,up,n,seed)
            records.append(r)
            print(d,up,r['status'],r.get('dp'),flush=True)
        (out/'eights_grid.json').write_text(json.dumps(report(records),indent=2,allow_nan=False)+'\n',
                                             encoding='utf8')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('directory',type=Path)
    main(ap.parse_args().directory)
