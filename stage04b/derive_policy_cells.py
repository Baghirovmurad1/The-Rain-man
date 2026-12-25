#!/usr/bin/env python3
"""Derive the ENHC (arm C) and OBO (arm D) policies cell by cell with the engine's
cellev roll-out instrument.

For every candidate decision cell the engine plays each matching round twice from the
identical shoe position, forcing one action and then the other, so the value of a
deviation is estimated from paired observations at the hand level.  A deviation from the
American reference chart is adopted when the paired t statistic reaches T_MIN and the
gain exceeds MIN_GAIN.  The candidate list and the reference chart actions were both
read off the engine itself (dump_chart.py, chart_effective.json, chart_pairs.json);
no published ENHC or OBO chart is used.
"""
import argparse, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(os.path.dirname(HERE), "code", "b22", "b22_engine")
T_MIN = 3.0
MIN_GAIN = 0.002

CANDIDATES = [
    (1, 11, 10, "H"), (1, 11, 1, "D"),
    (1, 10, 10, "D"), (1, 10, 1, "D"),
    (1, 9, 10, "D"),  (1, 9, 1, "D"),
    (2, 13, 10, "D"), (2, 13, 1, "D"),
    (2, 14, 10, "D"), (2, 14, 1, "D"),
    (2, 15, 10, "D"), (2, 15, 1, "D"),
    (2, 16, 10, "D"), (2, 16, 1, "D"),
    (2, 17, 10, "D"), (2, 17, 1, "D"),
    (2, 18, 10, "S"), (2, 18, 1, "S"),
    (2, 19, 10, "D"), (2, 19, 1, "D"),
    (3, 1, 10, "H"),  (3, 1, 1, "H"),
    (3, 2, 10, "P"),  (3, 2, 1, "P"),
    (3, 3, 10, "P"),  (3, 3, 1, "P"),
    (3, 4, 10, "P"),  (3, 4, 1, "P"),
    (3, 6, 10, "P"),  (3, 6, 1, "P"),
    (3, 7, 10, "P"),  (3, 7, 1, "P"),
    (3, 8, 10, "H"),  (3, 8, 1, "H"),
    (3, 9, 10, "P"),  (3, 9, 1, "P"),
    (3, 10, 10, "P"), (3, 10, 1, "P"),
    (1, 12, 10, "S"), (1, 12, 1, "S"),
    (1, 13, 10, "S"), (1, 13, 1, "S"),
    (1, 14, 10, "S"), (1, 14, 1, "S"),
    (1, 15, 10, "S"), (1, 15, 1, "S"),
    (1, 16, 10, "S"), (1, 16, 1, "S"),
    (1, 17, 10, "H"), (1, 17, 1, "H"),
]

def cell_tag(kind, value, up):
    return f"{['', 'H', 'S', 'P'][kind]}{value}v{'A' if up == 1 else up}"

def sym(c): return "A" if c == 1 else ("T" if c == 10 else str(c))

def chart_action(kind, value, up, arm="A"):
    import random
    if kind == 3:
        # The replay log records the hand total, not the pair value, so a pair cell is
        # probed by dealing a genuine pair and reading the first action taken.
        rnd0 = random.Random(hash(("pair", value, up)) & 0xffff)
        for _ in range(300):
            f = "".join(rnd0.choice("A23456789TTTT") for _ in range(30))
            s0 = f"{sym(value)}{sym(up)}{sym(value)}{f}"
            q = os.path.join(HERE, "_chart_tmp.txt"); open(q, "w").write(s0)
            o = subprocess.check_output([EXE, "mode=replay", "boxes=1", "decks=6", "das=1", "hsa=0",
                                         "rounds=1", f"arm={arm}", f"stream={q}"], text=True)
            r0 = json.loads(o)[0]
            if r0["events"]:
                e = r0["events"][0]
                if e["action"] == "P":
                    return "P"
                # not split: the engine fell through to the hard/soft total action
                return e["action"]
        return "?"
    rnd = random.Random(hash((kind, value, up)) & 0xffff)
    for _ in range(400):
        f = "".join(rnd.choice("A23456789TTTT") for _ in range(30))
        hand = None
        if kind == 2: hand = [1, value - 11]
        elif kind == 3: hand = [value, value]
        else:
            lo = max(2, value - 10); hi = value - lo
            if 1 <= lo <= 10 and 1 <= hi <= 10 and not (lo == hi and lo != 1):
                hand = [lo, hi]
            else:
                for aa in range(2, 11):
                    bb = value - aa
                    if 1 <= bb <= 10 and aa != bb:
                        hand = [aa, bb]; break
        if hand is None: continue
        s = f"{sym(hand[0])}{sym(up)}{sym(hand[1])}{f}"
        p = os.path.join(HERE, "_chart_tmp.txt"); open(p, "w").write(s)
        out = subprocess.check_output([EXE, "mode=replay", "boxes=1", "decks=6", "das=1", "hsa=0",
                                       "rounds=1", f"arm={arm}", f"stream={p}"], text=True)
        r = json.loads(out)[0]
        if r["events"]:
            e = r["events"][0]
            k = 3 if e["action"] == "P" else (2 if e["soft"] else 1)
            vv = e.get("pair") if k == 3 else e["total"]
            if k == kind and vv == value and e["up"] == up:
                return e["action"]
    return "?"

def measure(arm, kind, value, up, a1, a2, shoes, seed, boxes=1):
    cmd = [EXE, "mode=cellev", f"arm={arm}", f"boxes={boxes}", "decks=6", "das=1", "cut=78",
           f"shoes={shoes}", f"seed={seed}", f"cellk={kind}", f"cellv={value}",
           f"cellu={'A' if up == 1 else up}", f"cella1={a1}", f"cella2={a2}"]
    out = subprocess.check_output(cmd, text=True)
    return json.loads(out.strip().splitlines()[-1])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["A", "B", "E"])
    ap.add_argument("--label", default="")
    ap.add_argument("--shoes", type=int, default=400000)
    ap.add_argument("--seed", type=int, default=62001)
    ap.add_argument("--boxes", type=int, default=1)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    t0 = time.time(); rows = []
    for i, (kind, value, up, alt) in enumerate(CANDIDATES):
        cur = chart_action(kind, value, up)
        if cur == "?":
            print(f"{cell_tag(kind, value, up):8s} chart action unknown, skipped", flush=True); continue
        if cur == alt:
            alt = {"H": "S", "S": "H", "D": "H", "P": "H"}[cur]
        r = measure(a.arm, kind, value, up, alt, cur, a.shoes, a.seed + 7919 * i, a.boxes)
        gain = r["diff_a1_minus_a2"]; t = r["t"]
        adopt = bool(gain > MIN_GAIN and abs(t) >= T_MIN)
        rec = dict(cell=cell_tag(kind, value, up), kind=kind, value=value, up=up,
                   chart_action=cur, alternative=alt, occurrences=r["occurrences"],
                   ev_alternative=r["ev_a1"], ev_chart=r["ev_a2"],
                   gain_of_switch=float(gain), se=r["se"], t=float(t), adopt=adopt)
        rows.append(rec)
        print(f"{cell_tag(kind, value, up):8s} chart={cur} alt={alt} n={r['occurrences']:>8.0f} gain={gain:+.5f} se={r['se']:.5f} t={t:+7.2f} {'ADOPT' if adopt else ''}", flush=True)
    adopted = [r for r in rows if r["adopt"]]
    ov = ",".join(f"{r['cell']}:{r['alternative']}" for r in adopted)
    res = dict(arm=a.arm, label=a.label or a.arm, boxes=a.boxes, shoes=a.shoes, seed=a.seed,
               t_min=T_MIN, min_gain=MIN_GAIN,
               adopted=[r["cell"] + ":" + r["alternative"] for r in adopted],
               override_string=ov, measurements=rows, seconds=round(time.time() - t0, 1))
    out = a.out or os.path.join(HERE, f"policy_cells_{a.arm}_b{a.boxes}.json")
    json.dump(res, open(out, "w"), indent=1)
    print("adopted:", ov or "(none)"); print("wrote", out)

if __name__ == "__main__":
    main()
