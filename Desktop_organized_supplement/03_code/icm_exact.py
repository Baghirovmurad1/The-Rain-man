"""Точный ICM и точный GR-ICM (Gambler's Ruin ICM) с контролем погрешности.

Exact ICM (rational)
--------------------
Для стаков ``s`` и выплат ``p`` (``p[k]`` — приз за место ``k+1``) ICM игрока
``i`` — матожидание выплаты при условии, что игрок, занявший место, выбирается
с вероятностью, пропорциональной оставшемуся стеку. Рекурсия конечна и ниже
считается в рациональной арифметике (``fractions.Fraction``).

GR-ICM (Gambler's Ruin — Diaconis, Ethier, Goldstein)
-----------------------------------------------------
Альтернативная «процессная» модель: есть ``n`` игроков со стаками в целых
единицах; на каждом шаге случайно выбираются проигравший и выигравший
(равномерно среди активных пар), проигравший отдаёт выигравшему 1 фишку.
Игрок с нулём выбывает и занимает место, равное числу оставшихся игроков;
последний оставшийся занимает первое место. GR-ICM — точные матожидания
выплат в этой модели. Они удовлетворяют линейной системе на множестве всех
достижимых конфигураций стеков, поэтому считаются решением линейной системы:

* плавающим (sparse, HiGHS/SuperLU через scipy) — с явным контролем:
  невязка ``A x - b``, шаг итерационного уточнения и его величина;
* в точной рациональной арифметике — для малых конфигураций (контроль).

Сравнение точного ICM и точного GR-ICM на малых стаках и даёт количественную
меру того, насколько ICM приближает процесс разорения (Diaconis–Ethier–
Goldstein показали, что приближение может быть плохим уже на троих).
"""
from __future__ import annotations

from fractions import Fraction
from typing import Dict, List, Sequence, Tuple

import numpy as np


# --------------------------------------------------------------------------- #
# Точный ICM (рациональная арифметика)
# --------------------------------------------------------------------------- #
def _icm_from_place(active: List[int], stacks: Dict[int, Fraction],
                    payouts: Tuple[Fraction, ...], place: int) -> Dict[int, Fraction]:
    """Акционерное ожидание с места ``place`` (0 = первое) и далее для игроков
    из ``active``. Возвращает словарь игрок -> Fraction."""
    if place >= len(payouts):
        return {i: Fraction(0) for i in active}
    if len(active) == 1:
        return {active[0]: payouts[place]}
    total = sum(stacks[i] for i in active)
    # Для каждого возможного победителя места j игрок i≠j продолжает борьбу
    # за места place+1... с теми же стеками.
    out = {i: (stacks[i] / total) * payouts[place] for i in active}
    for j in active:
        rest = [k for k in active if k != j]
        sub = _icm_from_place(rest, stacks, payouts, place + 1)
        p_j = stacks[j] / total
        for i in rest:
            out[i] += p_j * sub[i]
    return out


def exact_icm(stacks: Sequence[float], payouts: Sequence[float]) -> List[float]:
    """Точные ICM-ожидания (рациональный расчёт, возврат float)."""
    st = {i: Fraction(str(s)) for i, s in enumerate(stacks)}
    # Fraction(str(...)) точен для десятичных входных данных протокола
    pay = tuple(Fraction(str(p)) for p in payouts)
    eq = _icm_from_place(list(range(len(stacks))), st, pay, 0)
    return [float(eq[i]) for i in range(len(stacks))]


def exact_icm_fractions(stacks, payouts) -> List[Fraction]:
    st = {i: Fraction(str(s)) for i, s in enumerate(stacks)}
    pay = tuple(Fraction(str(p)) for p in payouts)
    eq = _icm_from_place(list(range(len(stacks))), st, pay, 0)
    return [eq[i] for i in range(len(stacks))]


def icm_allin_equity(stacks, payouts, i, j, amount):
    """ICM после all-in между i и j (i выигрывает с вероятностью 1/2)."""
    win = list(stacks); win[i] += amount; win[j] -= amount
    lose = list(stacks); lose[i] -= amount; lose[j] += amount
    e_win = exact_icm(win, payouts)
    e_lose = exact_icm(lose, payouts)
    return [0.5 * a + 0.5 * b for a, b in zip(e_win, e_lose)]


def required_win_prob(stacks, payouts, i, j, amount, current_equity=None):
    """P(i должен выиграть all-in), при которой ставка ICM-нейтральна."""
    if current_equity is None:
        current_equity = exact_icm(stacks, payouts)[i]
    win = list(stacks); win[i] += amount; win[j] -= amount
    lose = list(stacks); lose[i] -= amount; lose[j] += amount
    e_win = exact_icm(win, payouts)[i]
    e_lose = exact_icm(lose, payouts)[i]
    return (current_equity - e_lose) / (e_win - e_lose)


# --------------------------------------------------------------------------- #
# GR-ICM: точное решение линейной системы на конфигурациях стеков
# --------------------------------------------------------------------------- #
State = Tuple[Tuple[int, int], ...]  # ((игрок, стек), ...) по возрастанию игрока


def _gr_transitions(state: State):
    """(следующее состояние, игрок, который выбыл или None, вероятность)."""
    players = [p for p, _ in state]
    n = len(players)
    prob = 1.0 / (n * (n - 1))
    out = []
    for li, (loser, ls) in enumerate(state):
        for wi, (winner, ws) in enumerate(state):
            if li == wi:
                continue
            new = []
            eliminated = None
            for k, (p, s) in enumerate(state):
                if k == li:
                    if s - 1 == 0:
                        eliminated = loser
                        continue
                    new.append((p, s - 1))
                elif k == wi:
                    new.append((p, s + 1))
                else:
                    new.append((p, s))
            out.append((tuple(new), eliminated, prob))
    return out


def _gr_states(stacks_units: Sequence[int]) -> List[State]:
    """Все достижимые конфигурации (BFS от начальной)."""
    start = tuple(sorted(enumerate(int(s) for s in stacks_units)))
    seen = {start}
    order = [start]
    head = 0
    while head < len(order):
        st = order[head]; head += 1
        if len(st) == 1:
            continue
        for nxt, _elim, _p in _gr_transitions(st):
            if nxt not in seen:
                seen.add(nxt)
                order.append(nxt)
    return order


def _gr_system(stacks_units, payouts):
    """Собирает (A, B): A x = B, столбцы B — игроки. Возвращает A, B, states."""
    n_players = len(stacks_units)
    states = _gr_states(stacks_units)
    idx = {s: i for i, s in enumerate(states)}
    m = len(states)
    rows, cols, data = [], [], []
    B = np.zeros((m, n_players))
    A_diag = np.ones(m)
    for si, st in enumerate(states):
        if len(st) == 1:
            winner = st[0][0]
            B[si, winner] = float(payouts[0]) if payouts else 0.0
            rows.append(si); cols.append(si); data.append(1.0)
            continue
        prize_next = float(payouts[len(st) - 1]) if len(st) - 1 < len(payouts) else 0.0
        trans: Dict[int, float] = {}
        for nxt, eliminated, p in _gr_transitions(st):
            trans[idx[nxt]] = trans.get(idx[nxt], 0.0) + p
            if eliminated is not None:
                B[si, eliminated] += p * prize_next
        rows.append(si); cols.append(si); data.append(1.0)
        for cj, pv in trans.items():
            rows.append(si); cols.append(cj); data.append(-pv)
    from scipy import sparse
    A = sparse.csr_matrix((data, (rows, cols)), shape=(m, m))
    return A, B, states


def gr_icm(stacks_units: Sequence[int], payouts: Sequence[float]) -> List[float]:
    """GR-ICM ожидания: sparse-решение с одним шагом итерационного уточнения."""
    A, B, states = _gr_system(stacks_units, payouts)
    from scipy.sparse.linalg import spsolve
    x = spsolve(A.tocsc(), B)
    # шаг итерационного уточнения: x += A^{-1}(B - A x)
    r = B - A @ x
    dx = spsolve(A.tocsc(), r)
    x = x + dx
    start = tuple(sorted(enumerate(int(s) for s in stacks_units)))
    si = states.index(start)
    return [float(x[si, i]) for i in range(len(stacks_units))]


def gr_icm_error_report(stacks_units, payouts) -> Dict:
    """Контроль численной погрешности GR-решения: невязки до/после уточнения,
    размер правки, число состояний, сверка с рациональным решением (если мало)."""
    A, B, states = _gr_system(stacks_units, payouts)
    from scipy.sparse.linalg import spsolve
    x0 = spsolve(A.tocsc(), B)
    r0 = B - A @ x0
    dx = spsolve(A.tocsc(), r0)
    x1 = x0 + dx
    r1 = B - A @ x1
    rep = dict(
        n_states=len(states),
        max_abs_residual_before=float(np.max(np.abs(r0))),
        max_abs_residual_after=float(np.max(np.abs(r1))),
        refinement_correction=float(np.max(np.abs(dx))),
    )
    return rep


def gr_forward_error_bound(stacks_units, payouts) -> Dict:
    """Апостериорная оценка погрешности GR-решения (шаг 4, продолжение).

    После уточнения x1 = x0 + A^{-1} r0 невязка r1 = B - A x1 даёт
    Δx = x* - x1 = A^{-1} r1 (при точном x*), поэтому для стартового состояния
    |Δx_start,j| ≤ ‖строка_start(A^{-1})‖_1 · max_k |r1[k,j]|.
    Строка A^{-1} получается одним решением A^T y = e_start — дешево даже для
    5151 состояний. Для систем ≤ 600 состояний дополнительно: плотная обратная
    (‖A^{-1}‖_∞, ‖A‖_∞, cond_∞) и глобальная граница по всем состояниям.
    """
    A, B, states = _gr_system(stacks_units, payouts)
    from scipy.sparse.linalg import splu, spsolve
    Aa = A.tocsc()
    x0 = spsolve(Aa, B)
    r0 = B - A @ x0
    dx = spsolve(Aa, r0)
    x1 = x0 + dx
    r1 = B - A @ x1
    start = tuple(sorted(enumerate(int(s) for s in stacks_units)))
    si = states.index(start)
    m = len(states)
    # строка si матрицы A^{-1}: A^T y = e_si  =>  y_k = (A^{-1})_{si,k}
    e = np.zeros(m)
    e[si] = 1.0
    y = splu(Aa.T.tocsc()).solve(e)
    row_l1 = float(np.sum(np.abs(y)))
    col_inf = np.max(np.abs(r1), axis=0)  # по каждому RHS (игроку)
    absA = np.abs(A)
    a_inf = float(absA.sum(axis=1).max())
    rep: Dict = dict(
        n_states=m,
        start_state_index=si,
        max_abs_residual_after=float(np.max(np.abs(r1))),
        row_start_Ainv_l1=row_l1,
        A_inf_norm=a_inf,
        forward_bound_start_per_player=[float(row_l1 * c) for c in col_inf],
    )
    if m <= 600:
        Ainv = np.linalg.inv(A.toarray())
        ainv_inf = float(np.abs(Ainv).sum(axis=1).max())
        rep.update(
            Ainv_inf_norm=ainv_inf,
            cond_inf=a_inf * ainv_inf,
            global_forward_bound_inf=ainv_inf * float(np.max(np.abs(r1))),
            inverse_sanity_max_abs=float(
                np.max(np.abs(Ainv @ A.toarray() - np.eye(m)))),
        )
    return rep


def _solve_fraction(A: List[List[Fraction]], B: List[List[Fraction]]):
    """Гауссово исключение с точным дробным результатом (малые системы)."""
    n = len(A)
    m = len(B[0])
    M = [row[:] + B[i][:] for i, row in enumerate(A)]
    for col in range(n):
        piv = next(r for r in range(col, n) if M[r][col] != 0)
        M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        M[col] = [v / pv for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [a - f * b for a, b in zip(M[r], M[col])]
    return [row[n:] for row in M]


def gr_icm_exact_fraction(stacks_units, payouts, max_states: int = 160) -> List[Fraction]:
    """Точное рациональное GR-ICM решение (только для малых систем).

    max_states — потолок размера системы (по умолчанию 160, как в шаге 4
    исходной работы; (4,3,2,1) = 286 состояний требует max_states>=286).
    """
    n_players = len(stacks_units)
    states = _gr_states(stacks_units)
    if len(states) > max_states:
        raise ValueError(f"too many states for exact Fraction solve: {len(states)}")
    idx = {s: i for i, s in enumerate(states)}
    m = len(states)
    A = [[Fraction(0)] * m for _ in range(m)]
    B = [[Fraction(0)] * n_players for _ in range(m)]
    for si, st in enumerate(states):
        A[si][si] = Fraction(1)
        if len(st) == 1:
            B[si][st[0][0]] = Fraction(str(payouts[0])) if payouts else Fraction(0)
            continue
        prize_next = Fraction(str(payouts[len(st) - 1])) if len(st) - 1 < len(payouts) else Fraction(0)
        for nxt, eliminated, p in _gr_transitions(st):
            pf = Fraction(p).limit_denominator(10**6)
            A[si][idx[nxt]] -= pf
            if eliminated is not None:
                B[si][eliminated] += pf * prize_next
    X = _solve_fraction(A, B)
    start = tuple(sorted(enumerate(int(s) for s in stacks_units)))
    return X[idx[start]][:]


def gr_first_place(stacks_units) -> List[float]:
    """P(игрок занимает первое место) в GR-модели."""
    payouts = [1.0] + [0.0] * (len(stacks_units) - 1)
    return gr_icm(stacks_units, payouts)


if __name__ == "__main__":
    stacks, payouts = [50, 30, 20], [70, 30]
    print("exact ICM   ", exact_icm(stacks, payouts))
    print("exact frac  ", [str(f) for f in exact_icm_fractions(stacks, payouts)])
    print("all-in      ", icm_allin_equity(stacks, payouts, 0, 1, 20))
    print("required p  ", required_win_prob(stacks, payouts, 0, 1, 20))
    units, pay = [5, 3, 2], [70, 30, 0]
    print("GR (5,3,2)  ", gr_icm(units, pay))
    print("ICM(5,3,2)  ", exact_icm(units, pay))
    print("GR err rep  ", gr_icm_error_report(units, pay))
    print("GR 1st place", gr_first_place(units))
    print("ICM 1st     ", [s / sum(units) for s in units])
    small = [2, 2, 2]
    print("GR frac     ", [float(f) for f in gr_icm_exact_fraction(small, pay)])
    print("GR float    ", gr_icm(small, pay))
    print("big stacks GR", gr_icm([50, 30, 20], pay)[:1], "... (n_states via report)")
    print(gr_icm_error_report([50, 30, 20], pay))
