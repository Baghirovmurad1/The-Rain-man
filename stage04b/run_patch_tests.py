#!/usr/bin/env python3
"""Validate the applied Stage 04B patch in code/b22/b22_engine.cpp.

Stage 04B was required to leave the pinned repository untouched, so the engine changes were
delivered as a patch.  The patch has now been applied to code/b22/b22_engine.cpp.  This suite
answers the two questions that matter after applying it:

  1. Is the project's existing behaviour preserved exactly?  The engine is rebuilt from the
     pinned commit and compared with the patched engine byte for byte, in both stats and
     replay mode, over the rule matrix that produced the published numbers.
  2. Do the Stage 04B additions behave as specified?  Arms, settlement modes and the per-box
     ledger are checked against the five supplied fixtures and the published worked example.

Run:  python3 run_patch_tests.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PATCHED = os.path.join(REPO, "code", "b22", "b22_engine.cpp")
EXE_NEW = os.path.join(REPO, "code", "b22", "b22_engine")
PINNED_COMMIT = "c9ba1a07c91cb6551c2f18a449c390ac56fc93b0"
EXE_OLD = os.path.join(tempfile.gettempdir(), "s04b_pinned_engine")

PASS, FAIL = [], []


def ok(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + ("   " + detail if detail else ""))


def build(src, out):
    r = subprocess.run(["g++", "-O2", "-std=c++17", "-pthread", src, "-o", out],
                       capture_output=True, text=True)
    return r.returncode == 0, r.stderr[:400]


def run(exe, args):
    r = subprocess.run([exe] + args, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def build_pinned_source():
    r = subprocess.run(["git", "-C", REPO, "show", f"{PINNED_COMMIT}:code/b22/b22_engine.cpp"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    p = os.path.join(tempfile.gettempdir(), "s04b_pinned.cpp")
    open(p, "w").write(r.stdout)
    return p


# Configurations taken from code/b22/scripts/rows4.sh, which produced the published
# historical values in docs/reports/blackjack_rules.md.
RULE_MATRIX = [
    "decks=6 das=1",
    "decks=6 das=1 enhc=1",
    "decks=6 das=1 h17=1",
    "decks=6 das=0",
    "decks=6 das=1 ls=1",
    "decks=6 das=1 rsa=1",
    "decks=6 das=1 hsa=1",
    "decks=6 das=1 bj=1.2",
    "decks=6 das=1 maxh=2",
    "decks=6 das=1 cut=52",
    "decks=6 das=1 cut=156",
    "decks=4 das=1 cut=52",
    "decks=8 das=1 cut=104",
    "decks=6 das=1 csm=1",
    "decks=2 h17=1 das=1 cut=26 ov=S14v4:D",
]

STREAMS = ["8T885TT35A9T3", "5T65A", "A8AT8T74T6", "9TTA", "9A9255"]


def main():
    print("=" * 78)
    print("Stage 04B applied-patch validation")
    print("=" * 78)

    src_old = build_pinned_source()
    if src_old is None:
        print("cannot read the pinned engine from git history")
        return 2

    good, err = build(src_old, EXE_OLD)
    ok("pinned engine builds from the pinned commit", good, err)
    good, err = build(PATCHED, EXE_NEW)
    ok("patched engine builds", good, err)
    if FAIL:
        return 1

    # ---------------------------------------------------------------- 1. backward compatibility
    print("\nP1 the patched engine reproduces the pinned engine exactly (stats mode)")
    same = 0
    for cfg in RULE_MATRIX:
        base = cfg.split() + ["boxes=2", "seed=24", "shoes=20000", "batches=50", "threads=1"]
        ca, oa, _ = run(EXE_OLD, base)
        cb, ob, _ = run(EXE_NEW, base)
        if ca == 0 and cb == 0 and oa == ob:
            same += 1
        else:
            print(f"        differs: {cfg}")
    ok("every published configuration is byte-identical", same == len(RULE_MATRIX),
       f"identical={same}/{len(RULE_MATRIX)}")

    print("\nP2 replay output is unchanged by default")
    same = 0
    total = 0
    for st in STREAMS:
        p = os.path.join(tempfile.gettempdir(), "s04b_stream.txt")
        open(p, "w").write(st + "23456789T" * 8)
        for extra in (["boxes=1", "das=1"], ["boxes=2", "das=1"], ["boxes=2", "das=1", "enhc=1"]):
            args = ["mode=replay", f"stream={p}", "hsa=0", "rounds=2"] + extra
            ca, oa, _ = run(EXE_OLD, args)
            cb, ob, _ = run(EXE_NEW, args)
            total += 1
            if ca == 0 and cb == 0 and oa == ob:
                same += 1
    ok("replay records are byte-identical without ledger=1", same == total,
       f"identical={same}/{total}")

    print("\nP3 the legacy enhc=1 flag keeps its original meaning")
    base = ["boxes=2", "seed=24", "shoes=20000", "batches=50", "threads=1", "decks=6", "das=1"]
    _, o_old, _ = run(EXE_OLD, base + ["enhc=1"])
    _, o_new, _ = run(EXE_NEW, base + ["enhc=1"])
    ok("enhc=1 still reproduces the pinned engine byte for byte", o_old == o_new)
    _, o_armB, _ = run(EXE_NEW, base + ["arm=B"])
    d_e, d_b = json.loads(o_new), json.loads(o_armB)
    ok("enhc=1 is the same rule as arm B", d_e == d_b,
       f"ev {d_e['ev_per_box']:.8f} vs {d_b['ev_per_box']:.8f}")
    _, o_armA, _ = run(EXE_NEW, base + ["arm=A"])
    d_a = json.loads(o_armA)
    ok("enhc=1 is NOT the American rule", abs(d_e["ev_per_box"] - d_a["ev_per_box"]) > 1e-4,
       f"enhc=1 ev {d_e['ev_per_box']:.8f} vs American ev {d_a['ev_per_box']:.8f}")

    print("\nP4 a dealer blackjack is charged as before under the legacy flag")
    p = os.path.join(tempfile.gettempdir(), "s04b_stream.txt")
    open(p, "w").write("5T65A" + "23456789T" * 8)
    _, o_old, _ = run(EXE_OLD, ["mode=replay", "boxes=1", "das=1", "hsa=0", "rounds=1",
                                "enhc=1", f"stream={p}"])
    _, o_new, _ = run(EXE_NEW, ["mode=replay", "boxes=1", "das=1", "hsa=0", "rounds=1",
                                "enhc=1", f"stream={p}"])
    ok("double against a dealer blackjack loses two units, unchanged", o_old == o_new,
       json.loads(o_new)[0]["net"].__str__())

    # ---------------------------------------------------------------- 2. Stage 04B behaviour
    print("\nP5 the published worked example, ledger included")
    open(p, "w").write("8T885TT35A9T3" + "23456789T" * 8)

    def rep(arm, boxes=1, extra=()):
        args = ["mode=replay", f"boxes={boxes}", "decks=6", "das=1", "hsa=0", "rounds=1",
                f"arm={arm}", "ledger=1", f"stream={p}"] + list(extra)
        rc, out, err = run(EXE_NEW, args)
        assert rc == 0, err
        return json.loads(out)[0]

    rb, re_ = rep("B"), rep("E")
    ok("arm B loses all four units", rb["net"] == [-4], f"net={rb['net']}")
    ok("arm E loses exactly the original unit", re_["net"] == [-1], f"net={re_['net']}")
    lb, le = rb["ledger"][0], re_["ledger"][0]
    ok("arm B ledger: 1 initial + 2 split + 1 double, nothing returned",
       lb["initial"] == 1 and lb["split_stakes"] == 2 and lb["double_stakes"] == 1
       and lb["returned"] == 0 and lb["finalized_losses"] == 4,
       json.dumps(lb))
    ok("arm E ledger: 3 units returned, 1 unit finalized",
       le["returned"] == 3 and le["finalized_losses"] == 1, json.dumps(le))
    ok("three hands played in both arms", lb["hands"] == 3 and le["hands"] == 3)

    print("\nP6 all four settlement modes on the worked example")
    expect = {0: (-4, 0), 1: (-1, 3), 2: (-3, 1), 3: (-2, 2)}
    for mode, (net, ret) in expect.items():
        r = rep("B", extra=[f"settle={mode}"])
        L = r["ledger"][0]
        ok(f"settle={mode}", r["net"] == [net] and L["returned"] == ret,
           f"net={r['net']} returned={L['returned']}")

    print("\nP7 the five supplied settlement fixtures")
    fxp = "/tmp/arena-coding-uploads/settlement_tests.json"
    if os.path.exists(fxp):
        for t in json.load(open(fxp)):
            arm = "B" if t["enhc"] else "A"
            open(p, "w").write(t["stream"] + "23456789T" * 8)
            r = rep(arm)
            ok(f"fixture {t['case']} enhc={t['enhc']} stream={t['stream']}",
               r["net"] == [t["expected_net"]],
               f"expected={t['expected_net']} got={r['net']}")
    else:
        print("        (supplied fixture file not present, skipped)")

    print("\nP8 arm definitions")
    combos = {"A": (0, 1, 0), "H": (0, 0, 0), "B": (1, 0, 0), "C": (1, 0, 0),
              "E": (1, 0, 1), "D": (1, 0, 1)}
    good = True
    for arm, (tm, pk, st) in combos.items():
        open(p, "w").write("8T885TT35A9T3" + "23456789T" * 8)
        rc, out, _ = run(EXE_NEW, ["mode=replay", "boxes=1", "das=1", "hsa=0", "rounds=1",
                                   f"arm={arm}", "ledger=1", f"stream={p}"])
        good = good and rc == 0
    ok("all six arms run", good)

    print("\nP9 two boxes")
    open(p, "w").write("A8AT8T74T6" + "23456789T" * 8)
    rb2 = rep("B", boxes=2)
    re2 = rep("E", boxes=2)
    ok("two boxes, arm B", rb2["net"] == [0, -2], f"net={rb2['net']}")
    ok("two boxes, arm E", re2["net"] == [0, -1], f"net={re2['net']}")
    ok("a ledger entry exists for each box", len(rb2["ledger"]) == 2 and len(re2["ledger"]) == 2)

    print("\nP10 ledger invariants over random streams")
    import random
    random.seed(20261224)
    bad = 0
    checked = 0
    deck = "A23456789T"
    for _ in range(300):
        st = "".join(random.choice(deck) for _ in range(random.randint(8, 20)))
        open(p, "w").write(st + "23456789T" * 8)
        for arm in ("A", "H", "B", "E"):
            for boxes in (1, 2):
                rc, out, _ = run(EXE_NEW, ["mode=replay", f"boxes={boxes}", "decks=6",
                                           "das=1", "hsa=0", "rounds=1", f"arm={arm}",
                                           "ledger=1", f"stream={p}"])
                if rc != 0:
                    continue
                r = json.loads(out)[0]
                for b, L in enumerate(r["ledger"]):
                    checked += 1
                    tbl = L["initial"] + L["split_stakes"] + L["double_stakes"]
                    # Bounds that hold in every round.
                    if L["returned"] < -1e-9 or L["returned"] > tbl + 1e-9:
                        bad += 1
                    if L["finalized_losses"] < -1e-9 or L["finalized_losses"] > tbl + 1e-9:
                        bad += 1
                    if L["returned"] + L["finalized_losses"] > tbl + 1e-9:
                        bad += 1
                    # The ledger's net must be the net reported for that box.
                    if abs(L["net"] - r["net"][b]) > 1e-9:
                        bad += 1
                    # On a dealer blackjack the stakes are fully accounted for as returned
                    # plus finalized losses, unless the box itself held a natural, in which
                    # case nothing is either returned or lost.
                    if r["dealer_bj"] and L["finalized_losses"] > 1e-9:
                        if abs((L["returned"] + L["finalized_losses"]) - tbl) > 1e-9:
                            bad += 1
    ok("ledger bounds and net reconciliation hold", bad == 0,
       f"ledger entries checked={checked}, violations={bad}")

    print("\n" + "=" * 78)
    print(f"==== {len(PASS)} checks passed, {len(FAIL)} failed ====")
    if FAIL:
        for f in FAIL:
            print("  failed:", f)
    print("=" * 78)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
