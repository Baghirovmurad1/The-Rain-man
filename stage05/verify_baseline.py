#!/usr/bin/env python3
"""Stage 05, шаг 0: воспроизведение собственных опорных результатов проекта до любых новых опытов.

Проверяется утверждение README.md / docs/poker.md: на Leduc Poker при целевом
exploitability 0.02 метод CFR+ проходит порог на 80-й итерации, CFR — на 510-й.

Каждое измерение независимо, seed фиксирован, окружение и версии пишутся в результат.
Запуск:  python3 stage05/verify_baseline.py
"""
import json
import os
import platform
import sys
import time
from importlib import metadata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "code", "experiments"))

import numpy as np  # noqa: E402
import pyspiel  # noqa: E402
import run_solver_benchmark as rb  # noqa: E402

TARGET = 0.02
CLAIM = {"cfr+": 80, "cfr": 510}


def versions():
    out = {"python": sys.version.split()[0], "platform": platform.platform(),
           "machine": platform.machine(), "cpu_count": os.cpu_count()}
    for p in ("numpy", "scipy", "cvxpy", "dm-tree", "open-spiel", "pokerkit"):
        try:
            out[p] = metadata.version(p)
        except Exception:
            out[p] = None
    return out


def exact_values():
    """Точная цена игры методом последовательной формы (LP, HiGHS) и размер дерева."""
    rows = {}
    for name in ("kuhn", "leduc"):
        g = rb.load(name)
        t0 = time.time()
        T = rb.Tree(g)
        v = T.lp()
        rows[name] = dict(nodes=T.nodes, leaves=T.leaves, infosets=[len(T.par[0]), len(T.par[1])],
                          sequences=list(T.nseq), lp_value_p1=float(v), seconds=round(time.time() - t0, 3))
    return rows


def threshold_iterations(game_name, solver_name, target=TARGET, cap=20000):
    """Число итераций до exploitability <= target. Итерации считаются по одной."""
    g = pyspiel.load_game(game_name)
    solver = pyspiel.CFRPlusSolver(g) if solver_name == "cfr+" else pyspiel.CFRSolver(g)
    t0 = time.time()
    it = 0
    hit = None
    while it < cap:
        solver.evaluate_and_update_policy()
        it += 1
        if it % 10 == 0 or it <= 100:
            pol = solver.average_policy()
            expl = pyspiel.exploitability(g, pol)
            if expl <= target:
                hit = dict(iterations=it, exploitability=float(expl), seconds=round(time.time() - t0, 3))
                break
    if hit is None:
        hit = dict(iterations=None, exploitability=float(pyspiel.exploitability(g, solver.average_policy())),
                   seconds=round(time.time() - t0, 3))
    return hit


def main():
    res = dict(step="05.0 baseline reproduction", environment=versions())
    res["exact"] = exact_values()
    leduc = {}
    for s in ("cfr+", "cfr"):
        r = threshold_iterations("leduc_poker", s)
        r["readme_claim_iterations"] = CLAIM[s]
        r["difference"] = (None if r["iterations"] is None else r["iterations"] - CLAIM[s])
        r["agrees_with_readme"] = (r["iterations"] == CLAIM[s])
        leduc[s] = r
        print("Leduc", s, r, flush=True)
    res["leduc_threshold_0.02"] = leduc

    # Независимая перекрёстная проверка: NashConv и exploitability связаны ровно 2:1.
    g = pyspiel.load_game("kuhn_poker")
    pol = pyspiel.UniformRandomPolicy(g)
    nc = float(pyspiel.nash_conv(g, pol))
    ex = float(pyspiel.exploitability(g, pol))
    res["kuhn_uniform_crosscheck"] = dict(nash_conv=nc, exploitability=ex,
                                          ratio=nc / ex if ex else None,
                                          identity_holds=abs(nc - 2 * ex) < 1e-12)
    print("Kuhn uniform nash_conv/exploitability:", nc, ex)

    os.makedirs(os.path.join(ROOT, "stage05", "data"), exist_ok=True)
    out = os.path.join(ROOT, "stage05", "data", "baseline_reproduction.json")
    with open(out, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("wrote", out)


if __name__ == "__main__":
    main()
