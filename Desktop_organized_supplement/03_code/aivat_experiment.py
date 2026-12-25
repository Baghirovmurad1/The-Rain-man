#!/usr/bin/env python3
"""Stage 04.2 Block 5: AIVAT variance reduction on Leduc-3p (Burch et al.,
'AIVAT: A New Variance Reduction Technique for Agent Evaluation in Imperfect
Information Games', AAAI 2018 / arXiv:1612.06915).

Estimator for player 0's expected payoff under a known profile sigma
(here uniform over legal actions):

    AIVAT(z) = Base_W(z) + sum_H k_H(z)

- Base_W(z): imaginary-observation value.  W(z) is the set of terminal
  histories with the same observed action signature (actions of players in
  Pa, the known-strategy set); Base = sum_{z' in W} pi^Pa(z') v(z') /
  sum_{z' in W} pi^Pa(z'), pi^Pa = reach under Pa players and chance.
- Player correction for an infoset partition H visited on the trajectory
  (acting player in Pa), with observed action a_O and heuristic successor
  values u_h(a):
      k_H = E_{h in H, a ~ sigma}[u_h(a)] - E_{h in H}[u_h(a_O)],
  reach-weighted over h in H (weights pi^Pa(h)).
- Chance correction at a visited chance node:
      k = E_{a ~ p}[u(child_a)] - u(child_observed).

Corrections have conditional expectation zero for ANY fixed heuristic u,
so the estimator is unbiased for any u; variance depends on u's quality.
Experiments:
 1. variance of raw / base-only / base+chance / base+player / full AIVAT
    for u = exact values, u = exact + bounded deterministic perturbation,
    u = 0, and for Pa excluding player 2 (unknown opponent).
 2. heuristic fitted from data: same-sample fit vs cross-fitting (2-fold),
    R replications; bias measured against the exact expected value.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leduc3p_cfr as L

ACT = L.ACT


class Aivat:
    def __init__(self, T, sigma=None, unknown_player=None):
        self.T = T
        self.unknown = unknown_player  # player index excluded from Pa, or None
        self.sigma = sigma or L.uniform_profile(T)
        self._precompute_values()
        self._precompute_informationsets()
        self._precompute_base()

    # -- exact counterfactual values and reaches under sigma --------------- #
    def _precompute_values(self):
        T = self.T
        n = len(T.kind)
        V = [0.0] * n
        reach = [0.0] * n

        def rec(node, r):
            reach[node] = r
            k = T.kind[node]
            if k == 2:
                V[node] = T.payoff[node][0]
                return V[node]
            if k == 0:
                acc = 0.0
                for c, p in zip(T.children[node], T.probs[node]):
                    acc += p * rec(c, r * p)
                V[node] = acc
                return acc
            ii = T.infoset[node]
            acc = 0.0
            for c, a in zip(T.children[node], T.actions[node]):
                pi = self.sigma[ii][ACT[a]]
                acc += pi * rec(c, r * pi)
            V[node] = acc
            return acc

        self.true_value = rec(T.root, 1.0)
        self.V = V
        self.reach = reach

    def _precompute_informationsets(self):
        T = self.T
        # infoset -> list of (node, {action: child})
        self.iset_nodes = {}
        for node in range(len(T.kind)):
            if T.kind[node] == 1:
                ii = T.infoset[node]
                self.iset_nodes.setdefault(ii, []).append(node)

    def _pa_reach(self, node):
        """Reach under Pa players (all except unknown) and chance only."""
        # computed via parent walk is too slow per call; precompute arrays
        if not hasattr(self, "_pa_reach_arr"):
            T = self.T
            arr = [0.0] * len(T.kind)
            arr[T.root] = 1.0
            order = list(range(len(T.kind)))  # parents created before children
            for node in order:
                r = arr[node]
                if r == 0.0:
                    continue
                k = T.kind[node]
                if k == 2:
                    continue
                if k == 0:
                    for c, p in zip(T.children[node], T.probs[node]):
                        arr[c] += r * p
                else:
                    pnode = T.player[node]
                    ii = T.infoset[node]
                    for c, a in zip(T.children[node], T.actions[node]):
                        w = r if pnode == self.unknown else r * self.sigma[ii][ACT[a]]
                        arr[c] += w
            self._pa_reach_arr = arr
        return self._pa_reach_arr[node]

    def _signature(self, path_actions):
        # actions of Pa players only (unknown player's actions are observed, fixed)
        sig = []
        for player, astr in path_actions:
            if player == self.unknown:
                sig.append((player, astr))
            else:
                sig.append(astr)
        return tuple(sig)

    def _precompute_base(self):
        """Terminal signature -> (weighted payoff sum, weight sum) under pi^Pa."""
        T = self.T
        self.base_by_sig = {}

        def rec(node, sig_actions):
            k = T.kind[node]
            if k == 2:
                sig = self._signature(sig_actions)
                w = self._pa_reach(node)
                s, tot = self.base_by_sig.get(sig, (0.0, 0.0))
                self.base_by_sig[sig] = (s + w * T.payoff[node][0], tot + w)
                return
            if k == 0:
                for c in T.children[node]:
                    rec(c, sig_actions)
                return
            p = T.player[node]
            for c, a in zip(T.children[node], T.actions[node]):
                rec(c, sig_actions + [(p, a)])

        rec(T.root, [])
        # pa reaches for all nodes (needed by corrections)
        self._pa_reach_arr = self._pa_reach_arr  # ensure computed
        _ = self._pa_reach(T.root)

    # -- heuristic values --------------------------------------------------- #
    def make_u(self, kind, param=0.0, seed=20261224):
        """Return u[node] array: exact V, V+perturbation, zero, or scaled."""
        V = np.array(self.V)
        if kind == "exact":
            return V
        if kind == "perturbed":
            rng = np.random.default_rng(seed)
            delta = rng.uniform(-param, param, size=len(V))
            return V + delta
        if kind == "zero":
            return np.zeros_like(V)
        if kind == "scaled":
            return param * V
        raise ValueError(kind)

    def correction_tables(self, u):
        """Precompute per-infoset (E, E_obs[action]) and per-chance-node terms."""
        T = self.T
        iset_tables = {}
        for ii, nodes in self.iset_nodes.items():
            p = T.infoset_player[ii]
            if p == self.unknown:
                continue
            num = 0.0; den = 0.0
            obs_num = {}
            obs_den = {}
            for h in nodes:
                rh = self._pa_reach(h)
                for c, a in zip(T.children[h], T.actions[h]):
                    w = rh * self.sigma[ii][ACT[a]]
                    num += w * u[c]; den += w
                    obs_num[a] = obs_num.get(a, 0.0) + w * u[c]
                    obs_den[a] = obs_den.get(a, 0.0) + w
            E = num / den if den else 0.0
            Eobs = {a: (obs_num[a] / obs_den[a] if obs_den.get(a) else 0.0) for a in obs_num}
            iset_tables[ii] = (E, Eobs)
        chance_tables = {}
        for node in range(len(T.kind)):
            if T.kind[node] != 0:
                continue
            exp_u = sum(p * u[c] for c, p in zip(T.children[node], T.probs[node]))
            chance_tables[node] = (exp_u, [u[c] for c in T.children[node]])
        return iset_tables, chance_tables

    # -- sampling ----------------------------------------------------------- #
    def sample_trajectory(self, rng):
        T = self.T
        node = T.root
        path = []          # (node, action_str or chance child index)
        sig_actions = []
        while T.kind[node] != 2:
            k = T.kind[node]
            if k == 0:
                x = rng.random()
                acc = 0.0
                for idx, (c, p) in enumerate(zip(T.children[node], T.probs[node])):
                    acc += p
                    if x <= acc:
                        path.append(("chance", node, idx))
                        node = c
                        break
            else:
                p = T.player[node]
                ii = T.infoset[node]
                x = rng.random()
                acc = 0.0
                for c, a in zip(T.children[node], T.actions[node]):
                    acc += self.sigma[ii][ACT[a]]
                    if x <= acc:
                        path.append(("player", node, a, ii, p))
                        sig_actions.append((p, a))
                        node = c
                        break
        return node, path, sig_actions

    def estimate(self, terminal, path, sig_actions, iset_tables, chance_tables, u):
        T = self.T
        sig = self._signature(sig_actions)
        s, tot = self.base_by_sig[sig]
        base = s / tot
        k_chance = 0.0
        k_player = 0.0
        for item in path:
            if item[0] == "chance":
                _, node, idx = item
                exp_u, u_children = chance_tables[node]
                k_chance += exp_u - u_children[idx]
            else:
                _, node, a, ii, p = item
                if ii in iset_tables:
                    E, Eobs = iset_tables[ii]
                    k_player += E - Eobs[a]
        raw = T.payoff[terminal][0]
        return dict(raw=raw, base=base, base_chance=base + k_chance,
                    base_player=base + k_player, aivat=base + k_chance + k_player)


def run_variance_experiment(n=20000, seed=20261224, unknown_player=None):
    T = L.build_leduc_3p()
    eng = Aivat(T, unknown_player=unknown_player)
    rng = random.Random(seed)
    trajectories = [eng.sample_trajectory(rng) for _ in range(n)]
    configs = [("exact", "exact", 0.0), ("perturbed0.5", "perturbed", 0.5),
               ("perturbed2.0", "perturbed", 2.0), ("zero", "zero", 0.0),
               ("scaled0.5", "scaled", 0.5)]
    out = {}
    for label, kind, param in configs:
        u = eng.make_u(kind, param)
        itab, ctab = eng.correction_tables(u)
        est = [eng.estimate(*tr, itab, ctab, u) for tr in trajectories]
        keys = ["raw", "base", "base_chance", "base_player", "aivat"]
        stats = {}
        for key in keys:
            arr = np.array([e[key] for e in est])
            stats[key] = dict(mean=float(arr.mean()), sd=float(arr.std(ddof=1)),
                              se=float(arr.std(ddof=1) / math.sqrt(n)),
                              bias=float(arr.mean() - eng.true_value),
                              rmse=float(np.sqrt(np.mean((arr - eng.true_value) ** 2))))
        var_raw = stats["raw"]["sd"] ** 2
        stats["aivat"]["variance_ratio_vs_raw"] = var_raw / (stats["aivat"]["sd"] ** 2)
        out[label] = stats
        print(f"[{label}] raw sd={stats['raw']['sd']:.4f} aivat sd={stats['aivat']['sd']:.4f} "
              f"bias={stats['aivat']['bias']:+.5f} (se {stats['aivat']['se']:.5f}) "
              f"var_ratio={stats['aivat']['variance_ratio_vs_raw']:.1f}x", flush=True)
    return dict(true_value=eng.true_value, unknown_player=unknown_player,
                n=n, seed=seed, configs=out)


def _fit_heuristic(eng, trajectories):
    """Empirical infoset-action heuristic: mean return from fitting sample."""
    sums, counts = {}, {}
    for terminal, path, _sig in trajectories:
        ret = eng.T.payoff[terminal][0]
        for item in path:
            if item[0] == "player":
                _, _node, a, ii, _p = item
                key = (ii, a)
                sums[key] = sums.get(key, 0.0) + ret
                counts[key] = counts.get(key, 0) + 1
    u = np.array(eng.V)  # fallback: exact on unobserved successors is cheating;
    # replace with true_value fallback for honesty:
    u = np.full(len(eng.V), eng.true_value)
    # map (infoset, action) -> heuristic applied at the CHILD node heuristic:
    # corrections use u[child]; set u[child] for children of fitted infosets.
    T = eng.T
    for ii, nodes in eng.iset_nodes.items():
        for h in nodes:
            for c, a in zip(T.children[h], T.actions[h]):
                key = (ii, a)
                if counts.get(key):
                    u[c] = sums[key] / counts[key]
    return u


def run_crossfit_experiment(replications=20, n=2000, seed0=777):
    T = L.build_leduc_3p()
    eng = Aivat(T)
    biases_same, biases_cross = [], []
    for r in range(replications):
        rng = random.Random(seed0 + r)
        trajs = [eng.sample_trajectory(rng) for _ in range(n)]
        ests_same = []
        u_same = _fit_heuristic(eng, trajs)
        itab, ctab = eng.correction_tables(u_same)
        for tr in trajs:
            ests_same.append(eng.estimate(*tr, itab, ctab, u_same)["aivat"])
        biases_same.append(float(np.mean(ests_same) - eng.true_value))
        # cross-fit 2-fold
        half = n // 2
        ests_cross = []
        for fit_part, eval_part in [(trajs[:half], trajs[half:]), (trajs[half:], trajs[:half])]:
            u_cf = _fit_heuristic(eng, fit_part)
            itab, ctab = eng.correction_tables(u_cf)
            for tr in eval_part:
                ests_cross.append(eng.estimate(*tr, itab, ctab, u_cf)["aivat"])
        biases_cross.append(float(np.mean(ests_cross) - eng.true_value))
    def summ(b):
        b = np.array(b)
        return dict(mean_bias=float(b.mean()), sd_bias=float(b.std(ddof=1)),
                    max_abs_bias=float(np.max(np.abs(b))))
    out = dict(replications=replications, n=n, same_sample=summ(biases_same),
               cross_fit=summ(biases_cross), true_value=eng.true_value)
    print("crossfit:", out, flush=True)
    return out


if __name__ == "__main__":
    import argparse, json
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--reps", type=int, default=20)
    ap.add_argument("--skip-crossfit", action="store_true")
    a = ap.parse_args()
    res = dict(
        all_known=run_variance_experiment(n=a.n),
        unknown_player2=run_variance_experiment(n=a.n, unknown_player=2),
    )
    if not a.skip_crossfit:
        res["crossfit"] = run_crossfit_experiment(replications=a.reps)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("WROTE", a.out)
