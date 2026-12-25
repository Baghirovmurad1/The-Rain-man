#!/usr/bin/env python3
"""Шаг 2 (расширение): бюджет2x для DCFR/CFR+ и дисперсия MCCFR по seed.

Дополняет run_leduc3p.py (базовое сравнение):
- DCFR 2000 итераций (чекпоинты 100/300/1000/2000) — держится ли лидерство
  при увеличенном бюджете; чекпоинт 1000 обязан совпасть с базовым прогоном;
- CFR+ 1400 итераций (100/300/700/1400) — сокращает ли чередующийся метод
  разрыв с DCFR при большем числе итераций;
- MCCFR external sampling 60k на 4 seed (20261224..20261227) — разброс
  финального NashConv по seed (A03: ошибки по разному seed).

Результат: ../04_results/leduc3p_cfr_ext.json (дописывается после каждого
прогона, устойчиво к прерыванию).
python run_leduc3p_ext.py --out ../04_results/leduc3p_cfr_ext.json
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leduc3p_cfr as L

MCCFR_SEEDS = (20261224, 20261225, 20261226, 20261227)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out_path = Path(a.out)

    T = L.build_leduc_3p()
    data = dict(
        game="Leduc-3p (та же спецификация, что в leduc3p_cfr.json)",
        tree=T.stats(),
        purpose="расширение шага 2: бюджет 2x для DCFR/CFR+; разброс MCCFR по seed",
        python=platform.python_version(),
        results={},
        mccfr_seeds={},
    )
    out_path.write_text(json.dumps(data, indent=1), encoding="utf-8")

    # --- DCFR 2000 / CFR+ 1400 ------------------------------------------------
    for name, method, iters, checks in (
        ("DCFR-2000", "dcfr", 2000, (100, 300, 1000, 2000)),
        ("CFR+-1400", "cfrplus", 1400, (100, 300, 700, 1400)),
    ):
        t0 = time.perf_counter()
        prof, hist = L.run_full_cfr(T, method, iters, checkpoints=set(checks))
        wall = time.perf_counter() - t0
        data["results"][name] = dict(
            iterations=iters,
            wall_s=wall,
            nashconv_checkpoints={str(k): v for k, v in sorted(hist.items())},
            final_nashconv=L.nashconv(T, prof),
            value=list(L.evaluate_profile(T, prof)),
        )
        out_path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        print(f"{name}: final={data['results'][name]['final_nashconv']:.6f} "
              f"ck={ {k: round(v, 4) for k, v in hist.items()} } wall={wall:.1f}s",
              flush=True)

    # --- MCCFR: 4 seed x 60k ---------------------------------------------------
    for seed in MCCFR_SEEDS:
        t0 = time.perf_counter()
        prof, hist = L.run_mccfr_external(
            T, 60000, seed=seed, checkpoints={5000, 20000, 60000})
        wall = time.perf_counter() - t0
        nc = L.nashconv(T, prof)
        data["mccfr_seeds"][str(seed)] = dict(
            iterations=60000,
            wall_s=wall,
            nashconv_checkpoints={str(k): v for k, v in sorted(hist.items())},
            final_nashconv=nc,
            value=list(L.evaluate_profile(T, prof)),
        )
        out_path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        print(f"MCCFR seed={seed}: final={nc:.6f} wall={wall:.1f}s", flush=True)

    finals = [v["final_nashconv"] for v in data["mccfr_seeds"].values()]
    data["mccfr_summary"] = dict(
        n_seeds=len(finals),
        mean_final_nashconv=statistics.fmean(finals),
        sd_final_nashconv=statistics.stdev(finals),
        min_final_nashconv=min(finals),
        max_final_nashconv=max(finals),
    )
    out_path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print("MCCFR summary:", data["mccfr_summary"], flush=True)


if __name__ == "__main__":
    main()
