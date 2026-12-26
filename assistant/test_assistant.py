#!/usr/bin/env python3
"""Exhaustive validation of the playing assistant against the engines of this project.

The assistant claims that its recommendation is exactly the action the project engine
takes in the same state. This file is what makes that claim checkable rather than
promotional.

Three independent comparisons:

  A. against reference.py, the pure-Python reference engine of Stage 04B, which is itself
     verified against the C++ engine on 34 ledger fixtures and 4000 random streams.
     Every reachable first decision is enumerated over several rule sets and several
     decision contexts: fresh hand, hand that has already been hit, hand that came from a
     split, and a table already holding the maximum number of hands.

  B. against the C++ engine itself, mode by mode, on a random sample of states, so the
     chain assistant -> reference -> C++ is closed end to end rather than assumed.

  C. structural checks: the chart the assistant builds is compared with the chart dumped
     from the engine by dump_chart.py, and the counting tags are compared with the TAG2
     table parsed straight out of the engine source.

Run:  python3 test_assistant.py
"""
import importlib.util
import itertools
import json
import os
import random
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
STAGE = os.path.join(REPO, "stage04b")
sys.path.insert(0, HERE)

import bjassist  # noqa: E402

ENGINE = os.path.join(REPO, "code", "b22", "b22_engine")

PASS, FAIL = [], []


def ok(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + ("   " + detail if detail else ""))


def load_reference():
    spec = importlib.util.spec_from_file_location("reference", os.path.join(STAGE, "reference.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def reference_first_action(ref, rules, cards, up, split_hand, already_hit, hands_on_table):
    """The action the reference engine takes in this exact state."""
    cfg = dict(ref.CFG_DEFAULTS)
    cfg.update(decks=rules.decks, h17=rules.h17, das=rules.das, ls=rules.ls,
               rsa=rules.rsa, hsa=rules.hsa, maxh=rules.maxh, boxes=1, cut=rules.cut)
    cfg["up"] = up
    cfg["cat"] = [0, 0]
    cfg["sur"] = [False, False]
    cfg["doubles"] = 0
    cfg["splits"] = 0
    cfg["splitboth"] = 0
    pol = ref.american_policy(h17=rules.h17, das=rules.das)
    h = ref.Hand()
    for c in cards:
        h.add(c)
    h.split = bool(split_hand)
    # A hand that has already been hit has three or more cards, which the caller encodes
    # by the cards themselves; `first` below carries it too.
    hs = [h]
    for _ in range(hands_on_table - 1):
        hs.append(ref.Hand())
    events = []
    filler = [2, 3, 4, 5, 6, 7, 8, 9, 10, 2, 3, 4, 5, 6, 7, 8, 9, 10] * 4
    ref.play_hand(hs, 0, 0, not already_hit, cfg, pol, filler, 0, events)
    if not events:
        return "-"
    return events[0]["action"]


def main():
    ref = load_reference()
    print("=" * 78)
    print("Validation of the playing assistant")
    print("=" * 78)

    # ---------------------------------------------------------------- A. vs reference.py
    print("\nA. every reachable decision against the reference engine")
    rule_sets = []
    for h17, das, ls in itertools.product((0, 1), (0, 1), (0, 1)):
        for rsa, hsa in ((0, 0), (1, 0), (0, 1)):
            rule_sets.append(bjassist.Rules(h17=h17, das=das, ls=ls, rsa=rsa, hsa=hsa))
    print(f"   rule sets: {len(rule_sets)}")

    hands = [[a, b] for a in range(1, 11) for b in range(a, 11)]
    # three card hands that arise after a hit
    three = [[a, b, c] for a in range(1, 11) for b in range(a, 11) for c in range(1, 11)]

    checked = agreed = 0
    bad = []
    for rules in rule_sets:
        adv = bjassist.Advisor(rules)
        for up in range(1, 11):
            for cards in hands:
                st = bjassist.hand_state(cards)
                if st["natural"] or st["val"] >= 21:
                    continue
                for split_hand, already_hit, hot in ((False, False, 1), (False, False, rules.maxh),
                                                     (True, False, 2), (False, True, 1)):
                    if split_hand and not (cards[0] == cards[1]):
                        continue
                    mine, _ = adv.decide(cards, up, split_hand=split_hand,
                                         hands_on_table=hot, first_decision=not already_hit)
                    theirs = reference_first_action(ref, rules, cards, up, split_hand,
                                                    already_hit, hot)
                    checked += 1
                    if mine == theirs:
                        agreed += 1
                    else:
                        bad.append((rules.h17, rules.das, rules.ls, rules.rsa, rules.hsa,
                                    cards, up, split_hand, already_hit, hot, mine, theirs))
    ok("first decisions agree with the reference engine", not bad,
       f"states={checked}, agreed={agreed}, mismatches={len(bad)}")
    for b in bad[:5]:
        print("        ", b)

    # three card hands, which is where surrender and double become illegal
    checked3 = agreed3 = 0
    bad3 = []
    rnd = random.Random(20261224)
    for rules in rule_sets:
        adv = bjassist.Advisor(rules)
        for up in range(1, 11):
            for cards in rnd.sample(three, 40):
                st = bjassist.hand_state(cards)
                if st["natural"] or st["val"] >= 21:
                    continue
                mine, _ = adv.decide(cards, up, split_hand=False, hands_on_table=1,
                                     first_decision=False)
                theirs = reference_first_action(ref, rules, cards, up, False, True, 1)
                checked3 += 1
                if mine == theirs:
                    agreed3 += 1
                else:
                    bad3.append((cards, up, rules.h17, rules.das, rules.ls, mine, theirs))
    ok("decisions after a hit agree with the reference engine", not bad3,
       f"states={checked3}, agreed={agreed3}, mismatches={len(bad3)}")
    for b in bad3[:5]:
        print("        ", b)

    # ---------------------------------------------------------------- B. vs the C++ engine
    print("\nB. against the C++ engine directly")
    rnd = random.Random(4242)
    checkedB = agreedB = 0
    badB = []
    sym = {1: "A", 10: "T"}
    for rules in [bjassist.Rules(), bjassist.Rules(h17=1, das=1), bjassist.Rules(ls=1),
                  bjassist.Rules(h17=1, das=0, ls=1)]:
        adv = bjassist.Advisor(rules)
        for _ in range(150):
            a, b = rnd.randint(1, 10), rnd.randint(1, 10)
            cards = [a, b]
            st = bjassist.hand_state(cards)
            if st["natural"] or st["val"] >= 21:
                continue
            up = rnd.randint(1, 10)
            mine, _ = adv.decide(cards, up)
            s = "".join(sym.get(v, str(v)) for v in cards)
            u = sym.get(up, str(up))
            p = os.path.join(tempfile.gettempdir(), "bjassist_t.txt")
            open(p, "w").write(f"{s[0]}{u}{s[1:]}".replace("10", "T") + "23456789T" * 8)
            cmd = [ENGINE, "mode=replay", "rounds=1", "ledger=1", f"stream={p}"] + rules.as_engine_args()
            rec = json.loads(subprocess.check_output(cmd, text=True))[0]
            theirs = rec["events"][0]["action"] if rec["events"] else "-"
            checkedB += 1
            if mine == theirs:
                agreedB += 1
            else:
                badB.append((cards, up, mine, theirs))
    ok("first decisions agree with the C++ engine", not badB,
       f"states={checkedB}, agreed={agreedB}, mismatches={len(badB)}")
    for b in badB[:5]:
        print("        ", b)

    # ---------------------------------------------------------------- C. structural
    print("\nC. structural checks")

    # C1 the assistant's decision, fallbacks included, equals the effective action the
    # engine itself took when the chart was dumped cell by cell. The dumped file holds the
    # EFFECTIVE action, so the raw chart code is not what must match; the decision is.
    ce = os.path.join(STAGE, "chart_effective.json")
    cp = os.path.join(STAGE, "chart_pairs.json")
    if os.path.exists(ce) and os.path.exists(cp):
        eff = json.load(open(ce))
        prs = json.load(open(cp))
        rules = bjassist.Rules()          # dump_chart.py used the engine defaults
        adv = bjassist.Advisor(rules)
        diff = []
        compared = 0
        for key, act in list(eff.items()) + list(prs.items()):
            if act in ("?", "-"):
                continue
            m = re.match(r"([HSP])(\d+)v(\d+|A)$", key)
            if not m:
                continue
            kind, val, up = m.group(1), int(m.group(2)), (1 if m.group(3) == "A" else int(m.group(3)))
            if kind == "H":
                # a hard total from two cards that is not a pair and contains no ace
                lo = max(2, val - 10)
                hi = val - lo
                if not (2 <= lo <= 10 and 2 <= hi <= 10) or lo == hi:
                    continue
                cards = [lo, hi]
            elif kind == "S":
                x = val - 11
                if not (1 <= x <= 10):
                    continue
                cards = [1, x]
            else:
                if not (1 <= val <= 10):
                    continue
                cards = [val, val]
            if bjassist.hand_state(cards)["val"] >= 21 or bjassist.hand_state(cards)["natural"]:
                continue
            mine, _ = adv.decide(cards, up)
            compared += 1
            # 'N' is dump_chart.py's marker for "this pair is NOT split, the hard total is
            # played instead". The engine then reports the hard-total action, so what must
            # match is that the assistant does not split either.
            if act == "N":
                if mine == "P":
                    diff.append((key, cards, up, mine, "not a split"))
            elif mine != act:
                diff.append((key, cards, up, mine, act))
        ok("decisions equal the effective actions dumped from the engine", not diff,
           f"cells compared={compared}, differences={len(diff)}")
        for d in diff[:5]:
            print("        ", d)
    else:
        print("        (chart_effective.json / chart_pairs.json missing, skipped)")

    # C2 the counting tags equal TAG2 in the engine source
    src = open(os.path.join(REPO, "code", "b22", "b22_engine.cpp"), encoding="utf-8").read()
    m = re.search(r"static const int TAG2\[6\]\[11\]=\s*(.*?);", src, re.S)
    if m:
        rows = re.findall(r"\{([-0-9,]+)\}", m.group(1))
        engine_tags = [[int(x) for x in r.split(",")] for r in rows]
        names = list(bjassist.TAGS)
        same = len(engine_tags) == 6 and all(bjassist.TAGS[names[i]] == engine_tags[i]
                                               for i in range(6))
        ok("the counting tags equal the engine TAG2 table", same,
           f"systems={len(engine_tags)}")
    else:
        ok("the counting tags equal the engine TAG2 table", False, "TAG2 not found in source")

    # C3 the assistant never recommends an illegal action. A hand that has already been hit
    # holds three or more cards, so those are the states tested; a two card hand that has
    # been hit cannot exist, and testing it would prove nothing.
    badc = []
    three_cards = [[a, b, c] for a in range(1, 11) for b in range(a, 11) for c in range(1, 11)]
    rnd = random.Random(777)
    for rules in rule_sets:
        adv = bjassist.Advisor(rules)
        for up in range(1, 11):
            for cards in rnd.sample(three_cards, 30):
                st = bjassist.hand_state(cards)
                if st["natural"] or st["val"] >= 21:
                    continue
                a, _ = adv.decide(cards, up, split_hand=False, hands_on_table=1,
                                  first_decision=False)
                if a in ("D", "R", "P"):
                    badc.append((cards, up, a))
                if a not in ("H", "S", "-"):
                    badc.append((cards, up, a))
    ok("never recommends double, surrender or split on a hand that has been hit",
       not badc, f"violations={len(badc)}")

    # C4 the risk figures agree with the values measured by this project
    r = bjassist.risk_report(hours=100, hands_per_hour=100)
    ok("the default expected value is the measured house edge of this project",
       abs(r["edge_pct_per_stake"] - (-0.428)) < 1e-9,
       f"{r['edge_pct_per_stake']:+.4f} %")
    ok("a longer session lowers the chance of finishing ahead under a negative edge",
       bjassist.risk_report(1000)["probability_of_finishing_ahead"]
       < bjassist.risk_report(10)["probability_of_finishing_ahead"],
       f"{100 * bjassist.risk_report(10)['probability_of_finishing_ahead']:.1f} % at 10 h "
       f"against {100 * bjassist.risk_report(1000)['probability_of_finishing_ahead']:.1f} % at 1000 h")

    # C5 the ruin arithmetic is consistent and honest
    print("\nD. risk arithmetic")
    ok("a negative edge means certain ruin in unlimited play",
       bjassist.risk_of_ruin(1000, -0.00428, 1.332) == 1.0,
       f"ruin={bjassist.risk_of_ruin(1000, -0.00428, 1.332)}")
    ok("under a negative edge no bankroll is large enough",
       bjassist.required_bankroll(0.05, -0.00428, 1.332) is None)
    good = True
    prev = 2.0
    for bank in (25, 50, 100, 200, 400, 800):
        p = bjassist.risk_of_ruin(bank, 0.006355, 1.332)
        if not (0 < p < 1) or p >= prev:
            good = False
        prev = p
    ok("under a positive edge the ruin risk falls as the bankroll grows", good,
       f"ruin from 25 units {bjassist.risk_of_ruin(25, 0.006355, 1.332):.4f} "
       f"down to {bjassist.risk_of_ruin(800, 0.006355, 1.332):.6f} from 800")
    b = bjassist.required_bankroll(0.05, 0.006355, 1.332)
    back = bjassist.risk_of_ruin(b, 0.006355, 1.332)
    ok("the required bankroll inverts the ruin formula", abs(back - 0.05) < 1e-9,
       f"bankroll={b:.2f} units gives ruin {back:.6f}")
    ok("the reported edge of a flat basic strategy game is the measured -0.428 %",
       abs(bjassist.MEASURED_FLAT_EV_PCT * 100 - (-0.428)) < 1e-12,
       f"{bjassist.MEASURED_FLAT_EV_PCT * 100:+.4f} %")

    print("\nD. the dealer-blackjack rule is honoured, not silently ignored")
    # Until 2026-12-25 Rules accepted timing, peek and settle and then used none of them:
    # as_engine_args never passed them to the engine, describe never named them and
    # build_chart always returned the American chart. A caller who asked for the European
    # no-hole-card rule was advised on the American rule and was never told. These checks
    # are what keeps that from coming back.
    american = bjassist.Rules()
    enhc = bjassist.Rules(timing=1, peek=0, settle=0)
    obo = bjassist.Rules(timing=1, peek=0, settle=1)
    bb1 = bjassist.Rules(timing=1, peek=0, settle=3)

    ok("the dealer-blackjack rule reaches the engine",
       "timing=1" in enhc.as_engine_args() and "peek=0" in enhc.as_engine_args()
       and "settle=0" in enhc.as_engine_args(),
       " ".join(enhc.as_engine_args()))
    ok("the dealer-blackjack rule is named in words",
       "no peek" in enhc.describe() and "strict OBO" in obo.describe()
       and "BB+1" in bb1.describe() and "no peek" not in american.describe(),
       obo.describe()[-90:])
    ok("the arms are recognised as the engine defines them",
       (american.arm(), enhc.arm(), obo.arm()) == ("A", "B", "E")
       and bb1.arm() is None,
       f"A={american.arm()} B={enhc.arm()} E={obo.arm()} BB+1={bb1.arm()}")

    ha, sa, pa = bjassist.build_chart(american)
    hb, sb, pb = bjassist.build_chart(enhc)
    he, se, pe = bjassist.build_chart(obo)

    def cells(a, b):
        out = []
        for k, ta, tb_ in (("hard", a[0], b[0]), ("soft", a[1], b[1]), ("pair", a[2], b[2])):
            for v in range(min(len(ta), len(tb_))):
                for u in range(11):
                    if ta[v][u] != tb_[v][u]:
                        out.append((k, v, u))
        return out

    diff_b = cells((ha, sa, pa), (hb, sb, pb))
    diff_e = cells((ha, sa, pa), (he, se, pe))
    ok("the ENHC chart deviates from the American chart in exactly the four measured cells",
       sorted(diff_b) == sorted([("hard", 11, 10), ("pair", 1, 1), ("pair", 8, 1), ("pair", 8, 10)]),
       f"{len(diff_b)} cells: {sorted(diff_b)}")
    ok("the strict OBO chart is the American chart, as measured",
       diff_e == [], f"{len(diff_e)} differing cells")
    adv_enhc = bjassist.Advisor(enhc)
    got = [adv_enhc.hard[11][10], adv_enhc.pair[1][1], adv_enhc.pair[8][10], adv_enhc.pair[8][1]]
    ok("the deviations match the tables Stage 04B derived",
       got == ["H", "H", "H", "H"],
       f"hard 11 v 10, pair A v A, pair 8 v 10, pair 8 v A are {got} under ENHC")

    # The derived tables in stage04b are the measured source; the assistant must agree with
    # them cell for cell rather than with a chart transcribed by hand.
    derived = os.path.join(STAGE, "policy_enhc_derived.json")
    if os.path.exists(derived):
        d = json.load(open(derived))
        adv = bjassist.Advisor(enhc)
        bad = []
        for key, tbl, lo in (("hard", adv.hard, 4), ("soft", adv.soft, 12), ("pair", adv.pair, 1)):
            for v in range(lo, 22 if key != "pair" else 11):
                row = d[key][v]
                if not row or not row.strip("-"):
                    continue
                for u in range(1, 11):
                    if tbl[v][u] != row[u]:
                        bad.append((key, v, u, tbl[v][u], row[u]))
        ok("the ENHC chart equals the table derived in Stage 04B, cell for cell",
           bad == [], f"{len(bad)} differing cells: {bad[:4]}")
    else:
        ok("the ENHC chart equals the table derived in Stage 04B, cell for cell", False,
           f"{derived} missing")

    ok("a measured rule set is reported as measured",
       american.policy_provenance()["measured"] and enhc.policy_provenance()["measured"]
       and obo.policy_provenance()["measured"],
       f"A={american.policy_provenance()['measured']} "
       f"B={enhc.policy_provenance()['measured']} E={obo.policy_provenance()['measured']}")
    ok("an unmeasured rule set is reported as unmeasured, not as advice",
       not bb1.policy_provenance()["measured"]
       and "never measured" in bb1.policy_provenance()["note"],
       bb1.policy_provenance()["note"][:70])
    ok("an unmeasured rule set carries a warning in the advice itself",
       "WARNING" in bjassist.Advisor(bb1).advise_text([8, 8], 10),
       bjassist.Advisor(bb1).advise_text([8, 8], 10).splitlines()[-1][:70])
    ok("the American rule carries no warning",
       "WARNING" not in bjassist.Advisor(american).advise_text([8, 8], 10),
       "no warning under the default rules")
    ok("the American advice is unchanged by the fix",
       bjassist.Advisor(american).decide([8, 8], 10)[0] == "P"
       and bjassist.Advisor(american).decide([7, 4], 10)[0] == "D",
       f"8,8 v 10 -> {bjassist.Advisor(american).decide([8, 8], 10)[0]}, "
       f"7,4 v 10 -> {bjassist.Advisor(american).decide([7, 4], 10)[0]}")
    ok("the ENHC advice differs exactly where it should",
       bjassist.Advisor(enhc).decide([8, 8], 10)[0] == "H"
       and bjassist.Advisor(enhc).decide([7, 4], 10)[0] == "H",
       f"8,8 v 10 -> {bjassist.Advisor(enhc).decide([8, 8], 10)[0]}, "
       f"7,4 v 10 -> {bjassist.Advisor(enhc).decide([7, 4], 10)[0]}")
    ok("strict OBO advises as the American rule does, which is the measured result",
       bjassist.Advisor(obo).decide([8, 8], 10)[0] == "P"
       and bjassist.Advisor(obo).decide([7, 4], 10)[0] == "D",
       f"8,8 v 10 -> {bjassist.Advisor(obo).decide([8, 8], 10)[0]}")
    ok("selftest verifies the advisor against the engine under every measured rule set",
       all(bjassist.selftest(r, verbose=False)[0] == 540
           and bjassist.selftest(r, verbose=False)[2] == []
           for r in (american, enhc, obo)),
       "540 states, 0 mismatches for arms A, B and E")
    ok("selftest refuses to certify an unmeasured rule set instead of passing it",
       bjassist.selftest(bb1, verbose=False)[0] == 0,
       "skipped for BB+1")

    print("\n" + "=" * 78)
    print(f"==== {len(PASS)} checks passed, {len(FAIL)} failed ====")
    for f in FAIL:
        print("  failed:", f)
    print("=" * 78)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
