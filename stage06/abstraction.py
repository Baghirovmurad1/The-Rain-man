"""Strategy transfer for HU trees with at most one raise."""
import ast
import numpy as np


def lift_single_raise(small, large, policy):
    """Map an unseen raise to the nearest abstract amount, breaking ties downward."""
    if small.players != 2 or large.players != 2:
        raise ValueError("HU only")
    small_keys = {key: i for i, key in enumerate(small.keys)}
    candidates = {}
    for (_, key), actions in zip(small.keys, small.actions):
        _, history = key.split("|", 1)
        history = ast.literal_eval(history)
        for a in actions:
            if a.startswith("raise:"):
                candidates.setdefault(history, set()).add(int(a.split(":")[1]))
    result = np.zeros(large.nslots)
    for i, (player, key) in enumerate(large.keys):
        hand, raw = key.split("|", 1)
        history = ast.literal_eval(raw)
        mapped = ()
        for a in history:
            if a.startswith("raise:"):
                options = candidates.get(mapped, ())
                if not options:
                    raise ValueError("unmapped raise")
                amount = int(a.split(":")[1])
                closest = min(options, key=lambda v: (abs(v-amount), v))
                a = "raise:" + str(closest)
            mapped += (a,)
        ii = small_keys.get((player, hand + "|" + repr(mapped)))
        if ii is None:
            raise ValueError("unmapped information set")
        aa, bb = small.info_offsets[ii:ii+2]
        x, y = large.info_offsets[i:i+2]
        for j, action in enumerate(small.actions[ii]):
            if action not in large.actions[i]:
                raise ValueError("expanded grid must contain the abstract actions")
            result[x + large.actions[i].index(action)] += policy[aa+j]
    return result
