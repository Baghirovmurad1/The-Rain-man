#!/usr/bin/env python3
"""Stage 04B analysis: pooled EV per original stake, paired contrasts, whole-batch
bootstrap intervals, and Holm-Bonferroni multiplicity adjustment.

Pure Python (no numpy/scipy available in this environment).

Estimand
--------
For arm x the return per original stake is the pooled ratio

    R_x = 100 * (sum over batches of net_x) / (sum over batches of original stakes_x)

in percentage points.  A contrast x - y is the difference of the two pooled ratios
computed on the SAME paired batches, so the pairing is preserved.

Interval
--------
Whole paired batches are resampled with replacement (B = 2000 by default).  In every
resample both arms' pooled ratios are recomputed from the same resampled batch indices
and their difference recorded; the 95% interval is the percentile interval of that
bootstrap distribution.  Batches are groups of independent whole shoes, so this
respects the shoe-boundary alignment.

Multiplicity
------------
Seven primary contrasts form the family.  Holm-Bonferroni adjusted p-values are
computed from the paired t statistics over the per-batch contrast values; both the
unadjusted 95% percentile interval and the Holm-adjusted (1 - alpha/(m - rank)) interval
are reported.
"""
import argparse, json, math, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

PRIMARY = [
    ("peek",              "H", "A", "hole-card timing, all-exposed settlement, American action map"),
    ("timing",            "B", "H", "no peek, all-exposed settlement, American action map"),
    ("settlement",        "E", "B", "ENHC timing, American action map"),
    ("adaptation_enhc",   "C", "B", "ENHC timing, all-exposed settlement"),
    ("adaptation_obo",    "D", "E", "ENHC timing, strict OBO settlement"),
    ("full_matched_policy","C", "A", "ENHC timing, all-exposed settlement, each arm on its own matched policy"),
    ("joint",             "D", "C", "ENHC timing, derived policies on both sides"),
]

def load(name):
    return json.load(open(os.path.join(DATA, f"paired_{name}.json")))

def pooled_ratio(batches, arm, idx=None):
    num = 0.0; den = 0.0
    it = batches if idx is None else (batches[i] for i in idx)
    for b in it:
        num += b[f"{arm}_net"]; den += b[f"{arm}_stakes"]
    return (100.0 * num / den) if den else 0.0, den

def bootstrap_diff(batches, a1, a2, B=2000, seed=20261224):
    rnd = random.Random(seed)
    n = len(batches)
    point1, n1 = pooled_ratio(batches, a1); point2, n2 = pooled_ratio(batches, a2)
    point = point1 - point2
    stats = []
    for _ in range(B):
        idx = [rnd.randrange(n) for _ in range(n)]
        p1, _ = pooled_ratio(batches, a1, idx); p2, _ = pooled_ratio(batches, a2, idx)
        stats.append(p1 - p2)
    stats.sort()
    lo = stats[int(0.025 * (B - 1))]; hi = stats[int(0.975 * (B - 1))]
    # per-batch paired differences for the t statistic
    d = []
    for b in batches:
        if b[f"{a1}_stakes"] and b[f"{a2}_stakes"]:
            d.append(100.0 * b[f"{a1}_net"] / b[f"{a1}_stakes"] - 100.0 * b[f"{a2}_net"] / b[f"{a2}_stakes"])
    k = len(d); m = sum(d) / k
    v = sum((x - m) ** 2 for x in d) / (k - 1)
    se = math.sqrt(v / k)
    t = m / se if se > 0 else 0.0
    return dict(point=point, ci_lo=lo, ci_hi=hi, boot_se=_sd(stats), batches=n,
                per_batch_mean=m, per_batch_se=se, t=t,
                stakes_a1=n1, stakes_a2=n2, ratio_a1=point1, ratio_a2=point2)

def _sd(xs):
    n = len(xs); m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))

def holm(pvals, alpha=0.05):
    """Holm-Bonferroni: returns adjusted p-values and adjusted two-sided alpha levels."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m; running = 0.0
    for rank, i in enumerate(order):
        val = (m - rank) * pvals[i]
        running = max(running, val)
        adj[i] = min(1.0, running)
    alpha_adj = [0.0] * m
    for rank, i in enumerate(order):
        alpha_adj[i] = alpha / (m - rank)
    return adj, alpha_adj

def normal_two_sided_p(t):
    return math.erfc(abs(t) / math.sqrt(2.0))

def analyse(name, B=2000, seed=20261224):
    d = load(name)
    batches = d["batches"]; arms = {a["arm"]: a for a in d["arms"]}
    res = dict(name=name, meta=d["meta"], arms=arms, contrasts={})
    rows = []
    for cname, x, y, cond in PRIMARY:
        if x not in arms or y not in arms:
            continue
        bs = bootstrap_diff(batches, x, y, B, seed)
        p = normal_two_sided_p(bs["t"])
        bs["p_unadjusted"] = p; bs["conditional_on"] = cond; bs["expression"] = f"{x} - {y}"
        res["contrasts"][cname] = bs
        rows.append((cname, bs))
    # Holm across the contrasts present
    pvals = [r[1]["p_unadjusted"] for r in rows]
    adj, alpha_adj = holm(pvals)
    for (cname, bs), pa, aa in zip(rows, adj, alpha_adj):
        bs["p_holm"] = pa; bs["alpha_holm"] = aa
        # Holm-adjusted interval: use the bootstrap distribution at level alpha_adj
        # (recomputed with the same resamples, percentile interval at 1-alpha_adj)
        bs["holm_ci_lo"], bs["holm_ci_hi"] = holm_interval(batches, bs["expression"], bs["alpha_holm"], B, seed)
    return res

def holm_interval(batches, expr, alpha, B, seed):
    a1, a2 = [s.strip() for s in expr.split("-")]
    rnd = random.Random(seed); n = len(batches); stats = []
    for _ in range(B):
        idx = [rnd.randrange(n) for _ in range(n)]
        p1, _ = pooled_ratio(batches, a1, idx); p2, _ = pooled_ratio(batches, a2, idx)
        stats.append(p1 - p2)
    stats.sort()
    lo_i = int((alpha / 2.0) * (B - 1)); hi_i = int((1.0 - alpha / 2.0) * (B - 1))
    return stats[lo_i], stats[hi_i]

def report(res):
    m = res["meta"]
    print(f"\n=== {res['name']}  boxes={m['boxes']}  shoes={m['shoes']:,}  batches={m['batches']}  seed={m['seed']} ===")
    print(f"{'arm':4s} {'EV/stake %':>12s} {'stakes':>14s} {'rounds':>13s} {'splits':>10s} {'doubles':>10s} {'returned':>10s}")
    for k in sorted(res["arms"]):
        a = res["arms"][k]
        print(f"{k:4s} {a['ev_per_stake_pct']:12.5f} {a['original_stakes']:14,.0f} {a['rounds']:13,.0f} "
              f"{a['led_split']:10,.0f} {a['led_dbl']:10,.0f} {a['led_returned']:10,.0f}")
    print(f"\n{'contrast':22s} {'expr':8s} {'pp':>10s} {'95% CI':>22s} {'se':>8s} {'t':>8s} {'p':>10s} {'p_holm':>10s}")
    for cname, x, y, cond in PRIMARY:
        if cname not in res["contrasts"]: continue
        b = res["contrasts"][cname]
        print(f"{cname:22s} {b['expression']:8s} {b['point']:+10.5f} "
              f"[{b['ci_lo']:+9.5f},{b['ci_hi']:+9.5f}] {b['boot_se']:8.5f} {b['t']:+8.2f} "
              f"{b['p_unadjusted']:10.3g} {b['p_holm']:10.3g}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="+")
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261224)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    all_res = {}
    for n in a.names:
        r = analyse(n, a.boot, a.seed)
        report(r)
        all_res[n] = r
    if a.out:
        json.dump(all_res, open(a.out, "w"), indent=1)
        print("wrote", a.out)
