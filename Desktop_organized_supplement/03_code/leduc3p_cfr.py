#!/usr/bin/env python3
"""Leduc-3p и сравнение CFR+, DCFR, LCFR, MCCFR (шаг 2 исследования).

Игра (фиксированная спецификация, воспроизводимая):
- 3 игрока, колода 6 карт: ранги J<Q<K, по 2 масти (масть влияет только на
  веса раздачи; дерево строится по рангам с точными весами);
- анте 1; два раунда торговли, размер ставки/рейза 2, не более 2 рейзов
  за раунд; действия F (fold, только против ставки), C (call/check), R (raise);
- между раундами открывается одна общая карта; на шоудауне пара с бордом
  бьёт старшую непарную руку, ничьи делят банк;
- информационное множество: (игрок, свой ранг, ранг борда после флопа,
  история торговли). Дерево строится один раз в массивах; игра постоянная
  сумма (сумма выигрышей всегда 0).

Реализованные варианты (все определения — как в коде, а не «по учебнику»):
- CFR (базовая линия): regret-matching по кумулятивным сожалениям;
- CFR+: regret-matching+ (сожаления обнуляются снизу в 0 при обновлении),
  чередующиеся обновления по игрокам, линейное взвешивание среднего t;
- DCFR: скидки Brown–Sandholm (alpha=1.5 на положительных сожалениях,
  beta=0 на отрицательных), взвешивание среднего t^2 (gamma=2);
- LCFR: сожаления и среднее взвешиваются линейно по t;
- MCCFR: external sampling (Lanctot et al.): на игроках кроме фокусного
  и на шансе действие сэмплируется по текущей стратегии; по фокусному
  обходятся все действия; три обхода на итерацию (каждый игрок фокусный).
Метрика: NashConv среднего профиля (сумма выигрышей точных best response
относительно значения профиля; best response — policy iteration по
информационным множествам).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from itertools import permutations
from typing import List, Tuple

ACT = {"f": 0, "c": 1, "r": 2}
BET = 2
MAX_RAISES = 2
ANTE = 1


@dataclass
class GameTree:
    kind: List[int] = field(default_factory=list)          # 0 chance, 1 player, 2 terminal
    player: List[int] = field(default_factory=list)
    infoset: List[int] = field(default_factory=list)
    children: List[List[int]] = field(default_factory=list)
    actions: List[List[str]] = field(default_factory=list)  # параллельно children
    probs: List[List[float]] = field(default_factory=list)  # шанс
    payoff: List[Tuple[float, float, float]] = field(default_factory=list)
    infoset_keys: list = field(default_factory=list)
    infoset_actions: List[Tuple[str, ...]] = field(default_factory=list)
    infoset_player: List[int] = field(default_factory=list)
    root: int = 0

    def stats(self):
        return dict(nodes=len(self.kind),
                    terminals=sum(1 for k in self.kind if k == 2),
                    infosets=len(self.infoset_keys))


def _next_player(active, acted, commits, after):
    mx = max(commits[i] for i in range(3) if active[i])
    for k in range(1, 4):
        i = (after + k) % 3
        if active[i] and (i not in acted or commits[i] < mx):
            return i
    return -1


def build_leduc_3p() -> GameTree:
    T = GameTree()
    iset_idx = {}

    def new_node(kind):
        T.kind.append(kind); T.player.append(-1); T.infoset.append(-1)
        T.children.append([]); T.actions.append([]); T.probs.append([])
        T.payoff.append((0.0, 0.0, 0.0))
        return len(T.kind) - 1

    def terminal(pay):
        nd = new_node(2)
        T.payoff[nd] = pay
        return nd

    def strength(rank, board):
        return (1, rank) if rank == board else (0, rank)

    def showdown(active, total, priv, board):
        pot = sum(total)
        best = max(strength(priv[i], board) for i in range(3) if active[i])
        winners = [i for i in range(3) if active[i] and strength(priv[i], board) == best]
        share = pot / len(winners)
        return terminal(tuple((share if i in winners else 0.0) - total[i] for i in range(3)))

    def win_uncontested(active, total):
        pot = sum(total)
        w = next(i for i in range(3) if active[i])
        return terminal(tuple((pot if i == w else 0.0) - total[i] for i in range(3)))

    def betting(active, rcommit, total, raises, acted, turn, rnd, h1, h2, priv, board, remaining):
        if sum(active) == 1:
            return win_uncontested(active, total)
        mx = max(rcommit[i] for i in range(3) if active[i])
        complete = all((i in acted and rcommit[i] == mx) for i in range(3) if active[i])
        if complete:
            if rnd == 1:
                nd = new_node(0)
                tot = sum(remaining)
                for b in range(3):
                    if remaining[b] == 0:
                        continue
                    rem2 = list(remaining); rem2[b] -= 1
                    first = next(i for i in range(3) if active[i])
                    child = betting(active, (0, 0, 0), total, 0, frozenset(), first,
                                    2, h1, "", priv, b, tuple(rem2))
                    T.children[nd].append(child); T.probs[nd].append(remaining[b] / tot)
                return nd
            return showdown(active, total, priv, board)
        p = turn
        hist_now = h1 if rnd == 1 else h2
        key = (p, priv[p], board if rnd == 2 else -1,
               hist_now if rnd == 1 else f"{h1}/{h2}")
        if key not in iset_idx:
            iset_idx[key] = len(T.infoset_keys)
            T.infoset_keys.append(key)
            T.infoset_player.append(p)
        ii = iset_idx[key]
        to_call = mx - rcommit[p]
        legal = []
        if to_call > 0:
            legal.append("f")
        legal.append("c")
        if raises < MAX_RAISES:
            legal.append("r")
        if ii < len(T.infoset_actions) and T.infoset_actions[ii] is not None:
            assert T.infoset_actions[ii] == tuple(legal), (key, legal, T.infoset_actions[ii])
        else:
            while len(T.infoset_actions) <= ii:
                T.infoset_actions.append(None)
            T.infoset_actions[ii] = tuple(legal)
        nd = new_node(1)
        T.player[nd] = p
        T.infoset[nd] = ii
        for a in legal:
            act = list(active); rc = list(rcommit); tc = list(total)
            h = hist_now + a
            if a == "f":
                act[p] = False
                nacted = acted | {p}
                nraises = raises
            elif a == "c":
                rc[p] += to_call; tc[p] += to_call
                nacted = acted | {p}
                nraises = raises
            else:
                pay = to_call + BET
                rc[p] += pay; tc[p] += pay
                nacted = frozenset({p})
                nraises = raises + 1
            nxt = _next_player(act, nacted, rc, p)
            child = betting(tuple(act), tuple(rc), tuple(tc), nraises, nacted,
                            nxt if nxt >= 0 else p, rnd,
                            h if rnd == 1 else h1, h if rnd == 2 else h2,
                            priv, board, remaining)
            T.children[nd].append(child); T.actions[nd].append(a)
        return nd

    # корень: раздача приватных рангов; веса — точный перебор 120 сиюит-раздач
    lit = {}
    for cards in permutations(range(6), 3):
        ranks = tuple(c // 2 for c in cards)
        lit[ranks] = lit.get(ranks, 0) + 1
    assert sum(lit.values()) == 120
    root = new_node(0)
    T.root = root
    for deal, w in sorted(lit.items()):
        remaining = tuple(2 - deal.count(r) for r in range(3))
        child = betting((True, True, True), (0, 0, 0), (ANTE,) * 3, 0,
                        frozenset(), 0, 1, "", "", deal, -1, remaining)
        T.children[root].append(child); T.probs[root].append(w / 120.0)
        T.actions[root].append("")
    return T


# --------------------------------------------------------------------------- #
# Стратегии и оценка
# --------------------------------------------------------------------------- #
def _regret_strategy(R, legal):
    pos = [max(R[ACT[a]], 0.0) for a in legal]
    s = sum(pos)
    out = [0.0, 0.0, 0.0]
    if s <= 0:
        for a in legal:
            out[ACT[a]] = 1.0 / len(legal)
    else:
        for a, v in zip(legal, pos):
            out[ACT[a]] = v / s
    return out


def uniform_profile(T: GameTree):
    prof = []
    for legal in T.infoset_actions:
        v = [0.0, 0.0, 0.0]
        for a in legal:
            v[ACT[a]] = 1.0 / len(legal)
        prof.append(v)
    return prof


def evaluate_profile(T: GameTree, prof) -> Tuple[float, float, float]:
    def ev(node):
        k = T.kind[node]
        if k == 2:
            return T.payoff[node]
        if k == 0:
            acc = [0.0, 0.0, 0.0]
            for c, p in zip(T.children[node], T.probs[node]):
                u = ev(c)
                for i in range(3):
                    acc[i] += p * u[i]
            return tuple(acc)
        ii = T.infoset[node]
        acc = [0.0, 0.0, 0.0]
        for c, a in zip(T.children[node], T.actions[node]):
            pi = prof[ii][ACT[a]]
            if pi:
                u = ev(c)
                for i in range(3):
                    acc[i] += pi * u[i]
        return tuple(acc)
    return ev(T.root)


def _br_value(T: GameTree, prof, p: int) -> float:
    """Точное BR-значение игрока p: policy iteration по его инфосетам."""
    policy = {}
    legal_of = {}
    for ii, pl in enumerate(T.infoset_player):
        if pl == p:
            legal_of[ii] = T.infoset_actions[ii]
            policy[ii] = T.infoset_actions[ii][0]

    def traverse(node, reach, record):
        k = T.kind[node]
        if k == 2:
            return T.payoff[node]
        if k == 0:
            acc = [0.0, 0.0, 0.0]
            for c, pr in zip(T.children[node], T.probs[node]):
                u = traverse(c, reach * pr, record)
                for i in range(3):
                    acc[i] += pr * u[i]
            return tuple(acc)
        q = T.player[node]
        ii = T.infoset[node]
        if q == p:
            chosen = None
            for c, a in zip(T.children[node], T.actions[node]):
                u = traverse(c, reach, record)
                if record is not None:
                    record[ii][ACT[a]] += reach * u[p]
                if a == policy[ii]:
                    chosen = u
            return chosen
        acc = [0.0, 0.0, 0.0]
        for c, a in zip(T.children[node], T.actions[node]):
            pi = prof[ii][ACT[a]]
            if pi:
                u = traverse(c, reach * pi, record)
                for i in range(3):
                    acc[i] += pi * u[i]
        return tuple(acc)

    for _ in range(200):
        record = {ii: [0.0, 0.0, 0.0] for ii in legal_of}
        traverse(T.root, 1.0, record)
        changed = False
        for ii in legal_of:
            best_a = max(legal_of[ii], key=lambda a: record[ii][ACT[a]])
            if best_a != policy[ii]:
                policy[ii] = best_a
                changed = True
        if not changed:
            break
    return traverse(T.root, 1.0, None)[p]


def nashconv(T: GameTree, prof) -> float:
    val = evaluate_profile(T, prof)
    return sum(_br_value(T, prof, p) - val[p] for p in range(3))


# --------------------------------------------------------------------------- #
# Полный CFR (варианты) и MCCFR external sampling
# --------------------------------------------------------------------------- #
def _avg_profile(T: GameTree, S):
    prof = []
    for ii, legal in enumerate(T.infoset_actions):
        s = sum(S[ii][ACT[a]] for a in legal)
        v = [0.0, 0.0, 0.0]
        if s <= 0:
            for a in legal:
                v[ACT[a]] = 1.0 / len(legal)
        else:
            for a in legal:
                v[ACT[a]] = S[ii][ACT[a]] / s
        prof.append(v)
    return prof


def run_full_cfr(T: GameTree, variant: str, iterations: int, checkpoints=()):
    I = len(T.infoset_keys)
    R = [[0.0, 0.0, 0.0] for _ in range(I)]
    S = [[0.0, 0.0, 0.0] for _ in range(I)]
    hist = {}

    def traverse(node, cf, own, t, update_player):
        k = T.kind[node]
        if k == 2:
            return T.payoff[node]
        if k == 0:
            acc = [0.0, 0.0, 0.0]
            for c, pr in zip(T.children[node], T.probs[node]):
                u = traverse(c, (cf[0] * pr, cf[1] * pr, cf[2] * pr), own, t, update_player)
                for i in range(3):
                    acc[i] += pr * u[i]
            return tuple(acc)
        p = T.player[node]
        ii = T.infoset[node]
        legal = T.infoset_actions[ii]
        pi3 = _regret_strategy(R[ii], legal)
        us = []
        v = [0.0, 0.0, 0.0]
        for c, a in zip(T.children[node], T.actions[node]):
            ai = ACT[a]
            pi = pi3[ai]
            cf_c = list(cf); own_c = list(own)
            for i in range(3):
                if i != p:
                    cf_c[i] *= pi
                else:
                    own_c[i] *= pi
            u = traverse(c, tuple(cf_c), tuple(own_c), t, update_player)
            us.append(u)
            if pi:
                for i in range(3):
                    v[i] += pi * u[i]
        if update_player is None or update_player == p:
            if variant == "dcfr":
                w_reg, w_avg = 1.0, float(t) ** 2
            elif variant == "lcfr":
                w_reg, w_avg = float(t), float(t)
            elif variant == "cfrplus":
                w_reg, w_avg = 1.0, float(t)
            else:
                w_reg, w_avg = 1.0, 1.0
            for a, u in zip(T.actions[node], us):
                ai = ACT[a]
                delta = w_reg * cf[p] * (u[p] - v[p])
                if variant == "cfrplus":
                    R[ii][ai] = max(R[ii][ai] + delta, 0.0)
                else:
                    R[ii][ai] += delta
                S[ii][ai] += w_avg * own[p] * pi3[ai]
        return tuple(v)

    for t in range(1, iterations + 1):
        if variant == "dcfr" and t > 1:
            fp = float(t) ** 1.5 / (float(t) ** 1.5 + 1.0)
            fn = 0.5  # beta=0
            for ii in range(I):
                Ri = R[ii]
                for ai in range(3):
                    Ri[ai] *= fp if Ri[ai] > 0 else fn
        if variant == "cfrplus":
            for p in range(3):
                traverse(T.root, (1.0, 1.0, 1.0), (1.0, 1.0, 1.0), t, p)
        else:
            traverse(T.root, (1.0, 1.0, 1.0), (1.0, 1.0, 1.0), t, None)
        if t in checkpoints:
            hist[t] = nashconv(T, _avg_profile(T, S))
    return _avg_profile(T, S), hist


def run_mccfr_external(T: GameTree, iterations: int, seed: int = 20261224, checkpoints=()):
    rng = random.Random(seed)
    I = len(T.infoset_keys)
    R = [[0.0, 0.0, 0.0] for _ in range(I)]
    S = [[0.0, 0.0, 0.0] for _ in range(I)]
    hist = {}

    def sample(prs):
        x = rng.random()
        acc = 0.0
        for i, p in enumerate(prs):
            acc += p
            if x <= acc:
                return i
        return len(prs) - 1

    def traverse(node, focus, cf, own):
        k = T.kind[node]
        if k == 2:
            return T.payoff[node]
        if k == 0:
            ci = sample(T.probs[node])
            return traverse(T.children[node][ci], focus, cf * T.probs[node][ci], own)
        p = T.player[node]
        ii = T.infoset[node]
        legal = T.infoset_actions[ii]
        pi3 = _regret_strategy(R[ii], legal)
        if p != focus:
            ai = sample([pi3[ACT[a]] for a in T.actions[node]])
            a = T.actions[node][ai]
            return traverse(T.children[node][ai], focus, cf * pi3[ACT[a]], own)
        us = []
        v = [0.0, 0.0, 0.0]
        for c, a in zip(T.children[node], T.actions[node]):
            ai = ACT[a]
            u = traverse(c, focus, cf, own * pi3[ai])
            us.append(u)
            for i in range(3):
                v[i] += pi3[ai] * u[i]
        for a, u in zip(T.actions[node], us):
            ai = ACT[a]
            R[ii][ai] += cf * (u[p] - v[p])
            S[ii][ai] += own * pi3[ai]
        return tuple(v)

    for t in range(1, iterations + 1):
        for focus in range(3):
            traverse(T.root, focus, 1.0, 1.0)
        if t in checkpoints:
            hist[t] = nashconv(T, _avg_profile(T, S))
    return _avg_profile(T, S), hist


if __name__ == "__main__":
    import time
    T = build_leduc_3p()
    print("tree:", T.stats(), flush=True)
    terms = [T.payoff[i] for i, k in enumerate(T.kind) if k == 2]
    assert all(abs(sum(x)) < 1e-9 for x in terms)
    prof0 = uniform_profile(T)
    print("value(uniform):", evaluate_profile(T, prof0), flush=True)
    t0 = time.perf_counter()
    nc0 = nashconv(T, prof0)
    print(f"nashconv(uniform) = {nc0:.6f}  ({time.perf_counter()-t0:.1f}s)", flush=True)
