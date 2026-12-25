#!/usr/bin/env python3
"""K17: сравнение постановок Келли и три эксперимента. Доли капитала, ставка 1:1, если не сказано иначе.
  python kelly_supplement.py --engine ./b22_engine --out ../04_results
Для опыта с шузом нужен собранный b22_engine.cpp (mode=path)."""
import argparse, csv, json, math, os, subprocess, tempfile
import numpy as np
from scipy import optimize, stats
G = lambda p, f: p * np.log1p(f) + (1 - p) * np.log1p(-f)
kelly = lambda p: max(2 * p - 1, 0.0)

def exact(p, f, h, level=0.5):
    """Точный расчёт при постоянной доле: P(W_h<1), P(min W < level) (DP по числу выигрышей), медиана и 5% квантиль W_h."""
    if f <= 0: return dict(p_loss=0.0, p_min=0.0, median=1.0, q05=1.0)
    u, d = math.log1p(f), math.log1p(-f); a = np.array([1.0]); L = math.log(level)
    for t in range(1, h + 1):
        b = np.zeros(t + 1); b[:-1] += a * (1 - p); b[1:] += a * p
        j = np.arange(t + 1); b[j * u + (t - j) * d < L - 1e-12] = 0; a = b
    j = np.arange(h + 1); w = j * u + (h - j) * d
    q = lambda x: math.exp(stats.binom.ppf(x, h, p) * u + (h - stats.binom.ppf(x, h, p)) * d)
    return dict(p_loss=float(stats.binom.pmf(j, h, p)[w < -1e-12].sum()), p_min=float(1 - a.sum()), median=q(.5), q05=q(.05))

def rck(p, alpha, beta):
    """Busseti-Ryu-Boyd: max E log W при E W^-lambda <= 1, lambda = ln(beta)/ln(alpha)."""
    lam = math.log(beta) / math.log(alpha); g = lambda f: p * (1 + f) ** -lam + (1 - p) * (1 - f) ** -lam - 1; k = kelly(p)
    if k == 0 or g(k) <= 0: return k, lam
    return optimize.brentq(g, 1e-9, k), lam

def lower(w, n, conf=.95):
    """Односторонняя граница Клоппера-Пирсона (скаляр или массив). AUDIT: w=0 раньше давал NaN (beta.ppf с a=0)."""
    wa = np.asarray(w, dtype=float)
    vals = stats.beta.ppf(1 - conf, np.maximum(wa, 1), n - wa + 1)
    vals = np.where(wa <= 0, 0.0, vals)
    return float(vals) if wa.ndim == 0 else vals

def shrink(p, n):
    """Доля k от подставной ставки, максимизирующая средний рост по выборочному распределению p_hat ~ Bin(n,p)/n (p известно оракулу)."""
    x = np.arange(n + 1); w = stats.binom.pmf(x, n, p); fh = np.maximum(2 * x / n - 1, 0)
    return optimize.minimize_scalar(lambda k: -(w * G(p, np.minimum(k * fh, .999999))).sum(), bounds=(0, 1), method="bounded", options=dict(xatol=1e-8)).x

def cvx_checks(ph, plo, alpha, beta):
    import cvxpy as cp
    lam = math.log(beta) / math.log(alpha); f = cp.Variable(nonneg=True); w = cp.hstack([1 + f, 1 - f])
    e = lambda q: q * cp.log(w[0]) + (1 - q) * cp.log(w[1])
    r = cp.Problem(cp.Maximize(e(ph)), [f <= .999, cp.log_sum_exp(cp.hstack([math.log(ph) - lam * cp.log(w[0]), math.log(1 - ph) - lam * cp.log(w[1])])) <= 0]); r.solve(solver="CLARABEL"); a = float(f.value)
    t = cp.Variable(); d = cp.Problem(cp.Maximize(t), [f <= .999, t <= e(plo), t <= e(2 * ph - plo)]); d.solve(solver="CLARABEL")
    return dict(rck_cvxpy=a, drk_box_cvxpy=float(f.value))

def exp1(rng):
    P, H = .51, 500; rows = []
    for pe in (.51, .52, .53, .54, .55):
        for nm, c in (("полная", 1), ("половинная", .5), ("четверть", .25)):
            f = c * kelly(pe); rows.append(dict(p_true=P, p_est=pe, rule=nm, f=f, growth_per_bet=float(G(P, f)), **exact(P, f, H)))
    ph = []
    for n in (50, 200, 1000, 5000, 20000, 100000):
        x = np.arange(n + 1); w = stats.binom.pmf(x, n, P); fh = np.minimum(np.maximum(2 * x / n - 1, 0), .999999); lo = np.r_[0, lower(x[1:], n)]; fl = np.maximum(2 * lo - 1, 0)
        k = shrink(P, n); fb = np.maximum(2 * (x + 500) / (n + 1000) - 1, 0)
        g = lambda f: float((w * G(P, f)).sum())
        ph.append(dict(n_obs=n, oracle=float(G(P, .02)), full=g(fh), half=g(fh / 2), oracle_shrink_k=float(k), shrunk=g(k * fh), shrunk_is_oracle=True, robust_lcb95=g(fl), bayes_beta500_500=g(fb), p_overbet2x=float(w[fh > .04 + 1e-12].sum()), p_no_bet=float(w[fh == 0].sum())))
    return dict(horizon=H, unit="доля капитала; рост: лог-единиц на ставку", method="точный расчёт (биномиальная DP), без Монте-Карло", note="shrunk — оракул: k выбран по истинному p; достижимым правилом не является", fixed_error=rows, sampled_estimate=ph)

def exp3(rng, N=40000):
    H, n, wins = 500, 400, 220; ph = wins / n; al, be = .5, .1; plo = float(lower(wins, n)); fr, lam = rck(ph, al, be)
    A, B = 500, 500   # скептический априор Beta(500,500)
    rules = {"полная (подстановка)": kelly(ph), "половинная": kelly(ph) / 2, "робастная: худшее p из [p_low95, 1]": kelly(plo), "RCK P(min<0,5)<0,1": fr, "байесовская Beta(500,500), без обновления": kelly((wins + A) / (n + A + B))}
    out = []; C = 8   # порциями: иначе пик памяти около 1 ГБ
    for pt in (.49, .51, .53, .55, .57):
        fs = list(rules.items()) + [("байесовская, с обновлением", None), ("оракул p", kelly(pt))]; acc = {k: [] for k, _ in fs}
        for _ in range(C):
            U = rng.random((N // C, H)) < pt
            for nm, f in fs:
                if f is None:
                    s = np.cumsum(U, 1); s = np.c_[np.zeros(len(U)), s[:, :-1]]; F = np.maximum(2 * (wins + A + s) / (n + A + B + np.arange(H)) - 1, 0)
                else: F = f
                W = np.cumsum(np.where(U, np.log1p(F), np.log1p(-F)), 1); M = np.maximum(np.maximum.accumulate(W, 1), 0)
                acc[nm].append(np.c_[W[:, -1], np.minimum(W.min(1), 0), (M - W).max(1)])
        for nm, f in fs:
            a = np.concatenate(acc[nm]); hit = (a[:, 1] < math.log(.5) - 1e-12).mean(); dd = (a[:, 2] > math.log(2) + 1e-12).mean(); se = lambda q: float((q * (1 - q) / N) ** .5)
            r = dict(p_true=pt, rule=nm, f=f, growth=float(a[:, 0].mean() / H), se_growth=float(a[:, 0].std(ddof=1) / H / N ** .5), median_final=float(np.exp(np.median(a[:, 0]))), q05_final=float(np.exp(np.quantile(a[:, 0], .05))), p_min_below_half=float(hit), se_p_min=se(hit), p_drawdown50=float(dd), se_dd=se(dd))
            if f: r["exact_p_min"] = exact(pt, f, H)["p_min"]
            out.append(r)
    priors = [(1, 1), (10, 10), (100, 100), (500, 500), (1000, 1000), (500, 100), (100, 500)]
    ps = []
    for A_, B_ in priors:
        fb = float(kelly((wins + A_) / (n + A_ + B_)))
        ps.append(dict(A=A_, B=B_, f_bayes_no_update=fb, growth={str(pt): float(G(pt, fb)) for pt in (.49, .51, .53, .55, .57)}, exact_p_min={str(pt): float(exact(pt, fb, H)["p_min"]) if fb > 0 else 0.0 for pt in (.49, .51, .53, .55, .57)}))
    xs = np.arange(n + 1)
    _lo = np.where(xs <= 0, 0.0, stats.beta.ppf(.05, np.maximum(xs, 1), n - np.maximum(xs, 1) + 1))
    _rules_s = {"full": np.maximum(2 * xs / n - 1, 0), "half": np.maximum(2 * xs / n - 1, 0) / 2, "robust_lcb95": np.maximum(2 * _lo - 1, 0), "bayes_beta500_500": np.maximum(2 * (xs + 500) / (n + 1000) - 1, 0)}
    _rules_s = {k: np.minimum(v, .999999) for k, v in _rules_s.items()}
    sa = []
    for pt in (.49, .51, .53, .55, .57):
        _w = stats.binom.pmf(xs, n, pt)
        sa.append(dict(p_true=pt, **{f"avg_growth_{nm}": float((_w * G(pt, fv)).sum()) for nm, fv in _rules_s.items()}))
    return dict(paths=N, horizon=H, observed=dict(wins=wins, n=n, p_hat=ph, p_low95=plo), rck=dict(alpha=al, beta=be, lam=lam, f=fr), cvxpy=cvx_checks(ph, plo, al, be), rows=out, prior_sensitivity=ps, sample_averaged_growth=sa, note="prior_sensitivity: сетка априоров для единственного observed=220/400; sample_averaged_growth: точное усреднение роста по Bin(400,p_true), не Монте-Карло")

def finite_horizon():
    """Целые фишки, минимум 1. Цель 200 из 100 за T=500 ставок, p=0,51. Максимум P(достичь цели) против дробного Келли."""
    p, K, T, s0 = .51, 200, 500, 100; V = np.zeros(K + 1); V[K] = 1; pol = None; bets = [np.arange(1, min(s, K - s) + 1) for s in range(K + 1)]
    for _ in range(T):
        W = V.copy()
        for s in range(1, K): b = bets[s]; q = p * V[s + b] + (1 - p) * V[s - b]; i = int(q.argmax()); W[s] = q[i]; 
        if _ == T - 1: pol = {str(s): int(bets[s][int((p * V[s + bets[s]] + (1 - p) * V[s - bets[s]]).argmax())]) for s in (25, 50, 75, 100, 125, 150, 175)}
        V = W
    def run(f):
        a = np.zeros(K + 1); a[s0] = 1
        for _ in range(T):
            b = np.zeros(K + 1); b[0], b[K] = a[0], a[K]
            for s in range(1, K):
                if a[s]: x = min(max(1, round(f * s)), s, K - s); b[s + x] += a[s] * p; b[s - x] += a[s] * (1 - p)
            a = b
        return dict(p_target=float(a[K]), p_ruin=float(a[0]), mean_final=float(a @ np.arange(K + 1)))
    return dict(p=p, target=K, start=s0, horizon=T, min_bet=1, optimal_p_target=float(V[s0]), optimal_first_bets=pol, kelly_full=run(.02), kelly_half=run(.01), fixed_5pct=run(.05), note="ставка округляется до целых фишек, не меньше 1; поэтому разорение возможно и при правиле Келли")

def exp2(engine, rng, shoes=200000):
    f = tempfile.NamedTemporaryFile(delete=False).name; cfg = ["mode=path", "decks=6", "das=1", "h17=0", "cut=78", f"shoes={shoes}", "seed=41", f"out={f}"]
    subprocess.run([engine, *cfg], check=True); a = np.fromfile(f, "<i2").reshape(-1, 3); os.unlink(f)
    st, tc, x = a[:, 0].astype(bool), a[:, 1].astype(int), a[:, 2] / 2.0; sh = np.cumsum(st) - 1; n = len(x); half = sh < shoes // 2
    # Ставки выбираются по первой половине шузов, проверка на второй.
    # AUDIT P0-2 (вариант kelly_exp2_clip_fix.py): один автовыбираемый CLIP для
    # fit и lookup (хвосты >=500 наблюдений, иначе CLIP уменьшается), edge —
    # взвешенный PAVA по n бина вместо молчаливого 0 для редких бинов.
    from kelly_exp2_clip_fix import fit_edge_by_tc, fit_exact_kelly_by_tc
    CLIP, _edge_arr, _var_arr, _n_arr, tab = fit_edge_by_tc(tc, x, half, clip0=10, min_n=500)
    tab_exact = fit_exact_kelly_by_tc(tc, x, half, CLIP, tab)  # AUDIT P1: точный max E log(1+fX) по эмпирике бина (n>=500), иначе edge/var
    T = np.clip(tc, -CLIP, CLIP); te = ~half
    edge = {t: float(_edge_arr[t + CLIP]) for t in range(-CLIP, CLIP + 1)}
    var = {t: float(_var_arr[t + CLIP]) for t in range(-CLIP, CLIP + 1)}
    cnt_bin = {t: int(_n_arr[t + CLIP]) for t in range(-CLIP, CLIP + 1)}
    print(f"exp2: CLIP={CLIP} n_by_tc={cnt_bin}", flush=True)
    y, s2, k = x[te], sh[te] - sh[te][0], tab[T[te] + CLIP]; k_exact = tab_exact[T[te] + CLIP]; ns = s2[-1] + 1
    sums = lambda v: np.bincount(s2, v, ns); cnt = np.bincount(s2)
    r1 = np.corrcoef(y[:-1][s2[:-1] == s2[1:]], y[1:][s2[:-1] == s2[1:]])[0, 1]; m2 = s2[:-1] == s2[1:]
    ac = {lag: float(np.corrcoef(y[:-lag][s2[:-lag] == s2[lag:]], y[lag:][s2[:-lag] == s2[lag:]])[0, 1]) for lag in (1, 2, 5, 10)}
    acb = {lag: float(np.corrcoef(k[:-lag][s2[:-lag] == s2[lag:]], k[lag:][s2[:-lag] == s2[lag:]])[0, 1]) for lag in (1, 5, 10)}
    dep = dict(rounds=int(te.sum()), shoes=int(ns), autocorr_result=ac, se_autocorr=float(1 / math.sqrt(m2.sum())), autocorr_kelly_fraction=acb)
    z = y - y.mean(); dep["flat_variance_ratio_shoe_sum"] = float(sums(z).var() / (cnt.mean() * y.var()))
    res = []
    for nm, fr in (("полная Келли по Hi-Lo TC", k), ("точная Келли по эмпирическому распределению бина", k_exact), ("половинная", k / 2), ("полная, но минимум 0,1% капитала", np.maximum(k, .001)), ("постоянная 1% без счёта", np.full(len(y), .01))):
        g = np.log1p(np.maximum(fr * y, -.999999)); gs = sums(g); B = 200; m = ns // B; NP = 20  # AUDIT P1: 20 перестановок вместо одной
        def paths(v):
            c = np.cumsum(v[:m * B].reshape(m, B), 1); c0 = np.c_[np.zeros(m), c]; dd = (np.maximum.accumulate(c0, 1) - c0).max(1); return dd
        d1 = paths(gs); d2 = np.concatenate([paths(sums(g[rng.permutation(len(g))])) for _ in range(NP)])
        res.append(dict(rule=nm, growth_per_round=float(g.mean()), se_growth=float(gs.std(ddof=1) / ns ** .5 / cnt.mean()), growth_per_100_rounds=float(100 * g.mean()), mean_fraction=float(fr.mean()), share_rounds_bet=float((fr > 0).mean()), var_ratio_shoe_vs_iid=float(gs.var() / (cnt.mean() * g.var())), max_drawdown_200shoes_median=dict(actual=float(1 - np.exp(-np.median(d1))), permuted=float(1 - np.exp(-np.median(d2)))), p_dd20_200shoes=dict(actual=float((d1 > -math.log(.8)).mean()), permuted=float((d2 > -math.log(.8)).mean()), n_blocks=int(m), n_permutations=int(NP), se=float(math.sqrt(max((d1 > -math.log(.8)).mean() * (1 - (d1 > -math.log(.8)).mean()), 1e-9) / m)))))
    return dict(config=" ".join(cfg[:-1]), strategy="WoO 4-8 колод, без отклонений по счёту и страховки", units="доля капитала; 1 бокс", fit="первая половина шузов", test="вторая половина", clip=CLIP, edge_n_by_tc={str(t): cnt_bin[t] for t in range(-CLIP, CLIP + 1)}, edge_by_tc={str(t): [float(edge[t]), float(var[t]), float(tab[t + CLIP])] for t in range(-3, min(8, CLIP) + 1)}, exact_kelly_by_tc={str(t): float(tab_exact[t + CLIP]) for t in range(-CLIP, CLIP + 1)}, exact_kelly_note="точная Келли по эмпирическому распределению бина при n>=500 на fit-половине; иначе edge/var", dependence=dep, rules=res)

def main():
    p = argparse.ArgumentParser(); p.add_argument("--engine", default="./b22_engine"); p.add_argument("--out", default="../04_results"); a = p.parse_args(); rng = np.random.default_rng(20261223)
    old = {f: exact(.51, f, 500)["p_min"] for f in (.02, .05, .10)}
    r = dict(seed=20261223, regression_old_base=dict(check="риск ниже половины старта за 500 ставок, p=0,51", exact=old, old_mc=dict(zip((.02, .05, .10), (.081333, .562483, .87905)))), experiment1_overestimated_p=exp1(rng), experiment2_dependent_shoe=exp2(a.engine, rng), experiment3_fractions=exp3(rng), finite_horizon_target=finite_horizon())
    json.dump(r, open(os.path.join(a.out, "kelly_sensitivity.json"), "w"), ensure_ascii=False, indent=1); return r
if __name__ == "__main__":
    r = main(); print(json.dumps({k: v for k, v in r.items()}, ensure_ascii=False)[:14000])
