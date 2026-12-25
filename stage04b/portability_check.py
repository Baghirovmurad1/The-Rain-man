#!/usr/bin/env python3
"""Portability check for the B15 card-counting comparison on independently generated shoes.

The supplied Stage 04 verification package (verify_stage04.py) re-uses the archived
aggregate files cnt_*.json and states in its own documentation that checking whether the
conclusions carry over to new data would require an independent generation of shoes.
This script does exactly that.

Fresh data is produced with the project engine `mode=count`, whose output format is
identical to the archived files, using seeds that were never used before. The estimator
itself is NOT reimplemented: fit, score and estimates are imported from the supplied
verify_stage04 module, so the arithmetic is the same and only the data differs.

For every scenario, every bet ramp and every independent replication it records the SCORE
of Hi-Lo and Wong Halves, their difference, both standard errors and the difference in
units of the refitted error, and then asks the two questions the archive asked:
  - is the SCORE difference positive (Wong Halves above Hi-Lo)?
  - does it exceed seven standard errors of the refitted estimator?

Run:
  python3 portability_check.py --shoes 1000000 --batches 40 --replications 2
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
ENGINE = os.path.join(REPO, "code", "b22", "b22_engine")
REPLICATION = os.path.join(HERE, "replication")

# The five scenarios of the archived B15 table: decks, h17, das, cut_cards, label.
SCENARIOS = [
    dict(decks=2, h17=1, das=1, cut=26, label="2D H17 DAS NS"),
    dict(decks=6, h17=1, das=1, cut=78, label="6D H17 DAS NS"),
    dict(decks=6, h17=0, das=1, cut=52, label="6D S17 DAS NS"),
    dict(decks=6, h17=0, das=1, cut=78, label="6D S17 DAS NS"),
    dict(decks=8, h17=1, das=1, cut=104, label="8D H17 DAS NS"),
]
RAMPS = [(8, False), (12, False), (16, False), (12, True)]
NAMES = ["Hi-Lo", "Wong Halves"]


def load_supplied():
    """Import the supplied estimator so the arithmetic is identical to the archived run."""
    path = os.path.join(REPLICATION, "verify_stage04.py")
    if not os.path.exists(path):
        raise SystemExit("supplied verify_stage04.py not found in " + REPLICATION)
    spec = importlib.util.spec_from_file_location("verify_stage04", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def generate(sc, shoes, batches, seed, threads):
    cmd = [ENGINE, "mode=count", "boxes=1", f"decks={sc['decks']}", f"h17={sc['h17']}",
           f"das={sc['das']}", "ls=0", "rsa=0", f"cut={sc['cut']}",
           f"shoes={shoes}", f"batches={batches}", f"threads={threads}", f"seed={seed}"]
    out = subprocess.check_output(cmd, text=True)
    return json.loads(out)


def arrays(d, batches):
    """Two arrays of shape (batches, 121, 3) for Hi-Lo and Wong Halves."""
    import numpy as np
    a = np.zeros((2, d["batches"], 121, 3))
    for i, name in enumerate(NAMES):
        m = d["systems"].index(name)
        for j, batch in enumerate(d["data"]):
            for index, n, s, q in batch[m]:
                a[i, j, index - d["bin_offset"]] = [n, s, q]
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shoes", type=int, default=1000000)
    ap.add_argument("--batches", type=int, default=40)
    ap.add_argument("--replications", type=int, default=2)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--seed-base", type=int, default=77000)
    ap.add_argument("--out", default=os.path.join(HERE, "data", "portability_check.json"))
    a = ap.parse_args()

    v = load_supplied()
    import math
    rows = []
    rep = 0
    for si, sc in enumerate(SCENARIOS):
        for r in range(a.replications):
            seed = a.seed_base + si * 100 + r
            rep += 1
            print(f"[{rep}/{len(SCENARIOS) * a.replications}] {sc['label']} cut={sc['cut']} "
                  f"replication {r + 1}, seed {seed}: generating {a.shoes} shoes ...",
                  flush=True)
            d = generate(sc, a.shoes, a.batches, seed, a.threads)
            assert d["batches"] == len(d["data"]) == a.batches
            arr = arrays(d, a.batches)
            assert (arr[0].sum(axis=1) == arr[1].sum(axis=1)).all()
            for cap, skip in RAMPS:
                spread = "back-count 0/1-12" if skip else f"1-{cap}"
                h, ha = v.estimates(arr[0], cap, skip)
                w, wa = v.estimates(arr[1], cap, skip)
                diff = w - h
                frozen, refit = (wa - ha).std(axis=1) * math.sqrt(d["batches"] - 1)
                rows.append(dict(scenario=sc["label"], cut_cards=sc["cut"],
                                 decks=sc["decks"], penetration=round(1 - sc["cut"] / 52 / sc["decks"], 4),
                                 replication=r + 1, seed=seed, spread=spread,
                                 shoes=d["shoes"], batches=d["batches"],
                                 rounds=int(arr[0, :, :, 0].sum()),
                                 score_hi_lo=h, score_halves=w, delta=diff,
                                 se_fixed=float(frozen), se_refitted=float(refit),
                                 ratio_fixed=diff / frozen if frozen else float("nan"),
                                 ratio_refitted=diff / refit if refit else float("nan"),
                                 positive=bool(diff > 0),
                                 above_seven=bool(refit and diff / refit >= 7)))
                print(f"      {spread:18s} SCORE Hi-Lo {h:8.3f}  Wong {w:8.3f}  "
                      f"delta {diff:+7.3f}  ratio_refitted {rows[-1]['ratio_refitted']:6.2f}",
                      flush=True)

    n = len(rows)
    pos = sum(x["positive"] for x in rows)
    seven = sum(x["above_seven"] for x in rows)
    summary = dict(
        what="B15 card-counting comparison re-run on independently generated shoes",
        why="the supplied verification package states that checking whether its conclusions "
            "carry over to new data requires an independent generation of shoes",
        engine=ENGINE,
        estimator="fit/score/estimates imported from the supplied verify_stage04.py, so the "
                  "arithmetic is identical and only the data differs",
        shoes_per_replication=a.shoes, batches=a.batches, replications=a.replications,
        comparisons=n, positive_differences=pos, above_seven_errors=seven,
        min_ratio_refitted=min(x["ratio_refitted"] for x in rows),
        max_ratio_refitted=max(x["ratio_refitted"] for x in rows),
        rows=rows)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(summary, open(a.out, "w"), indent=1)
    print()
    print(f"comparisons: {n}   positive differences: {pos}   above seven errors: {seven}")
    print(f"ratio_refitted range: {summary['min_ratio_refitted']:.2f} .. "
          f"{summary['max_ratio_refitted']:.2f}")
    print("written:", a.out)


if __name__ == "__main__":
    main()
