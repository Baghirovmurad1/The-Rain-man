#!/usr/bin/env python3
"""Stage 05, шаг 05.4: коррелированное сэмплирование случайных событий в External Sampling MCCFR.

План этапа предлагает начать с CCS-MCCFR (персистентная последовательность Вейля для
каждого узла шанса) как drop-in замены генератора случайных событий, с ориентиром
проверки: снижение exploitability на 24.59% (Leduc) и 27.64% (Kuhn) по препринту
arXiv:2607.27035. Статус этого ориентира в проекте — «извлечено из обзора»: arxiv.org
недоступен из рабочей среды, поэтому число берётся как заявка источника, а не как факт.

Реализация: собственный External Sampling MCCFR поверх OpenSpiel (дерево, информационные
множества, точная exploitability). Заменяется ТОЛЬКО способ выбора случайного исхода:

  обычный:  исход выбирается из RNG при каждом посещении узла шанса;
  CCS:      для каждого узла шанса c ведётся счётчик посещений k_c и случайная фаза phi_c,
            берётся u = frac(k_c * alpha + phi_c) и исход выбирается обратной функцией
            распределения. Выбор маргинально корректен при фиксированном индексе, но
            набор исходов вдоль траектории становится низкодискрепансным.

План сам предупреждает: в адаптивном MCCFR это может вносить смещение. Поэтому здесь
измеряется фактическая exploitability, а не предполагается улучшение.

Запуск:  python3 stage05/exp05_4_ccs_mccfr.py
"""
import json
import os
import sys
import time

import numpy as np
import pyspiel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "stage05", "data")

ALPHA = (np.sqrt(5.0) - 1.0) / 2.0      # сопряжённое золотое сечение, классическая
                                        # одномерная последовательность Вейля (Кронекера)
GAMES = {"kuhn": "kuhn_poker", "leduc": "leduc_poker"}
CHECKPOINTS = {"kuhn": (1000, 3000, 10000, 30000, 100000),
               "leduc": (2000, 10000, 30000, 100000)}
REPS = {"kuhn": 20, "leduc": 12}
REPS_NOTE = ("Объём выбран по измеренной скорости: Leduc даёт около 2000 итераций в секунду, "
             "поэтому 12 парных повторов до 100000 итераций — около 20 минут. Kuhn выполнен в полном "
             "объёме: 20 повторов до 100000 итераций.")
MASTER_SEED = 20261225


class ExternalSamplingMCCFR:
    """External Sampling MCCFR (Lanctot et al.) с заменяемым источником случайных событий."""

    def __init__(self, game, ccs=False, seed=0, alpha=ALPHA):
        self.game = game
        self.ccs = ccs
        self.rng = np.random.default_rng(seed)
        self.alpha = alpha
        self.regret = {}          # infoset -> массив сумм сожалений
        self.strategy_sum = {}    # infoset -> накопленная стратегия
        self.visits = {}          # узел шанса -> число посещений k_c (только CCS)
        self.phase = {}           # узел шанса -> случайная фаза phi_c (только CCS)
        self.rng_draws = 0
        self.ccs_draws = 0

    # ---- случайный исход в узле шанса
    def chance_index(self, state, n_outcomes, probs):
        if not self.ccs:
            self.rng_draws += 1
            return int(self.rng.choice(n_outcomes, p=probs))
        key = tuple(state.history())
        k = self.visits.get(key, 0)
        if key not in self.phase:
            self.phase[key] = float(self.rng.random())
        u = (k * self.alpha + self.phase[key]) % 1.0
        self.visits[key] = k + 1
        self.ccs_draws += 1
        cum = 0.0
        for i, p in enumerate(probs):
            cum += p
            if u < cum:
                return i
        return n_outcomes - 1

    # ---- regret matching
    @staticmethod
    def strategy(regret):
        pos = np.maximum(regret, 0.0)
        s = pos.sum()
        if s > 0:
            return pos / s
        return np.full(len(regret), 1.0 / len(regret))

    def infoset(self, state):
        p = state.current_player()
        k = state.information_state_string(p)
        n = len(state.legal_actions())
        if k not in self.regret:
            self.regret[k] = np.zeros(n)
            self.strategy_sum[k] = np.zeros(n)
        return k

    def traverse(self, state, player):
        if state.is_terminal():
            return state.returns()[player]
        if state.is_chance_node():
            outs = state.chance_outcomes()
            probs = np.array([p for _, p in outs])
            i = self.chance_index(state, len(outs), probs)
            return self.traverse(state.child(outs[i][0]), player)
        k = self.infoset(state)
        pol = self.strategy(self.regret[k])
        if state.current_player() == player:
            util = np.zeros(len(pol))
            for a, act in enumerate(state.legal_actions()):
                util[a] = self.traverse(state.child(act), player)
            node = float(pol @ util)
            self.regret[k] += util - node
            return node
        # узел соперника: накапливаем среднюю стратегию и сэмплируем одно действие
        self.strategy_sum[k] += pol
        a = int(self.rng.choice(len(pol), p=pol))
        return self.traverse(state.child(state.legal_actions()[a]), player)

    def iteration(self):
        for pl in (0, 1):
            self.traverse(self.game.new_initial_state(), pl)

    def average_policy(self):
        tab = {}
        for k, s in self.strategy_sum.items():
            tot = s.sum()
            tab[k] = (s / tot) if tot > 0 else np.full(len(s), 1.0 / len(s))
        return tab


def infoset_actions(game):
    """Обход дерева: информационное множество -> список легальных действий."""
    out = {}

    def walk(st):
        if st.is_terminal():
            return
        if st.is_chance_node():
            for a, _ in st.chance_outcomes():
                walk(st.child(a))
            return
        p = st.current_player()
        k = st.information_state_string(p)
        if k not in out:
            out[k] = list(st.legal_actions())
        for a in st.legal_actions():
            walk(st.child(a))

    walk(game.new_initial_state())
    return out


class TabularPolicy:
    """Отображение, которое требует pyspiel.exploitability в OpenSpiel 2.0.2:
    информационное множество -> последовательность пар (действие, вероятность)."""

    def __init__(self, game, tab):
        acts = infoset_actions(game)
        self.mapping = {}
        for k, la in acts.items():
            v = tab.get(k)
            if v is None or len(v) != len(la):
                v = np.full(len(la), 1.0 / len(la))
            self.mapping[k] = [(int(a), float(v[i])) for i, a in enumerate(la)]


def run_one(game_name, ccs, iters, seed):
    game = pyspiel.load_game(game_name)
    s = ExternalSamplingMCCFR(game, ccs=ccs, seed=seed)
    done = 0
    out = {}
    for target in iters:
        while done < target:
            s.iteration()
            done += 1
        pol = TabularPolicy(game, s.average_policy())
        out[target] = float(pyspiel.exploitability(game, pol.mapping))
    return out, dict(rng_draws=s.rng_draws, ccs_draws=s.ccs_draws,
                     chance_nodes=len(s.visits) if ccs else None, infosets=len(s.regret))


def paired_bootstrap_ci(diffs, n_boot=10000, seed=12345):
    diffs = np.asarray(diffs, float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diffs), size=(n_boot, len(diffs)))
    means = diffs[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def _flush(res):
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "exp05_4_ccs_mccfr.json"), "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)


def main():
    os.makedirs(DATA, exist_ok=True)
    t0 = time.time()
    res = dict(step="05.4 CCS-MCCFR против обычного External Sampling MCCFR",
               master_seed=MASTER_SEED, reps=REPS, reps_note=REPS_NOTE, alpha_weil=ALPHA,
               alpha_note="сопряжённое золотое сечение; одномерная последовательность Вейля (Кронекера)",
               claimed_reference=dict(
                   source="arXiv:2607.27035v1, CCS-MCCFR",
                   status="извлечено из обзора — arxiv.org из рабочей среды недоступен, первичная публикация не проверена",
                   kuhn_exploitability_reduction_percent=27.64,
                   leduc_exploitability_reduction_percent=24.59),
               games={})

    for short, gname in GAMES.items():
        iters = CHECKPOINTS[short]
        rows = []
        for r in range(REPS[short]):
            seed = MASTER_SEED + 1000 * r + (0 if short == "kuhn" else 500000)
            std, si = run_one(gname, False, iters, seed)
            ccs, ci = run_one(gname, True, iters, seed)   # ТОТ ЖЕ seed: парное сравнение
            for it in iters:
                rows.append(dict(rep=r, seed=seed, iterations=it,
                                 standard_exploitability=std[it], ccs_exploitability=ccs[it],
                                 difference=std[it] - ccs[it],
                                 reduction_percent=100.0 * (1.0 - ccs[it] / std[it]) if std[it] > 0 else None,
                                 ratio=ccs[it] / std[it] if std[it] > 0 else None))
            print(short, "rep", r, "при", iters[-1], "std=%.6f ccs=%.6f" % (std[iters[-1]], ccs[iters[-1]]), flush=True)

        summary = []
        for it in iters:
            sel = [x for x in rows if x["iterations"] == it]
            d = [x["difference"] for x in sel]
            red = [x["reduction_percent"] for x in sel if x["reduction_percent"] is not None]
            lo, hi = paired_bootstrap_ci(d)
            n_better = sum(1 for x in sel if x["ccs_exploitability"] < x["standard_exploitability"])
            summary.append(dict(iterations=it, reps=len(sel),
                                standard_mean=float(np.mean([x["standard_exploitability"] for x in sel])),
                                ccs_mean=float(np.mean([x["ccs_exploitability"] for x in sel])),
                                mean_paired_difference=float(np.mean(d)),
                                ci95_lo=lo, ci95_hi=hi,
                                ci_excludes_zero=bool(lo > 0 or hi < 0),
                                ci_strictly_positive=bool(lo > 0),
                                mean_reduction_percent=float(np.mean(red)) if red else None,
                                median_reduction_percent=float(np.median(red)) if red else None,
                                ccs_better_count=n_better))

        res["games"][short] = dict(game=gname, checkpoints=list(iters), rows=rows, summary=summary)
        print("\n  сводка", short)
        for s in summary:
            print("   итераций %7d  std %.6f  ccs %.6f  снижение %6.2f%%  парн.разность %.3e [%.3e, %.3e]  лучше в %d/%d"
                  % (s["iterations"], s["standard_mean"], s["ccs_mean"],
                     s["mean_reduction_percent"], s["mean_paired_difference"],
                     s["ci95_lo"], s["ci95_hi"], s["ccs_better_count"], s["reps"]), flush=True)

        _flush(res)

    res["seconds"] = round(time.time() - t0, 1)
    path = os.path.join(DATA, "exp05_4_ccs_mccfr.json")
    with open(path, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("wrote", path, "%.1f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
