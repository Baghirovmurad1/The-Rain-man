#!/usr/bin/env python3
"""Stage 05: генераторы выборок и пробные функции с точно известным интегралом.

Все генераторы выдают массив формы (n, d) на [0,1)^d. Ни один генератор не
пропускает начальные точки и не прореживается: для последовательностей Соболя и
Халтона это разрушило бы свойство баланса цифровой сети.

Пробные функции подобраны так, чтобы точное значение интеграла было известно
аналитически, и чтобы предъявить оба случая, о которых говорит план этапа:
гладкую функцию и разрывную индикаторную.
"""
import numpy as np
from scipy.stats import qmc

METHODS = ("mc_pcg64", "lhs", "lattice_r1", "sobol_scrambled", "halton_scrambled")


# ---------------------------------------------------------------- генераторы
def sample(method, n, d, seed):
    """n точек в [0,1)^d методом method. n для Соболя обязано быть степенью двойки."""
    rng = np.random.default_rng(seed)
    if method == "mc_pcg64":
        return rng.random((n, d))
    if method == "lhs":
        return qmc.LatinHypercube(d=d, seed=rng).random(n)
    if method == "sobol_scrambled":
        m = int(round(np.log2(n)))
        if 2 ** m != n:
            raise ValueError("Соболь требует n = 2^m, получено n=%d" % n)
        eng = qmc.Sobol(d=d, scramble=True, seed=rng)
        # Строго random_base2: ни fast_forward, ни отбрасывания первой точки.
        return eng.random_base2(m)
    if method == "halton_scrambled":
        return qmc.Halton(d=d, scramble=True, seed=rng).random(n)
    if method == "lattice_r1":
        return lattice_rank1(n, d, rng)
    raise ValueError("неизвестный метод %r" % method)


_CBC_CACHE = {}


def generating_vector(n, d):
    """Образующий вектор решётки ранга 1, подобранный жадно по центрированному
    дискрепансу (упрощённый конструктивный поиск Коксамы). Кэшируется по (n, d):
    вектор детерминирован, рандомизация вносится только сдвигом."""
    key = (n, d)
    if key in _CBC_CACHE:
        return _CBC_CACHE[key]
    cand = [a for a in range(1, min(n, 512)) if np.gcd(a, n) == 1 and a % 2 == 1]
    if not cand:
        cand = [1]
    z = [1]
    pts = np.arange(n)
    for j in range(1, d):
        best, best_d = None, np.inf
        for a in cand[:64]:
            trial = np.stack([(pts * zi) % n for zi in z + [a]], axis=1) / n
            try:
                dd = qmc.discrepancy(trial, method="CD")
            except Exception:
                dd = np.inf
            if dd < best_d:
                best_d, best = dd, a
        z.append(best)
    _CBC_CACHE[key] = np.array(z, dtype=np.int64)
    return _CBC_CACHE[key]


def lattice_rank1(n, d, rng):
    """Решётка ранга 1 со случайным сдвигом: x_i = frac(i*z/n + Delta)."""
    z = generating_vector(n, d)
    base = np.outer(np.arange(n), z) / n
    shift = rng.random(d)
    return (base + shift) % 1.0


# ------------------------------------------------------- пробные функции
def f_smooth(x):
    """Гладкая: f(x) = prod_i exp(c_i x_i), c_i = 1/sqrt(d). Интеграл известен точно."""
    d = x.shape[1]
    c = 1.0 / np.sqrt(d)
    return np.exp(c * x.sum(axis=1))


def exact_smooth(d):
    c = 1.0 / np.sqrt(d)
    return float(((np.exp(c) - 1.0) / c) ** d)


def f_indicator(x):
    """Разрывная индикаторная: 1{sum x_i > d/2}. Точное значение 1/2 по симметрии.
    Это модель индикатора выигрыша на шоудауне, о разрывности которого warns план."""
    d = x.shape[1]
    return (x.sum(axis=1) > d / 2.0).astype(np.float64)


def exact_indicator(d):
    return 0.5


INTEGRANDS = {
    "smooth": (f_smooth, exact_smooth),
    "indicator": (f_indicator, exact_indicator),
}
