#!/usr/bin/env python3
"""B22 tranche: paired rerun NDAS vs NDAS-with-DAS-pairs (Stage 04, task 4).

Knowledge card B22 (status "противоречие"): Wizard of Odds variance table
gives var=1.295, cov=0.478 for 6D S17 NDAS, outside the intervals of the
published-table NDAS run (var 1.2874, cov 0.4736).  The existing Desktop
comparison (04_results/b22_external_engine_comparison.md) already found
that splitting pairs by the DAS table under NDAS rules reproduces the
WoO moments to the third digit at ~10^8 rounds.  This tranche repeats
that paired comparison at smoke scale with b22_engine directly:

  base_ndas       6D S17 NDAS, published (NDAS) pair table
  ndas_daspairs   same rules/seed/shoes + ov=DASPAIRS overrides
                  (P2v2:P,P2v3:P,P3v2:P,P3v3:P,P4v5:P,P4v6:P,P6v2:P)
  das_control     6D S17 DAS LS RSA (the WoO DAS row: ev -0.00281,
                  var 1.303, cov 0.479) as engine sanity control

Same seed for the two NDAS runs (paired shoes until card consumption
diverges).  EV is reported but not judged against WoO: WoO cut-card depth
is unpublished and EV depends on it (see existing comparison report).
B22's card status is NOT changed by this script; the tranche verdict
(lives in STAGE04_TRANCHE1_REPORT.md) is: gap replicates, DAS-pairs
explanation reproduces moments within jackknife SE at smoke scale,
WoO confirmation still outstanding -> contradiction narrowed, not closed.

Usage: python b22_ndas_check.py OUT.json [--shoes 20000] [--seed 21]
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGINE_SRC = ROOT / "Desktop_organized_supplement/03_code/b22_engine.cpp"
DASPAIRS = "P2v2:P,P2v3:P,P3v2:P,P3v3:P,P4v5:P,P4v6:P,P6v2:P"
WOO_NDAS = dict(ev=-0.00573, var=1.295, cov=0.478)
WOO_DAS = dict(ev=-0.00281, var=1.303, cov=0.479)


def build_engine(tmp):
    exe = os.path.join(tmp, "b22_engine")
    subprocess.run(["g++", "-O3", "-std=c++17", "-pthread", str(ENGINE_SRC), "-o", exe],
                   check=True, capture_output=True, text=True)
    return exe


def run_engine(exe, shoes, seed, **kw):
    args = [exe, "decks=6", "cut=78", "boxes=2", f"shoes={shoes}", f"seed={seed}",
            "threads=4", "batches=12"]
    args += [f"{k}={v}" for k, v in kw.items()]
    out = subprocess.run(args, check=True, capture_output=True, text=True).stdout
    line = out.strip().splitlines()[0]
    return json.loads(line)


def slim(r):
    keys = ("ev_per_box", "se_ev", "var_box", "se_var", "cov_boxes", "se_cov",
            "shoes", "rounds", "seed", "das", "overrides")
    return {k: r.get(k) for k in keys}


def run(shoes=20000, seed=21):
    if shutil.which("g++") is None:
        raise RuntimeError("g++ required")
    with tempfile.TemporaryDirectory() as tmp:
        exe = build_engine(tmp)
        common = dict(h17=0, ls=0, rsa=0)
        base = run_engine(exe, shoes, seed, das=0, **common)
        pairs = run_engine(exe, shoes, seed, das=0, ov=DASPAIRS, **common)
        das = run_engine(exe, shoes, seed, das=1, h17=0, ls=1, rsa=1)
    res = dict(shoes_per_config=shoes, seed=seed,
               base_ndas=slim(base), ndas_daspairs=slim(pairs), das_control=slim(das),
               woo_ndas=WOO_NDAS, woo_das=WOO_DAS)
    res["deltas_vs_woo_ndas"] = {
        name: dict(d_ev=c["ev_per_box"] - WOO_NDAS["ev"],
                   d_var=c["var_box"] - WOO_NDAS["var"],
                   d_cov=c["cov_boxes"] - WOO_NDAS["cov"])
        for name, c in (("base_ndas", res["base_ndas"]), ("ndas_daspairs", res["ndas_daspairs"]))}
    res["paired_delta_daspairs_minus_base"] = dict(
        d_ev=res["ndas_daspairs"]["ev_per_box"] - res["base_ndas"]["ev_per_box"],
        d_var=res["ndas_daspairs"]["var_box"] - res["base_ndas"]["var_box"],
        d_cov=res["ndas_daspairs"]["cov_boxes"] - res["base_ndas"]["cov_boxes"])
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--shoes", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=21)
    a = ap.parse_args()
    res = run(a.shoes, a.seed)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    for name in ("base_ndas", "ndas_daspairs", "das_control"):
        c = res[name]
        print(f"{name}: ev={c['ev_per_box']:.5f}±{c['se_ev']:.5f} "
              f"var={c['var_box']:.4f}±{c['se_var']:.4f} cov={c['cov_boxes']:.4f}±{c['se_cov']:.4f} "
              f"rounds={c['rounds']:.0f}")


if __name__ == "__main__":
    main()
