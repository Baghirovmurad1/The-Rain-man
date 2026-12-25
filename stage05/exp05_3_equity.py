#!/usr/bin/env python3
"""Stage 05, шаг 05.3: RQMC для расчёта эквити с блокерами и оценка эффективной размерности.

План этапа требует измерять фактическую скорость убывания RMSE и оценивать эффективную
размерность с учётом разрывности индикатора выигрыша.

Постановка: фиксированный спот NLHE, известные карты героя и борда (блокеры), соперник с
полным диапазоном. Точное эквити получается ПОЛНЫМ ПЕРЕБОРОМ (не Monte Carlo), поэтому
измеряемая ошибка — это ошибка оценивателя, а не неточность эталона.

Отображение точки u в [0,1)^d в раздачу без возвращения: жадное взятие по обратной
функции распределения. Оно несмещённо (каждая координата выбирает равновероятную
оставшуюся карту) и сохраняет структуру малого дискрепанса. Координаты 0,1 — карты
соперника (в наибольшей влияют на исход), далее — карты борда.

Запуск:  python3 stage05/exp05_3_equity.py
"""
import itertools
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "code", "experiments"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import run_solver_benchmark as rb  # noqa: E402
import qmc  # noqa: E402

DATA = os.path.join(ROOT, "stage05", "data")
DECK = [r + s for r in rb.RANKS for s in "cdhs"]

HERO = "AhKh"
SPOTS = {
    "turn": dict(board="2c 7d 9h Js".split(), note="одна карта до выхода ривера"),
    "flop": dict(board="2c 7d 9h".split(), note="две карты до выхода торна и ривера"),
}
MASTER_SEED = 20261225
K = 32
POWERS = (6, 8, 10, 12)


def showdown(hero, opp, board):
    x = rb.rank7([hero[:2], hero[2:], *board])
    y = rb.rank7([opp[0], opp[1], *board])
    return 1.0 if x > y else (0.0 if x < y else 0.5)


def exact_equity(hero, board):
    """Полный перебор по всем рукам соперника и всем выходам борда."""
    dead = {hero[:2], hero[2:]} | set(board)
    rest = [c for c in DECK if c not in dead]
    need = 5 - len(board)
    tot = 0.0
    cnt = 0
    for opp in itertools.combinations(rest, 2):
        rest2 = [c for c in rest if c not in opp]
        for run in itertools.combinations(rest2, need):
            tot += showdown(hero, opp, list(board) + list(run))
            cnt += 1
    return tot / cnt, cnt


def draw_without_replacement(u, pool):
    """Жадное взятие без возвращения по обратной функции распределения."""
    d = list(pool)
    out = []
    for ui in u:
        i = int(ui * len(d))
        if i >= len(d):
            i = len(d) - 1
        out.append(d.pop(i))
    return out


def equity_from_points(pts, hero, board, pool):
    need = 5 - len(board)
    tot = 0.0
    for u in pts:
        cards = draw_without_replacement(u, pool)
        opp = (cards[0], cards[1])
        bd = list(board) + cards[2:2 + need]
        tot += showdown(hero, opp, bd)
    return tot / len(pts)


def estimate(method, n, d, k, hero, board, pool, seed0, mixed_s=None):
    """K рандомизаций по n точек -> (RMSE, смещение) относительно точного значения.
    mixed_s: если задано, первые s координат берутся из RQMC, остальные — из обычного MC
    (оценка эффективной размерности в смысле усечения)."""
    vals = np.empty(k)
    for j in range(k):
        pts = qmc.sample(method, n, d, seed0 + j)
        if mixed_s is not None and mixed_s < d:
            rnd = np.random.default_rng(seed0 + 999983 + j).random((n, d - mixed_s))
            pts = np.hstack([pts[:, :mixed_s], rnd])
        vals[j] = equity_from_points(pts, hero, board, pool)
    return vals


def main():
    os.makedirs(DATA, exist_ok=True)
    t0 = time.time()
    res = dict(step="05.3 RQMC для эквити с блокерами", hero=HERO, master_seed=MASTER_SEED, k=K,
               powers=list(POWERS), spots={})

    for name, sp in SPOTS.items():
        board = sp["board"]
        dead = {HERO[:2], HERO[2:]} | set(board)
        pool = [c for c in DECK if c not in dead]
        d = 2 + (5 - len(board))
        t1 = time.time()
        exact, nterms = exact_equity(HERO, board)
        print("спот %s: точное эквити %.10f, слагаемых %d, %.1f с" % (name, exact, nterms, time.time() - t1), flush=True)

        rows = []
        for m_pow in POWERS:
            n = 2 ** m_pow
            for mi, method in enumerate(qmc.METHODS):
                seed0 = MASTER_SEED + 100000 * d + 1000 * m_pow + 17 * mi
                vals = estimate(method, n, d, K, HERO, board, pool, seed0)
                err = vals - exact
                rows.append(dict(n=n, method=method, k=K, budget=n * K,
                                 rmse=float(np.sqrt(np.mean(err ** 2))), bias=float(np.mean(err)),
                                 seed0=seed0))
        rates = {}
        for method in qmc.METHODS:
            sel = sorted([r for r in rows if r["method"] == method], key=lambda r: r["n"])
            A = np.vstack([np.log([r["n"] for r in sel]), np.ones(len(sel))]).T
            rates[method] = float(np.linalg.lstsq(A, np.log([r["rmse"] for r in sel]), rcond=None)[0][0])

        # Эффективная размерность в смысле усечения: s координат из RQMC, d-s из MC
        nmax = 2 ** POWERS[-1]
        effdim = []
        for method in ("sobol_scrambled", "halton_scrambled", "lattice_r1"):
            for s in range(0, d + 1):
                seed0 = MASTER_SEED + 700000 + 1000 * s + (0 if method == "sobol_scrambled" else
                                                           (50 if method == "halton_scrambled" else 90))
                vals = estimate(method, nmax, d, K, HERO, board, pool, seed0, mixed_s=s)
                err = vals - exact
                effdim.append(dict(method=method, s_qmc_coords=s, n=nmax, k=K,
                                   rmse=float(np.sqrt(np.mean(err ** 2)))))
        mc_ref = [r for r in rows if r["method"] == "mc_pcg64" and r["n"] == nmax][0]["rmse"]
        ed_mc = []
        for s in range(0, d + 1):
            seed0 = MASTER_SEED + 700000 + 500 + 1000 * s
            vals = estimate("mc_pcg64", nmax, d, K, HERO, board, pool, seed0)
            ed_mc.append(dict(method="mc_pcg64", s_qmc_coords=s, n=nmax, k=K,
                              rmse=float(np.sqrt(np.mean((vals - exact) ** 2)))))
        effdim.extend(ed_mc)

        res["spots"][name] = dict(board=board, note=sp["note"], dimension=d,
                                 remaining_cards=len(pool), exact_equity=exact,
                                 exact_enumeration_terms=nterms, rows=rows, slopes=rates,
                                 effective_dimension_scan=effdim, mc_rmse_at_n_max=mc_ref)

        print("  наклоны log(RMSE)/log(n):", {k2: round(v, 3) for k2, v in rates.items()})
        print("  RMSE при n=%d:" % nmax, {r["method"]: round(r["rmse"], 7) for r in rows if r["n"] == nmax})
        for method in ("sobol_scrambled", "halton_scrambled", "lattice_r1"):
            seq = [e for e in effdim if e["method"] == method]
            seq.sort(key=lambda e: e["s_qmc_coords"])
            print("  усечение s=0..%d, %s: %s" % (d, method, ["%.2e" % e["rmse"] for e in seq]))
        print("  обычный MC для сравнения: %.2e" % mc_ref, flush=True)

    res["seconds"] = round(time.time() - t0, 1)
    path = os.path.join(DATA, "exp05_3_equity_rqmc.json")
    with open(path, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("wrote", path, "%.1f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
