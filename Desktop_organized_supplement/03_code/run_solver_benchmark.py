#!/usr/bin/env python3
"""Воспроизводимый бенчмарк решателей для A33/A34 (Kuhn, Leduc, фиксированный river, ограниченный turn).

  python run_solver_benchmark.py --out ../04_results [--texas-solver /путь/к/TexasSolver-console] [--quick]

Каждый прогон идёт в отдельном процессе с одним потоком, поэтому пик памяти относится только к нему.
Время обучения не включает оценку NashConv. Оценщик NashConv общий для всех методов.
"""
import argparse, csv, json, os, platform, random, re, resource, statistics, subprocess, sys, time
from importlib import metadata
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import warnings; warnings.filterwarnings("ignore", message=".*[Ss]parse.*")
import numpy as np

RANKS = "23456789TJQKA"
P1 = "AsAd QhQs JcJd Td8d AcKc 6h5h".split()
P2 = "AhKh QhJh KdTc 9s9d As7s 8c6c".split()
RIVER = "2c 7d 9h Js Qc".split()
TURN = RIVER[:4]
EVAL_AT = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 500000, 1000000, 2000000, 5000000]

# ---------- покер: оценка руки и деревья в формате Gambit EFG ----------
def rank5(cs):
    v = sorted((RANKS.index(c[0]) for c in cs), reverse=True)
    flush = len({c[1] for c in cs}) == 1
    u = sorted(set(v), reverse=True)
    st = u[0] if len(u) == 5 and u[0] - u[4] == 4 else (3 if u == [12, 3, 2, 1, 0] else -1)
    g = sorted(((v.count(x), x) for x in u), reverse=True)
    pat, ks = tuple(a for a, _ in g), tuple(b for _, b in g)
    if flush and st >= 0: return (8, st)
    if pat == (4, 1): return (7,) + ks
    if pat == (3, 2): return (6,) + ks
    if flush: return (5,) + tuple(v)
    if st >= 0: return (4, st)
    if pat == (3, 1, 1): return (3,) + ks
    if pat == (2, 2, 1): return (2,) + ks
    if pat == (2, 1, 1, 1): return (1,) + ks
    return (0,) + tuple(v)

def rank7(cs):
    from itertools import combinations
    return max(rank5(c) for c in combinations(cs, 5))

def pairs(board):
    ok = lambda h, dead: not ({h[:2], h[2:]} & set(dead))
    return [(a, b) for a in P1 for b in P2 if ok(a, board) and ok(b, board) and ok(b, [a[:2], a[2:]])]

def poker_efg(board, bet_fraction=0.5):
    """Один размер ставки (доля банка), без рейзов, рейк 0, банк 2 (по 1 от игрока).
    Ход: P1 check/bet; ответ call/fold; после check то же у P2. Выплаты чистые от начала раздачи.
    AUDIT P1: это маленькая фиксированная игра (6x6 рук, фикс-доска), а не полный NLHE;
    ранжирования методов на ней не переносятся на многосторонний NLHE с рейзами/рейком."""
    out, ids, nout = [], {}, [0]
    prs = pairs(board)
    out.append('EFG 2 R "NLHE" { "P1" "P2" } ""')
    cache = {}
    def leaf(u):
        nout[0] += 1
        out.append(f't "" {nout[0]} "" {{ {u!r}, {-u!r} }}')
    def iset(pl, key):
        return ids.setdefault((pl, key), sum(1 for k in ids if k[0] == pl) + 1)
    def cmp(a, b, bd):
        k = (a, b, bd)
        if k not in cache:
            x, y = rank7([a[:2], a[2:], *bd]), rank7([b[:2], b[2:], *bd]); cache[k] = (x > y) - (x < y)
        return cache[k]
    def street(a, b, bd, c, hist):
        """c — вклад каждого игрока на начало улицы."""
        B = 2 * c * bet_fraction
        def end(c2, h):
            if len(bd) == 5: leaf(cmp(a, b, bd) * c2)
            else:
                rest = [r + s for r in RANKS for s in "cdhs" if r + s not in bd and r + s not in (a[:2], a[2:], b[:2], b[2:])]
                out.append('c "" %d "" { %s } 0' % (chance_id(bd, h, a, b), " ".join(f'"{x}" 1/{len(rest)}' for x in rest)))
                for x in rest: street(a, b, bd + (x,), c2, h + x)
        def node(pl, h, acts, conts):
            key = f'{a if pl == 1 else b}|{h}'
            out.append(f'p "" {pl} {iset(pl, key)} "{key}" {{ {" ".join(chr(34)+x+chr(34) for x in acts)} }} 0')
            for f in conts: f()
        node(1, hist + "/", ["check", "bet"], [
            lambda: node(2, hist + "/x", ["check", "bet"], [
                lambda: end(c, hist + "/xx"),
                lambda: node(1, hist + "/xb", ["fold", "call"], [lambda: leaf(-c), lambda: end(c + B, hist + "/xbc")])]),
            lambda: node(2, hist + "/b", ["fold", "call"], [lambda: leaf(c), lambda: end(c + B, hist + "/bc")])])
    cids = {}
    def chance_id(*k): return cids.setdefault(k, len(cids) + 2)
    out.append('c "" 1 "" { %s } 0' % " ".join(f'"{a}{b}" 1/{len(prs)}' for a, b in prs))
    for a, b in prs: street(a, b, tuple(board), 1.0, "")
    return "\n".join(out) + "\n"

def load(name):
    import pyspiel
    if name == "kuhn": return pyspiel.load_game("kuhn_poker")
    if name == "leduc": return pyspiel.load_game("leduc_poker")
    return pyspiel.load_efg_game(poker_efg({"river": RIVER, "turn": TURN}[name]))

# ---------- последовательная форма: общий точный оценщик ----------
class Tree:
    """Последовательности 0 = пустая; seq[p][infoset, action]. A — разрежённая матрица выплат игрока 0 с шансом."""
    def __init__(s, game, river_scale=1.0):
        """river_scale: множитель веса раздач после карты river. 44/46 воспроизводит нормировку TexasSolver."""
        import scipy.sparse as sp
        s.keys, s.par, s.acts, s.first, s.labels = [{}, {}], [[], []], [[], []], [[], []], [[], []]
        s.rep = [[], []]; nseq = [1, 1]; I, J, V = [], [], []; s.nodes = s.leaves = 0
        def rec(st, q, ch, deals=0):
            s.nodes += 1
            if st.is_terminal():
                s.leaves += 1; I.append(q[0]); J.append(q[1]); V.append(ch * st.returns()[0] * (river_scale if deals > 1 else 1)); return
            if st.is_chance_node():
                for a, p in st.chance_outcomes(): rec(st.child(a), q, ch * p, deals + 1)
                return
            p = st.current_player(); k = st.information_state_string(p)
            if k not in s.keys[p]:
                s.keys[p][k] = len(s.par[p]); s.par[p].append(q[p]); la = st.legal_actions(); s.acts[p].append(la)
                s.rep[p].append(st.clone()); s.first[p].append(nseq[p]); nseq[p] += len(la)
            i = s.keys[p][k]
            assert s.par[p][i] == q[p], "нет perfect recall"
            for j, a in enumerate(st.legal_actions()):
                r = list(q); r[p] = s.first[p][i] + j; rec(st.child(a), r, ch, deals)
        rec(game.new_initial_state(), [0, 0], 1.0)
        s.nseq = nseq
        s.A = sp.csr_matrix((V, (I, J)), shape=nseq)
    def uniform(s, p): return [np.full(len(a), 1 / len(a)) for a in s.acts[p]]
    def plan(s, p, pol):
        x = np.zeros(s.nseq[p]); x[0] = 1
        for i, q in enumerate(s.par[p]): x[s.first[p][i]:s.first[p][i] + len(pol[i])] = x[q] * pol[i]
        return x
    def best(s, p, g):
        g = g.copy()
        for i in range(len(s.par[p]) - 1, -1, -1):
            f = s.first[p][i]; g[s.par[p][i]] += g[f:f + len(s.acts[p][i])].max()
        return g[0]
    def evaluate(s, pol):
        x, y = s.plan(0, pol[0]), s.plan(1, pol[1]); Ay = s.A @ y; xA = s.A.T @ x
        v = float(x @ Ay); b0, b1 = float(s.best(0, Ay)), float(s.best(1, -xA))
        return dict(value=v, br0=b0, br1=b1, nash_conv=b0 + b1, exploitability=(b0 + b1) / 2)
    def lp(s):
        """Точная цена игры: последовательная форма, HiGHS. max f0, E^T f <= A^T x, Fx = e."""
        import scipy.sparse as sp; from scipy.optimize import linprog
        def cons(p):
            m = len(s.par[p]) + 1; r, c, v = [0], [0], [1.0]
            for i, q in enumerate(s.par[p]):
                r.append(i + 1); c.append(q); v.append(-1.0)
                for j in range(len(s.acts[p][i])): r.append(i + 1); c.append(s.first[p][i] + j); v.append(1.0)
            e = np.zeros(m); e[0] = 1
            return sp.csr_matrix((v, (r, c)), shape=(m, s.nseq[p])), e
        E, e = cons(0); F, f = cons(1)
        n, m = s.nseq[0], F.shape[0]
        r = linprog(np.r_[np.zeros(n), -f], A_ub=sp.hstack([-s.A.T, F.T]), b_ub=np.zeros(s.nseq[1]),
                    A_eq=sp.hstack([E, sp.csr_matrix((E.shape[0], m))]), b_eq=e, bounds=[(0, None)] * n + [(None, None)] * m, method="highs")
        assert r.status == 0, r.message
        return -r.fun
    def from_states(s, probs):
        o = [[], []]
        for p in (0, 1):
            for st, a in zip(s.rep[p], s.acts[p]):
                d = dict(probs(st)); w = np.array([max(d.get(x, 0.0), 0) for x in a]); o[p].append(w / w.sum() if w.sum() > 0 else np.full(len(w), 1 / len(w)))
        return o
    def from_policy(s, policy):
        out = [[], []]
        for p in (0, 1):
            for k, i in s.keys[p].items():
                d = dict(policy.get_state_policy(k)) if hasattr(policy, "get_state_policy") else dict(policy(k))
                w = np.array([max(d.get(a, 0.0), 0) for a in s.acts[p][i]]); out[p].append(w / w.sum() if w.sum() > 0 else np.full(len(w), 1 / len(w)))
        return out

# ---------- тензорный CFR (собственный код, устройство выбирается; здесь только CPU) ----------
class TensorCFR:
    def __init__(s, T, variant, device="cpu"):
        import torch; s.t = torch; s.T, s.v = T, variant; torch.set_num_threads(1); D = dict(device=device); s.n = 0
        coo = T.A.tocoo(); ten = lambda r, c, v, sh: torch.sparse_coo_tensor(np.array([r, c]), v, sh, dtype=torch.float64, **D).coalesce().to_sparse_csr()
        s.A = [ten(coo.row, coo.col, coo.data, T.nseq), ten(coo.col, coo.row, -coo.data, T.nseq[::-1])]
        s.L, s.iset, s.cnt, s.R, s.S, s.sig = [], [], [], [], [], []
        for p in (0, 1):
            m = len(T.par[p]); own = np.zeros(T.nseq[p], int) - 1
            for i in range(m): own[T.first[p][i]:T.first[p][i] + len(T.acts[p][i])] = i
            dep = np.zeros(m, int)
            for i in range(m): q = T.par[p][i]; dep[i] = 0 if q == 0 else dep[own[q]] + 1
            par = np.array(T.par[p]); lev = []
            for d in range(dep.max() + 1):
                sq = np.where((own >= 0) & (dep[np.maximum(own, 0)] == d))[0]; I = np.where(dep == d)[0]
                lev.append(tuple(torch.as_tensor(z, **D) for z in (sq, own[sq], par[own[sq]], I, par[I])))
            s.L.append(lev); s.iset.append(torch.as_tensor(own[1:], **D)); c = torch.as_tensor([len(a) for a in T.acts[p]], dtype=torch.float64, **D); s.cnt.append(c)
            z = lambda: torch.zeros(T.nseq[p], dtype=torch.float64, **D)
            s.R.append(z()); s.S.append(z()); g = z(); g[0] = 1; g[1:] = 1 / c[s.iset[p]]; s.sig.append(g)
        s.x = [s.plan(p) for p in (0, 1)]
    def plan(s, p):
        x = s.t.zeros_like(s.sig[p]); x[0] = 1
        for sq, _, pa, _, _ in s.L[p]: x[sq] = x[pa] * s.sig[p][sq]
        return x
    def match(s, p):
        r = s.R[p][1:].clamp(min=0); m = len(s.cnt[p]); z = s.t.zeros(m, dtype=r.dtype, device=r.device).index_add_(0, s.iset[p], r)
        k = z[s.iset[p]]; s.sig[p][1:] = s.t.where(k > 0, r / s.t.where(k > 0, k, 1.0), 1 / s.cnt[p][s.iset[p]])
    def step(s):
        s.n += 1; t = s.n
        for p in (0, 1):
            q = s.A[p] @ s.x[1 - p]; m = len(s.cnt[p]); v = s.t.zeros(m, dtype=q.dtype, device=q.device)
            for sq, ow, _, I, pi in reversed(s.L[p]): v.index_add_(0, ow, s.sig[p][sq] * q[sq]); q.index_add_(0, pi, v[I])
            s.R[p][1:] += q[1:] - v[s.iset[p]]
            if s.v == "cfr+": s.R[p].clamp_(min=0); w = t
            elif s.v == "dcfr": s.R[p] *= s.t.where(s.R[p] > 0, t ** 1.5 / (t ** 1.5 + 1), 0.5); w = t ** 2
            else: w = 1
            s.S[p] += w * s.x[p]        # средняя копится по стратегии, с которой пройден шаг
            s.match(p); s.x[p] = s.plan(p)
    def average(s):
        o = []
        for p in (0, 1):
            S = s.S[p].cpu().numpy(); r = []
            for f, a in zip(s.T.first[p], s.T.acts[p]): w = S[f:f + len(a)]; r.append(w / w.sum() if w.sum() > 0 else np.full(len(a), 1 / len(a)))
            o.append(r)
        return o

# ---------- запуск одного метода в отдельном процессе ----------
def hwm():
    m = re.search(r"VmHWM:\s+(\d+)", open("/proc/self/status").read()); return int(m[1]) / 1024
def rss():
    m = re.search(r"VmRSS:\s+(\d+)", open("/proc/self/status").read()); return int(m[1]) / 1024

def worker(a):
    import pyspiel
    g = load(a["game"]); T = Tree(g); m = a["method"]; pts = []; train = 0.0
    # AUDIT P0-5: сеять все генераторы. Раньше был только np.random.seed —
    # инициализация сетей Deep CFR зависела от глобального RNG процесса.
    np.random.seed(a["seed"]); random.seed(a["seed"])
    if m.startswith("tensor"): import torch; torch.manual_seed(a["seed"])
    if m.startswith("deep"): import torch; from open_spiel.python.pytorch import deep_cfr; torch.set_num_threads(1); torch.manual_seed(a["seed"])
    base = rss(); t0 = time.perf_counter()
    if m == "lp":
        v = T.lp(); _tw = time.perf_counter() - t0; print(json.dumps(dict(points=[], value=v, setup_s=0, train_s=_tw, wall_s=_tw, rss_before=base, rss_peak=hwm(), nodes=T.nodes, leaves=T.leaves, infosets=[len(x) for x in T.par], sequences=T.nseq))); return
    if m.startswith("deep"):
        c = a["cfg"]; s = deep_cfr.DeepCFRSolver(g, policy_network_layers=c["layers"], advantage_network_layers=c["layers"], num_iterations=c["iterations"], num_traversals=c["traversals"],
            learning_rate=c["lr"], batch_size_advantage=c["batch"], batch_size_strategy=c["batch"], memory_capacity=c["memory"], policy_network_train_steps=c["policy_steps"], advantage_network_train_steps=c["adv_steps"], reinitialize_advantage_networks=True, device="cpu", seed=a["seed"])
        t0 = time.perf_counter(); s.solve(); train = time.perf_counter() - t0
        pts.append(dict(iterations=c["iterations"], train_s=train, wall_s=train, **T.evaluate(T.from_states(s.action_probabilities))))  # AUDIT P0-3: wall=train для CPU-методов (setup вынесен отдельно)
    else:
        if m == "os-cpp-cfr": s = pyspiel.CFRSolver(g); step = s.evaluate_and_update_policy
        elif m == "os-cpp-cfr+": s = pyspiel.CFRPlusSolver(g); step = s.evaluate_and_update_policy
        elif m == "os-py-dcfr":
            from open_spiel.python.algorithms import discounted_cfr; s = discounted_cfr.DCFRSolver(g); step = s.evaluate_and_update_policy
        elif m == "os-cpp-es-mccfr": s = pyspiel.ExternalSamplingMCCFRSolver(g, a["seed"], pyspiel.MCCFRAverageType.SIMPLE); step = s.run_iteration
        elif m == "os-cpp-os-mccfr": s = pyspiel.OutcomeSamplingMCCFRSolver(g, epsilon=0.6, seed=a["seed"]); step = s.run_iteration
        elif m.startswith("tensor-"): s = TensorCFR(T, m[7:]); step = s.step
        setup = time.perf_counter() - t0
        def avg():
            if m.startswith("tensor-"): return s.average()
            ap = s.average_policy()
            if m == "os-py-dcfr":
                d = {k: list(enumerate(ap.action_probability_array[i])) for k, i in ap.state_lookup.items()}; return T.from_policy(lambda k: d[k])
            if m.endswith("mccfr"): return T.from_states(ap.action_probabilities)
            return T.from_policy(ap)
        n = 0
        for N in EVAL_AT:
            if N > a["max_iter"] or train > a["budget"]: break
            t0 = time.perf_counter(); 
            while n < N:
                step(); n += 1
                if n % 16 == 0 and train + time.perf_counter() - t0 > a["budget"]: break
            train += time.perf_counter() - t0
            pts.append(dict(iterations=n, train_s=train, wall_s=train + setup, **T.evaluate(avg())))  # AUDIT P0-3: wall = setup + train (без NashConv-оценки, как раньше)
            if n < N: break
        if m in ("os-cpp-cfr", "os-cpp-cfr+", "os-cpp-es-mccfr") and a["game"] in ("kuhn", "leduc"):
            pts[-1]["openspiel_nash_conv"] = pyspiel.nash_conv(g, s.average_policy())
    print(json.dumps(dict(points=pts, setup_s=locals().get("setup", 0), train_s=train, rss_before=base, rss_peak=hwm(), nodes=T.nodes, leaves=T.leaves, infosets=[len(x) for x in T.par], sequences=T.nseq)))

# ---------- TexasSolver ----------
def texas(T, game, root, iters, threads, tmp, T46=None):
    bd = {"river": RIVER, "turn": TURN}[game]
    sizes = "".join(f"set_bet_sizes {p},{r},bet,50\n" for r in (["turn", "river"] if game == "turn" else ["river"]) for p in ("oop", "ip"))
    if game == "turn": sizes += "set_bet_sizes oop,river,donk,50\n"   # иначе решатель убирает ставку P1 после колла на ходу
    out = os.path.join(tmp, f"ts_{game}.json"); cfg = os.path.join(tmp, f"ts_{game}.txt")
    stack = {"river": 10, "turn": 30}[game]   # фишки x10: при вкладе 1 = big blind решатель включает префлоп-ветку и теряет ставку
    open(cfg, "w").write(f"set_pot 20\nset_effective_stack {stack}\nset_board {','.join(bd)}\nset_range_oop {','.join(P1)}\nset_range_ip {','.join(P2)}\n{sizes}set_allin_threshold 1.0\nbuild_tree\n"
        f"set_thread_num {threads}\nset_accuracy -1\nset_max_iteration {iters + 1}\nset_print_interval {iters}\nset_use_isomorphism 0\nstart_solve\nset_dump_rounds 2\ndump_result {out}\n")
    if os.path.exists(out): os.remove(out)
    binp = next(p for p in (os.path.join(root, "b/console_solver"), os.path.join(root, "build/console_solver")) if os.path.exists(p))
    p = subprocess.Popen(["stdbuf", "-oL", binp, "-i", cfg, "-r", os.path.join(root, "resources"), "-m", "holdem"], stdout=subprocess.PIPE, text=True, env={**os.environ, "OMP_NUM_THREADS": str(threads)})
    t0 = time.perf_counter(); rep = []; used = None
    for l in p.stdout:
        if "Total exploitability" in l: rep.append(float(l.split()[2]))
        if l.startswith("time used"): used = float(l.split()[-1])   # секунды, шаг 1 мс, без расчёта лучшего ответа
    _, st, ru = os.wait4(p.pid, 0); wall = time.perf_counter() - t0
    j = json.load(open(out)); pol = [T.uniform(0), T.uniform(1)]; got = [0, 0]
    canon = lambda h: "".join(sorted((h[:2], h[2:])))
    def rec(n, hist):
        if n is None: return
        if "deal_number" in n or n.get("node_type") == "chance_node":
            for c, k in (n.get("dealcards") or {}).items(): rec(k, hist + c)
            return
        if "strategy" not in n: return
        pl = 1 - n["player"]; acts = n["actions"]
        assert len(acts) == 2, acts
        for h, w in n["strategy"]["strategy"].items():
            i = names[pl].get((canon(h), hist if hist and hist[-1] in "/xb" else hist + "/"))
            if i is None: continue
            order = ["CHECK", "BET"] if acts[0].startswith(("CHECK", "BET")) else ["FOLD", "CALL"]
            pol[pl][i] = np.array([next(float(x) for x, a in zip(w, acts) if a.startswith(o)) for o in order]); got[pl] += 1
        pre = hist if hist and hist[-1] in "/xb" else hist + "/"
        for a, k in n.get("childrens", {}).items():
            rec(k, pre + {"CHECK": "x", "BET": "b", "CALL": "c", "FOLD": "f"}[a.split()[0]])
    names = [{}, {}]
    for pl in (0, 1):
        for k, i in T.keys[pl].items():
            m = re.search(r"([2-9TJQKA][cdhs][2-9TJQKA][cdhs])\|(\S*)", k); names[pl][(canon(m[1]), m[2])] = i
    rec(j, "")
    for p_ in (0, 1): pol[p_] = [w / w.sum() if w.sum() > 0 else np.full(len(w), 1 / len(w)) for w in pol[p_]]
    own = T46.evaluate(pol) if T46 else None   # та же стратегия в игре с нормировкой самого решателя
    # AUDIT P0-3: train_s — самоотчёт солвера (1 мс), wall_s — честный wall-clock
    # (дерево+запуск+дамп). Раньше в таблицу скоростей попадал только train_s.
    return dict(own_normalisation=own, points=[dict(iterations=iters + 1, train_s=used, wall_s=wall, **T.evaluate(pol))], reported_percent_of_pot=rep, wall_s=wall, rss_peak=ru.ru_maxrss / 1024, mapped_infosets=got, infosets=[len(x) for x in T.par], nodes=T.nodes, leaves=T.leaves, exit=st)

def env():
    cpu = re.search(r"model name\s+: (.*)", open("/proc/cpuinfo").read())[1]
    v = lambda p: metadata.version(p)
    sh = lambda *c: subprocess.run(c, capture_output=True, text=True).stdout.strip()
    return dict(date=time.strftime("%Y-%m-%d"), os=platform.platform(), distro=re.search(r'PRETTY_NAME="(.*)"', open("/etc/os-release").read())[1], cpu=cpu, logical_cpus=os.cpu_count(),
        mem_total_mib=round(int(re.search(r"MemTotal:\s+(\d+)", open("/proc/meminfo").read())[1]) / 1024), gpu="нет (nvidia-smi отсутствует, torch.cuda недоступна)", python=platform.python_version(), gxx=sh("g++", "-dumpfullversion"),
        packages={p: v(p) for p in ("open_spiel", "pokerkit", "numpy", "scipy", "torch")})

def pokerkit_check():
    from pokerkit import StandardHighHand
    n = bad = 0; t = 0.0
    for bd in [tuple(RIVER)] + [tuple(TURN) + (r + s,) for r in RANKS for s in "cdhs" if r + s not in TURN]:
        for a, b in pairs(bd):
            x, y = rank7([a[:2], a[2:], *bd]), rank7([b[:2], b[2:], *bd]); t0 = time.perf_counter()
            u, w = (StandardHighHand.from_game(h, "".join(bd)) for h in (a, b)); t += time.perf_counter() - t0
            n += 1; bad += ((x > y) - (x < y)) != ((u > w) - (u < w))
    return dict(showdowns=n, mismatches=bad, hands_per_s=2 * n / t)

DEEP = dict(kuhn=dict(layers=(32, 32), iterations=100, traversals=100, lr=1e-3, batch=256, memory=100000, policy_steps=2000, adv_steps=200),
            leduc=dict(layers=(64, 64), iterations=40, traversals=300, lr=1e-3, batch=512, memory=300000, policy_steps=3000, adv_steps=300))

def csv_rows(res):
    """Строки solver_benchmark.csv из runs JSON. AUDIT: LP раньше терялся (points=[]),
    wall_seconds для старых прогонов восстанавливается честно: point.wall_s, иначе
    run.wall_s у TexasSolver (одна точка), иначе setup_s + train_s (как в новом worker)."""
    rows = []
    for r in res["runs"]:
        pts = r.get("points") or []
        if not pts:
            if r.get("method") == "lp" and "value" in r:
                rows.append(dict(game=r["game"], method=r["method"], seed=r["seed"], threads=r.get("threads", 1), nodes=r["nodes"], leaves=r["leaves"], infosets=sum(r["infosets"]), iterations=0, train_seconds=round(r.get("train_s", 0), 6), wall_seconds=round(r.get("wall_s", r.get("train_s", 0)), 6), value_p1=r["value"], nash_conv="", exploitability="", peak_rss_mib=round(r.get("rss_peak", 0), 1), rss_before_solver_mib=round(r.get("rss_before", 0), 1)))
            continue
        for q in pts:
            if "wall_s" in q: wall = q["wall_s"]
            elif r["method"].startswith("texas"): wall = r.get("wall_s", q["train_s"])
            else: wall = r.get("setup_s", 0) + q["train_s"]
            rows.append(dict(game=r["game"], method=r["method"], seed=r["seed"], threads=r.get("threads", 1), nodes=r["nodes"], leaves=r["leaves"], infosets=sum(r["infosets"]), iterations=q["iterations"], train_seconds=round(q["train_s"], 6), wall_seconds=round(wall, 6), value_p1=q["value"], nash_conv=q["nash_conv"], exploitability=q["exploitability"], peak_rss_mib=round(r.get("rss_peak", 0), 1), rss_before_solver_mib=round(r.get("rss_before", 0), 1)))
    return rows

def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", default="../04_results"); p.add_argument("--texas-solver"); p.add_argument("--texas-solver-patched", help="сборка с делителем 44 вместо 46"); p.add_argument("--quick", action="store_true"); p.add_argument("--worker"); p.add_argument("--games", default="kuhn,leduc,river,turn"); p.add_argument("--repeats", type=int, default=3); p.add_argument("--no-deep", action="store_true"); p.add_argument("--rebuild-csv", action="store_true", help="пересобрать CSV из сохранённого solver_benchmark.json без перепрогона")
    a = p.parse_args()
    if a.rebuild_csv:
        res = json.load(open(os.path.join(a.out, "solver_benchmark.json"))); rows = csv_rows(res)
        with open(os.path.join(a.out, "solver_benchmark.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n"); w.writeheader(); w.writerows(rows)
        print("rebuilt", len(rows), "rows; methods:", sorted({r["method"] for r in rows})); return
    if a.worker: return worker(json.loads(a.worker))
    sys.setrecursionlimit(10000); res = dict(environment=env(), pokerkit=pokerkit_check(), runs=[]); print(res["environment"], res["pokerkit"], flush=True)
    budget = dict(kuhn=2, leduc=12, river=2, turn=20)
    if a.quick: budget = {k: v / 10 for k, v in budget.items()}; a.repeats = 1
    def go(**k):
        r = subprocess.run([sys.executable, __file__, "--worker", json.dumps(k)], capture_output=True, text=True)
        k["ok"] = r.returncode == 0
        if k["ok"]: k.update(json.loads(r.stdout.splitlines()[-1]))
        else: k["error"] = r.stderr.strip().splitlines()[-1][:300]
        res["runs"].append(k); print(k["game"], k["method"], k["seed"], (k.get("points") or [k.get("value", k.get("error"))])[-1], flush=True)
        json.dump(res, open(os.path.join(a.out, "solver_benchmark.json"), "w"), ensure_ascii=False, indent=1)
    for g in a.games.split(","):
        go(game=g, method="lp", seed=0, max_iter=0, budget=0)
        for m in ("os-cpp-cfr", "os-cpp-cfr+", "os-py-dcfr", "tensor-cfr", "tensor-cfr+", "tensor-dcfr"):
            for s in range(a.repeats): go(game=g, method=m, seed=s, max_iter=10000, budget=budget[g])
        for m in ("os-cpp-es-mccfr", "os-cpp-os-mccfr"):
            for s in range(5 if not a.quick else 1): go(game=g, method=m, seed=s + 1, max_iter=5000000, budget=budget[g])
        if g in DEEP and not a.no_deep:
            for s in range(3 if not a.quick else 1): go(game=g, method="deep-cfr", seed=s + 1, max_iter=0, budget=0, cfg=DEEP[g])
        for tname, troot in (("texassolver-dcfr", a.texas_solver), ("texassolver-dcfr-patched44", a.texas_solver_patched)):
            if not troot or g not in ("river", "turn"): continue
            T = Tree(load(g)); T46 = Tree(load(g), 44 / 46) if g == "turn" else None
            for th in (1, 2):
                for it in ((100, 1000, 10000) if g == "river" else (100, 1000)):
                    for s in range(a.repeats):
                        k = dict(game=g, method=tname, seed=0, repeat=s, threads=th); k.update(texas(T, g, troot, it, th, "/tmp", T46)); k["ok"] = k["exit"] == 0
                        res["runs"].append(k); print(g, tname, th, k["points"][-1], k["reported_percent_of_pot"], k["mapped_infosets"], flush=True)
    json.dump(res, open(os.path.join(a.out, "solver_benchmark.json"), "w"), ensure_ascii=False, indent=1)
    rows = csv_rows(res)  # AUDIT: LP больше не выпадает из CSV (points=[] -> отдельная строка)
    with open(os.path.join(a.out, "solver_benchmark.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n"); w.writeheader(); w.writerows(rows)  # AUDIT P0-1

if __name__ == "__main__": main()
