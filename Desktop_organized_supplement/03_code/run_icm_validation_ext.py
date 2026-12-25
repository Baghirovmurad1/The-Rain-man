#!/usr/bin/env python3
"""Шаг 6 (продолжение): репликация ICM-валидации и биномиальный анализ.

1. Повторный experiment(seed=20261224, n_tourn=100000) — побитовое сравнение
   с 04_results/icm_validation.json (воспроизводимость);
2. Репликация вторым seed (20261225):systemатичность провалов ICM-покрытия;
3. Новые конфигурации:
   - (5,5) 70/30 — 2 игрока, GR и ICM тождественны (контроль аппаратуры);
   - (5,3,2) 60/30/10 — вторая структура выплат (ICM ≠ GR);
4. Биномиальный анализ покрытия: P(X ≤ k), X~Bin(n, 0.95) — поправка на
   множественные проверки (ограничение исходного шага 6).

python run_icm_validation_ext.py --out ../04_results/icm_validation_ext.json
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import icm_exact as icm
import icm_validation as val
from scipy import stats

N_TOURN = 100_000
NEW_CONFIGS = [
    dict(stacks=[5, 5], payouts=[70, 30], seeds=(20261244, 20261245),
         note="2 игрока: GR-процесс и ICM дают одинаковые ожидания "
              "(контроль аппаратуры: обе модели обязаны покрывать)"),
    dict(stacks=[5, 3, 2], payouts=[60, 30, 10], seeds=(20261246, 20261247),
         note="вторая структура выплат для тех же стеков: ICM ≠ GR, "
              "направление расхождения должно повториться"),
]


def eq(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(eq(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(eq(x, y) for x, y in zip(a, b))
    return a == b


def pool_coverage(experiment: dict):
    icm_cov, gr_cov, pl_cov, icm_z = [], [], [], []
    per_config = []
    for c in experiment["configs"]:
        row = dict(stacks=c["stacks"], payouts=c["payouts"])
        a = c["gr_process_vs_icm"]["ci95_covers_prediction"]
        z = c["gr_process_vs_icm"]["z_vs_prediction"]
        icm_cov += a
        icm_z.append(z)
        row["gr_vs_icm"] = dict(covers=a, z=z)
        pl = c["pl_control_vs_icm"]["ci95_covers_prediction"]
        pl_cov += pl
        row["pl_vs_icm"] = dict(covers=pl,
                                z=c["pl_control_vs_icm"]["z_vs_prediction"])
        if "gr_process_vs_exact_gr" in c:
            g = c["gr_process_vs_exact_gr"]["ci95_covers_prediction"]
            gr_cov += g
            row["gr_vs_exact_gr"] = dict(
                covers=g, z=c["gr_process_vs_exact_gr"]["z_vs_prediction"])
        per_config.append(row)
    return icm_cov, gr_cov, pl_cov, icm_z, per_config


def binom_summary(flags) -> dict:
    k, n = sum(flags), len(flags)
    return dict(k_covered=k, n_checks=n, coverage=k / n if n else None,
                nominal=0.95, expected_failures=0.05 * n,
                p_value_P_X_le_k=float(stats.binom.cdf(k, n, 0.95)),
                interpretation="двойной хвост не нужен: нас интересует, "
                               "насколько покрытие НИЖЕ номинала")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--recorded", required=False,
                    default=str(Path(__file__).resolve().parents[1] /
                               "04_results" / "icm_validation.json"))
    a = ap.parse_args()
    recorded = json.load(open(a.recorded, encoding="utf-8"))

    out = dict(
        artifact="шаг 6 (продолжение 24.12.2026): репликация ICM-валидации, "
                 "новые конфигурации, биномиальный анализ покрытия",
        status="проверено расчётом",
        python=platform.python_version(),
        n_tourn=N_TOURN,
        ci="95% normal CI (1.96·SE) по эмпирическим матожиданиям выплат",
    )

    # --- 1. воспроизводимость записанного артефакта ---------------------------
    t0 = time.perf_counter()
    fresh = val.experiment(seed=20261224, n_tourn=N_TOURN)
    out["recorded_reproduction"] = dict(
        all_bitwise_equal=eq(recorded, fresh),
        wall_s=time.perf_counter() - t0,
        seed=recorded["seed"],
    )

    # --- 2. репликация вторым seed -------------------------------------------
    t0 = time.perf_counter()
    fresh2 = val.experiment(seed=20261225, n_tourn=N_TOURN)
    icm2, gr2, pl2, z2, cfg2 = pool_coverage(fresh2)
    out["seed2_replication"] = dict(
        seed=fresh2["seed"],
        wall_s=time.perf_counter() - t0,
        icm_coverage=binom_summary(icm2),
        pl_coverage=binom_summary(pl2),
        gr_vs_exact_gr_coverage=binom_summary(gr2),
        per_config=cfg2,
    )

    # --- 3. новые конфигурации ------------------------------------------------
    icm_new, gr_new, pl_new, z_new, rows_new = [], [], [], [], []
    for cfg in NEW_CONFIGS:
        stacks, payouts = cfg["stacks"], cfg["payouts"]
        gseed, pseed = cfg["seeds"]
        exact_icm = [float(x) for x in icm.exact_icm(stacks, payouts)]
        exact_gr = [float(x) for x in icm.gr_icm(stacks, payouts)]
        place, pmat, steps = val.simulate_gr(stacks, payouts, N_TOURN, gseed)
        gr_icm_s = val._summarize(place, pmat, payouts, exact_icm,
                                  "GR process vs ICM")
        gr_gr_s = val._summarize(place, pmat, payouts, exact_gr,
                                 "GR process vs exact GR")
        place2, pmat2, _ = val.simulate_plackett_luce(stacks, payouts,
                                                      N_TOURN, pseed)
        pl_s = val._summarize(place2, pmat2, payouts, exact_icm,
                              "Plackett-Luce vs ICM")
        row = dict(
            stacks=stacks, payouts=payouts, note=cfg["note"],
            seeds=dict(gr=gseed, pl=pseed),
            exact_icm=exact_icm, exact_gr=exact_gr,
            max_abs_icm_minus_gr=max(abs(x - y)
                                     for x, y in zip(exact_icm, exact_gr)),
            gr_process_vs_icm=gr_icm_s,
            gr_process_vs_exact_gr=gr_gr_s,
            pl_control_vs_icm=pl_s,
            gr_mean_steps=steps,
            models_coincide=all(abs(x - y) < 1e-9
                                for x, y in zip(exact_icm, exact_gr)),
            status="проверено расчётом",
        )
        rows_new.append(row)
        icm_new += gr_icm_s["ci95_covers_prediction"]
        gr_new += gr_gr_s["ci95_covers_prediction"]
        pl_new += pl_s["ci95_covers_prediction"]
        z_new.append(gr_icm_s["z_vs_prediction"])
    out["new_configs"] = rows_new

    # --- 4. биномиальный анализ (запись + репликация + новые) ------------------
    icm1, gr1, pl1, z1, cfg1 = pool_coverage(fresh)
    icm_all = icm1 + icm2 + icm_new
    pl_all = pl1 + pl2 + pl_new
    gr_all = gr1 + gr2 + gr_new
    out["binomial_analysis"] = dict(
        note="покрытие при верной модели ~Bin(n, 0.95); p = P(X ≤ k) — "
             "насколько наблюдаемое покрытие аномально низко",
        icm_recorded_seed1=binom_summary(icm1),
        icm_seed2=binom_summary(icm2),
        icm_new_configs=binom_summary(icm_new),
        icm_pooled=binom_summary(icm_all),
        pl_control_pooled=binom_summary(pl_all),
        gr_vs_exact_gr_pooled=binom_summary(gr_all),
        status="проверено расчётом",
    )
    # направление ошибки ICM: z лидера (игрок 0) против z аутсайдера (последний)
    # в 3-игровых конфигурациях записи и репликации
    leader_z, outsider_z = [], []
    for zrow in z1 + z2:
        if len(zrow) == 3:
            leader_z.append(zrow[0])
            outsider_z.append(zrow[2])
    out["bias_direction_3p"] = dict(
        mean_z_leader= sum(leader_z) / len(leader_z) if leader_z else None,
        mean_z_outsider= sum(outsider_z) / len(outsider_z) if outsider_z else None,
        n=len(leader_z),
        note="z = (эмпирика GR − предсказание ICM)/SE: положительный z "
             "лидера = ICM занижает лидера; отрицательный z аутсайдера = "
             "ICM завышает аутсайдера",
        status="проверено расчётом",
    )

    # --- сводка ---------------------------------------------------------------
    out["aggregate"] = dict(
        icm_pooled_coverage=out["binomial_analysis"]["icm_pooled"]["coverage"],
        icm_pooled_p_value=out["binomial_analysis"]["icm_pooled"]["p_value_P_X_le_k"],
        pl_pooled_coverage=out["binomial_analysis"]["pl_control_pooled"]["coverage"],
        pl_pooled_p_value=out["binomial_analysis"]["pl_control_pooled"]["p_value_P_X_le_k"],
        gr_vs_exact_pooled_coverage=out["binomial_analysis"]["gr_vs_exact_gr_pooled"]["coverage"],
        all_seeds_reproduce_recorded=out["recorded_reproduction"]["all_bitwise_equal"],
    )

    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False),
                           encoding="utf-8")
    print("recorded bitwise:", out["recorded_reproduction"]["all_bitwise_equal"])
    print("ICM pooled:", out["binomial_analysis"]["icm_pooled"])
    print("PL pooled :", out["binomial_analysis"]["pl_control_pooled"])
    print("GR vs exact pooled:", out["binomial_analysis"]["gr_vs_exact_gr_pooled"])
    print("bias3p:", {k: (round(v, 3) if isinstance(v, float) else v)
                      for k, v in out["bias_direction_3p"].items()
                      if k != "note"})
    for r in rows_new:
        print("new", r["stacks"], r["payouts"],
              "ICM cover:", r["gr_process_vs_icm"]["ci95_covers_prediction"],
              "PL cover:", r["pl_control_vs_icm"]["ci95_covers_prediction"],
              "models_coincide:", r["models_coincide"])
    print("WROTE", a.out)


if __name__ == "__main__":
    main()
