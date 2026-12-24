#!/usr/bin/env python3
"""K17 (KB fix): robust/conformal Kelly vs plug-in, fractional and zero stakes
on independent blackjack shoes.

Protocol: 6D S17 DAS, cut=78 (75% dealt), basic strategy (WoO 4-8D tables in
b22_engine), one box, flat unit outcomes. Engine mode=path emits per-round
{floor(true count), 2*net} int16 triples grouped by shoe-start flag.

Calibration shoes (seed 9101) fit the edge mu(TC) (isotonic in TC). Test shoes
(seed 9102) are independent streams never used for fitting. Methods, all as
fractions of current wealth per round (no table minimum/maximum):

  zero          f = 0 (sit out)
  plugin        full Kelly on mu_hat: f = clip(mu/v, 0, 0.05)
  half/quarter  0.5x / 0.25x plug-in
  robust_rect   mu_lo = mu_hat - 1.96*SE(bin), Kelly on mu_lo
  conformal     split-conformal: mu fit on even calibration shoes; shoe-level
                overprediction scores on odd calibration shoes give a 90%
                lower shift; Kelly on mu_A(TC) - shift

Metrics per method on test shoes: mean log growth per shoe, its SE, median,
P(final wealth < start), P(wallet ever below 50% of start within shoe).
Coverage: fraction of test shoes whose realized mean net per round is at
least predicted mean (mu_A) minus the conformal shift (target 0.90).

  python kb_k17_conformal.py [out.json] [--cal-shoes N] [--test-shoes N]
"""
import json, os, subprocess, sys, tempfile
import numpy as np

H = os.path.dirname(os.path.abspath(__file__))
BIN_LO, BIN_HI = -8, 8
NB = BIN_HI - BIN_LO + 1
FMAX = 0.05


def gen_shoes(engine, seed, shoes, path):
    args = [engine, "mode=path", "decks=6", "h17=0", "das=1", "ls=0", "rsa=0",
            "cut=78", f"seed={seed}", f"shoes={shoes}", f"out={path}"]
    subprocess.run(args, check=True)
    a = np.fromfile(path, dtype="<i2").reshape(-1, 3)
    flag, tc, net2 = a[:, 0], a[:, 1].astype(np.int64), a[:, 2].astype(np.float64) / 2.0
    starts = np.flatnonzero(flag == 1)
    shoes_list = []
    bounds = np.append(starts, len(a))
    for s in range(len(starts)):
        i, j = bounds[s], bounds[s + 1]
        shoes_list.append((tc[i:j], net2[i:j]))
    rmax = max(len(x[1]) for x in shoes_list)
    TC = np.zeros((len(shoes_list), rmax), dtype=np.int64)
    NET = np.zeros((len(shoes_list), rmax))
    MASK = np.zeros((len(shoes_list), rmax), dtype=bool)
    for s, (t, x) in enumerate(shoes_list):
        TC[s, :len(x)] = np.clip(t, BIN_LO, BIN_HI) - BIN_LO
        NET[s, :len(x)] = x
        MASK[s, :len(x)] = True
    return TC, NET, MASK


def fit_mu(TC, NET, MASK):
    """Isotonic (nondecreasing in TC) bin means by weighted PAVA. Returns mu, var, n per bin."""
    n = np.zeros(NB); s = np.zeros(NB); q = np.zeros(NB)
    idx = TC[MASK]; x = NET[MASK]
    np.add.at(n, idx, 1.0); np.add.at(s, idx, x); np.add.at(q, idx, x * x)
    raw = np.where(n > 0, s / np.maximum(n, 1), 0.0)
    # weighted PAVA over bins with n>0, then extend constant to empty edge bins
    blocks = []  # [sum_s, sum_n, [bins]]
    for b in range(NB):
        if n[b] == 0:
            continue
        blocks.append([s[b], n[b], [b]])
        while len(blocks) >= 2 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            top = blocks.pop()
            blocks[-1][0] += top[0]; blocks[-1][1] += top[1]; blocks[-1][2] += top[2]
    mu = np.zeros(NB)
    for ss, nn, bins in blocks:
        mu[bins] = ss / nn
    filled = n > 0
    if filled.any():
        lo, hi = np.argmax(filled), NB - 1 - np.argmax(filled[::-1])
        mu[:lo] = mu[lo]; mu[hi + 1:] = mu[hi]
    v_global = (q.sum() / n.sum()) - (s.sum() / n.sum()) ** 2
    v_raw = np.where(n > 0, q / np.maximum(n, 1) - raw ** 2, v_global)
    v = (n * v_raw + 500.0 * v_global) / (n + 500.0)
    v = np.clip(v, 0.5, None)
    return mu, v, n


def kelly_f(mu, v):
    return np.clip(mu / v, 0.0, FMAX)


def evaluate(f_by_bin, TC, NET, MASK):
    fmat = np.where(MASK, f_by_bin[TC], 0.0)
    inc = np.where(MASK, np.log1p(fmat * NET), 0.0)
    cum = np.cumsum(inc, axis=1)
    final = cum[:, -1]
    mn = cum.min(axis=1)
    S = len(final)
    return dict(mean_log_growth=float(final.mean()),
                se_mean_log=float(final.std(ddof=1) / np.sqrt(S)),
                median_log_growth=float(np.median(final)),
                p_final_below_start=float((final < 0).mean()),
                p_below_half_at_any_point=float((mn < np.log(0.5)).mean()),
                shoes=S)


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "../04_results/kb_k17_conformal.json")
    cal_shoes = int(os.environ.get("KB_CAL_SHOES", "20000"))
    test_shoes = int(os.environ.get("KB_TEST_SHOES", "20000"))
    tmp = tempfile.mkdtemp()
    engine = os.path.join(tmp, "b22_engine")
    subprocess.run(["g++", "-O3", "-march=native", "-std=c++17", "-pthread",
                    os.path.join(H, "b22_engine.cpp"), "-o", engine], check=True)
    cal = gen_shoes(engine, 9101, cal_shoes, os.path.join(tmp, "cal.bin"))
    test = gen_shoes(engine, 9102, test_shoes, os.path.join(tmp, "test.bin"))
    TCc, NETc, Mc = cal
    mu, v, n = fit_mu(TCc, NETc, Mc)
    f_plugin = kelly_f(mu, v)
    se_bin = np.sqrt(v / np.maximum(n, 1.0))
    f_robust = kelly_f(mu - 1.96 * se_bin, v)
    # split-conformal on calibration shoes: fit even, scores on odd
    even = np.arange(cal_shoes) % 2 == 0
    mu_a, v_a, _ = fit_mu(TCc[even], NETc[even], Mc[even])
    odd = ~even
    pred = np.where(Mc[odd], mu_a[TCc[odd]], 0.0)
    cnt = Mc[odd].sum(axis=1)
    scores = pred.sum(axis=1) / cnt - (NETc[odd] * Mc[odd]).sum(axis=1) / cnt
    lvl = 0.90
    k = int(np.ceil((len(scores) + 1) * lvl))
    shift = float(np.sort(scores)[min(k, len(scores)) - 1])
    f_conf = kelly_f(mu_a - shift, v_a)
    # Width variant (the Conformal Kelly construction in the corpus): replace
    # the variance in the Kelly denominator by the squared 90% conformal
    # half-width of per-round residuals (odd shoes vs mu_a), mu from all cal.
    resid = (NETc[odd] - pred)[Mc[odd]]
    h90 = float(np.quantile(np.abs(resid), 0.90))
    f_conf_width = np.clip(mu / h90 ** 2, 0.0, FMAX)
    methods = {
        "zero": np.zeros(NB),
        "plugin_full": f_plugin,
        "half_plugin": 0.5 * f_plugin,
        "quarter_plugin": 0.25 * f_plugin,
        "robust_rect_196se": f_robust,
        "conformal90_shoe_lb": f_conf,
        "conformal_width90": f_conf_width,
    }
    results = {}
    for name, f in methods.items():
        results[name] = dict(test=evaluate(f, *test), calibration=evaluate(f, *cal))
        t = results[name]["test"]
        print(f"{name:18s} TEST meanlog={t['mean_log_growth']:+.4f}±{t['se_mean_log']:.4f} "
              f"P(loss)={t['p_final_below_start']:.3f} P(<50%)={t['p_below_half_at_any_point']:.3f}")
    # conformal coverage on test shoes
    TCt, NETt, Mt = test
    pred_t = np.where(Mt, mu_a[TCt], 0.0)
    cnt_t = Mt.sum(axis=1)
    real_mean = (NETt * Mt).sum(axis=1) / cnt_t
    pred_mean = pred_t.sum(axis=1) / cnt_t
    coverage = float((real_mean >= pred_mean - shift).mean())
    print(f"conformal shift={shift:.5f} coverage90 on test={coverage:.4f} (target 0.90)")
    doc = dict(
        question="K17", protocol=dict(engine="03_code/b22_engine.cpp mode=path", decks=6, h17=0, das=1,
                                     ls=0, rsa=0, cut=78, boxes=1, strategy="WoO 4-8D tables in engine",
                                     cal_seed=9101, cal_shoes=cal_shoes, test_seed=9102, test_shoes=test_shoes,
                                     fmax=FMAX, tc="floor(true count) before round, bins clipped [-8,8]"),
        mu_table=[dict(tc=int(b + BIN_LO), n_cal=int(n[b]), mu=float(mu[b]), var=float(v[b]),
                       f_plugin=float(f_plugin[b]), f_robust=float(f_robust[b])) for b in range(NB)],
        conformal=dict(level=0.90, shift=shift, coverage_on_test=coverage, fit="mu fit on even cal shoes, scores on odd",
                       width_halfwidth90=h90, width_note="conformal_width90: f=clip(mu/h90^2,0,0.05); shoe_lb shift is on shoe-mean scale (~0.22/round) and collapses the stake to zero"),
        methods=results,
        limitations=["Fraction-of-wealth staking without table minimum/maximum; edge model mu(TC) only (no other counts).",
                     "Outcomes from the same engine/strategy family used for fitting; independence is across shoe streams (seeds), not across engines."])
    json.dump(doc, open(out_path, "w"), ensure_ascii=False, indent=1)
    print("WROTE", out_path)


if __name__ == "__main__":
    main()
