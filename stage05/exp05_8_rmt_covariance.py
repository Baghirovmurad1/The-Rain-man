#!/usr/bin/env python3
"""Stage 05, шаг 05.8: RMT против Ledoit–Wolf против PCA с порогом Gavish–Donoho.

План этапа требует сравнивать эти методы для моделей оппонентов ТОЛЬКО при достаточном
объёме наблюдений (n >> p) и обязательно перенормировать диагональ корреляционной
матрицы к единице после реконструкции.

ВАЖНОЕ ОГРАНИЧЕНИЕ ЧЕСТНОСТИ: реальной базы историй раздач оппонентов в репозитории нет.
Опыт ставится на СИНТЕТИЧЕСКИХ данных с заранее известной факторной структурой, поэтому
он проверяет методику и поведение оценщиков, а не даёт оценку качества на реальной игре.
Этот вывод на реальную игру не переносится.

Признаки моделируют поведение оппонента: VPIP, PFR, 3-bet, частота контбета по улицам,
частота фолда на 3-bet, агрессия по улицам, распределение сайзингов.

Запуск:  python3 stage05/exp05_8_rmt_covariance.py
"""
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "stage05", "data")

FEATURES = ["vpip", "pfr", "three_bet", "fold_to_3bet", "cbet_flop", "cbet_turn", "cbet_river",
            "agg_flop", "agg_turn", "agg_river", "fold_to_cbet", "bet_size_tendency"]
P = len(FEATURES)
MASTER_SEED = 20261225
N_FACTORS = 3


def true_correlation(p=P, n_factors=N_FACTORS, seed=99991):
    """Истинная корреляция: факторная структура плюс независимая составляющая."""
    rng = np.random.default_rng(seed)
    L = rng.standard_normal((p, n_factors)) * 0.6
    C = L @ L.T + np.eye(p) * 0.5
    d = np.sqrt(np.diag(C))
    R = C / np.outer(d, d)
    return R


def sample_data(R, n, rng):
    X = rng.multivariate_normal(np.zeros(len(R)), R, size=n)
    return X


def corr(X):
    Z = (X - X.mean(axis=0)) / X.std(axis=0, ddof=1)
    return (Z.T @ Z) / len(Z), Z


def rmt_clip(R, n, p):
    """Клиппинг по Марченко — Пастуру: собственные значения ниже верхней границы
    шумовой зоны заменяются их средним с сохранением следа."""
    w, Q = np.linalg.eigh(R)
    w = w[::-1]
    Q = Q[:, ::-1]
    lam_plus = (1.0 + np.sqrt(p / n)) ** 2
    noise = w <= lam_plus
    w2 = w.copy()
    if noise.any() and noise.sum() < len(w):
        w2[noise] = w[noise].mean()
    elif noise.all():
        w2[:] = w.mean()
    else:
        w2[0] = w[0]
        w2[1:] = w[1:].mean()
    Rr = (Q * w2) @ Q.T
    return Rr, float(lam_plus), int(noise.sum())


def ledoit_wolf_identity(R, Z):
    """Линейное сжатие к единичной матрице, стандартная формула Ledoit–Wolf.
    Интенсивность: delta = sum_ij pi_ij / ||R - I||_F^2,
    pi_ij = (1/n) sum_k (z_ki z_kj - r_ij)^2,  z — стандартизованные наблюдения."""
    n, p = Z.shape
    pi_mat = np.zeros((p, p))
    for i in range(p):
        for j in range(p):
            pi_mat[i, j] = np.mean((Z[:, i] * Z[:, j] - R[i, j]) ** 2) / n
    num = pi_mat.sum()
    den = ((R - np.eye(p)) ** 2).sum()
    delta = 1.0 if den <= 0 else float(min(1.0, max(0.0, num / den)))
    return (1.0 - delta) * R + delta * np.eye(p), delta


def pca_gavish_donoho(X, R):
    """Hard threshold по Gavish–Donoho для неизвестного уровня шума.
    Порог: tau = omega(beta) * median(singular values), beta = min(p,n)/max(p,n)."""
    n, p = X.shape
    Z = (X - X.mean(axis=0)) / X.std(axis=0, ddof=1)
    sv = np.linalg.svd(Z, compute_uv=False) / np.sqrt(n)
    beta = min(p, n) / max(p, n)
    omega = 0.56 * beta ** 3 - 0.95 * beta ** 2 + 1.82 * beta + 1.43
    tau = omega * np.median(sv)
    keep = int((sv > tau).sum())
    U, s, Vt = np.linalg.svd(Z / np.sqrt(n), full_matrices=False)
    s2 = np.where(s > tau, s, 0.0)
    # ковариация признаков: Z^T Z / n = V diag(s^2) V^T, поэтому берутся ПРАВЫЕ векторы
    Rr = (Vt.T * (s2 ** 2)) @ Vt
    d = np.sqrt(np.diag(Rr))
    d[d == 0] = 1.0
    Rr = Rr / np.outer(d, d)
    return Rr, float(tau), keep


def renormalize(R):
    d = np.sqrt(np.clip(np.diag(R), 1e-300, None))
    return R / np.outer(d, d)


def frob(A, B):
    return float(np.linalg.norm(A - B, "fro"))


def main():
    os.makedirs(DATA, exist_ok=True)
    t0 = time.time()
    Rtrue = true_correlation()
    p = P
    res = dict(step="05.8 RMT против Ledoit-Wolf против PCA(GD) для моделей оппонентов",
               features=FEATURES, p=p, n_factors=N_FACTORS, master_seed=MASTER_SEED,
               data_caveat=("СИНТЕТИЧЕСКИЕ данные с известной факторной структурой. Реальной базы "
                            "историй раздач оппонентов в репозитории нет. Проверяется методика, "
                            "а не качество на реальной игре; вывод на реальную игру не переносится."),
               design_constraint=("План этапа требует достаточного объёма наблюдений (n >> p) и "
                                  "обязательной перенормировки диагонали к единице."),
               true_correlation=Rtrue.tolist(), by_n={})

    rng = np.random.default_rng(MASTER_SEED)
    for n in (60, 120, 300, 1000, 3000, 10000):
        reps = 25
        acc = {k: [] for k in ("sample", "rmt", "rmt_no_renorm", "lw", "lw_no_renorm", "pca_gd", "pca_gd_no_renorm")}
        diag_err = {k: [] for k in ("rmt", "lw", "pca_gd")}
        extra = dict(lam_plus=[], n_noise=[], delta_lw=[], tau_gd=[], rank_gd=[])
        for r in range(reps):
            X = sample_data(Rtrue, n, np.random.default_rng(MASTER_SEED + 1000 * n + r))
            R, Z = corr(X)
            acc["sample"].append(frob(R, Rtrue))

            Rr, lam_plus, nnoise = rmt_clip(R, n, p)
            extra["lam_plus"].append(lam_plus); extra["n_noise"].append(nnoise)
            acc["rmt_no_renorm"].append(frob(Rr, Rtrue))
            diag_err["rmt"].append(float(np.max(np.abs(np.diag(Rr) - 1.0))))
            acc["rmt"].append(frob(renormalize(Rr), Rtrue))

            Rw, delta = ledoit_wolf_identity(R, Z)
            extra["delta_lw"].append(delta)
            acc["lw_no_renorm"].append(frob(Rw, Rtrue))
            diag_err["lw"].append(float(np.max(np.abs(np.diag(Rw) - 1.0))))
            acc["lw"].append(frob(renormalize(Rw), Rtrue))

            Rp, tau, keep = pca_gavish_donoho(X, R)
            extra["tau_gd"].append(tau); extra["rank_gd"].append(keep)
            acc["pca_gd_no_renorm"].append(frob(Rp, Rtrue))
            diag_err["pca_gd"].append(float(np.max(np.abs(np.diag(Rp) - 1.0))))
            acc["pca_gd"].append(frob(renormalize(Rp), Rtrue))

        row = {k: dict(mean=float(np.mean(v)), sd=float(np.std(v, ddof=1))) for k, v in acc.items()}
        res["by_n"][str(n)] = dict(n=n, p=p, n_over_p=n / p, reps=reps, frobenius_error=row,
                                   max_diagonal_error_before_renormalization={k: float(np.mean(v)) for k, v in diag_err.items()},
                                   lam_plus=float(np.mean(extra["lam_plus"])),
                                   noise_eigenvalues_mean=float(np.mean(extra["n_noise"])),
                                   lw_delta_mean=float(np.mean(extra["delta_lw"])),
                                   gd_tau_mean=float(np.mean(extra["tau_gd"])),
                                   gd_rank_mean=float(np.mean(extra["rank_gd"])))
        print("n=%5d (n/p %6.1f):  выборка %.4f | RMT %.4f | LW %.4f | PCA-GD %.4f  ||  без перенорм.: RMT %.4f LW %.4f GD %.4f"
              % (n, n / p, row["sample"]["mean"], row["rmt"]["mean"], row["lw"]["mean"], row["pca_gd"]["mean"],
                 row["rmt_no_renorm"]["mean"], row["lw_no_renorm"]["mean"], row["pca_gd_no_renorm"]["mean"]), flush=True)

    res["seconds"] = round(time.time() - t0, 1)
    path = os.path.join(DATA, "exp05_8_rmt_covariance.json")
    with open(path, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("wrote", path, "%.1f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
