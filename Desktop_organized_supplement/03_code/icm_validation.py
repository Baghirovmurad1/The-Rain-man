#!/usr/bin/env python3
"""Шаг 6: эмпирическая валидация ICM на симуляции процесса разорения (GR).

ICM — модель; «эмпирическая» проверка здесь означает: реальные (симулированные
пошагово) турниры в процессе случайного перераспределения фишек сравниваются
с предсказаниями ICM. Это независимый от формулы ICM эксперимент: симулятор
ходит фишки по одной, ICM о ходе процесса ничего не знает.

Контроль: та же статистика по симуляции порядка финиша по Плукетту–Люсу с
весами стеков — эта генеративная модель ICM соответствует по построению,
поэтому её CI обязаны покрывать точный ICM (проверка аппаратуры).

Диакона–Этьера–Голдстейна результат ожидается воспроизвести: покрытия ICM
для GR-процесса на троих могут проваливаться, а точного GR — нет.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import icm_exact as icm


def simulate_gr(stacks_units, payouts, n_tourn, seed):
    rng = np.random.default_rng(seed)
    n = len(stacks_units)
    stacks = np.tile(np.asarray(stacks_units, dtype=int), (n_tourn, 1))
    place = np.zeros((n_tourn, n), dtype=int)
    ar = np.arange(n_tourn)
    active_count = np.full(n_tourn, n)
    steps = 0
    while True:
        live = np.where(active_count > 1)[0]
        if len(live) == 0:
            break
        sub = stacks[live]
        active = sub > 0
        m_live = len(live)
        lar = np.arange(m_live)
        # проигравший: равномерный среди активных живых турниров
        key = rng.random((m_live, n))
        key = np.where(active, key, -1.0)
        loser = np.argmax(key, axis=1)
        # выигравший: равномерный среди активных, кроме проигравшего
        key2 = rng.random((m_live, n))
        key2 = np.where(active, key2, -1.0)
        key2[lar, loser] = -1.0
        winner = np.argmax(key2, axis=1)
        stacks[live, loser] -= 1
        stacks[live, winner] += 1
        steps += 1
        newly_zero = active & (stacks[live] == 0)
        if newly_zero.any():
            for i in range(n):
                mm = newly_zero[:, i]
                if mm.any():
                    idxs = live[mm]
                    place[idxs, i] = active_count[idxs]
            active_count[live] = (stacks[live] > 0).sum(axis=1)
    winner = np.argmax(stacks > 0, axis=1)
    place[ar, winner] = 1
    pay = np.asarray(payouts, dtype=float)
    payouts_mat = pay[place - 1]
    return place, payouts_mat, steps


def simulate_plackett_luce(stacks, payouts, n_tourn, seed):
    rng = np.random.default_rng(seed)
    n = len(stacks)
    w = np.asarray(stacks, dtype=float)
    keys = rng.exponential(size=(n_tourn, n)) / w
    order = np.argsort(keys, axis=1)
    place = np.empty((n_tourn, n), dtype=int)
    ar = np.arange(n_tourn)
    for k in range(n):
        place[ar, order[:, k]] = k + 1
    pay = np.asarray(payouts, dtype=float)
    return place, pay[place - 1], 0


def _summarize(place, payouts_mat, payouts, exact_pred, label):
    n = place.shape[1]
    N = place.shape[0]
    pay = np.asarray(payouts, dtype=float)
    emp_eq = payouts_mat.mean(axis=0)
    se_eq = payouts_mat.std(axis=0, ddof=1) / math.sqrt(N)
    z = (emp_eq - np.asarray(exact_pred)) / np.where(se_eq > 0, se_eq, np.inf)
    cov95 = [bool(abs(emp_eq[i] - exact_pred[i]) <= 1.96 * se_eq[i]) if se_eq[i] > 0
             else bool(emp_eq[i] == exact_pred[i]) for i in range(n)]
    # эмпирические вероятности мест
    emp_place = np.zeros((n, n))
    for p in range(n):
        for k in range(n):
            emp_place[p, k] = float((place[:, p] == k + 1).mean())
    return dict(
        model=label,
        empirical_equity=[float(x) for x in emp_eq],
        se_equity=[float(x) for x in se_eq],
        abs_deviation_vs_prediction=[float(abs(emp_eq[i] - exact_pred[i])) for i in range(n)],
        z_vs_prediction=[float(z[i]) for i in range(n)],
        ci95_covers_prediction=cov95,
        empirical_place_probs=[[float(x) for x in row] for row in emp_place],
        n_tourn=int(N),
    )


def experiment(seed: int = 20261224, n_tourn: int = 100_000):
    configs = [
        dict(stacks=[5, 3, 2], payouts=[70, 30, 0], gr_exact=True),
        dict(stacks=[50, 30, 20], payouts=[70, 30, 0], gr_exact=False,
             gr_units_scale=10, note="масштаб 10: (5,3,2) в единицах по 10 фишек"),
        dict(stacks=[4, 3, 2, 1], payouts=[50, 30, 20, 0], gr_exact=True),
    ]
    out = dict(seed=seed, configs=[])
    rng_seed = seed
    for cfg in configs:
        stacks = cfg["stacks"]; payouts = cfg["payouts"]
        units = stacks if cfg.get("gr_exact") else [s // cfg["gr_units_scale"] for s in stacks]
        sim_units = units
        exact_icm_vals = icm.exact_icm(stacks, payouts)
        entry = dict(stacks=stacks, payouts=payouts,
                     exact_icm=[float(x) for x in exact_icm_vals],
                     sim_units=sim_units)
        # GR-процесс
        place, pmat, steps = simulate_gr(sim_units, payouts, n_tourn, rng_seed); rng_seed += 1
        gr_emp = _summarize(place, pmat, payouts, exact_icm_vals, "GR process vs ICM")
        gr_emp["mean_steps"] = steps
        entry["gr_process_vs_icm"] = gr_emp
        if cfg.get("gr_exact"):
            exact_gr_vals = icm.gr_icm(sim_units, payouts)
            entry["exact_gr"] = [float(x) for x in exact_gr_vals]
            entry["gr_process_vs_exact_gr"] = _summarize(
                place, pmat, payouts, exact_gr_vals, "GR process vs exact GR")
            entry["max_abs_icm_minus_gr"] = float(
                max(abs(a - b) for a, b in zip(exact_icm_vals, exact_gr_vals)))
        elif "10" in str(cfg.get("note", "")):
            pass
        # Контроль PL
        place2, pmat2, _ = simulate_plackett_luce(stacks, payouts, n_tourn, rng_seed); rng_seed += 1
        entry["pl_control_vs_icm"] = _summarize(place2, pmat2, payouts, exact_icm_vals,
                                                 "Plackett-Luce vs ICM")
        out["configs"].append(entry)
    return out


if __name__ == "__main__":
    import json
    res = experiment(n_tourn=20_000)
    for c in res["configs"]:
        print(c["stacks"], "ICM", [round(x, 2) for x in c["exact_icm"]],
              "GRsim", [round(x, 2) for x in c["gr_process_vs_icm"]["empirical_equity"]],
              "cover ICM:", c["gr_process_vs_icm"]["ci95_covers_prediction"],
              "PL cover:", c["pl_control_vs_icm"]["ci95_covers_prediction"])
