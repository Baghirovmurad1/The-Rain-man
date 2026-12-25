#!/usr/bin/env python3
"""Crossed-policy evaluations.

The specification requires that crossed-policy evaluations be added if interactions
matter.  The rule dimension (settlement against a dealer blackjack) and the policy
dimension (which basic-strategy table the player uses) are crossed completely:

    rules   : ENHC (no hole card, all wagers exposed)  = arm B settlement
              OBO  (no hole card, strict original bet) = arm E settlement
    policy  : american_reference    the reference chart, no deviations
              derived_enhc          the deviations measured for the ENHC rules
              derived_obo           the deviations measured for the OBO rules

All six cells are played on the SAME paired shoe batches, so the interaction
    (ENHC rules, derived_enhc) - (ENHC rules, american) - [(OBO rules, derived_enhc) - (OBO rules, american)]
is estimable with the pairing intact.

The contrast "adaptation under ENHC" is cell (ENHC rules, derived_enhc) minus
(ENHC rules, american); "adaptation under OBO" is (OBO rules, derived_obo) minus
(OBO rules, american); the interaction is the difference of the two adaptation gains
evaluated at the same policy.

Usage: python3 run_crossed.py --boxes 1 --shoes 6000000 --batches 200 --seed 20261230
"""
import argparse, csv, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(os.path.dirname(HERE), "code", "b22", "b22_engine")
DATA = os.path.join(HERE, "data")

CELLS = [
    # (label, arm whose timing/peek/settlement we use, policy file or None)
    ("ENHC_rules__american_policy", "B", None),
    ("ENHC_rules__derived_enhc_policy", "B", "derived_enhc"),
    ("ENHC_rules__derived_obo_policy", "B", "derived_obo"),
    ("OBO_rules__american_policy", "E", None),
    ("OBO_rules__derived_enhc_policy", "E", "derived_enhc"),
    ("OBO_rules__derived_obo_policy", "E", "derived_obo"),
]

def policy_file(kind, boxes):
    if kind is None:
        return None
    arm = "B" if kind == "derived_enhc" else "E"
    p = os.path.join(HERE, f"policy_cells_{arm}_b{boxes}.json")
    if not os.path.exists(p):
        raise SystemExit(f"missing derived policy evidence: {p}")
    d = json.load(open(p))
    return d["override_string"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boxes", type=int, required=True)
    ap.add_argument("--shoes", type=int, required=True)
    ap.add_argument("--batches", type=int, default=200)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--threads", type=int, default=2)
    a = ap.parse_args()

    # The engine's paired mode applies one policy file per arm name, and an override
    # string is global, so each cell is run as its own paired pair against a common
    # reference arm "A" on identical shoes.  Pairing with a shared anchor keeps every
    # cell on the same shoe stream, so differences between cells remain paired.
    out = {"boxes": a.boxes, "shoes": a.shoes, "batches": a.batches, "seed": a.seed,
           "cells": {}, "rules": {}}
    os.makedirs(DATA, exist_ok=True)
    for label, arm, polkind in CELLS:
        ov = policy_file(polkind, a.boxes)
        cmd = [EXE, "mode=paired", f"arms={arm},A", f"boxes={a.boxes}", "decks=6", "das=1",
               "cut=78", f"shoes={a.shoes}", f"batches={a.batches}", f"threads={a.threads}",
               f"seed={a.seed}"]
        if ov:
            cmd.append("ov=" + ov)
        t0 = time.time()
        txt = subprocess.check_output(cmd, text=True)
        recs = [json.loads(l) for l in txt.splitlines() if l.strip()]
        armrecs = {r["arm"]: r for r in recs if r["kind"] == "arm"}
        batchrecs = [r for r in recs if r["kind"] == "batch"]
        out["cells"][label] = dict(rules_arm=arm, policy=polkind or "american_reference",
                                   override_string=ov or "", command=" ".join(cmd),
                                   wall_seconds=round(time.time() - t0, 1),
                                   arm_record=armrecs[arm], anchor_A=armrecs["A"],
                                   batches=batchrecs)
        r = armrecs[arm]
        print(f"  {label:34s} ev/stake={r['ev_per_stake_pct']:+.5f}%  stakes={r['original_stakes']:.0f}", flush=True)
    # paired contrasts between cells, using the shared anchor A to stay on the same shoes
    def ratio(cell, which):
        b = out["cells"][cell]["batches"]
        num = sum(x[f"{which}_net"] for x in b); den = sum(x[f"{which}_stakes"] for x in b)
        return 100.0 * num / den
    c = {lab: ratio(lab, out["cells"][lab]["rules_arm"]) for lab, _, _ in CELLS}
    out["cell_ev_pct"] = c
    out["contrasts"] = {
        "adaptation_under_ENHC (derived_enhc - american)":
            c["ENHC_rules__derived_enhc_policy"] - c["ENHC_rules__american_policy"],
        "adaptation_under_OBO (derived_obo - american)":
            c["OBO_rules__derived_obo_policy"] - c["OBO_rules__american_policy"],
        "crossed_adaptation_under_OBO (derived_enhc - american, under OBO rules)":
            c["OBO_rules__derived_enhc_policy"] - c["OBO_rules__american_policy"],
        "settlement_effect_under_american_policy (OBO rules - ENHC rules)":
            c["OBO_rules__american_policy"] - c["ENHC_rules__american_policy"],
        "settlement_effect_under_derived_enhc_policy (OBO rules - ENHC rules)":
            c["OBO_rules__derived_enhc_policy"] - c["ENHC_rules__derived_enhc_policy"],
        "settlement_effect_under_derived_obo_policy (OBO rules - ENHC rules)":
            c["OBO_rules__derived_obo_policy"] - c["ENHC_rules__derived_obo_policy"],
    }
    out["interaction"] = (
        (c["ENHC_rules__derived_enhc_policy"] - c["ENHC_rules__american_policy"])
        - (c["OBO_rules__derived_enhc_policy"] - c["OBO_rules__american_policy"]))
    out["interaction_definition"] = ("[adaptation gain of the derived ENHC policy under ENHC rules] "
                                     "minus [adaptation gain of the same policy under OBO rules], in percentage points")
    path = os.path.join(DATA, f"crossed_boxes{a.boxes}.json")
    json.dump(out, open(path, "w"), indent=1)
    print("\ncontrasts (pp):")
    for k, v in out["contrasts"].items():
        print(f"  {k}: {v:+.5f}")
    print(f"  interaction: {out['interaction']:+.5f}")
    print("wrote", path)

if __name__ == "__main__":
    main()
