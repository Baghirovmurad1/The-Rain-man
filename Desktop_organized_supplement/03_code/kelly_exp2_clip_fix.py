#!/usr/bin/env python3
"""Фикс клиппинга опыта 2 Келли (AUDIT P0-2), вариант автора аудита-проверки.

Заменяет блок «fit по clip(tc,-10,10), lookup по clip(tc,-20,20) void kelly_supplement.exp2»:

- один CLIP общий для обучения и lookup; хвостовые бины (tc<=-CLIP, tc>=CLIP)
  обязаны иметь >= min_n наблюдений на обучающей половине, иначе CLIP
  автоматически уменьшается (но не ниже 1);
- edge по бину сглаживается взвешенным PAVA с весами = n бина (пустые бины
  исключены из PAVA и заполнены интерполяцией монотонного ряда), а не
  молчаливым edge=0 для редких бинов;
- n по каждому бину возвращается и печатается вызывающим кодом.

Использование в kelly_supplement.exp2:
    from kelly_exp2_clip_fix import fit_edge_by_tc
    clip, edge, var, n_by_bin, tab = fit_edge_by_tc(tc, x, half)
    T = np.clip(tc, -clip, clip); k = tab[T[te] + clip]

Самотест: python kelly_exp2_clip_fix.py [--hands 300000] — синтетика с
линейным edge(tc), печатает RMSE ставки старого и нового вариантов.
"""
import numpy as np


def pava(values, weights):
    """Взвешенный isotonic (PAVA), возвращает монотонно неубывающий ряд."""
    blocks = []
    for v, w in zip(values, weights):
        blocks.append([v * w, w, 1])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            x = blocks.pop()
            blocks[-1][0] += x[0]; blocks[-1][1] += x[1]; blocks[-1][2] += x[2]
    out = np.empty(len(values))
    i = 0
    for s, w, cnt in blocks:
        out[i:i + cnt] = s / w; i += cnt
    return out


def choose_clip(tc_fit, clip0=10, min_n=500):
    """Наибольший CLIP <= clip0, у которого оба хвоста (>=CLIP и <=-CLIP)
    на обучающей выборке имеют не меньше min_n наблюдений."""
    clip = int(clip0)
    while clip > 1:
        if (tc_fit <= -clip).sum() >= min_n and (tc_fit >= clip).sum() >= min_n:
            break
        clip -= 1
    return clip


def fit_edge_by_tc(tc, x, fit_mask, clip0=10, min_n=500):
    """Оценить edge/var/tab по TC на fit_mask одним и тем же CLIP везде.

    Возвращает (clip, edge, var, n_by_bin, tab) — dict/array по индексам
    t=-clip..clip; tab[t] = max(edge[t],0)/var[t]."""
    clip = choose_clip(tc[fit_mask], clip0, min_n)
    T = np.clip(tc, -clip, clip)
    ts = list(range(-clip, clip + 1))
    n_by = np.array([int((fit_mask & (T == t)).sum()) for t in ts])
    edge_raw = np.array([x[fit_mask & (T == t)].mean() if n > 0 else np.nan
                         for t, n in zip(ts, n_by)])
    var = np.array([x[fit_mask & (T == t)].var() if n > 500 else 1.3
                    for t, n in zip(ts, n_by)])
    have = n_by > 0
    edge = edge_raw.copy()
    edge[have] = pava(edge_raw[have], n_by[have].astype(float))
    # пустые внутренние бины: линейная интерполяция монотонного ряда
    idx = np.arange(len(ts))
    if (~have).any() and have.any():
        edge[~have] = np.interp(idx[~have], idx[have], edge[have])
    edge = np.where(np.isnan(edge), 0.0, edge)
    tab = np.maximum(edge, 0) / var
    return clip, edge, var, n_by, tab


def _synthetic(hands=300_000, seed=7):
    """Синтетика в духе проверки автора: TC блуждает, edge линейно растёт."""
    rng = np.random.default_rng(seed)
    tc = np.clip(np.rint(rng.normal(0, 2.5, hands)), -15, 15).astype(int)
    p = 0.5 + 0.004 * tc  # edge на единицу = 2p-1 = 0.008*tc
    x = np.where(rng.random(hands) < p, 1.0, -1.0)
    half = np.arange(hands) < hands // 2
    # старый вариант: fit clip ±10, lookup ±20, редкие бины -> edge 0
    edge_old = {}
    for t in range(-20, 21):
        m = half & (np.clip(tc, -10, 10) == np.clip(t, -10, 10))
        edge_old[t] = x[m].mean() if m.sum() > 500 else 0.0
    tab_old = np.array([max(edge_old[t], 0) / 1.3 for t in range(-20, 21)])
    k_old = tab_old[np.clip(tc[~half], -20, 20) + 20]
    clip, edge, var, n_by, tab = fit_edge_by_tc(tc, x, half)
    k_new = tab[np.clip(tc[~half], -clip, clip) + clip]
    k_true = np.maximum(0.008 * tc[~half], 0) / 1.3
    y = x[~half]
    rmse = lambda k: float(np.sqrt(np.mean((k - k_true) ** 2)))
    growth = lambda k: float(np.log1p(np.maximum(k * y, -0.999999)).mean())
    print(f"CLIP={clip} (автовыбор, min_n=500)")
    print("n_by_tc:", {t: int(n) for t, n in zip(range(-clip, clip + 1), n_by)})
    print(f"RMSE ставки: старый {rmse(k_old):.5f}  новый {rmse(k_new):.5f}")
    print(f"Лог-рост:    старый {growth(k_old):.3e}  новый {growth(k_new):.3e}  "
          f"оракул {growth(k_true):.3e}")
    return clip


if __name__ == "__main__":
    import argparse
    a = argparse.ArgumentParser(); a.add_argument("--hands", type=int, default=300_000)
    _synthetic(a.parse_args().hands)
