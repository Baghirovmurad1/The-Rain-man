#!/usr/bin/env python3
"""B15: SCORE только за счёт размера ставки (игра всегда по базовой стратегии) по выгрузкам b22_engine mode=count.
  python counting_score.py ../04_results/b22_raw ../04_results
SCORE = 1e6*(E/SD)^2 на раунд (100 раундов, банк 10 000, условие DI^2). Лестница ставок целочисленная, 1..S,
пропорциональна mu/Var(X|TC) (условная дисперсия по бину, сглажена окном ±2 и обрезана в [0.5v, 2v] от глобальной),
строится на обучающей половине пакетов и оценивается на другой (две перекрёстные половины). Все системы видят одни и
те же шузы. n0_se — jackknife-SE для N0 по тем же delete-one псевдорепликатам (AUDIT P0-4)."""
import json, sys, glob, os, csv, math
import numpy as np
if len(sys.argv) != 3:
    print(__doc__); raise SystemExit(2)
src, out = sys.argv[1:3]
TAGS = {"Hi-Lo": "-1,1,1,1,1,1,0,0,0,-1", "KO/REKO tags": "-1,1,1,1,1,1,1,0,0,-1", "Zen": "-1,1,1,2,2,2,1,0,0,-2", "Wong Halves": "-1,.5,1,1,1.5,1,.5,0,-.5,-1", "Hi-Opt II (no side count)": "0,1,1,2,2,1,1,0,0,-2", "Hi-Opt I (no side count)": "0,0,1,1,1,1,0,0,0,-1"}
L = 121
def arr(d):
    K, M = len(d["data"]), len(d["systems"]); a = np.zeros((K, M, L, 3))
    for k in range(K):
        for m in range(M):
            for b, n, s, q in d["data"][k][m]: a[k, m, int(b) + 60] = n, s, q
    return a
def smooth(n, s):   # изотонная регрессия среднего по счёту: шумные крайние корзины не дают ложного края
    idx = np.where(n > 0)[0]; bl = []
    for i in idx:
        bl.append([s[i], n[i], [i]])
        while len(bl) > 1 and bl[-2][0] / bl[-2][1] > bl[-1][0] / bl[-1][1]: x = bl.pop(); bl[-1][0] += x[0]; bl[-1][1] += x[1]; bl[-1][2] += x[2]
    mu = np.full(L, np.nan)
    for S, N, I in bl: mu[I] = S / N
    lo, hi = idx[0], idx[-1]; mu[:lo] = mu[lo]; mu[hi + 1:] = mu[hi]
    for i in range(L):
        if np.isnan(mu[i]): mu[i] = mu[i - 1]
    return mu
def ramp(t, S, wong=False):
    # AUDIT P0-4: условная дисперсия по бину (сглажена и отрезана от глобальной
    # в [0.5v, 2v] против шума), целые ставки. Раньше: глобальная v=E[X^2]
    # для всех TC и непрерывные ставки — SCORE был недостижимой верхней границей.
    n, s, q = t.T; mu = smooth(n, s); v = q.sum() / n.sum(); best = None; lo = 0 if wong else 1
    vv = np.where(n > 0, q / np.maximum(n, 1) - mu ** 2, v); vv = np.clip(np.where(np.isnan(vv), v, vv), .5 * v, 2 * v)
    # сглаживание условной дисперсии окном ±2 с весами n (сырая по-биновая Var шумна в хвостах)
    _num = np.convolve(vv * n, np.ones(5), mode="same"); _den = np.convolve(n, np.ones(5), mode="same")
    vv = np.where(_den > 0, _num / np.maximum(_den, 1), vv); vv = np.clip(vv, .5 * v, 2 * v)
    for c in np.geomspace(1e-4, .2, 160):
        b = np.clip(np.rint(mu / vv / c), lo, S); b[mu <= 0] = lo
        if wong: b = np.where(mu > 0, np.clip(np.rint(mu / vv / c), 1, S), 0)
        e, w = (n * b * mu).sum(), (n * b * b * vv).sum()  # AUDIT P0-4: критерий выбора c — та же условная дисперсия
        if e > 0 and (best is None or e / math.sqrt(w) > best[0]): best = (e / math.sqrt(w), b)
    return best[1] if best else np.ones(L)
def ev(t, b):
    n, s, q = t.T; N = n.sum(); m = (b * s).sum() / N; v = (b * b * q).sum() / N - m * m; return m, v, (b * n).sum() / N
def score(m, v): return 1e6 * m * m / v * (1 if m > 0 else -1)
rows, js = [], []
for f in sorted(glob.glob(os.path.join(src, "cnt_*.json"))):
    d = json.load(open(f)); a = arr(d); K = len(a); h = [np.arange(K) % 2 == 0, np.arange(K) % 2 == 1]; pen = 1 - d["cut_cards"] / 52 / d["decks"]
    for S, wong in ((1, False), (8, False), (12, False), (16, False), (12, True)):
        res = {}
        for m, nm in enumerate(d["systems"]):
            B = [ramp(a[h[i], m].sum(0), S, wong) for i in (0, 1)]   # обучено на i, проверяется на 1-i
            def tot(mask):
                M = V = A = 0.0; R = 0
                for i in (0, 1):
                    k = mask & h[1 - i]; t = a[k, m].sum(0); N = t[:, 0].sum(); mm, vv, ab = ev(t, B[i]); M += N * mm; V += N * (vv + mm * mm); A += N * ab; R += N
                M /= R; return M, V / R - M * M, A / R, R
            full = tot(np.ones(K, bool)); jk = np.array([(lambda z: (z[0], score(z[0], z[1]), z[1]))(tot(np.arange(K) != k)) for k in range(K)])  # AUDIT P0-4: +var для n0_se
            res[nm] = (full, jk)
        ref = res["Hi-Lo"]
        for nm, (z, jk) in res.items():
            se = lambda x: float(math.sqrt((K - 1) / K * ((x - x.mean()) ** 2).sum())); sc = score(z[0], z[1]); df = sc - score(ref[0][0], ref[0][1]); sd = se(jk[:, 1] - ref[1][:, 1])
            # AUDIT P0-4: jackknife N0 = var_jk / ev_jk^2; репликаты с ev<=0 исключаем явно, se — по тем же K
            if z[0] > 0:
                _jk_n0 = jk[:, 2] / np.where(jk[:, 0] > 0, jk[:, 0] ** 2, np.nan); _fin = _jk_n0[np.isfinite(_jk_n0)]
                n0_se_val = float(math.sqrt((len(_fin) - 1) / len(_fin) * ((_fin - _fin.mean()) ** 2).sum())) if len(_fin) > 1 else None
            else: n0_se_val = None
            _strat = d.get("strategy_table") or "базовая стратегия WoO 4-8D"
            r = dict(evidence="проверено расчётом", scenario=f'{d["decks"]}D {"H17" if d["h17"] else "S17"} DAS NS', penetration=round(pen, 4), system=nm, tags_A_2_9_T=TAGS[nm], balanced="нет" if nm.startswith("KO") else "да", spread=("back-count 0/1-12" if wong else f"1-{S}"), playing=f"{_strat}, без индексов и страховки", side_count="нет", rounds=int(z[3]),
                ev_units_per_round=z[0], se_ev=se(jk[:, 0]), sd_units=math.sqrt(z[1]), avg_bet=z[2], score_bet_only=sc, se_score=se(jk[:, 1]), n0_rounds=(z[1] / z[0] ** 2 if z[0] > 0 else None), n0_se=n0_se_val, diff_vs_hilo=df, se_diff=sd)
            rows.append(r)
w = csv.DictWriter(open(os.path.join(out, "card_counting_comparison.csv"), "w", newline=""), rows[0].keys(), lineterminator="\n")  # AUDIT P0-1
w.writeheader(); w.writerows(rows)
json.dump(rows, open(os.path.join(out, "card_counting_comparison_raw.json"), "w"), ensure_ascii=False, indent=1)
for r in rows: print(r["scenario"], r["penetration"], r["spread"], r["system"][:14], "EV %.5f±%.5f SD %.3f SCORE %.2f±%.2f d=%.2f±%.2f" % (r["ev_units_per_round"], r["se_ev"], r["sd_units"], r["score_bet_only"], r["se_score"], r["diff_vs_hilo"], r["se_diff"]))
