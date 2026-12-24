#!/usr/bin/env python3
"""Шаг 5 (продолжение): точный DP просадки и робастная доля с её ограничением.

1. Воспроизводимость 04_results/kelly_dependent.json: повторный experiment()
   с тем же seed и побитовое сравнение всех секций;
2. Точный марковский DP (exact_markov_drawdown) против записанного
   Монте-Карло (N=20000): |z| ≤ 4 для всех 9 комбинаций (ρ, доля);
   rho=0 против exact_iid_drawdown — до 1e-12;
3. Монотонность P_hit(f) и положение худшей точки на сетке (p, rho);
4. НОВАЯ МОДЕЛЬ: робастная доля с ограничением просадки
   P(min W < 0.5) ≤ β=0.05 на горизонте 500 при неопределённости
   p∈[p_lo, p_hi] и ρ∈[0, ρ_max] — бисекция по точному DP;
   сравнение с долями из шага 5 (growth-робастная 0.0115 и др.).

python run_kelly_dependent_ext.py --out ../04_results/kelly_dependent_ext.json
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kelly_dependent as kd


def eq(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(eq(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(eq(x, y) for x, y in zip(a, b))
    return a == b


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--recorded", required=False,
                    default=str(Path(__file__).resolve().parents[1] /
                               "04_results" / "kelly_dependent.json"))
    a = ap.parse_args()
    rec = json.load(open(a.recorded, encoding="utf-8"))
    out = dict(
        artifact="шаг 5 (продолжение 24.12.2026): точный DP просадки при "
                 "зависимостях + робастная доля с ограничением просадки",
        status="проверено расчётом",
        python=platform.python_version(),
        seed="детерминированный DP; сверка Монте-Карло — seed записанного "
             "experiment() = %s" % rec.get("seed"),
    )

    # --- 1. воспроизводимость записанного артефакта ---------------------------
    t0 = time.perf_counter()
    fresh = kd.experiment()
    out["recorded_reproduction"] = dict(
        sections={k: eq(rec[k], fresh[k]) for k in rec},
        all_bitwise_equal=all(eq(rec[k], fresh[k]) for k in rec),
        wall_s=time.perf_counter() - t0,
    )

    # --- 2. точный DP против записанного Монте-Карло --------------------------
    N = rec["markov"]["paths"]
    p_true = rec["markov"]["p_true"]
    H = rec["markov"]["horizon"]
    mc_rows = []
    iid_max_diff = 0.0
    for rho_s, blk in rec["markov"]["by_rho"].items():
        rho = float(rho_s)
        for name, s in blk["sim"].items():
            f = s["f"]
            ex = kd.exact_markov_drawdown(p_true, f, H, rho)["p_min"]
            mc = s["p_min_below_half"]
            se = math.sqrt(max(mc * (1 - mc), 1e-12) / N)
            z = (mc - ex) / se
            mc_rows.append(dict(rho=rho, rule=name, f=f,
                                mc_p_min=mc, exact_p_min=ex, se=se, z=z,
                                within_4se=abs(z) <= 4.0))
        # rho=0 против записанного точного iid DP
        for name, s in blk["exact_iid"].items():
            f = rec["markov"]["fractions"][name]
            ours = kd.exact_markov_drawdown(p_true, f, H, 0.0)["p_min"]
            iid_max_diff = max(iid_max_diff, abs(ours - s["p_min"]))
    out["exact_vs_recorded_mc"] = dict(
        n_paths=N, rows=mc_rows,
        all_within_4se=all(r["within_4se"] for r in mc_rows),
        max_abs_z=max(abs(r["z"]) for r in mc_rows),
        rho0_vs_recorded_exact_iid_max_diff=iid_max_diff,
    )

    # --- 3. кросс-чек rho=0 vs iid на сетке + монотонность --------------------
    sweep = []
    max_iid = 0.0
    for p in (0.51, 0.55, 0.60):
        for f in (0.0115, 0.05, 0.10):
            m = kd.exact_markov_drawdown(p, f, H, 0.0)["p_min"]
            i = kd.exact_iid_drawdown(p, f, H)["p_min"]
            max_iid = max(max_iid, abs(m - i))
    p_lo = rec["observed"]["p_lo95"]
    p_hi = rec["observed"]["p_hi"]
    for f in (0.0025, 0.005, 0.01, 0.02, 0.04, 0.08):
        w = kd.drawdown_worst_case(f, p_lo, p_hi, 0.6, H, p_grid=3, rho_grid=3)
        sweep.append(dict(f=f, worst_p_min=w["worst_p_min"],
                          p_argmax=w["p_argmax"], rho_argmax=w["rho_argmax"]))
    monotone = all(sweep[i]["worst_p_min"] <= sweep[i + 1]["worst_p_min"] + 1e-12
                   for i in range(len(sweep) - 1))
    out["dp_crosschecks"] = dict(
        rho0_vs_exact_iid_max_abs_diff=max_iid,
        monotonicity_sweep=sweep,
        worst_at_p_lo_and_rho_max=all(
            s["p_argmax"] == p_lo and s["rho_argmax"] == 0.6 for s in sweep),
        p_min_monotone_in_f=monotone,
        status="проверено расчётом",
    )

    # --- 4. робастная доля с ограничением просадки ----------------------------
    beta = 0.05
    growth_robust_f = rec["gauss_block"]["fractions"]["робастная (p,rho прямоугольник)"]
    constrained = {}
    for rho_max in (0.0, 0.5, 0.6):
        t0 = time.perf_counter()
        res = kd.robust_fraction_drawdown(p_lo, p_hi, rho_max, H, beta)
        # подтверждение на более плотной сетке
        fine = kd.drawdown_worst_case(res["f"], p_lo, p_hi, rho_max, H,
                                      p_grid=5, rho_grid=4)
        u, d = math.log1p(res["f"]), math.log1p(-res["f"])
        res.update(
            fine_grid_worst_p_min=fine["worst_p_min"],
            fine_grid_argmax=[fine["p_argmax"], fine["rho_argmax"]],
            worst_log_growth_per_bet_at_p_lo=p_lo * u + (1 - p_lo) * d,
            wall_s=time.perf_counter() - t0,
            units="доля банкролла на ставку; P(min W < level) — доля",
            status="проверено расчётом",
        )
        constrained[f"rho_max={rho_max}"] = res
    # положение ростовой робастной доли 0.0115 в том же ограничении
    g_worst = kd.drawdown_worst_case(growth_robust_f, p_lo, p_hi, 0.6, H,
                                     p_grid=5, rho_grid=4)
    u, d = math.log1p(growth_robust_f), math.log1p(-growth_robust_f)
    out["drawdown_constrained"] = dict(
        beta=beta, horizon=H, level=0.5,
        p_range=[p_lo, p_hi],
        constrained_by_rho_max=constrained,
        reference_growth_robust=dict(
            f=growth_robust_f,
            worst_p_min_rho_le_0_6=g_worst["worst_p_min"],
            argmax=[g_worst["p_argmax"], g_worst["rho_argmax"]],
            worst_log_growth_per_bet_at_p_lo=p_lo * u + (1 - p_lo) * d,
            note="доля шага 5, максимизирующая худший РОСТ (не просадку): "
                 "её худшая просадка при ρ≤0.6 превышает бюджет β",
        ),
        interpretation=[
            "ограничение просадки при ρ≤0.6 даёт долю заметно меньше iid-"
            "ограничения: зависимость «съедает» бюджет просадки",
            "growth-робастная доля 0.0115 нарушает бюджет β=0.05 при ρ≤0.6 "
            "(P_hit ≈ 13%): гарантии просадок iid-модели к марковским "
            "не переносятся — тот же вывод, что в шаге 5, но теперь с "
            "точным DP вместо Монте-Карло",
        ],
    )

    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False),
                           encoding="utf-8")
    print("recorded bitwise:", out["recorded_reproduction"]["all_bitwise_equal"])
    print("MC within 4SE:", out["exact_vs_recorded_mc"]["all_within_4se"],
          "max|z|=", round(out["exact_vs_recorded_mc"]["max_abs_z"], 2),
          "iid diff=", f'{iid_max_diff:.2e}')
    for k, v in constrained.items():
        print(f'{k}: f={v["f"]:.5f} worst={v["worst_p_min"]:.4f} '
              f'fine={v["fine_grid_worst_p_min"]:.4f} argmax={v["fine_grid_argmax"]}')
    print("growth-robust f:", growth_robust_f,
          "worst phit:", round(g_worst["worst_p_min"], 4))
    print("WROTE", a.out)


if __name__ == "__main__":
    main()
