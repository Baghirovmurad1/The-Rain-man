#!/usr/bin/env python3
"""Робастный Келли для зависимых исходов (шаг 5 исследования).

Предыдущий анализ (kelly_supplement.py) рассматривал независимые ставки и
неопределённость p. Здесь неопределённость расширяется на зависимость:

Модель A — блок из m=2 одновременных ставок, гауссова копула с корреляцией
rho между исходами (каждый исход ±1, маргинальная вероятность победы p).
Совместное распределение S=X1+X2 известно в замкнутой форме через
двумерную нормальную CDF; рост E log(1+f*S) считается точно.
Робастная доля: max_f min_{(p,rho) в прямоугольнике неопределённости} g(f;p,rho).

Модель B — последовательность ставок с марковской зависимостью (лаг-1
корреляция rho при стационарной маргинале p). Для постоянной доли f
ожидаемый лог-рост на ставку от rho не зависит (важно!), но вероятности
просадок зависят от rho. Проверяется Монте-Карло против точного
биномиального DP независимого случая.

Модель C — блок из m ставок без возвращения (гипергеометрический шуз):
число побед W ~ Hypergeometric(N, K, m); робастная доля по интервалу K.

Во всех моделях робастная доля сравнивается с plug-in Келли (независимая
модель, точечная p) и с Risk-Constrained Kelly в iid-постановке.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from scipy import optimize, stats


# --------------------------------------------------------------------------- #
# Модель A: две одновременные ставки, гауссова копула
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=None)
def joint2(p: float, rho: float):
    """(P11, P10+P01, P00) для пары исходов ±1 с маргиналью p и копулой rho."""
    if rho == 0.0:
        p11 = p * p
    elif rho >= 0.999:
        p11 = p
    else:
        a = stats.norm.ppf(p)
        cov = [[1.0, rho], [rho, 1.0]]
        p11 = float(stats.multivariate_normal.cdf([a, a], mean=[0.0, 0.0], cov=cov))
    p11 = min(max(p11, 0.0), p)
    return p11, 2.0 * (p - p11), 1.0 - 2.0 * p + p11


def growth_block2(f: float, p: float, rho: float) -> float:
    """E log(1 + f*(X1+X2)) при ставке f на каждый исход (макс. экспозиция 2f)."""
    if f <= 0:
        return 0.0
    if 2 * f >= 1:
        return -np.inf
    qa, qb, qc = joint2(p, rho)
    return (qa * math.log1p(2 * f) + qb * math.log1p(0.0) + qc * math.log1p(-2 * f))


def _robust_obj_gauss(f, p_grid, rho_grid):
    return min(growth_block2(f, p, rho) for p in p_grid for rho in rho_grid)


def robust_fraction_gauss(p_lo: float, p_hi: float, rho_max: float):
    p_grid = np.linspace(p_lo, p_hi, 13)
    rho_grid = np.linspace(0.0, rho_max, 9)
    res = optimize.minimize_scalar(lambda f: -_robust_obj_gauss(f, p_grid, rho_grid),
                                   bounds=(0.0, 0.499), method="bounded",
                                   options=dict(xatol=1e-10))
    # глобальная проверка сеткой
    grid = np.linspace(0.0, 0.499, 401)
    vals = [_robust_obj_gauss(f, p_grid, rho_grid) for f in grid]
    f_grid = float(grid[int(np.argmax(vals))])
    return dict(f=float(res.x), worst_growth=float(-res.fun), f_grid=f_grid,
                worst_at_grid=float(max(vals)))


def plugin_fraction_block2(p: float, rho_assumed: float = 0.0) -> float:
    """Оптимальная f в блоке при известной (p, rho_assumed) — plug-in."""
    res = optimize.minimize_scalar(lambda f: -growth_block2(f, p, rho_assumed),
                                   bounds=(0.0, 0.499), method="bounded",
                                   options=dict(xatol=1e-10))
    return float(res.x)


def rck_fraction_iid(p: float, alpha: float = 0.5, beta: float = 0.1) -> float:
    """Risk-Constrained Kelly для одиночной ставки ±1 при верной p
    (Busseti–Ryu–Boyd): max E log при E[(1±f)^-lambda] <= 1."""
    lam = math.log(beta) / math.log(alpha)
    kelly = max(2 * p - 1, 0.0)
    g = lambda f: p * (1 + f) ** -lam + (1 - p) * (1 - f) ** -lam - 1
    if kelly == 0 or g(kelly) <= 0:
        return kelly
    return float(optimize.brentq(g, 1e-12, kelly))


# --------------------------------------------------------------------------- #
# Модель C: гипергеометрический блок (шуз без возвращения)
# --------------------------------------------------------------------------- #
def growth_hyper(f: float, N: int, K: int, m: int) -> float:
    if f <= 0:
        return 0.0
    if m * f >= 1:
        return -np.inf
    w = np.arange(0, m + 1)
    pmf = stats.hypergeom.pmf(w, N, K, m)
    S = 2 * w - m
    return float((pmf * np.log1p(f * S)).sum())


def robust_fraction_hyper(N: int, K_lo: int, K_hi: int, m: int):
    grid = np.linspace(0.0, 0.999 / m, 301)
    vals = [min(growth_hyper(f, N, K, m) for K in range(K_lo, K_hi + 1)) for f in grid]
    i = int(np.argmax(vals))
    f0 = float(grid[i])
    lo = float(grid[max(i - 1, 0)]); hi = float(grid[min(i + 1, len(grid) - 1)])
    res = optimize.minimize_scalar(
        lambda f: -min(growth_hyper(f, N, K, m) for K in range(K_lo, K_hi + 1)),
        bounds=(lo, hi), method="bounded", options=dict(xatol=1e-10))
    return dict(f=float(res.x), worst_growth=float(-res.fun), K_grid_param=float(f0))


# --------------------------------------------------------------------------- #
# Модель B: марковская последовательность исходов
# --------------------------------------------------------------------------- #
def markov_wins(rng: np.random.Generator, n_paths: int, horizon: int,
                p: float, rho: float) -> np.ndarray:
    """Булева матрица исходов: стационарная маргиналь p, лаг-1 корреляция rho."""
    p11 = p + rho * (1 - p)          # P(win | prev win)
    p10 = p * (1 - rho)              # P(win | prev loss)
    U = rng.random((n_paths, horizon))
    out = np.empty((n_paths, horizon), dtype=bool)
    out[:, 0] = rng.random(n_paths) < p
    for t in range(1, horizon):
        prev = out[:, t - 1]
        prob = np.where(prev, p11, p10)
        out[:, t] = U[:, t] < prob
    return out


def exact_iid_drawdown(p: float, f: float, horizon: int, level: float = 0.5):
    """Точный DP независимого случая: P(min W < level) при постоянной доле f."""
    if f <= 0:
        return dict(p_min=0.0, p_loss=0.0)
    u, d = math.log1p(f), math.log1p(-f)
    a = np.array([1.0])
    L = math.log(level)
    for t in range(1, horizon + 1):
        b = np.zeros(t + 1)
        b[:-1] += a * (1 - p); b[1:] += a * p
        j = np.arange(t + 1)
        b[j * u + (t - j) * d < L - 1e-12] = 0
        a = b
    j = np.arange(horizon + 1)
    w = j * u + (horizon - j) * d
    p_loss = float(stats.binom.pmf(j, horizon, p)[w < -1e-12].sum())
    return dict(p_min=float(1 - a.sum()), p_loss=p_loss)


def exact_markov_drawdown(p: float, f: float, horizon: int, rho: float,
                          level: float = 0.5):
    """Точный DP для марковской последовательности (шаг 5, продолжение).

    Лаг-1 корреляция rho при маргинали p (та же параметрика, что в markov_wins:
    p11 = p + rho*(1-p), p10 = p*(1-rho)); постоянная доля f; богатство
    W_t = (1+f)^w (1-f)^(t-w) зависит только от числа побед w.

    Возвращает dict(p_min, p_loss):
    - p_min = P(min_{t<=H} W_t < level) — масса гасится в момент ПЕРВОГО
      пробоя (как в exact_iid_drawdown);
    - p_loss = P(W_H < level) — по негашёному (total) распределению.
    rho=0 даёт iid-случай (сверяется с exact_iid_drawdown до 1e-12).
    Состояния — массивы numpy размера O(H); шаг O(H), всего O(H^2) элементов.
    """
    if f <= 0:
        return dict(p_min=0.0, p_loss=0.0)
    u, d = math.log1p(f), math.log1p(-f)
    L = math.log(level) - 1e-12
    p11 = p + rho * (1 - p)
    p10 = p * (1 - rho)
    n = horizon + 2
    a0 = np.zeros(n)   # живая масса, последний исход — проигрыш
    a1 = np.zeros(n)   # живая масса, последний исход — победа
    t0 = np.zeros(n)   # негашёное распределение (для p_loss)
    t1 = np.zeros(n)
    p_hit = 0.0
    # шаг 1: маргинальная вероятность p
    a1[1] = t1[1] = p
    a0[0] = t0[0] = 1.0 - p
    w_idx = np.arange(n)
    for t in range(1, horizon + 1):
        if t > 1:
            win = np.zeros(n); loss = np.zeros(n)
            win[1:] = a0[:-1] * p10 + a1[:-1] * p11
            loss[:] = a0 * (1 - p10) + a1 * (1 - p11)
            a0, a1 = loss, win
            tw = np.zeros(n); tl = np.zeros(n)
            tw[1:] = t0[:-1] * p10 + t1[:-1] * p11
            tl[:] = t0 * (1 - p10) + t1 * (1 - p11)
            t0, t1 = tl, tw
        # первый пробой на шаге t
        below = (w_idx * u + (t - w_idx) * d) < L
        p_hit += float(a0[below].sum() + a1[below].sum())
        a0 = np.where(below, 0.0, a0)
        a1 = np.where(below, 0.0, a1)
    p_loss = float(t0[below].sum() + t1[below].sum())
    return dict(p_min=p_hit, p_loss=p_loss)


def drawdown_worst_case(f: float, p_lo: float, p_hi: float, rho_max: float,
                        horizon: int, level: float = 0.5,
                        p_grid: int = 3, rho_grid: int = 3):
    """Худшая на сетке P(min W < level) по прямоугольнику (p, rho)."""
    ps = list(np.linspace(p_lo, p_hi, p_grid))
    rhos = list(np.linspace(0.0, rho_max, rho_grid))
    best = (-1.0, None, None)
    for pp in ps:
        for rr in rhos:
            v = exact_markov_drawdown(pp, f, horizon, rr, level)["p_min"]
            if v > best[0]:
                best = (v, pp, rr)
    return dict(worst_p_min=best[0], p_argmax=best[1], rho_argmax=best[2],
                p_grid=ps, rho_grid=rhos)


def robust_fraction_drawdown(p_lo: float, p_hi: float, rho_max: float,
                             horizon: int, beta: float, level: float = 0.5,
                             tol: float = 1e-5):
    """Максимальная доля f такое, что худшая на сетке просадка
    P(min W < level) ≤ beta (модели робастного Келли, шаг 5: ограничение
    просадки при зависимостях вместо максимизации роста).

    Бисекция по f; предполагается монотонность P_hit(f) (проверяется
    сеткой в run_kelly_dependent_ext.py).
    """
    lo, hi = 0.0, 0.5
    while drawdown_worst_case(hi, p_lo, p_hi, rho_max, horizon,
                              level)["worst_p_min"] < beta and hi < 16:
        hi *= 2  # страховка: при f=0.5 просадка почти гарантирована
    evals = []
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        w = drawdown_worst_case(mid, p_lo, p_hi, rho_max, horizon, level)
        evals.append(dict(f=mid, worst_p_min=w["worst_p_min"],
                          p_argmax=w["p_argmax"], rho_argmax=w["rho_argmax"]))
        if w["worst_p_min"] > beta:
            hi = mid
        else:
            lo = mid
        if hi - lo < tol:
            break
    final = drawdown_worst_case(lo, p_lo, p_hi, rho_max, horizon, level)
    return dict(f=lo, worst_p_min=final["worst_p_min"],
                p_argmax=final["p_argmax"], rho_argmax=final["rho_argmax"],
                beta=beta, horizon=horizon, level=level,
                rho_max=rho_max, p_range=[p_lo, p_hi],
                n_bisection_evals=len(evals))


def simulate_rules(wins: np.ndarray, fractions: dict):
    """Рост на ставку и P(min W<0.5) для постоянных долей по матрице исходов."""
    H = wins.shape[1]
    out = {}
    for name, f in fractions.items():
        if f <= 0:
            out[name] = dict(f=0.0, growth_per_bet=0.0, p_min_below_half=0.0)
            continue
        inc = np.where(wins, math.log1p(f), math.log1p(-f))
        W = np.cumsum(inc, axis=1)
        out[name] = dict(
            f=float(f),
            growth_per_bet=float(W[:, -1].mean() / H),
            se_growth=float(W[:, -1].std(ddof=1) / H / math.sqrt(len(W))),
            p_min_below_half=float((W.min(axis=1) < math.log(0.5) - 1e-12).mean()),
        )
    return out


# --------------------------------------------------------------------------- #
# Эксперимент шага 5
# --------------------------------------------------------------------------- #
def experiment(seed: int = 20261224):
    rng = np.random.default_rng(seed)
    # наблюдаемая выборка как в kelly_supplement exp3: 220 побед из 400
    wins_obs, n_obs = 220, 400
    p_hat = wins_obs / n_obs
    p_lo = float(stats.beta.ppf(0.05, wins_obs, n_obs - wins_obs + 1))  # CP95 односторонняя
    p_hi = 0.57
    rho_max = 0.5

    rob = robust_fraction_gauss(p_lo, p_hi, rho_max)
    f_plugin = plugin_fraction_block2(p_hat, 0.0)
    f_rck = rck_fraction_iid(p_hat)
    rules = {
        "plug-in iid Kelly (блок)": f_plugin,
        "робастная (p,rho прямоугольник)": rob["f"],
        "половинная plug-in": 0.5 * f_plugin,
        "RCK iid (на ставку, в блоке)": f_rck,
    }
    scenarios = []
    for p_true in (0.49, 0.51, p_hat, 0.57):
        for rho_true in (0.0, 0.25, 0.5, 0.75):
            row = dict(p_true=p_true, rho_true=rho_true,
                       growth={nm: growth_block2(f, p_true, rho_true) for nm, f in rules.items()})
            scenarios.append(row)

    # модель C: шуз из 104 карт, блок m=6; K соответствует p~0.51
    hyper = robust_fraction_hyper(N=104, K_lo=48, K_hi=58, m=6)
    hyper_plugin_f = float(optimize.minimize_scalar(
        lambda f: -growth_hyper(f, 104, 54, 6), bounds=(0, 0.999 / 6),
        method="bounded").x)

    # модель B: марковские последовательности, горизонт 500
    H, NPATH = 500, 20000
    markov = {}
    fr_rules = {"plug-in": max(2 * p_hat - 1, 0.0),
                "робастная блок-f": rob["f"],
                "половинная": 0.5 * max(2 * p_hat - 1, 0.0)}
    for rho_true in (0.0, 0.3, 0.6):
        W = markov_wins(rng, NPATH, H, 0.51, rho_true)
        sim = simulate_rules(W, fr_rules)
        exact = {nm: exact_iid_drawdown(0.51, f, H) for nm, f in fr_rules.items()}
        markov[str(rho_true)] = dict(sim=sim, exact_iid=exact)

    return dict(
        observed=dict(wins=wins_obs, n=n_obs, p_hat=p_hat, p_lo95=p_lo, p_hi=p_hi, rho_max=rho_max),
        gauss_block=dict(robust=rob, fractions=rules, scenarios=scenarios),
        hyper_block=dict(N=104, m=6, K_range=[48, 58], robust=hyper,
                           plugin_at_K54=hyper_plugin_f),
        markov=dict(horizon=H, paths=NPATH, p_true=0.51, fractions=fr_rules, by_rho=markov),
        seed=seed,
    )


if __name__ == "__main__":
    import json, sys
    res = experiment()
    print(json.dumps(res["gauss_block"]["fractions"], indent=1))
    print("robust:", res["gauss_block"]["robust"])
    print("hyper:", res["hyper_block"])
    for rho, d in res["markov"]["by_rho"].items():
        print("rho", rho, {k: (round(v["growth_per_bet"], 6), round(v["p_min_below_half"], 4))
                           for k, v in d["sim"].items()})
