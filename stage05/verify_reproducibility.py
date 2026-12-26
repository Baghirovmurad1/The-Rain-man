#!/usr/bin/env python3
"""Read-only check. Print the current run as JSON on stdout."""
import argparse
import json
import math
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import scipy

if __package__:
    from . import qmc
    from .generate_checksums import GROUPS, MANIFEST, ROOT, fingerprint
else:
    import qmc
    from generate_checksums import GROUPS, MANIFEST, ROOT, fingerprint


def verify_engine_manifests(root):
    """Redundant current-source digests must agree even after an outer rehash."""
    engine_path = root / "stage04b/data/engine_manifest.json"
    rule_path = root / "stage04b/data/rule_manifest.json"
    engines = json.loads(engine_path.read_text(encoding="utf-8"))
    rules = json.loads(rule_path.read_text(encoding="utf-8"))
    sources = {
        "production": "code/b22/b22_engine.cpp",
        "cpp_reference": "stage04b/s04b_engine.cpp",
        "python_reference": "stage04b/reference.py",
        "historical": "code/b22/stage04b/pinned/code/b22/b22_engine.cpp",
    }
    rule_keys = {
        "production": "production_sha256",
        "cpp_reference": "s04b_engine.cpp_sha256",
        "python_reference": "reference_py_sha256",
    }
    errors = []
    for role, source in sources.items():
        actual = fingerprint(root / source, "related_files_sha256")
        record = engines.get(role, {})
        if record.get("source") != source or record.get("sha256") != actual:
            errors.append(f"{engine_path}: {role} source or SHA-256 mismatch")
        if role in rule_keys and rules.get("built_from", {}).get(rule_keys[role]) != actual:
            errors.append(f"{rule_path}: built_from.{rule_keys[role]} SHA-256 mismatch")
    if engines.get("historical", {}).get("commit") != "c9ba1a07c91cb6551c2f18a449c390ac56fc93b0":
        errors.append(f"{engine_path}: historical commit mismatch")
    if errors:
        raise ValueError("\n".join(errors))


def verify_checksums(root=ROOT):
    snapshot = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    errors = []
    if snapshot.get("version") != 2 or set(snapshot) != set(GROUPS) | {"version"}:
        errors.append(f"{MANIFEST}: unexpected manifest schema")
    for group, (folder, names) in GROUPS.items():
        records = snapshot.get(group, {})
        for name in sorted(set(records) - set(names)):
            errors.append(f"{Path(folder) / name}: unexpected entry")
        for name in names:
            path = root / folder / name
            if name not in records:
                errors.append(f"{path}: missing manifest entry")
            elif not path.is_file():
                errors.append(f"{path}: missing file")
            elif fingerprint(path, group) != records[name]:
                errors.append(f"{path}: SHA-256 or size mismatch")
    if errors:
        raise ValueError("\n".join(errors))
    verify_engine_manifests(root)
    return sum(len(names) for _, names in GROUPS.values())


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
        manual = (math.expm1(c) / c) ** d
        rng = np.random.default_rng(4242 + d)
        mc = float(np.mean([f(rng.random((200000, d))).mean() for _ in range(20)]))
        variance = (math.expm1(2 * c) / (2 * c)) ** d - manual ** 2
        out.append(dict(d=d, exact=exact, independent_formula=manual,
                        mc_se=math.sqrt(variance / 4000000),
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
    with tempfile.TemporaryDirectory(prefix="sos-check-") as work:
        exe = Path(work) / "sos_dp"
        subprocess.run(["g++", "-O3", "-std=c++17", ROOT / "stage05/sos_dp.cpp", "-o", exe],
                       check=True)
        a = subprocess.check_output([exe], text=True)
        b = subprocess.check_output([exe], text=True)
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checksums-only", action="store_true")
    args = parser.parse_args()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    report = dict(commit=commit.stdout.strip() or "source archive", python=platform.python_version(),
                  numpy=np.__version__, scipy=scipy.__version__, files_verified=verify_checksums())
    if args.checksums_only:
        print(json.dumps(report))
        return
    samplers = check_qmc_determinism()
    integrals = check_integrand_exactness()
    sos = check_sos_dp_repeatable()
    data = sos["deterministic_fields"]
    poker = data["poker_application"]
    checks = {
        "samplers": all(x["identical"] for x in samplers),
        "integrals": all(x["formula_abs_error"] < 1e-12 and x["indicator_exact"] == 0.5
                         for x in integrals),
        "mc_six_se": all(x["abs_difference_mc"] < 6 * x["mc_se"]
                         and x["indicator_abs_difference"] < 3 / math.sqrt(400000)
                         for x in integrals),
        "sos_repeat": sos["deterministic_fields_identical"],
        "sos_sizes": all(data[f"N{n}"]["states"] == 2 ** n for n in (4, 13, 20)),
        "sos_brute": all(0 <= data[key]["max_abs_error_vs_bruteforce"] < 1e-9
                         and 0 <= data[key]["or_convolution_error"] < 1e-6 for key in ("N4", "N13")),
        "poker": poker["combos_by_sos"] == poker["combos_by_bruteforce"] == math.comb(45, 2),
    }
    report.update(checks=checks, samplers=samplers, integrals=integrals, sos=sos)
    print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    if not all(checks.values()):
        raise SystemExit(f"Failed checks: {[k for k, v in checks.items() if not v]}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
