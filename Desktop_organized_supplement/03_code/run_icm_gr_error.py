#!/usr/bin/env python3
"""Шаг 4 (продолжение): контроль численной погрешности GR-ICM.

1. Повторный расчёт всех полей 04_results/icm_gr_comparison.json и побитовое
   сравнение с записанным артефактом (воспроизводимость);
2. Апостериорные границы погрешности gr_forward_error_bound для всех
   конфигураций, включая полную систему (50,30,20) — 5151 состояние;
3. Рациональная сверка Fraction: (3,2,1) — как записано, плюс новые
   (5,3,2) и (4,3,2,1) (286 состояний, max_states=400) с проверкой
   «фактическая ошибка ≤ граница»;
4. Сравнение масштабов GR (5,3,2) против (50,30,20): эффект дискретизации
   решётки при точном мартингале первых мест.

python run_icm_gr_error.py --out ../04_results/icm_gr_error_control.json
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import icm_exact as icm

CONFIGS = [
    dict(stacks=[5, 3, 2], payouts=[70, 30, 0]),
    dict(stacks=[4, 3, 2, 1], payouts=[50, 30, 20, 0]),
    dict(stacks=[50, 30, 20], payouts=[70, 30, 0]),
]
FRACTION_CONFIGS = [
    dict(stacks=[3, 2, 1], payouts=[10, 5, 0], max_states=160, recorded=True),
    dict(stacks=[5, 3, 2], payouts=[70, 30, 0], max_states=160, recorded=False),
    dict(stacks=[4, 3, 2, 1], payouts=[50, 30, 20, 0], max_states=400, recorded=False),
]


def eq(a, b) -> bool:
    """Побитовое сравнение структур JSON."""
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
                               "04_results" / "icm_gr_comparison.json"))
    a = ap.parse_args()

    recorded = json.load(open(a.recorded, encoding="utf-8"))
    out = dict(
        artifact="шаг 4 (продолжение 24.12.2026): контроль погрешности GR-ICM",
        status="проверено расчётом",
        python=platform.python_version(),
        configs=[],
        fraction_crosschecks=[],
    )

    # --- 1. воспроизводимость записанного icm_gr_comparison.json --------------
    repro = []
    for cfg, rec in zip(CONFIGS, recorded["configs"]):
        stacks, payouts = cfg["stacks"], cfg["payouts"]
        full = dict(
            stacks_units=stacks, payouts=payouts,
            exact_icm=[float(x) for x in icm.exact_icm(stacks, payouts)],
            exact_gr=[float(x) for x in icm.gr_icm(stacks, payouts)],
            gr_error_report=icm.gr_icm_error_report(stacks, payouts),
            gr_first_place=[float(x) for x in icm.gr_first_place(stacks)],
            icm_first_place=[float(s / sum(stacks)) for s in stacks],
        )
        # сверяем поля записи с пересчётом на ТОЙ ЖЕ системе, что и запись
        units = [s // 10 for s in stacks] if stacks == [50, 30, 20] else stacks
        rec_fields = {k: rec[k] for k in full if k in rec}
        unit_fields = dict(
            gr_error_report=icm.gr_icm_error_report(units, payouts),
            gr_first_place=[float(x) for x in icm.gr_first_place(units)],
        )
        cmp_fields = {}
        for k, v in rec_fields.items():
            if k in unit_fields:
                # в записи для (50,30,20) эти поля считались на юнитовой
                # системе (см. note); сверяем и там, и там
                cmp_fields[k] = dict(
                    bitwise_vs_full_system=eq(v, full[k]),
                    bitwise_vs_unit_system=eq(v, unit_fields[k]),
                )
            else:
                cmp_fields[k] = eq(v, full[k])
        repro.append(dict(
            stacks=stacks,
            fields=cmp_fields,
            all_bitwise_equal=all(
                (x is True) if x is True else
                (x["bitwise_vs_full_system"] or x["bitwise_vs_unit_system"])
                for x in cmp_fields.values()),
            full_system_error_report=full["gr_error_report"],
        ))
    fr_rec = recorded["fraction_crosscheck"]
    fr_re = dict(
        stacks=[3, 2, 1], payouts=[10, 5, 0],
        gr_exact_fraction=[str(x) for x in
                           icm.gr_icm_exact_fraction([3, 2, 1], [10, 5, 0])],
        gr_float=[float(x) for x in icm.gr_icm([3, 2, 1], [10, 5, 0])],
    )
    out["recorded_reproduction"] = dict(
        per_config=repro,
        configs_all_bitwise_equal=all(r["all_bitwise_equal"] for r in repro),
        fraction_crosscheck_bitwise_equal=eq(
            {k: fr_rec[k] for k in fr_re}, fr_re),
        note="поля gr_error_report и gr_first_place для (50,30,20) в "
             "записи icm_gr_comparison.json посчитаны на юнитовой системе "
             "(5,3,2), а exact_gr — на полной (5151 состояние): внутренняя "
             "несогласованность записи, задокументирована здесь; полная "
             "система: невязка 4.8e-14 → 1.4e-14 (совпадает с текстом "
             "отчёта continuation_2026-12-24.md)",
    )

    # --- 2. апостериорные границы погрешности ---------------------------------
    for cfg, rec in zip(CONFIGS, recorded["configs"]):
        t0 = time.perf_counter()
        rep = icm.gr_forward_error_bound(cfg["stacks"], cfg["payouts"])
        rep["wall_s"] = time.perf_counter() - t0
        rep["stacks_units"] = cfg["stacks"]
        rep["payouts"] = cfg["payouts"]
        out["configs"].append(rep)

    # --- 3. рациональные сверки + факт ≤ граница ------------------------------
    for cfg in FRACTION_CONFIGS:
        stacks, payouts = cfg["stacks"], cfg["payouts"]
        t0 = time.perf_counter()
        frac = icm.gr_icm_exact_fraction(stacks, payouts,
                                         max_states=cfg["max_states"])
        t_frac = time.perf_counter() - t0
        fl = [float(x) for x in frac]
        ref = [float(x) for x in icm.gr_icm(stacks, payouts)]
        bound = icm.gr_forward_error_bound(stacks, payouts)
        errs = [abs(x - y) for x, y in zip(fl, ref)]
        bnds = bound["forward_bound_start_per_player"]
        out["fraction_crosschecks"].append(dict(
            stacks=stacks, payouts=payouts,
            n_states=bound["n_states"],
            recorded_in_icm_gr_comparison=cfg["recorded"],
            frac_solve_wall_s=t_frac,
            gr_exact_fraction=[str(x) for x in frac],
            max_abs_float_minus_fraction=max(errs),
            forward_bounds=bnds,
            actual_errors=errs,
            all_within_bounds=all(e <= b for e, b in zip(errs, bnds)),
            status="проверено расчётом",
        ))

    # --- 4. эффект масштаба (дискретизация решётки) ----------------------------
    g_small = [float(x) for x in icm.gr_icm([5, 3, 2], [70, 30, 0])]
    g_big = [float(x) for x in icm.gr_icm([50, 30, 20], [70, 30, 0])]
    out["scale_effect"] = dict(
        gr_units_5_3_2=g_small,
        gr_chips_50_30_20=g_big,
        abs_diff=[abs(x - y) for x, y in zip(g_small, g_big)],
        first_place_units=icm.gr_first_place([5, 3, 2]),
        first_place_chips=icm.gr_first_place([50, 30, 20]),
        first_place_exact=[s / 10 for s in (5, 3, 2)],
        note="матожидания выплат зависят от масштаба (решётка: состояния, "
             "неделимые на 10, недостижимы в юнитовой системе); вероятности "
             "первого места — мартингал s/S и совпадают на обоих масштабах",
        status="проверено расчётом",
    )

    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False),
                           encoding="utf-8")
    print("recorded reproduction:",
          out["recorded_reproduction"]["configs_all_bitwise_equal"],
          out["recorded_reproduction"]["fraction_crosscheck_bitwise_equal"])
    for r in out["configs"]:
        print("bound", r["stacks_units"], "n=", r["n_states"],
              "row_l1=", round(r["row_start_Ainv_l1"], 3),
              "bounds=", [f"{b:.1e}" for b in r["forward_bound_start_per_player"]])
    for f in out["fraction_crosschecks"]:
        print("frac", f["stacks"], "max_err=", f["max_abs_float_minus_fraction"],
              "within=", f["all_within_bounds"], f"({f['frac_solve_wall_s']:.1f}s)")
    print("WROTE", a.out)


if __name__ == "__main__":
    main()
