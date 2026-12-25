#!/usr/bin/env python3
"""Stage 05: проверка воспроизводимости и контроль целостности результатов.

План этапа требует полной воспроизводимости: фиксированные seed, версии зависимостей,
SHA-256. Здесь это проверяется, а не декларируется.

Запуск:  python3 stage05/verify_reproducibility.py
"""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "stage05", "data")
sys.path.insert(0, os.path.join(ROOT, "stage05"))
import qmc  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 16), b""):
            h.update(blk)
    return h.hexdigest()


def check_qmc_determinism():
    """Повторный вызов генератора с тем же seed обязан дать побитово ту же выборку."""
    out = []
    for m in qmc.METHODS:
        a = qmc.sample(m, 256, 4, 777)
        b = qmc.sample(m, 256, 4, 777)
        out.append(dict(method=m, identical=bool(np.array_equal(a, b)),
                        max_abs_difference=float(np.max(np.abs(a - b)))))
    return out


def check_integrand_exactness():
    """Точные значения интегралов сверяются с независимым расчётом и с крупной выборкой."""
    out = []
    for d in (1, 2, 4, 8, 16):
        f, exactf = qmc.INTEGRANDS["smooth"]
        exact = exactf(d)
        # независимая проверка: интеграл произведения равен произведению интегралов
        c = 1.0 / np.sqrt(d)
        manual = float(np.prod([(np.exp(c * 1) - 1) / c] * d))
        rng = np.random.default_rng(4242 + d)
        mc = float(np.mean([f(rng.random((200000, d))).mean() for _ in range(20)]))
        out.append(dict(d=d, exact=exact, independent_formula=manual,
                        formula_abs_error=abs(exact - manual),
                        large_mc_estimate=mc, abs_difference_mc=abs(mc - exact)))
        # индикатор: точное значение 1/2 проверяется симметрией суммы равномерных
        g, gexactf = qmc.INTEGRANDS["indicator"]
        x = rng.random((400000, d))
        v = float(g(x).mean())
        out[-1].update(dict(indicator_exact=gexactf(d), indicator_large_mc=v,
                            indicator_abs_difference=abs(v - 0.5)))
    return out


def check_sos_dp_repeatable():
    """C++-программа детерминирована: повторный запуск даёт тот же вывод."""
    exe = os.path.join(ROOT, "stage05", "sos_dp")
    if not os.path.exists(exe):
        subprocess.run(["g++", "-O3", "-march=native", "-std=c++17", "sos_dp.cpp", "-o", "sos_dp"],
                       cwd=os.path.join(ROOT, "stage05"), check=True)
    a = subprocess.run([exe], capture_output=True, text=True).stdout
    b = subprocess.run([exe], capture_output=True, text=True).stdout
    # Вывод содержит измеренное время, поэтому побитовое совпадение всего вывода
    # невозможно и не требуется. Сравниваются только детерминированные величины.
    da, db = json.loads(a), json.loads(b)

    def det(d):
        out = {}
        for k, v in d.items():
            out[k] = {kk: vv for kk, vv in v.items() if not kk.startswith("seconds") and kk != "speedup"}
        return out

    return dict(whole_output_identical=a == b,
                whole_output_identical_note="не требуется: вывод содержит измеренное время",
                deterministic_fields_identical=det(da) == det(db),
                deterministic_fields=det(da))


def main():
    res = dict(step="проверка воспроизводимости Stage 05")
    res["sampler_determinism"] = check_qmc_determinism()
    res["integrand_exactness"] = check_integrand_exactness()
    res["sos_dp_repeatable"] = check_sos_dp_repeatable()
    files = {}
    for fn in sorted(os.listdir(DATA)):
        p = os.path.join(DATA, fn)
        if os.path.isfile(p):
            files[fn] = dict(sha256=sha256(p), bytes=os.path.getsize(p))
    res["result_files"] = files
    src = {}
    for fn in sorted(os.listdir(os.path.join(ROOT, "stage05"))):
        p = os.path.join(ROOT, "stage05", fn)
        if os.path.isfile(p) and fn.endswith((".py", ".cpp", ".json")):
            src[fn] = sha256(p)
    res["source_files_sha256"] = src
    res["all_samplers_deterministic"] = all(x["identical"] for x in res["sampler_determinism"])
    res["integrand_formulas_agree"] = all(x["formula_abs_error"] < 1e-12 for x in res["integrand_exactness"])

    out = os.path.join(DATA, "reproducibility_check.json")
    with open(out, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("все генераторы детерминированы:", res["all_samplers_deterministic"])
    print("аналитические формулы интегралов совпадают:", res["integrand_formulas_agree"])
    print("SOS DP: детерминированные поля совпадают:", res["sos_dp_repeatable"]["deterministic_fields_identical"])
    for x in res["integrand_exactness"]:
        print("  d=%2d  точное %.12f  крупная MC %.6f  |разн.| %.2e | индикатор: крупная MC %.5f |разн.| %.2e"
              % (x["d"], x["exact"], x["large_mc_estimate"], x["abs_difference_mc"],
                 x["indicator_large_mc"], x["indicator_abs_difference"]))
    print("wrote", out)


if __name__ == "__main__":
    main()
