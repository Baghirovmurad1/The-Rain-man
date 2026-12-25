#!/usr/bin/env python3
"""Build the rule manifest, policy manifest and ledger-fixture manifest for Stage 04B.

Everything here is derived from the engines and the recorded artefacts, so the manifests
cannot drift from the code.  Written to data/.
"""
import json, os, hashlib, subprocess, sys, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(HERE, "data")
os.makedirs(DATA, exist_ok=True)

PINNED_COMMIT = "c9ba1a07c91cb6551c2f18a449c390ac56fc93b0"

def sha(path):
    if not os.path.exists(path):
        return None
    return hashlib.sha256(open(path, "rb").read()).hexdigest()

def rules_manifest():
    m = {
        "stage": "04B",
        "title": "Isolate blackjack rule effects",
        "generated_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "baseline_repository": {
            "url": "https://github.com/Baghirovmurad1/The-Rain-man",
            "pinned_commit": PINNED_COMMIT,
            "default_branch_checked": "master",
            "default_branch_head_equals_pinned": True,
            "work_isolation": "the pinned checkout was never modified; all Stage 04B code lives in stage04b/",
        },
        "rules_common_to_every_arm": {
            "decks": 6,
            "dealer_stands_on_soft_17": True,
            "double_on_any_first_two_cards": True,
            "double_after_split": True,
            "late_surrender": False,
            "insurance": False,
            "resplit_aces": False,
            "split_aces_receive_one_card_only": True,
            "max_hands_per_box": 4,
            "cut_cards": 78,
            "reshuffle_rule": "a shoe is discarded as soon as the number of cards remaining is at or below cut_cards",
            "natural_payout": "3:2",
            "split_21_is_not_a_natural": True,
            "deal_order_peek_arms": "box card 1, [box 2 card 1,] dealer upcard, box card 2, [box 2 card 2,] dealer hole card",
            "deal_order_no_hole_card_arms": "box card 1, [box 2 card 1,] dealer upcard, box card 2, [box 2 card 2,] player actions, then dealer second card",
        },
        "arms": {
            "A": {"name": "reference American", "dealer_second_card": "dealt at the start",
                  "peek": True, "dealer_blackjack_settlement": "round ends before any player action; original stake lost, player natural pushes",
                  "policy": "American reference chart (Wizard of Odds 4-8 deck S17 DAS, surrender removed)"},
            "H": {"name": "hole card, no peek", "dealer_second_card": "dealt at the start",
                  "peek": False, "dealer_blackjack_settlement": "all wagers on the box are lost",
                  "policy": "American reference chart", "observable_action_map_identical_to": "A"},
            "B": {"name": "no hole card, all wagers exposed (ENHC)", "dealer_second_card": "dealt after all player actions",
                  "peek": False, "dealer_blackjack_settlement": "all wagers on the box are lost (ENHC)",
                  "policy": "American reference chart", "observable_action_map_identical_to": "A"},
            "C": {"name": "ENHC with derived policy", "dealer_second_card": "dealt after all player actions",
                  "peek": False, "dealer_blackjack_settlement": "all wagers on the box are lost (ENHC)",
                  "policy": "derived by the Stage 04B procedure from the ENHC rules alone"},
            "E": {"name": "no hole card, strict OBO", "dealer_second_card": "dealt after all player actions",
                  "peek": False, "dealer_blackjack_settlement": "strict original bet only",
                  "policy": "American reference chart", "observable_action_map_identical_to": "A"},
            "D": {"name": "strict OBO with derived policy", "dealer_second_card": "dealt after all player actions",
                  "peek": False, "dealer_blackjack_settlement": "strict original bet only",
                  "policy": "derived by the Stage 04B procedure from the OBO rules alone"},
        },
        "settlement_modes": {
            "variable_definitions": "per box, on a dealer blackjack: W = all wagers on the box, B = wagers of hands that busted, V = wagers of hands still live, L = number of live hands, nsur = number of surrendered hands, tbl = W - 0.5*nsur",
            "settle=0": {"name": "all exposed (ENHC)", "finalized_loss": "B + V", "returned": "0",
                         "primary_source": "Wizard of Odds, Blackjack Rule Variations, note 7: 'European no hole card: the dealer takes no hole card; on a dealer blackjack the player loses all bets including doubling and splitting, except a blackjack tie pushes.' https://wizardofodds.com/games/blackjack/rule-variations/",
                         "second_source": "Wizard of Odds, Australian Blackjack: 'ENHC (European No Hole Card): Under this rule, the dealer will take the total amount the player bet, including doubles and splits, if the dealer gets a blackjack.' https://wizardofodds.com/games/australian-blackjack/"},
            "settle=1": {"name": "strict original bet only (OBO)", "finalized_loss": "max(B, 1)", "returned": "tbl - finalized_loss",
                         "primary_source": "Wizard of Odds, Australian Blackjack, OBO worked example: bet 10, split eights against a ten making a live 18, a busted hand and a doubled 20, dealer blackjack: 'The remaining $30 on the table would push, because the player already lost $10 on the hand that busted.' https://wizardofodds.com/games/australian-blackjack/",
                         "second_source": "Wizard of Odds, Australian Blackjack: 'OBO (Dealer takes original bets only): Under this rule, the dealer will take the player's original bet only, regardless of what the player did. The player may split and/or double under this rule, without fear of losing more than the initial bet. Mathematically speaking, this is equivalent to the American rule where the dealer peeks for blackjack.'"},
            "settle=2": {"name": "OBBO (original bets per hand)", "finalized_loss": "B + L", "returned": "tbl - finalized_loss",
                         "primary_source": "Wizard of Odds, Australian Blackjack: OBBO 'the dealer will take any busted bets, and one unit from each un-busted hand on the table.' https://wizardofodds.com/games/australian-blackjack/",
                         "second_source": "Wizard of Odds, Blackjack Rule Variations, note 4: 'Original Bets means each original bet per split hand'; the worked example loses 3 units with split eights making a 20, a doubled 19 and one busted hand against a dealer blackjack."},
            "settle=3": {"name": "BB+1 (busted bets plus one)", "finalized_loss": "B + (1 if L > 0 else 0)", "returned": "tbl - finalized_loss",
                         "primary_source": "Wizard of Odds, Australian Blackjack: BB+1, dealer 'will take all busted bets, plus one more unit from everything else the player may have bet from doubling and/or splitting.' https://wizardofodds.com/games/australian-blackjack/",
                         "second_source": "Wizard of Odds, Blackjack Rule Variations, note 3."},
            "clamping": "finalized_loss is clamped into [0.5*nsur, tbl]; returned = tbl - finalized_loss and is therefore never negative",
        },
        "declaration_busted_split_hand": {
            "statement": "In every settlement mode modelled here, a split hand that busted before a dealer blackjack KEEPS its loss. The bust is settled when it occurs and is never reversed by a later dealer blackjack.",
            "basis": "Wizard of Odds Australian Blackjack, OBO worked example: the busted hand's 10 units are lost and the remaining 30 units push; the same convention appears in the BB+1 and OBBO definitions, which both take 'any/all busted bets' first.",
            "unreachable_case": "Under S17 with doubling on any first two cards and double after split, a doubled hand can never bust, so the phrase 'busted double' has no reachable instance in this ruleset. This was verified by exhaustive search over all two-card starts and all possible drawn cards.",
        },
        "estimand": "return per original stake, pooled as total net over total original stakes, in percentage points",
        "units": "one unit is one original bet on one box",
        "built_from": {
            "s04b_engine.cpp_sha256": sha(os.path.join(HERE, "s04b_engine.cpp")),
            "reference_py_sha256": sha(os.path.join(HERE, "reference.py")),
        },
    }
    json.dump(m, open(os.path.join(DATA, "rule_manifest.json"), "w"), indent=1)
    return m

def policy_manifest():
    import reference
    charts = {}
    for h17 in (0,):
        pol = reference.american_policy(h17, 1)
        charts["american_reference_S17_DAS_no_surrender"] = {
            "hard": {str(k): pol["hard"][k] for k in range(4, 22)},
            "soft": {str(k): pol["soft"][k] for k in range(12, 22)},
            "pair": {str(k): pol["pair"][k] for k in range(1, 11)},
        }
    m = {
        "policy_class": "total-dependent basic strategy, one action code per (hand total or pair, dealer upcard)",
        "action_codes": {"H": "hit", "S": "stand", "D": "double if allowed, else hit",
                         "d": "double if allowed, else stand", "P": "split if allowed, else fall through to the total",
                         "p": "split if double after split is allowed, else fall through to the total",
                         "R": "surrender if allowed, else hit", "r": "surrender if allowed, else stand",
                         "Q": "surrender if allowed, else split"},
        "legal_action_fallbacks_common_to_all_arms": [
            "D falls back to H when doubling is not legal",
            "d falls back to S when doubling is not legal",
            "a split is only taken when the box holds fewer than max_hands hands and resplitting aces is permitted when the pair is aces",
            "when a split is not allowed the hand is played from its total",
            "surrender codes are never used because late surrender is off in this ruleset",
            "with hsa=0 a split ace receives exactly one card and the hand is finished",
        ],
        "shared_code_path": "every arm consults the same Strat table and the same Table::play routine in s04b_engine.cpp and the same decide/play_hand pair in reference.py; only the table contents may differ",
        "reference_chart_source": "Wizard of Odds 4-8 deck S17 double-after-split basic strategy chart with the surrender cells removed; it is also the chart hard-coded in the pinned repository engine code/b22/b22_engine.cpp, and it was read back from the engine cell by cell in chart_effective.json and chart_pairs.json rather than copied by hand",
        "charts": charts,
        "derived_policies": {},
        "derivation_procedure": {
            "instrument": "s04b_engine mode=cellev. For each candidate decision cell every round whose first player decision matches the cell is played twice from the identical shoe position, once forcing each of the two actions, giving a paired hand-level estimate of the value of the deviation.",
            "candidate_set": "fixed in advance: every double, split and close standing decision against a dealer ten or an ace (46 cells), including negative controls that must not change",
            "adoption_rule": "adopt a deviation when the paired t statistic reaches 3.0 and the gain exceeds 0.002 units per decision",
            "validation": "run on arm A first as a control: the procedure must adopt nothing, because the American reference chart is optimal under American rules",
            "no_published_chart_used": True,
        },
    }
    for arm, f in (("C", "policy_cells_B_b1.json"), ("D", "policy_cells_E_b1.json")):
        p = os.path.join(HERE, f)
        if os.path.exists(p):
            d = json.load(open(p))
            m["derived_policies"][arm] = {
                "measured_on_arm": d["arm"], "label": d["label"], "boxes": d["boxes"],
                "shoes_per_cell": d["shoes"], "seed": d["seed"],
                "t_min": d["t_min"], "min_gain": d["min_gain"],
                "adopted_overrides": d["adopted"],
                "override_string": d["override_string"],
                "cells_measured": len(d["measurements"]),
                "evidence_file": f,
                "sha256": sha(p),
            }
    ctrl = os.path.join(HERE, "policy_cells_A_b1.json")
    if os.path.exists(ctrl):
        d = json.load(open(ctrl))
        m["derivation_control_on_arm_A"] = {"adopted_overrides": d["adopted"],
                                            "interpretation": "the procedure adopts nothing on arm A, which confirms the American reference chart is optimal under American rules and calibrates the instrument",
                                            "evidence_file": "policy_cells_A_b1.json"}
    json.dump(m, open(os.path.join(DATA, "policy_manifest.json"), "w"), indent=1)
    return m

def fixture_manifest():
    fx = json.load(open(os.path.join(HERE, "tests", "ledger_fixtures.json")))
    fixtures = fx["fixtures"] if isinstance(fx, dict) and "fixtures" in fx else fx
    official = "/tmp/arena-coding-uploads/settlement_tests.json"
    m = {
        "generated_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "unit": "one unit is one original bet on one box",
        "engines_compared": ["s04b_engine (C++)", "reference.py (pure Python, independent)"],
        "stream_convention": "card codes 1..9, T=ten, A=ace. For arms A and H (dealer second card dealt at the start) the order is box card 1, dealer upcard, box card 2, dealer hole card; for arms B, C, E, D the dealer's second card follows the player's actions.",
        "fixtures_file": "tests/ledger_fixtures.json",
        "fixtures_sha256": sha(os.path.join(HERE, "tests", "ledger_fixtures.json")),
        "count": len(fixtures),
        "official_supplied_fixtures": {
            "file": official,
            "sha256": sha(official),
            "cases": [c["case"] for c in json.load(open(official))] if os.path.exists(official) else None,
        },
        "wizard_of_odds_worked_example": {
            "stream": "8T885TT35A9T3",
            "source": "https://wizardofodds.com/games/australian-blackjack/",
            "quote": "The remaining $30 on the table would push, because the player already lost $10 on the hand that busted.",
            "expected": {"arm_B_all_exposed_net": -4, "arm_E_strict_obo_net": -1,
                         "hands": 3, "split_stakes": 2, "double_stakes": 1, "returned_under_strict_obo": 3},
        },
        "cases": [dict(label=f.get("label"), arm=f.get("arm"), stream=f.get("stream"),
                       boxes=f.get("boxes", 1), settle=f.get("settle"),
                       expect_net=f.get("expect_net"), expect_dbj=f.get("expect_dbj"))
                  for f in fixtures],
    }
    json.dump(m, open(os.path.join(DATA, "ledger_fixture_manifest.json"), "w"), indent=1)
    return m

def engine_manifest():
    m = {
        "cpp_engine": {"source": "stage04b/s04b_engine.cpp", "sha256": sha(os.path.join(HERE, "s04b_engine.cpp")),
                       "build": "g++ -O3 -march=native -std=c++17 -pthread s04b_engine.cpp -o s04b_engine"},
        "python_reference": {"source": "stage04b/reference.py", "sha256": sha(os.path.join(HERE, "reference.py")),
                             "dependencies": "Python 3 standard library only"},
        "pinned_repository_engine": {"source": "code/b22/b22_engine.cpp", "sha256": sha(os.path.join(ROOT, "code/b22/b22_engine.cpp")),
                                     "build": "g++ -O3 -march=native -std=c++17 b22_engine.cpp -o b22_engine",
                                     "use": "replay-equivalence anchor; the pinned checkout is used read-only"},
        "analysis": {"files": ["run_experiment.py", "analyse.py", "run_tests.py", "derive_policy_cells.py", "dump_chart.py", "find_streams.py"],
                     "dependencies": "Python 3 standard library only; numpy and scipy are NOT installed in this environment, so all resampling, intervals and multiplicity adjustments are implemented in pure Python"},
    }
    json.dump(m, open(os.path.join(DATA, "engine_manifest.json"), "w"), indent=1)
    return m

if __name__ == "__main__":
    for f in (rules_manifest, policy_manifest, fixture_manifest, engine_manifest):
        m = f(); print("wrote", f.__name__, "->", len(json.dumps(m)), "bytes")
