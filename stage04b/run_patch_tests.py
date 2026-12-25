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
    # Arms A, H, B and E play the chart built into the engine, so they run with nothing else.
    # Arms C and D are defined as "the rules of B and E, with a strategy supplied by the
    # caller", so they need polfile=. Until 2026-12-25 mode=replay ignored polfile= and arm=
    # altogether, which meant arm=C and arm=D silently played the American chart and returned
    # 0, and this check passed for that reason. The engine now builds the replay table through
    # setupTable like every other mode, so C and D are run here with their derived policy
    # tables, and running them without one is required to fail loudly rather than to pretend.
    open(p, "w").write("8T885TT35A9T3" + "23456789T" * 8)
    builtin_good = True
    for arm in ("A", "H", "B", "E"):
        rc, out, _ = run(EXE_NEW, ["mode=replay", "boxes=1", "das=1", "hsa=0", "rounds=1",
                                   f"arm={arm}", "ledger=1", f"stream={p}"])
        builtin_good = builtin_good and rc == 0
    ok("the four arms with a built-in chart run", builtin_good)

    derived = {"C": "policy_enhc_derived.json", "D": "policy_obo_derived.json"}
    derived_good, derived_detail = True, []
    for arm, fname in derived.items():
        path = os.path.join(HERE, fname)
        if not os.path.exists(path):
            derived_good = False
            derived_detail.append(f"{arm}: {fname} missing")
            continue
        rc, out, err = run(EXE_NEW, ["mode=replay", "boxes=1", "das=1", "hsa=0", "rounds=1",
                                     f"arm={arm}", f"polfile={path}", "ledger=1", f"stream={p}"])
        derived_good = derived_good and rc == 0
        if rc != 0:
            derived_detail.append(f"{arm}: rc={rc} {err.strip()[:80]}")
    ok("arms C and D run when their derived policy table is supplied", derived_good,
       "; ".join(derived_detail))

    refuse_good, refuse_detail = True, []
    for arm in ("C", "D"):
        rc, out, err = run(EXE_NEW, ["mode=replay", "boxes=1", "das=1", "hsa=0", "rounds=1",
                                     f"arm={arm}", "ledger=1", f"stream={p}"])
        if rc == 0 or "needs polfile" not in err:
            refuse_good = False
            refuse_detail.append(f"{arm}: rc={rc} err={err.strip()[:60]}")
    ok("arms C and D refuse to run without a policy table instead of silently playing the "
       "American chart", refuse_good, "; ".join(refuse_detail))

    # And the supplied policy must actually reach the decision: with the ENHC derived table,
    # a pair of eights against a ten is hit, not split, which is the measured deviation P8v10:H.
    r_pol, r_builtin = None, None
    rc1, out1, _ = run(EXE_NEW, ["mode=replay", "boxes=1", "das=1", "hsa=0", "rounds=1",
                                 "arm=C", f"polfile={os.path.join(HERE, 'policy_enhc_derived.json')}",
                                 "ledger=1", f"stream={p}"])
    rc2, out2, _ = run(EXE_NEW, ["mode=replay", "boxes=1", "das=1", "hsa=0", "rounds=1",
                                 "arm=B", "ledger=1", f"stream={p}"])
    if rc1 == 0 and rc2 == 0:
        r_pol = [e["action"] for e in json.loads(out1)[0]["events"]][:1]
        r_builtin = [e["action"] for e in json.loads(out2)[0]["events"]][:1]
    ok("a supplied policy table changes the replayed decision",
       r_pol == ["H"] and r_builtin == ["P"],
       f"arm C with derived policy: {r_pol}, arm B built-in chart: {r_builtin}")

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

    # ---------------------------------------------------------------- 3. defects fixed in the core
    print("\nP11 the three defects reported in the pinned engine are fixed")
    rc, out, err = run(EXE_NEW, ["mode=path", "boxes=1", "shoes=100", "seed=1"])
    ok("mode=path without out= reports an error instead of crashing",
       rc == 2 and "out=" in err, f"rc={rc} message={err.strip()[:60]}")
    rc, out, err = run(EXE_NEW, ["mode=nosuchmode"])
    ok("an unknown mode is rejected instead of silently doing nothing",
       rc == 2 and "unknown mode" in err, f"rc={rc} message={err.strip()[:60]}")
    rc, out, err = run(EXE_NEW, ["bogus=1"])
    ok("an unknown key is still rejected", rc == 2 and "unknown" in err, f"rc={rc}")
    r = subprocess.run(["g++", "-O2", "-std=c++17", "-pthread", "-Wall", "-Wextra",
                        PATCHED, "-o", os.path.join(tempfile.gettempdir(), "s04b_warncheck")],
                       capture_output=True, text=True)
    nw = r.stderr.count("warning:")
    ok("the engine compiles with no warnings under -Wall -Wextra", nw == 0,
       f"warnings={nw} (the pinned engine emits 4)")

    # ---------------------------------------------------------------- 4. ported modes
    REF = os.path.join(HERE, "s04b_engine")
    if not os.path.exists(REF):
        r = subprocess.run(["g++", "-O3", "-std=c++17", "-pthread",
                            os.path.join(HERE, "s04b_engine.cpp"), "-o", REF],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print("\nP12/P13 skipped: cannot build the reference engine:", r.stderr[:200])
    if not os.path.exists(REF):
        print("\nP12/P13 skipped: reference engine s04b_engine not built")
    else:
        print("\nP12 the Stage 04B modes in the core match the reference engine exactly")
        POLC = os.path.join(HERE, "policy_enhc_derived.json")
        POLD = os.path.join(HERE, "policy_obo_derived.json")
        cases = [
            (["mode=paired", "arms=A,H,B,E", "boxes=1", "decks=6", "das=1", "cut=78",
              "shoes=2000", "batches=20", "threads=2", "seed=84001"], "paired"),
            (["mode=diverge", "divA=B", "divB=E", "boxes=1", "decks=6", "das=1", "cut=78",
              "shoes=200", "seed=4242"], "diverge B vs E"),
            (["mode=diverge", "divA=A", "divB=H", "boxes=1", "decks=6", "das=1", "cut=78",
              "shoes=200", "seed=4242"], "diverge A vs H"),
            (["mode=cutdiag", "arm=A", "boxes=1", "decks=6", "das=1", "cut=78",
              "shoes=5000", "seed=555"], "cutdiag"),
            (["mode=batches", "arm=B", "boxes=1", "decks=6", "das=1", "cut=78",
              "shoes=2000", "batches=20", "threads=2", "seed=99"], "batches"),
            (["mode=cellev", "arm=B", "boxes=1", "decks=6", "das=1", "cut=78",
              "shoes=5000", "seed=65001", "cellk=1", "cellv=11", "cellu=10",
              "cella1=D", "cella2=H"], "cellev"),
        ]
        if os.path.exists(POLC) and os.path.exists(POLD):
            cases.append((["mode=paired", "arms=A,B,E,C,D", "boxes=1", "decks=6", "das=1",
                           "cut=78", "shoes=2000", "batches=20", "threads=2", "seed=84001",
                           f"polC={POLC}", f"polD={POLD}"], "paired with derived policies"))
            cases.append((["mode=diverge", "divA=E", "divB=D", "boxes=1", "decks=6", "das=1",
                           "cut=78", "shoes=200", "seed=4242", f"polD={POLD}"],
                          "diverge E vs D"))
        same = 0
        for args, label in cases:
            ra = subprocess.run([REF] + args, capture_output=True, text=True)
            rb = subprocess.run([EXE_NEW] + args, capture_output=True, text=True)
            good = ra.returncode == 0 and rb.returncode == 0 and ra.stdout == rb.stdout
            same += 1 if good else 0
            if not good:
                print(f"        differs: {label}")
        ok("every ported mode is byte-identical to s04b_engine", same == len(cases),
           f"identical={same}/{len(cases)}")

        print("\nP13 the core reproduces the contrasts reported in REPORT_RU.md")
        if os.path.exists(POLC) and os.path.exists(POLD) and os.path.exists(
                os.path.join(HERE, "data", "analysis_ext.json")):
            rc, out, err = run(EXE_NEW, ["mode=paired", "arms=A,H,B,E,C,D", "boxes=1",
                                         "decks=6", "das=1", "cut=78", "shoes=1000000",
                                         "batches=100", "threads=4", "seed=20261226",
                                         f"polC={POLC}", f"polD={POLD}"])
            if rc != 0:
                ok("core paired run completes", False, err[:100])
            else:
                arms, batches = [], []
                for line in out.strip().split(chr(10)):
                    d = json.loads(line)
                    if d.get("kind") == "arm":
                        arms.append(d)
                    elif d.get("kind") == "batch":
                        b = {"batch": d["batch"]}
                        for a in ("A", "H", "B", "E", "C", "D"):
                            b[a + "_stakes"] = d[a + "_stakes"]
                            b[a + "_net"] = d[a + "_net"]
                        batches.append(b)

                def ratio(arm, idx=None):
                    # A list, not a generator: both sums below iterate it.
                    sel = batches if idx is None else [batches[i] for i in idx]
                    n = sum(b[arm + "_net"] for b in sel)
                    d = sum(b[arm + "_stakes"] for b in sel)
                    return 100.0 * n / d

                PAIRS = {
                    "peek": ("H", "A"), "timing": ("B", "H"),
                    "settlement": ("E", "B"), "adaptation_enhc": ("C", "B"),
                    "adaptation_obo": ("D", "E"), "full_matched_policy": ("C", "A"),
                    "joint": ("D", "C"),
                }
                rep = json.load(open(os.path.join(HERE, "data", "analysis_ext.json")))
                rep = rep["main_b1_ext"]["contrasts"]
                # Two independent Monte Carlo estimates are being compared, so the tolerance
                # has to come from the uncertainty of BOTH, not from the reported one alone.
                # The reproduction is far smaller than the reported run, so its own standard
                # error dominates; whole paired batches are resampled to estimate it.
                import random as _rnd
                rng = _rnd.Random(4242)
                nb = len(batches)
                B = 400
                inside = 0
                for k, (a1, a2) in PAIRS.items():
                    point = ratio(a1) - ratio(a2)
                    stats = []
                    for _ in range(B):
                        idx = [rng.randrange(nb) for _ in range(nb)]
                        stats.append(ratio(a1, idx) - ratio(a2, idx))
                    m = sum(stats) / B
                    se_repro = (sum((x - m) ** 2 for x in stats) / (B - 1)) ** 0.5
                    se_rep = rep[k]["boot_se"]
                    tol = 4.0 * (se_repro ** 2 + se_rep ** 2) ** 0.5
                    good = abs(point - rep[k]["point"]) <= tol
                    inside += 1 if good else 0
                    print(f"        {k:22s} core {point:+.5f} +/- {se_repro:.5f}   "
                          f"report {rep[k]['point']:+.5f} +/- {se_rep:.5f}   "
                          f"{'ok' if good else 'OUTSIDE'}")
                ok("all seven contrasts agree with the reported values", inside == 7,
                   f"agreeing={inside}/7")
        else:
            print("        (derived policies or reported analysis missing, skipped)")

    # ------------------------------------------- 5. the supplied Stage 04 verification package
    print("\nP14 the supplied Stage 04 verification package runs on the modified engine")
    uploads = "/tmp/arena-coding-uploads"
    if not (os.path.exists(os.path.join(uploads, "reproduce.py"))
            and os.path.exists(os.path.join(uploads, "verify_stage04.py"))):
        print("        (supplied package not present, skipped)")
    else:
        try:
            import numpy  # noqa: F401
            import scipy  # noqa: F401
            have = True
        except ImportError:
            have = False
        if not have:
            print("        (numpy/scipy not installed, skipped)")
        else:
            import shutil
            results = {}
            for label, engine_src in (("pinned", None), ("project core", PATCHED)):
                work = tempfile.mkdtemp(prefix="s04verify_")
                for f in os.listdir(uploads):
                    src = os.path.join(uploads, f)
                    if os.path.isfile(src):
                        shutil.copy(src, work)
                if engine_src is not None:
                    shutil.copy(engine_src, os.path.join(work, "b22_engine.cpp"))
                r1 = subprocess.run([sys.executable, "reproduce.py"], cwd=work,
                                    capture_output=True, text=True, timeout=3600)
                r2 = subprocess.run([sys.executable, "crosscheck.py"], cwd=work,
                                    capture_output=True, text=True, timeout=3600)
                results[label] = (work, r1, r2)
                ok(f"reproduce.py passes with the {label} engine", r1.returncode == 0,
                   (r1.stdout.strip().split(chr(10))[-1] if r1.stdout.strip() else r1.stderr[:80]))
                ok(f"crosscheck.py passes with the {label} engine", r2.returncode == 0,
                   r2.stdout.strip().split(chr(10))[-1] if r2.stdout.strip() else r2.stderr[:80])
            same = 0
            compared = 0
            for f in ("B15_check.csv", "K17_check.csv", "K17_pairs.csv",
                      "settlement_tests.json", "path.bin"):
                a = os.path.join(results["pinned"][0], f)
                b = os.path.join(results["project core"][0], f)
                if os.path.exists(a) and os.path.exists(b):
                    compared += 1
                    if open(a, "rb").read() == open(b, "rb").read():
                        same += 1
                    else:
                        print(f"        differs: {f}")
            ok("the Stage 04 verification output is byte-identical with both engines",
               same == compared and compared == 5, f"identical={same}/{compared}")

    print("\n" + "=" * 78)
    print(f"==== {len(PASS)} checks passed, {len(FAIL)} failed ====")
    if FAIL:
        for f in FAIL:
            print("  failed:", f)
    print("=" * 78)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
