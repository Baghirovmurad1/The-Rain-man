#!/usr/bin/env python3
"""Materialise the derived policies as complete strategy tables.

The measured deviations recorded in policy_cells_<arm>_b<n>.json are applied to the
American reference chart and written out as a full table in the engine's policy schema
{"hard":[22 strings of length 11],"soft":[22],"pair":[11]}.  Index = dealer upcard,
1 = ace, 2..9, 10 = ten.  Unused cells are '-', which means "no pair row / not reachable".
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
import reference

def blank():
    return ["-----------"] * 22, ["-----------"] * 22, ["-----------"] * 11

def from_reference():
    hard, soft, pair = blank()
    pol = reference.american_policy(0, 1)
    for t in range(4, 22):
        row = pol["hard"][t]
        hard[t] = "-" + "".join(str(row[u]) for u in range(1, 11))
    for t in range(12, 22):
        row = pol["soft"][t]
        soft[t] = "-" + "".join(str(row[u]) for u in range(1, 11))
    for k in range(1, 11):
        row = pol["pair"][k]
        s = "-" + "".join(str(row[u]) for u in range(1, 11))
        pair[k] = s if s != "-----------" else "-----------"
    return {"hard": hard, "soft": soft, "pair": pair}

def apply_override(d, ov):
    """ov like 'H11v10:H' or 'P1vA:H'; upcard index 1 = ace."""
    kind = ov[0]
    rest = ov[1:]
    val_s, rest2 = rest.split("v")
    up_s, act = rest2.split(":")
    up = 1 if up_s == "A" else int(up_s)
    val = int(val_s)
    key = {"H": "hard", "S": "soft", "P": "pair"}[kind]
    row = list(d[key][val]); row[up] = act
    d[key][val] = "".join(row)

def build(arm, boxes, out):
    src = os.path.join(HERE, f"policy_cells_{arm}_b{boxes}.json")
    ev = json.load(open(src))
    d = from_reference()
    for ov in ev["adopted"]:
        apply_override(d, ov)
    d["_provenance"] = {
        "derived_for_rules_of_arm": arm, "boxes": boxes,
        "measured_deviations": ev["adopted"], "override_string": ev["override_string"],
        "instrument": "s04b_engine mode=cellev", "shoes_per_cell": ev["shoes"],
        "seed": ev["seed"], "t_min": ev["t_min"], "min_gain": ev["min_gain"],
        "base": "American reference chart, Wizard of Odds 4-8 deck S17 DAS, surrender removed",
        "note": "no published ENHC or OBO chart was used; every deviation was measured"}
    json.dump(d, open(out, "w"), indent=1)
    print(f"wrote {out}  deviations={ev['adopted']}")
    return d

if __name__ == "__main__":
    boxes = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    build("B", boxes, os.path.join(HERE, "policy_enhc_derived.json"))
    build("E", boxes, os.path.join(HERE, "policy_obo_derived.json"))
