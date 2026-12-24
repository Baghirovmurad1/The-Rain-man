"""Best responses for three-player Leduc/Kuhn from saved average strategies.

Only game states come from pyspiel. Chance-weighted terminal payoffs and the last
private action sequence of each player suffice for a linear maximisation over
each player's realisation plan. Perfect recall is checked when indexing.
"""
import argparse
from array import array
import hashlib
import json
import lzma
from pathlib import Path
import subprocess
import sys

import numpy as np
import pyspiel

TOL = 1e-9
TARGET = 1e-6


def unpack(path):
    data = Path(path).read_bytes()
    return json.loads(lzma.decompress(data) if str(path).endswith('.xz') else data)


def canonical(s):
    return json.dumps(s, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()


def check(ok, message):
    if not ok:
        raise ValueError(message)


class Sequences:
    def __init__(self, name):
        check(name in ('leduc_poker', 'kuhn_poker'), 'unsupported game')
        seq, pay = array('i'), array('d')
        self.name = name
        self.info = {}
        self.nseq = [1]*3
        last = [0]*3

        def visit(st, chance):
            if st.is_terminal():
                seq.extend(last)
                pay.extend(chance * x for x in st.returns())
            elif st.is_chance_node():
                for a, p in st.chance_outcomes():
                    visit(st.child(a), chance*p)
            else:
                i = st.current_player()
                k = st.information_state_string()
                prev = last[i]
                acts = tuple(st.legal_actions())
                if k not in self.info:
                    self.info[k] = (i, prev, acts, self.nseq[i])
                    self.nseq[i] += len(acts)
                player, predecessor, legal, offset = self.info[k]
                check((i, prev, acts) == (player, predecessor, legal), 'imperfect recall or mixed keys')
                for j, a in enumerate(acts):
                    last[i] = offset+j
                    visit(st.child(a), chance)
                last[i] = prev

        visit(pyspiel.load_game(name, {'players': 3}).new_initial_state(), 1.)
        self.seq = np.frombuffer(seq, dtype=np.int32).reshape(-1, 3).T.copy()
        self.pay = np.frombuffer(pay, dtype=np.float64).reshape(-1, 3).T.copy()

    def evaluate(self, saved):
        check(saved['players'] == 3 and saved['game'] == self.name, 'game mismatch')
        table = saved['strategy']
        check(saved['num_information_states'] == len(self.info) and table.keys() == self.info.keys(),
              'wrong information states')
        x = [np.ones(n) for n in self.nseq]
        for k, (i, parent, actions, start) in self.info.items():
            row = dict(table[k])
            check(len(table[k]) == len(actions) and set(actions) == row.keys(), 'illegal or duplicate action')
            check(all(0 <= v <= 1 for v in row.values()) and abs(sum(row.values())-1) < 1e-12,
                  'invalid distribution')
            for j, a in enumerate(actions):
                x[i][start+j] = x[i][parent]*row[a]
        reach = [x[i][self.seq[i]] for i in range(3)]
        ev, br, actions = [], [], {}
        for i in range(3):
            weighted = self.pay[i]*reach[(i+1)%3]*reach[(i+2)%3]
            values = np.bincount(self.seq[i], weights=weighted, minlength=self.nseq[i])
            ev.append(float(values @ x[i]))
            # Descendants were inserted after parents. A single action is
            # selected across all histories sharing the same information set.
            for k in reversed(self.info):
                p, parent, legal, start = self.info[k]
                if p != i:
                    continue
                j = int(values[start:start+len(legal)].argmax())
                values[parent] += values[start+j]
                actions[k] = legal[j]
            br.append(float(values[0]))
        gains = [b-v for b, v in zip(br, ev, strict=True)]
        nc = sum(gains)
        check(min(gains) >= -TOL and abs(sum(ev)) < TOL, 'best response or zero-sum invariant')
        return dict(expected_returns=ev, best_response_values=br, gains=gains, nash_conv=nc,
                    status='converged' if nc <= TARGET else 'budget_limited',
                    best_response_actions=actions)


def reference(path, player):
    """OpenSpiel independent BR. The process exits before the next tree is built."""
    s = unpack(path)
    g = pyspiel.load_game(s['game'], {'players': 3})
    policy = pyspiel.TabularPolicy({k: [tuple(pair) for pair in v] for k, v in s['strategy'].items()})
    if player == -1:
        return pyspiel.expected_returns(g.new_initial_state(), policy, -1, True)
    responder = pyspiel.TabularBestResponse(g, player, policy)
    return responder.value('')


def verify(path, external=False, evidence=None):
    check(external or not evidence, "evidence requires --external")
    record = unpack(path)
    result = Sequences(record['game']).evaluate(record)
    check(result['best_response_actions'] == record['best_response_actions'], 'actions differ')
    check(result['status'] == record['status'], 'status differs')
    for field in ('expected_returns', 'best_response_values', 'gains', 'nash_conv'):
        np.testing.assert_allclose(result[field], record[field], atol=TOL, rtol=0)
    if external:
        values = []
        for p in (-1, 0, 1, 2):
            raw = subprocess.check_output([sys.executable, __file__, 'reference', str(path), str(p)],
                                          timeout=600, text=True)
            values.append(json.loads(raw))
            print('OpenSpiel', p, values[-1], flush=True)
        np.testing.assert_allclose(values[0], result['expected_returns'], atol=TOL, rtol=0)
        np.testing.assert_allclose(values[1:], result['best_response_values'], atol=TOL, rtol=0)
        if evidence:
            ref = dict(game=record['game'], players=3, iterations=record['iterations'],
                       solver=record['solver'], sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                       open_spiel=pyspiel.__version__, expected_returns=values[0],
                       best_response_values=values[1:], gains=[x-y for x,y in zip(values[1:], values[0])],
                       nash_conv=sum(values[1:])-sum(values[0]), abs_tolerance=TOL)
            Path(evidence).write_text(json.dumps(ref, indent=2)+'\n', encoding='utf8')
    print('verified', result['nash_conv'], result['status'])


def summarize(folder, output, name):
    engine = Sequences(name)
    rows, best = [], None
    for file in sorted(folder.glob(name + '_*.json')):
        profile = unpack(file)
        profile["strategy"] = {k: sorted(v) for k, v in profile["strategy"].items()}
        outcome = engine.evaluate(profile)
        meta = {k: v for k, v in profile.items() if k != 'strategy'}
        row = {**meta, **{k: v for k, v in outcome.items() if k != 'best_response_actions'}}
        row['strategy_sha256'] = hashlib.sha256(canonical(profile['strategy'])).hexdigest()
        rows.append(row)
        print(file.name, outcome['nash_conv'], flush=True)
        if name=='leduc_poker' and profile['solver']=='cfrplus' and profile['iterations']==100:
            output.mkdir(parents=True, exist_ok=True)
            (output/'leduc_cfrplus_100.json.xz').write_bytes(lzma.compress(canonical({**profile, **outcome}), preset=5))
        if best is None or best['nash_conv'] > outcome['nash_conv']:
            best = {**profile, **outcome}
    check(best is not None, 'empty checkpoint directory')
    rows.sort(key=lambda r: (r['solver'], r['iterations']))
    output.mkdir(parents=True, exist_ok=True)
    dst = output / (name + '_best.json.xz')
    tmp = dst.with_suffix('.tmp')
    tmp.write_bytes(lzma.compress(canonical(best), preset=5))
    tmp.replace(dst)
    summary = dict(game=name, players=3, open_spiel=pyspiel.__version__, terminals=engine.seq.shape[1],
                   information_states=len(engine.info), target=TARGET, metric='NashConv', checkpoints=rows,
                   best_file=dst.name, sha256=hashlib.sha256(dst.read_bytes()).hexdigest())
    (output / (name + '_curve.json')).write_text(json.dumps(summary, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    sm = sub.add_parser('summarize')
    sm.add_argument('folder', type=Path)
    sm.add_argument('output', type=Path)
    sm.add_argument('--game', default='leduc_poker')
    vf = sub.add_parser('verify')
    vf.add_argument('file', type=Path)
    vf.add_argument('--external', action='store_true')
    vf.add_argument('--evidence', type=Path)
    ref = sub.add_parser('reference')
    ref.add_argument('file', type=Path)
    ref.add_argument('player', type=int, choices=(-1, 0, 1, 2))
    args = parser.parse_args()
    if args.cmd == 'summarize':
        summarize(args.folder, args.output, args.game)
    elif args.cmd == 'verify':
        verify(args.file, args.external, args.evidence)
    else:
        print(json.dumps(reference(args.file, args.player)))
