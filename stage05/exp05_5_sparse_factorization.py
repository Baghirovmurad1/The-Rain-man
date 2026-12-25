#!/usr/bin/env python3
"""Stage 05, шаг 05.5: разреженная факторизация матрицы выплат вместо плотного SVD.

Входной документ (раздел 3.3) предупреждает: в Tree уже строится разрежённая матрица выплат
s.A, и предложение применить к ней усечённое сингулярное разложение сталкивается с тем,
что остаток после вычитания лучшего плотного приближения ранга 1 часто оказывается
ПОЛНОСТЬЮ ПЛОТНЫМ. Это превращает умножение за O(nnz) в операцию за O(n^2) по времени и
памяти и может исказить стратегическую структуру.

Здесь это проверяется измерением на реальных матрицах выплат проекта (Kuhn, Leduc, river):
  1) измеряется разреженность и память исходной матрицы;
  2) строится плотное усечённое SVD и измеряется плотность остатка, время и память;
  3) строится разреженная альтернатива с сохранением разреженности;
  4) итоговая стратегия ВСЕГДА оценивается на точной исходной матрице, как требует план.

Запуск:  python3 stage05/exp05_5_sparse_factorization.py
"""
import json
import os
import resource
import sys
import time

import numpy as np
import scipy.sparse as sp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "code", "experiments"))
import run_solver_benchmark as rb  # noqa: E402

DATA = os.path.join(ROOT, "stage05", "data")
GAMES = ("kuhn", "leduc", "river")
RANKS = (1, 2, 4, 8, 16)


def rss_mib():
    """Пиковая память процесса, МиБ (ru_maxrss в КиБ в Linux)."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def dense_svd_study(A, ranks):
    """Плотное усечённое SVD: плотность остатка, время, память."""
    t0 = time.time()
    Ad = np.asarray(A.todense())
    t_dense = time.time() - t0
    t0 = time.time()
    U, s, Vt = np.linalg.svd(Ad, full_matrices=False)
    t_svd = time.time() - t0
    out = dict(shape=list(A.shape), nnz=int(A.nnz), density=float(A.nnz) / (A.shape[0] * A.shape[1]),
               dense_bytes=int(Ad.nbytes), dense_build_seconds=round(t_dense, 6),
               svd_seconds=round(t_svd, 6), ranks=[])
    for k in ranks:
        if k > len(s):
            continue
        R = Ad - (U[:, :k] * s[:k]) @ Vt[:k, :]
        # «плотность» остатка: доля элементов, превышающих 1e-12 по модулю
        dens = float(np.mean(np.abs(R) > 1e-12))
        err = float(np.linalg.norm(R) / np.linalg.norm(Ad))
        out["ranks"].append(dict(rank=k, residual_density=dens,
                                 relative_frobenius_error=err,
                                 residual_bytes=int(R.nbytes)))
    return out


def sparse_alternative(A, tol_ranks):
    """Разреженная альтернатива: оставляем произведение в разрежённом виде и
    пороговаем остаток, сохраняя его разреженным. measures nnz, время умножения и память."""
    m = A.shape[0]
    res = []
    # базовый вариант: сама матрица остаётся CSR — «факторизация» тождественная
    t0 = time.time()
    v = np.random.default_rng(0).standard_normal(A.shape[1])
    for _ in range(200):
        _ = A @ v
    t_csr = (time.time() - t0) / 200.0
    res.append(dict(variant="исходная CSR без факторизации", nnz=int(A.nnz),
                    density=float(A.nnz) / (A.shape[0] * A.shape[1]),
                    matvec_seconds=t_csr, bytes=int(A.data.nbytes + A.indices.nbytes + A.indptr.nbytes)))
    # разреженное усечение: оставляем только наибольшие по модулю элементы каждой строки
    for frac in tol_ranks:
        C = A.tocsr(copy=True)
        indptr, indices, data = [0], [], []
        for i in range(C.shape[0]):
            a, b = C.indptr[i], C.indptr[i + 1]
            row_i, row_d = C.indices[a:b], C.data[a:b]
            keep = max(1, int(round(frac * len(row_d)))) if len(row_d) else 0
            if 0 < keep < len(row_d):
                sel = np.argpartition(-np.abs(row_d), keep - 1)[:keep]
                row_i, row_d = row_i[sel], row_d[sel]
            indices.extend(row_i.tolist())
            data.extend(row_d.tolist())
            indptr.append(len(indices))
        T = sp.csr_matrix((np.array(data), np.array(indices), np.array(indptr)), shape=C.shape)
        rel = float(sp.linalg.norm(A - T) / sp.linalg.norm(A)) if sp.linalg.norm(A) > 0 else 0.0
        t0 = time.time()
        for _ in range(200):
            _ = T @ v
        t_t = (time.time() - t0) / 200.0
        res.append(dict(variant="разреженное усечение, доля %.2f собственных ненулевых в строке" % frac,
                        nnz=int(T.nnz), density=float(T.nnz) / (A.shape[0] * A.shape[1]),
                        matvec_seconds=t_t, relative_frobenius_error=rel,
                        bytes=int(T.data.nbytes + T.indices.nbytes + T.indptr.nbytes)))
    return res


def solve_on_matrix(T, A_use):
    """Решить игру на (возможно возмущённой) матрице A_use в последовательной форме и
    вернуть оптимальные стратегии. Далее они оцениваются на ТОЧНОЙ исходной T.A."""
    from scipy.optimize import linprog
    def cons(p):
        m = len(T.par[p]) + 1; r, c, v = [0], [0], [1.0]
        for i, q in enumerate(T.par[p]):
            r.append(i + 1); c.append(q); v.append(-1.0)
            for j in range(len(T.acts[p][i])): r.append(i + 1); c.append(T.first[p][i] + j); v.append(1.0)
        e = np.zeros(m); e[0] = 1
        return sp.csr_matrix((v, (r, c)), shape=(m, T.nseq[p])), e
    E, e = cons(0); F, f = cons(1)
    n, m = T.nseq[0], F.shape[0]
    r = linprog(np.r_[np.zeros(n), -f], A_ub=sp.hstack([-A_use.T, F.T]), b_ub=np.zeros(A_use.shape[1]),
                A_eq=sp.hstack([E, sp.csr_matrix((E.shape[0], m))]), b_eq=e,
                bounds=[(0, None)] * n + [(None, None)] * m, method="highs")
    if r.status != 0:
        return None
    x = np.maximum(r.x[:n], 0)
    yv = np.maximum(r.x[n:], 0)
    out = []
    for p, plan in ((0, x), (1, yv)):
        pol = []
        for i in range(len(T.par[p])):
            f0 = T.first[p][i]; k = len(T.acts[p][i])
            w = plan[f0:f0 + k] if f0 + k <= len(plan) else np.zeros(k)
            ssum = w.sum()
            pol.append(w / ssum if ssum > 0 else np.full(k, 1.0 / k))
        out.append(pol)
    return out


def strategy_quality(T, A_variants):
    """Итоговая стратегия ВСЕГДА оценивается на ТОЧНОЙ исходной матрице T.A."""
    pol = [T.uniform(0), T.uniform(1)]
    out = dict(uniform_policy_on_exact_matrix=T.evaluate(pol), variants=[])
    A0 = T.A.tocsr()
    for label, A_use in A_variants:
        pols = solve_on_matrix(T, A_use)
        if pols is None:
            out["variants"].append(dict(variant=label, solved=False))
            continue
        ev = T.evaluate(pols)          # оценка на ТОЧНОЙ исходной матрице T.A
        out["variants"].append(dict(variant=label, solved=True,
                                    solved_value_on_perturbed=None,
                                    evaluated_on_exact_matrix=ev))
    return out


def main():
    os.makedirs(DATA, exist_ok=True)
    res = dict(step="05.5 разреженная факторизация матрицы выплат",
               note="Стратегия оценивается только на точной исходной матрице, как требует план этапа.",
               games={})
    for gname in GAMES:
        t0 = time.time()
        game = rb.load(gname)
        T = rb.Tree(game)
        A = T.A
        print("\n=== %s: форма %s, nnz %d, плотность %.6f, пик памяти %.1f МиБ ==="
              % (gname, A.shape, A.nnz, A.nnz / (A.shape[0] * A.shape[1]), rss_mib()), flush=True)
        svd = dense_svd_study(A, RANKS)
        for r in svd["ranks"]:
            print("   SVD ранг %2d: плотность остатка %.6f, отн. ошибка %.3e, остаток %d байт"
                  % (r["rank"], r["residual_density"], r["relative_frobenius_error"], r["residual_bytes"]), flush=True)
        alt = sparse_alternative(A, (1.0, 0.5, 0.25, 0.1, 0.05))
        for a in alt:
            print("   %-52s nnz %8d  плотн. %.6f  matvec %.3e с  %8d байт  отн.ошибка %.3e"
                  % (a["variant"], a["nnz"], a["density"], a["matvec_seconds"], a["bytes"],
                     a.get("relative_frobenius_error", 0.0)), flush=True)
        # варианты матриц: плотное усечённое SVD и разреженное усечение
        Ad = np.asarray(A.todense()); U, sg, Vt = np.linalg.svd(Ad, full_matrices=False)
        variants = []
        for k in (1, 2, 4):
            if k <= len(sg):
                variants.append(("плотное SVD ранга %d" % k, sp.csr_matrix((U[:, :k] * sg[:k]) @ Vt[:k, :])))
        for frac in (0.5, 0.25, 0.1):
            C = A.tocsr(copy=True); indptr, indices, data = [0], [], []
            for i in range(C.shape[0]):
                a, b = C.indptr[i], C.indptr[i + 1]
                ri, rd = C.indices[a:b], C.data[a:b]
                keep = max(1, int(round(frac * len(rd)))) if len(rd) else 0
                if 0 < keep < len(rd):
                    sel = np.argpartition(-np.abs(rd), keep - 1)[:keep]; ri, rd = ri[sel], rd[sel]
                indices.extend(ri.tolist()); data.extend(rd.tolist()); indptr.append(len(indices))
            variants.append(("разреженное усечение %.2f" % frac,
                             sp.csr_matrix((np.array(data), np.array(indices), np.array(indptr)), shape=C.shape)))
        exact_val = T.lp()
        q = strategy_quality(T, variants)
        for v in q["variants"]:
            if v.get("solved"):
                e = v["evaluated_on_exact_matrix"]
                print("   %-26s -> exploitability на ТОЧНОЙ матрице %.6e, NashConv %.6e"
                      % (v["variant"], e["exploitability"], e["nash_conv"]), flush=True)
        print("   точная цена игры (LP на исходной матрице): %.12f" % exact_val, flush=True)
        res["games"][gname] = dict(shape=list(A.shape), nnz=int(A.nnz),
                                   infosets=[len(T.par[0]), len(T.par[1])], sequences=list(T.nseq),
                                   exact_game_value_lp=float(exact_val),
                                   dense_svd=svd, sparse_alternatives=alt,
                                   strategy_on_exact_matrix=q,
                                   peak_rss_mib=rss_mib(), seconds=round(time.time() - t0, 2))
    path = os.path.join(DATA, "exp05_5_sparse_factorization.json")
    with open(path, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("\nwrote", path)


if __name__ == "__main__":
    main()
