#!/usr/bin/env python3
"""Stage 04B main experiment driver.

Runs every arm on FRESH INDEPENDENT batches of shuffled shoes, PAIRED ACROSS ARMS:
for each batch and each shoe a single six-deck sequence is materialised once and every
arm replays that identical sequence from position zero, aligned at the shoe boundary.

Outputs per (boxes, experiment):
  data/paired_<name>.json      arm totals + per-batch totals + ledger aggregates
  data/paired_<name>_batches.csv   one row per batch (paired totals per arm)

Usage:
  python3 run_experiment.py --name main_b1 --boxes 1 --arms A,H,B,E,C,D --shoes 4000000 --batches 200 --seed 84001
"""
import argparse, json, os, subprocess, sys, time, csv
HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "s04b_engine")
DATA = os.path.join(HERE, "data")
POL = {"C": os.path.join(HERE, "policy_enhc_derived.json"),
       "D": os.path.join(HERE, "policy_obo_derived.json")}

def arm_polfiles(arms):
    """Policy files for the derived-policy arms; other arms use the American chart."""
    polC = POL["C"] if os.path.exists(POL["C"]) else os.path.join(HERE, "policy_enhc.json")
    polD = POL["D"] if os.path.exists(POL["D"]) else os.path.join(HERE, "policy_obo.json")
    return polC, polD

def run_paired(name, boxes, arms, shoes, batches, seed, threads=2, cut=78, extra=None):
    polC, polD = arm_polfiles(arms)
    cmd = [EXE, "mode=paired", f"arms={','.join(arms)}", f"boxes={boxes}", "decks=6", "das=1",
           f"cut={cut}", f"shoes={shoes}", f"batches={batches}", f"threads={threads}", f"seed={seed}",
           f"polC={polC}", f"polD={polD}"]
    if extra: cmd += extra
    t0 = time.time()
    out = subprocess.check_output(cmd, text=True)
    dt = time.time() - t0
    recs = [json.loads(l) for l in out.splitlines() if l.strip()]
    armrecs = [r for r in recs if r["kind"] == "arm"]
    batchrecs = [r for r in recs if r["kind"] == "batch"]
    meta = dict(name=name, boxes=boxes, arms=arms, shoes=shoes, batches=batches, seed=seed,
                cut_cards=cut, threads=threads, wall_seconds=round(dt, 2),
                polC=polC, polD=polD, command=" ".join(cmd),
                rules=dict(decks=6, h17=0, das=1, ls=0, rsa=0, hsa=0, max_hands=4, cut_cards=cut,
                           natural_payout=1.5, surrender="none", insurance="none",
                           one_card_to_split_aces=True, resplit_aces=False))
    res = dict(meta=meta, arms=armrecs, batches=batchrecs)
    os.makedirs(DATA, exist_ok=True)
    json.dump(res, open(os.path.join(DATA, f"paired_{name}.json"), "w"), indent=1)
    # paired aggregate CSV: one row per batch with per-arm totals
    if batchrecs:
        keys = [k for k in batchrecs[0].keys()]
        with open(os.path.join(DATA, f"paired_{name}_batches.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(batchrecs)
    for a in armrecs:
        print(f"  {a['arm']}: ev/stake = {a['ev_per_stake_pct']:+.5f}%  stakes={a['original_stakes']:.0f} "
              f"rounds={a['rounds']:.0f} split={a['led_split']:.0f} dbl={a['led_dbl']:.0f} "
              f"returned={a['led_returned']:.0f}", flush=True)
    print(f"  [{name}] {shoes} shoes x {batches} batches in {dt:.1f}s", flush=True)
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--boxes", type=int, required=True)
    ap.add_argument("--arms", default="A,H,B,E,C,D")
    ap.add_argument("--shoes", type=int, required=True)
    ap.add_argument("--batches", type=int, default=200)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--cut", type=int, default=78)
    ap.add_argument("--exe", default=None,
                    help="engine binary; defaults to s04b_engine. The project core "
                         "code/b22/b22_engine supports the same modes and produces "
                         "byte-identical output.")
    a = ap.parse_args()
    if a.exe:
        global EXE
        EXE = a.exe
    arms = [x.strip() for x in a.arms.split(",") if x.strip()]
    run_paired(a.name, a.boxes, arms, a.shoes, a.batches, a.seed, a.threads, a.cut)

if __name__ == "__main__":
    main()
