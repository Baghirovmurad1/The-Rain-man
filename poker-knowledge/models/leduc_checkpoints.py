"""Generate recoverable average strategy snapshots. No BR trees in the solver."""
import argparse
import json
import time
from pathlib import Path

import pyspiel


def atomic(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, allow_nan=False, separators=(',', ':'), sort_keys=True)+'\n', encoding='utf-8')
    tmp.replace(path)


def representatives(game):
    by_info = {}

    def walk(state):
        if state.is_terminal():
            return
        if not state.is_chance_node():
            by_info.setdefault(state.information_state_string(), state)
        for action in state.legal_actions():
            walk(state.child(action))

    walk(game.new_initial_state())
    return by_info


def solve(game_name, solver, checkpoints, directory, seed):
    if not checkpoints or min(checkpoints) < 1:
        raise ValueError('positive checkpoints required')
    directory.mkdir(parents=True, exist_ok=True)
    game = pyspiel.load_game(game_name, {'players': 3})
    if solver == 'cfrplus':
        alg = pyspiel.CFRPlusSolver(game)
        step = alg.evaluate_and_update_policy
        seed = None
    else:
        reps = representatives(game)
        alg = pyspiel.ExternalSamplingMCCFRSolver(game, seed=seed)
        step = alg.run_iteration
    prev = 0
    elapsed = 0.
    for n in sorted(set(checkpoints)):
        tic = time.monotonic()
        for _ in range(n-prev):
            step()
        elapsed += time.monotonic() - tic
        if solver == 'cfrplus':
            strategy = alg.tabular_average_policy().policy_table()
        else:
            policy = alg.average_policy()
            strategy = {k: list(policy.action_probabilities(s).items()) for k, s in reps.items()}
        out = directory / f'{game_name}_{solver}_{n}.json'
        atomic(out, dict(game=game_name, players=3, solver=solver, iterations=n, seed=seed,
                         num_information_states=len(strategy), strategy=strategy))
        print(out, len(strategy), round(elapsed, 3), 'solver seconds', flush=True)
        prev = n


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('solver', choices=['cfrplus', 'mccfr_ext'])
    ap.add_argument('directory', type=Path)
    ap.add_argument('checkpoints', type=int, nargs='+')
    ap.add_argument('--game', choices=['kuhn_poker', 'leduc_poker'], default='leduc_poker')
    ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args()
    solve(a.game, a.solver, a.checkpoints, a.directory, a.seed)
