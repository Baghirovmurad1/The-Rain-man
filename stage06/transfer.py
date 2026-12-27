"""Policy transfer between restricted strategic HU trees."""
import ast
import numpy as np

from .metrics import check_policy


def _unpack(key):
    hand, history = key.split("|", 1)
    return hand, ast.literal_eval(history)


def _map_action(action, legal):
    if action in legal:
        return action
    if action.startswith("raise:"):
        raises = [int(a.split(":", 1)[1]) for a in legal if a.startswith("raise:")]
        if raises:
            amount = int(action.split(":", 1)[1])
            return "raise:" + str(min(raises, key=lambda x: (abs(x-amount), x)))
    return None


def lift_strategic(source, target, policy):
    """Map public raises to nearest legal source sizes, with uniform fallback.

    Source and target should share rules, ranges and runouts. A source action
    is mapped to the nearest legal target raise if its exact size is absent.
    An unmappable information set receives uniform play and is counted.
    """
    if source.players != 2 or target.players != 2:
        raise ValueError("HU required")
    check_policy(source, policy)
    source_keys = {key: i for i, key in enumerate(source.keys)}
    actions_by_history = {}
    for (_, key), actions in zip(source.keys, source.actions):
        _, history = _unpack(key)
        prior = actions_by_history.setdefault(history, actions)
        if prior != actions:
            raise ValueError("legal actions must depend on public history")
    result = target.uniform()
    fallback = mapped_raises = 0
    for i, (player, key) in enumerate(target.keys):
        hand, history = _unpack(key)
        mapped = ()
        valid = True
        for action in history:
            if action.startswith("board:"):
                mapped += (action,)
                continue
            legal = actions_by_history.get(mapped, ())
            translated = _map_action(action, legal)
            if translated is None:
                valid = False
                break
            mapped_raises += translated != action
            mapped += (translated,)
        j = source_keys.get((player, hand + "|" + repr(mapped))) if valid else None
        if j is None:
            fallback += 1
            continue
        a, b = source.info_offsets[j:j+2]
        x, y = target.info_offsets[i:i+2]
        translated = [_map_action(action, target.actions[i]) for action in source.actions[j]]
        if any(a is None and w > 0 for a, w in zip(translated, policy[a:b])):
            fallback += 1
            continue
        result[x:y] = 0
        for action, weight in zip(translated, policy[a:b]):
            if action is not None:
                result[x + target.actions[i].index(action)] += weight
    check_policy(target, result)
    return result, {"fallback_infosets": fallback, "total_infosets": len(target.keys),
                    "mapped_raises_across_infoset_histories": int(mapped_raises)}


def lift_preflop(source, target, source_policy, target_policy):
    """Replace target preflop decisions, preserving its postflop policy."""
    if source.players != 2 or target.players != 2:
        raise ValueError("HU required")
    check_policy(source, source_policy)
    check_policy(target, target_policy)
    lookup = {key: i for i, key in enumerate(source.keys)}
    result = target_policy.copy()
    for i, (player, key) in enumerate(target.keys):
        _, history = _unpack(key)
        if any(a.startswith("board:") for a in history):
            continue
        j = lookup.get((player, key))
        if j is None or source.actions[j] != target.actions[i]:
            raise ValueError("preflop information sets and actions must match")
        a, b = source.info_offsets[j:j+2]
        x, y = target.info_offsets[i:i+2]
        result[x:y] = source_policy[a:b]
    check_policy(target, result)
    return result
