#!/usr/bin/env python3
"""Шаг 2: сравнение CFR / CFR+ / DCFR / LCFR / MCCFR на Leduc-3p.
Результат дописывается после каждого варианта (устойчиво к прерыванию).
python run_leduc3p.py --out ../04_results/leduc3p_cfr.json"""
import argparse, json, platform, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leduc3p_cfr as L

PLAN = [
    # (имя, метод, итерации, чекпоинты)
    ("CFR", "cfr", 1000, (100, 300, 1000)),
    ("CFR+", "cfrplus", 700, (100, 300, 700)),
    ("DCFR", "dcfr", 1000, (100, 300, 1000)),
    ("LCFR", "lcfr", 1000, (100, 300, 1000)),
    ("MCCFR-external", "mccfr", 300000, (5000, 20000, 60000, 300000)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--quick", action="store_true", help="короткий дымовой прогон")
    a = ap.parse_args()
    out_path = Path(a.out)

    T = L.build_leduc_3p()
    prof0 = L.uniform_profile(T)
    data = dict(
        game="Leduc-3p: 3 игрока, ранги J/Q/K x2 масти, анте 1, ставка 2, "
             "макс 2 рейза/раунд, борд между раундами, пара с бордом выигрывает",
        tree=T.stats(),
        uniform=dict(value=list(L.evaluate_profile(T, prof0)), nashconv=L.nashconv(T, prof0)),
        python=platform.python_version(),
        results={},
    )
    print("uniform:", data["uniform"], flush=True)
    out_path.write_text(json.dumps(data, indent=1), encoding="utf-8")

    for name, method, iters, checks in PLAN:
        if a.quick:
            iters = min(iters, 300)
            checks = tuple(min(c, iters) for c in checks)
        t0 = time.perf_counter()
        if method == "mccfr":
            prof, hist = L.run_mccfr_external(T, iters, seed=20261224, checkpoints=set(checks))
        else:
            prof, hist = L.run_full_cfr(T, method, iters, checkpoints=set(checks))
        wall = time.perf_counter() - t0
        val = L.evaluate_profile(T, prof)
        nc = L.nashconv(T, prof)
        data["results"][name] = dict(
            iterations=iters, wall_s=wall,
            nashconv_checkpoints={str(k): v for k, v in sorted(hist.items())},
            final_nashconv=nc, value=list(val),
        )
        out_path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        print(f"{name}: iters={iters} nashconv={nc:.6f} value={[round(x,4) for x in val]} "
              f"wall={wall:.1f}s checkpoints={ {k: round(v,4) for k,v in hist.items()} }",
              flush=True)
    print("DONE", a.out, flush=True)


if __name__ == "__main__":
    main()
