#!/usr/bin/env python3
"""Малые точные опыты к 01_reports/poker_supplement.md:  python poker_supplement_experiments.py ../04_results
1) Kuhn на 3 игроков: CFR/CFR+, NashConv и CCE-разрыв. 2) river с рейком: игра перестаёт быть с нулевой суммой.
3) безопасная эксплуатация на river (LP). 4) абстракция ставок: решение с одним размером внутри игры с двумя. 5) ICM."""
import itertools, json, os, sys
import numpy as np, scipy.sparse as sp
from scipy.optimize import linprog
import pyspiel
import run_solver_benchmark as rb
sys.setrecursionlimit(10000)

def river_efg(bets, rake=0.0, cap=1e9):
    out, ids, n = ['EFG 2 R "river" { "P1" "P2" } ""'], {}, [0]; prs = rb.pairs(rb.RIVER)
    def leaf(w, c0, c1):          # w: 1 выиграл P1, -1 P2, 0 ничья; рейк со всего банка
        n[0] += 1; pot = c0 + c1; r = min(rake * pot, cap); s = {1: 1, -1: 0, 0: .5}[w]
        out.append(f't "" {n[0]} "" {{ {s*(pot-r)-c0!r}, {(1-s)*(pot-r)-c1!r} }}')
    def node(p, key, acts): out.append('p "" %d %d "%s" { %s } 0' % (p, ids.setdefault((p, key), 1 + sum(k[0] == p for k in ids)), key, " ".join(f'"{a}"' for a in acts)))
    out.append('c "" 1 "" { %s } 0' % " ".join(f'"{a}{b}" 1/{len(prs)}' for a, b in prs)); B = [f"b{x:g}" for x in bets]
    for a, b in prs:
        x, y = rb.rank7([a[:2], a[2:], *rb.RIVER]), rb.rank7([b[:2], b[2:], *rb.RIVER]); w = (x > y) - (x < y)
        node(1, a + "|/", ["x"] + B); node(2, b + "|/x", ["x"] + B); leaf(w, 1, 1)
        for z, l in zip(bets, B): node(1, a + "|/x" + l, ["f", "c"]); leaf(-1, 1, 1); leaf(w, 1 + z, 1 + z)
        for z, l in zip(bets, B): node(2, b + "|/" + l, ["f", "c"]); leaf(1, 1, 1); leaf(w, 1 + z, 1 + z)
    return pyspiel.load_efg_game("\n".join(out) + "\n")

def multi():
    from open_spiel.python.algorithms import exploitability as E
    from open_spiel.python import policy as P
    rows = []
    for n in (2, 3):
        g = pyspiel.load_game("kuhn_poker", {"players": n})
        for nm, C in (("CFR", pyspiel.CFRSolver), ("CFR+", pyspiel.CFRPlusSolver)):
            s = C(g); k = 0
            for N in (100, 1000, 10000):
                while k < N: s.evaluate_and_update_policy(); k += 1
                a = s.average_policy(); r = dict(players=n, method=nm, iterations=N, nash_conv=pyspiel.nash_conv(g, a), value=[float(v) for v in pyspiel.expected_returns(g.new_initial_state(), a, -1, True)]); rows.append(r)
    return rows

def rake():
    rows = []
    for r in (0.0, .05, .10):
        g = river_efg([1.0], r); s = pyspiel.CFRPlusSolver(g)
        for _ in range(5000): s.evaluate_and_update_policy()
        a = s.average_policy(); v = pyspiel.expected_returns(g.new_initial_state(), a, -1, True); st = {}
        for h in rb.P1: st[h] = None
        T = rb.Tree(river_efg([1.0])); pol = T.from_policy(a); f = {}
        for p in (0, 1):
            for k, i in T.keys[p].items(): f[k.split("-")[-1]] = round(float(pol[p][i][1]), 4)
        assert all(h + "|/" in f for h in rb.P1) and all(h + "|/b1" in f for h in rb.P2), "перевод политики rake(): нет ожидаемых infoset"
        z0 = [f[h + "|/"] for h in rb.P1]; call = [f[h + "|/b1"] for h in rb.P2]
        rows.append(dict(rake=r, method="CFR+ 5000 итераций", ev_p1=float(v[0]), ev_p2=float(v[1]), house=float(-v[0] - v[1]), nash_conv=pyspiel.nash_conv(g, a), p1_bet_freq=dict(zip(rb.P1, z0)), p2_call_freq=dict(zip(rb.P2, call))))
    return rows

def cons(T, p):
    m = len(T.par[p]) + 1; r, c, v = [0], [0], [1.0]
    for i, q in enumerate(T.par[p]):
        r.append(i + 1); c.append(q); v.append(-1.0)
        for j in range(len(T.acts[p][i])): r.append(i + 1); c.append(T.first[p][i] + j); v.append(1.0)
    e = np.zeros(m); e[0] = 1; return sp.csr_matrix((v, (r, c)), shape=(m, T.nseq[p])), e

def safe():
    """max x'A y_model при худшем случае x >= v* - eps. Модель соперника: равномерная."""
    T = rb.Tree(river_efg([1.0])); v = T.lp(); E, e = cons(T, 0); F, f = cons(T, 1); y = T.plan(1, T.uniform(1)); n, m = T.nseq[0], F.shape[0]; rows = []
    c = -(T.A @ y); Aeq = sp.hstack([E, sp.csr_matrix((E.shape[0], m))])
    for eps in (0, .01, .05, .1, .25, .5, 1, 2):
        A = sp.vstack([sp.hstack([-T.A.T, F.T]), sp.csr_matrix(np.r_[np.zeros(n), -f])]); b = np.r_[np.zeros(T.nseq[1]), -(v - eps)]
        r = linprog(np.r_[c, np.zeros(m)], A_ub=A, b_ub=b, A_eq=Aeq, b_eq=e, bounds=[(0, None)] * n + [(None, None)] * m, method="highs"); assert r.status == 0
        x = r.x[:n]; rows.append(dict(epsilon=eps, ev_vs_model=float(-r.fun), worst_case=float(-T.best(1, -(T.A.T @ x)))))
    return dict(value=v, model="соперник действует равномерно", rows=rows)

def abstraction():
    rows = []; F = rb.Tree(river_efg([1.0, 2.0])); vf = F.lp()
    for small, off in ((1.0, 2.0), (2.0, 1.0)):
        g = river_efg([small]); S = rb.Tree(g); s = rb.TensorCFR(S, "cfr+")
        for _ in range(5000): s.step()
        a = s.average(); own = S.evaluate(a); pol = [F.uniform(0), F.uniform(1)]; bk = "b%g" % small
        name = lambda T, p: {k.split("-")[-1]: i for k, i in T.keys[p].items()}
        for p in (0, 1):
            src, dst = name(S, p), name(F, p)
            for k, i in dst.items():
                q = k.replace("b%g" % off, bk)
                assert q in src, f"нет абстрактного infoset {q} для полного {k}"  # AUDIT P1: легальность перевода не молчим
                w = a[p][src[q]]
                assert len(w) == len(S.acts[p][src[q]])
                if len(F.acts[p][i]) == 3:
                    assert len(w) == 2, (k, len(w)); w = np.array([w[0], w[1], 0.0] if small < off else [w[0], 0.0, w[1]])
                elif len(F.acts[p][i]) == 2:
                    assert len(w) == 2, (k, len(w))
                else:
                    raise AssertionError(f"неожиданное число действий {len(F.acts[p][i])} в {k}")
                pol[p][i] = w
        r = F.evaluate(pol); rows.append(dict(abstract_bet=small, off_tree_bet=off, translation="ответ на чужой размер как на единственный известный", own_exploitability=own["exploitability"], full_game_exploitability=r["exploitability"], full_nash_conv=r["nash_conv"], loss_p1_side=vf + r["br1"], loss_p2_side=r["br0"] - vf))
    return dict(full_game="два размера: 1 и 2 при банке 2", full_value=vf, rows=rows)

def icm(st, pay):
    s = np.array(st, float); n = len(s); o = np.zeros(n)
    for perm in itertools.permutations([i for i in range(n) if s[i] > 0]):
        p, left = 1.0, s.sum()
        for i in perm: p *= s[i] / left if left > 0 else 1; left -= s[i]
        for k, i in enumerate(perm):
            if k < len(pay): o[i] += p * pay[k]
    return o
def icm_test():
    b = icm([50, 30, 20], [70, 30]); lo, hi = icm([30, 50, 20], [70, 30]), icm([70, 10, 20], [70, 30]); m = (lo + hi) / 2
    need = (b[0] - lo[0]) / (hi[0] - lo[0])
    return dict(stacks=[50, 30, 20], payouts=[70, 30], icm=b.tolist(), bet="P1 и P2 ставят по 20 фишек, шанс 50/50", after=m.tolist(), change=(m - b).tolist(), required_win_prob_p1=float(need), note="при chipEV нужно 0,5")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__); raise SystemExit(2)
    r = dict(versions=rb.env()["packages"], three_player_kuhn=multi(), river_rake=rake(), safe_exploitation=safe(), action_abstraction=abstraction(), icm=icm_test())
    json.dump(r, open(os.path.join(sys.argv[1], "poker_experiments_supplement.json"), "w"), ensure_ascii=False, indent=1); print(json.dumps(r, ensure_ascii=False, indent=0))
