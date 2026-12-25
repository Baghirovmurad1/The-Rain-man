#!/usr/bin/env python3
"""Шаг 3: точный DP 2D H17 DAS — EV игры, распределения дилера, бенчмарк, стратегия.

Каждый апкарт считается в отдельном процессе (ограничение памяти: кэши DP на
один апкарт — сотни тысяч состояний). Главный процесс агрегирует вклады:
EV = сумма по апкартам весов начальных раздач.

python run_blackjack2deck.py --out ../04_results/blackjack2deck_dp.json"""
import argparse, json, platform, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blackjack2deck_dp as bj

LABELS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "T"]


def worker(up: int, peek: bool = False):
    """Вклад одного апкарта в общий EV + строки стратегии для него."""
    code0 = bj.full_code(2)
    n = bj.total_cards(code0)
    ev_up = 0.0
    strategy = {}
    for i1 in range(10):
        c1 = bj.count_of(code0, i1) / n
        for i2 in range(10):
            c2 = (bj.count_of(code0, i2) - (i2 == i1)) / (n - 1)
            c3 = (bj.count_of(code0, up) - (i1 == up) - (i2 == up)) / (n - 2)
            w = c1 * c2 * c3
            if not w:
                continue
            ev_up += w * bj.initial_hand_ev(i1, i2, up, 2, peek)
            if i1 == 0 and i2 == 9:
                continue
            if i1 > i2:
                continue
            code = code0
            for idx in (i1, i2, up):
                code = bj.remove1(code, idx)
            low = bj.LOW[i1] + bj.LOW[i2]
            aces = (i1 == 0) + (i2 == 0)
            pair = i1 if i1 == i2 else -1
            acts = bj._hand_actions(code, up, low, aces, True, pair, 3 if pair >= 0 else 0, peek)
            strategy[f"{LABELS[i1]},{LABELS[i2]} vs {LABELS[up]}"] = max(acts, key=acts.get)
    print(json.dumps(dict(up=LABELS[up], ev_contribution=ev_up, strategy=strategy)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=False, default=None)
    ap.add_argument("--worker-upcard", type=int, default=None)
    ap.add_argument("--peek", action="store_true", help="peek rules")
    a = ap.parse_args()
    if a.worker_upcard is not None:
        worker(a.worker_upcard, a.peek)
        return

    here = Path(__file__).resolve()
    total_ev = 0.0
    strategy = {}
    per_up = {}
    t_all = time.perf_counter()
    for up in range(10):
        t0 = time.perf_counter()
        cmd = [sys.executable, str(here), "--worker-upcard", str(up)] + (["--peek"] if a.peek else [])
        r = subprocess.run(cmd,
                           capture_output=True, text=True, timeout=3600)
        if r.returncode != 0:
            print(r.stderr[-3000:], flush=True)
            raise SystemExit(f"worker upcard {LABELS[up]} failed rc={r.returncode}")
        d = json.loads(r.stdout.strip().splitlines()[-1])
        total_ev += d["ev_contribution"]
        strategy.update(d["strategy"])
        per_up[LABELS[up]] = d["ev_contribution"]
        print(f"upcard {LABELS[up]}: contribution={d['ev_contribution']:.6f} "
              f"({time.perf_counter()-t0:.1f}s) cumulative={total_ev:.6f}", flush=True)
    t_ev = time.perf_counter() - t_all

    dealer = {}
    for up in range(10):
        code = bj.remove1(bj.full_code(2), up)
        d = bj.dealer_dist(code, up)
        dealer[LABELS[up]] = dict(zip(("BJ",) + bj.OUTCOMES, [round(x, 10) for x in d]))

    bench = bj.benchmark(2)
    spots = {}
    for (i1, i2, up, name) in [(9, 5, 9, "16 vs T"), (9, 6, 9, "17 vs T"), (9, 9, 9, "20 vs T"),
                              (7, 7, 9, "8,8 vs T"), (0, 7, 5, "A,8 vs 6"),
                              (0, 0, 5, "A,A vs 6"), (4, 4, 5, "5,5 vs 6"),
                              (1, 1, 5, "2,2 vs 6"), (9, 2, 5, "T,3 vs 6")]:
        spots[name] = bj.initial_hand_ev(i1, i2, up, 2, a.peek)

    out = dict(
        rules="2D H17 DAS 3:2, no insurance/surrender, no-peek dealer convention, "
              "split hands composition-independent, max 3 split levels per branch",
        game_ev=total_ev, game_ev_time_s=t_ev, per_upcard_contribution=per_up,
        dealer_distributions=dealer,
        benchmark=bench,
        spot_evs=spots,
        basic_strategy=strategy,
        python=platform.python_version(),
        note="WoO published 2D H17 DAS EV = -0.00398 (peek rules, casino split accounting); "
             "see report for difference discussion. Memory-bounded: one subprocess per upcard.",
    )
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("WROTE", a.out, "EV=", round(total_ev, 6), flush=True)


if __name__ == "__main__":
    main()
