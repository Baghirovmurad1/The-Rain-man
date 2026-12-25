#!/usr/bin/env python3
"""Stage 05, шаги 05.1–05.2: базовое сравнение методов QMC/RQMC.

План этапа требует сравнить PCG64, скремблированный Соболь, скремблированный Халтон,
решётку ранга 1 со сдвигом и стратифицированную выборку, строго при n = 2^m, без
пропуска начальной точки Соболя, при K >= 30 независимых рандомизаций.

Ключевое требование честного сравнения — равный бюджет: каждый метод тратит одно и
то же число вычислений интеграла N = n * K. RMSE считается по K средним
рандомизаций. Дополнительно оценивается эмпирическая скорость убывания RMSE по n
(наклон log-log), что и есть проверка предупреждения плана о разрывности.

Запуск:  python3 stage05/exp05_1_2_base.py
"""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qmc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "stage05", "data")

DIMS = (1, 2, 4, 8, 16)
POWERS = (6, 8, 10, 12)          # n = 2^m
K = 32                            # независимых рандомизаций, требует >= 30
MASTER_SEED = 20261225


def rmse_for(method, integrand, n, d, k, seed0):
    """K независимых рандомизаций по n точек -> RMSE среднего по K."""
    f, exactf = qmc.INTEGRANDS[integrand]
    exact = exactf(d)
    vals = np.empty(k)
    for j in range(k):
        x = qmc.sample(method, n, d, seed0 + j)
        vals[j] = f(x).mean()
    err = vals - exact
    return float(np.sqrt(np.mean(err ** 2))), float(np.mean(err)), float(np.std(vals, ddof=1))


def slope(ns, rmses):
    """Наклон log(RMSE) по log(n): -0.5 у обычного MC, ближе к -1 у RQMC на гладком."""
    A = np.vstack([np.log(ns), np.ones(len(ns))]).T
    y = np.log(np.asarray(rmses, float))
    return float(np.linalg.lstsq(A, y, rcond=None)[0][0])


def main():
    os.makedirs(DATA, exist_ok=True)
    t0 = time.time()
    rows = []
    for integrand in ("smooth", "indicator"):
        for d in DIMS:
            for m in POWERS:
                n = 2 ** m
                for mi, method in enumerate(qmc.METHODS):
                    seed0 = MASTER_SEED + 100000 * d + 1000 * m + 17 * mi + (0 if integrand == "smooth" else 5000000)
                    rmse, bias, sd = rmse_for(method, integrand, n, d, K, seed0)
                    rows.append(dict(integrand=integrand, d=d, m=m, n=n, method=method,
                                     k=K, budget=n * K, rmse=rmse, bias=bias, sd=sd,
                                     exact=qmc.INTEGRANDS[integrand][1](d), seed0=seed0))
            print(integrand, "d=%d готово (%.1f с)" % (d, time.time() - t0), flush=True)

    # Сводка: скорость убывания RMSE по n для каждой пары (интеграл, размерность, метод)
    rates = []
    for integrand in ("smooth", "indicator"):
        for d in DIMS:
            for method in qmc.METHODS:
                sel = [r for r in rows if r["integrand"] == integrand and r["d"] == d and r["method"] == method]
                sel.sort(key=lambda r: r["n"])
                rates.append(dict(integrand=integrand, d=d, method=method,
                                  slope=slope([r["n"] for r in sel], [r["rmse"] for r in sel]),
                                  rmse_at_n_max=sel[-1]["rmse"], n_max=sel[-1]["n"]))

    # Отношение RMSE к обычному MC при наибольшем n, по размерностям
    ratio = []
    for integrand in ("smooth", "indicator"):
        for d in DIMS:
            base = [r for r in rates if r["integrand"] == integrand and r["d"] == d and r["method"] == "mc_pcg64"][0]
            for method in qmc.METHODS:
                if method == "mc_pcg64":
                    continue
                r = [x for x in rates if x["integrand"] == integrand and x["d"] == d and x["method"] == method][0]
                ratio.append(dict(integrand=integrand, d=d, method=method,
                                  rmse_ratio_to_mc=r["rmse_at_n_max"] / base["rmse_at_n_max"],
                                  rmse_reduction_percent=100.0 * (1.0 - r["rmse_at_n_max"] / base["rmse_at_n_max"]),
                                  n=r["n_max"], k=K, budget=r["n_max"] * K))

    out = dict(step="05.1-05.2 QMC/RQMC base comparison", master_seed=MASTER_SEED,
               design=dict(dimensions=list(DIMS), powers=list(POWERS), n=[2 ** m for m in POWERS],
                           k_randomizations=K, budget_rule="N = n * K одинаков для всех методов",
                           sobol_rule="строго random_base2(m); первая точка НЕ отбрасывается, прореживания нет",
                           halton_rule="скремблированный, случайная инициализация",
                           lattice_rule="решётка ранга 1, образующий вектор жадно по центрированному дискрепансу, случайный сдвиг",
                           strat_rule="латинский гиперкуб (стратификация по каждой координате)",
                           integrands=dict(
                               smooth="f(x)=prod exp(x_i/sqrt(d)), интеграл prod (e^c-1)/c, гладкая",
                               indicator="f(x)=1{sum x_i > d/2}, интеграл 1/2 точно, РАЗРЫВНАЯ")),
               rows=rows, rates=rates, ratio_to_mc=ratio, seconds=round(time.time() - t0, 1))
    path = os.path.join(DATA, "exp05_1_2_qmc_base.json")
    with open(path, "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("wrote", path, "%.1f s" % (time.time() - t0))

    print("\n=== НАКЛОН log(RMSE)/log(n) при n до %d (MC даёт -0.5) ===" % (2 ** POWERS[-1]))
    for integrand in ("smooth", "indicator"):
        print("\n ", integrand)
        print("   d   " + "".join("%18s" % m for m in qmc.METHODS))
        for d in DIMS:
            line = "  %3d " % d
            for m in qmc.METHODS:
                v = [r for r in rates if r["integrand"] == integrand and r["d"] == d and r["method"] == m][0]["slope"]
                line += "%18.3f" % v
            print(line)

    print("\n=== СНИЖЕНИЕ RMSE К MC, %% при n=%d, K=%d ===" % (2 ** POWERS[-1], K))
    for integrand in ("smooth", "indicator"):
        print("\n ", integrand)
        print("   d   " + "".join("%18s" % m for m in qmc.METHODS if m != "mc_pcg64"))
        for d in DIMS:
            line = "  %3d " % d
            for m in qmc.METHODS:
                if m == "mc_pcg64":
                    continue
                v = [r for r in ratio if r["integrand"] == integrand and r["d"] == d and r["method"] == m][0]["rmse_reduction_percent"]
                line += "%18.1f" % v
            print(line)


if __name__ == "__main__":
    main()
