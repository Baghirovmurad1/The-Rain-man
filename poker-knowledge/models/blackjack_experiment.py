"""Compile the DP, record all root EVs, and pair each policy with b22_engine."""
import argparse
import csv
from io import StringIO
import json
from math import fsum, sqrt
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
SEED = 20261224
CAP = 500000


def compile_dp(binary):
    subprocess.run(['g++', '-O3', '-std=c++17', '-pthread', str(HERE/'blackjack_dp.cpp'),
                    '-o', str(binary)], check=True)


def rows(binary, *argv):
    return list(csv.reader(StringIO(subprocess.check_output(
        [str(binary), *map(str, argv)], timeout=600, text=True))))


def stats(n, sums, truth):
    total, squares = map(float, sums)
    mean = total/n
    se = sqrt(max(0., squares-total*mean)/(n*(n-1)))
    return dict(mean=mean, se=se, ci95=[mean-1.96*se, mean+1.96*se],
                z=(mean-truth)/se if se else None, total=total, squares=squares)


def run(binary, decks, n, seed, root_dir=None):
    roots, mc, sizes = [], [], []
    for label, *data in rows(binary, decks, n, seed):
        if label == 'root':
            roots.append(data)
        elif label == 'mc':
            mc.append(data)
        elif label == 'size':
            sizes.append(list(map(int, data)))
        else:
            raise ValueError(label)
    if len(roots) != (450 if decks else 550) or len(mc) != 3:
        raise ValueError('incomplete run')
    if root_dir:
        with (root_dir/f'blackjack_{decks or "iid"}.csv').open('w', newline='') as out:
            writer = csv.writer(out, lineterminator='\n')
            writer.writerow(['a', 'b', 'up', 'probability', 'table', 'best', 'table_ev', 'best_ev'])
            writer.writerows(roots)
    mass = fsum(float(row[3]) for row in roots)
    tab, opt = (fsum(float(row[3])*float(row[i]) for row in roots)/mass for i in (6,7))
    values = dict(table=tab, best=opt, delta=opt-tab)
    return dict(decks=decks or 'iid', scope='nonpairs' if decks else 'all',
                roots=len(roots), mass=mass, initial_action_changes=sum(r[4]!=r[5] for r in roots),
                cache_sizes_up_player_dealer=sizes, dp=values, gain_per_initial_bet=mass*(opt-tab),
                seed=seed, n=n, engine_replay_mismatches=0,
                paired_mc={k:stats(n, sums, values[k]) for k, sums in zip(values, mc, strict=True)})


def checks(binary):
    mini = []
    for a, up, n, ref, tab, opt in rows(binary, 'mini'):
        mini.append(dict(pair=int(a), up=int(up), permutations=int(n),
                         engine=float(ref), table_dp=float(tab), best_dp=float(opt)))
    joint = []
    for d in (1,2):
        for a, up in [(1, u) for u in range(1,11)]+[(8,10),(8,6)]:
            [(status, base, best, tab, opt, player, dealer)] = rows(binary, 'pair', d, up, a, CAP)
            row = dict(decks=d, pair=a, up=up, status=status, cap_per_cache=CAP,
                       player_entries=int(player), dealer_entries=int(dealer))
            if status == 'solved':
                row.update(table=base, best=best, table_ev=float(tab), best_ev=float(opt))
            elif status != 'capped':
                raise ValueError(status)
            joint.append(row)
    return dict(permutations=mini, finite_pair_probes=joint)


def eights(result, n=3000000, seed=20261230):
    (status, base, best, tab, opt, players, dealer), *mc = result
    if status != 'solved' or len(mc) != 3:
        raise ValueError('missing conditional result')
    values=dict(table=float(tab), best=float(opt), delta=float(opt)-float(tab))
    return dict(decks=1, pair=8, up=10, cap_per_cache=18000000,
                player_entries=int(players), dealer_entries=int(dealer),
                table=base, best=best, dp=values, method='integrated settlement',
                seed=seed, n=n, engine_replay_mismatches=0,
                paired_mc={k:stats(n, line[1:], values[k]) for k,line in zip(values,mc,strict=True)})


def main(out, n, joint=False):
    out.mkdir(exist_ok=True, parents=True)
    result = dict(rules='one box, first round, S17 DAS peek, max 4, sequential, no LS/RSA/HSA, 3:2',
                  unit='net profit per original bet, conditional on scope',
                  confidence='pointwise normal 95%, paired differences by round',
                  finite_policy='keep table on all pairs, optimise all nonpairs',
                  smoke=[], full=[])
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp)/'dp'
        compile_dp(binary)
        if joint:
            saved=eights(rows(binary,'eights',3000000,20261230))
            (out/'blackjack_eights.json').write_text(json.dumps(saved,indent=2,allow_nan=False)+'\n', encoding='utf8')
            return
        for d in (0,1,2):
            result['smoke'].append(run(binary, d, 10000, 717))
        result.update(checks(binary))
        for d in (0,1,2):
            row = run(binary, d, n, SEED+d, out)
            result['full'].append(row)
            print(row['decks'], row['dp'], row['paired_mc']['delta'], flush=True)
    (out/'blackjack.json').write_text(json.dumps(result, indent=2, allow_nan=False)+'\n', encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--rounds', type=int, default=10000000)
    parser.add_argument('--eights', action='store_true', help='run the separate 1D 8,8 vs ten case')
    args = parser.parse_args()
    main(args.directory, args.rounds, args.eights)
