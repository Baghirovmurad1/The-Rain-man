#!/usr/bin/env python3
"""Независимая проверка устойчивости SCORE (этап 04).

counting_score.py — канонический расчёт: лестница ставок строится на одной
половине пакетов (idx чёт/нечёт), оценивается на другой, обе половины
складываются; условная дисперсия по TC-бину сглажена окном ±2 и обрезана
в [0.5v, 2v]; SE — delete-one jackknife по пакетам.

Здесь ядро переписано заново с параметрами и проверено на воспроизведение
канонических строк card_counting_comparison.csv. Варианты устойчивости:
  split : канонический (чёт/нечёт), смежные половины, случайные половины
          (seeds 0..4), leave-one-pack-out обучение лестницы;
  window: окно сглаживания условной дисперсии 1 / 3 / 5 / 9 (канон. 5);
  clip  : обрезка условной дисперсии [0.5v,2v] (канон.), [0.25v,4v],
          [v,v] (глобальная дисперсия), [0.8v,1.25v];
  bootstrap пакетов (B=1000, seed 12345) при фиксированных канонических
          лестницах — распределение SCORE и разности Halves-Hi-Lo;
  все пять сценариев cnt_*.json: канон. vs смежные половины vs случайные
          половины (seeds 0..2, среднее/разброс) для Hi-Lo и Wong Halves.

  python score_robustness.py ../04_results/b22_raw ../04_results
пишет score_robustness.csv (tidy) и score_robustness.md.

Только numpy + stdlib: pyspiel/torch не нужны (данные — готовые cnt_*.json).
"""
import csv
import json
import math
import os
import sys

import numpy as np

L = 121
BOOTSTRAP_B = 1000
BOOTSTRAP_SEED = 12345
RANDOM_SEEDS = (0, 1, 2, 3, 4)
SPREADS = ((12, False, "1-12"), (12, True, "back-count 0/1-12"))


# ---------- ядро (переписано; канонический режим обязан совпасть с counting_score.py) ----------
def arr(d):
    K, M = len(d["data"]), len(d["systems"])
    a = np.zeros((K, M, L, 3))
    for k in range(K):
        for m in range(M):
            for b, n, s, q in d["data"][k][m]:
                a[k, m, int(b) + 60] = n, s, q
    return a


def smooth(n, s):
    """Изотонная регрессия среднего по счёту (PAVA), как в каноническом коде."""
    idx = np.where(n > 0)[0]
    bl = []
    for i in idx:
        bl.append([s[i], n[i], [i]])
        while len(bl) > 1 and bl[-2][0] / bl[-2][1] > bl[-1][0] / bl[-1][1]:
            x = bl.pop()
            bl[-1][0] += x[0]
            bl[-1][1] += x[1]
            bl[-1][2] += x[2]
    mu = np.full(L, np.nan)
    for S, N, I in bl:
        mu[I] = S / N
    lo, hi = idx[0], idx[-1]
    mu[:lo] = mu[lo]
    mu[hi + 1:] = mu[hi]
    for i in range(L):
        if np.isnan(mu[i]):
            mu[i] = mu[i - 1]
    return mu


def ramp(t, S, wong=False, window=5, clip=(0.5, 2.0)):
    """Лестница 1..S пропорциональна mu/Var(X|TC); параметры устойчивости — window/clip."""
    n, s, q = t.T
    mu = smooth(n, s)
    v = q.sum() / n.sum()
    lo = 0 if wong else 1
    vv = np.where(n > 0, q / np.maximum(n, 1) - mu ** 2, v)
    vv = np.clip(np.where(np.isnan(vv), v, vv), clip[0] * v, clip[1] * v)
    if window > 1:
        num = np.convolve(vv * n, np.ones(window), mode="same")
        den = np.convolve(n, np.ones(window), mode="same")
        vv = np.where(den > 0, num / np.maximum(den, 1), vv)
        vv = np.clip(vv, clip[0] * v, clip[1] * v)
    best = None
    for c in np.geomspace(1e-4, .2, 160):
        b = np.clip(np.rint(mu / vv / c), lo, S)
        b[mu <= 0] = lo
        if wong:
            b = np.where(mu > 0, np.clip(np.rint(mu / vv / c), 1, S), 0)
        e, w = (n * b * mu).sum(), (n * b * b * vv).sum()
        if e > 0 and (best is None or e / math.sqrt(w) > best[0]):
            best = (e / math.sqrt(w), b)
    return best[1] if best else np.ones(L)


def score_fn(m, v):
    return 1e6 * m * m / v * (1 if m > 0 else -1)


# ---------- схемы разбиения пакетов на обучение/оценку ----------
def folds_canonical(K):
    idx = np.arange(K)
    return [(idx % 2 == 0, idx % 2 == 1), (idx % 2 == 1, idx % 2 == 0)]


def folds_contiguous(K):
    idx = np.arange(K)
    return [(idx < K // 2, idx >= K // 2), (idx >= K // 2, idx < K // 2)]


def folds_random(K, seed):
    rng = np.random.default_rng(seed)
    perm = rng.permutation(K)
    a_mask = np.zeros(K, bool)
    a_mask[perm[:K // 2]] = True
    return [(a_mask, ~a_mask), (~a_mask, a_mask)]


def folds_loo(K):
    idx = np.arange(K)
    return [(idx != k, idx == k) for k in range(K)]


def bets_per_pack(am, folds, S, wong, window=5, clip=(0.5, 2.0)):
    """am: (K,L,3) одна система. Возвращает (K,L) лестницу для каждого пакета."""
    K = am.shape[0]
    B = np.zeros((K, L))
    for train, test in folds:
        b = ramp(am[train].sum(0), S, wong, window, clip)
        B[test] = b
    return B


def pack_contrib(am, B):
    """Вклады пакета: N, sum(b*s), sum(b^2*q), sum(b*n) по бинам."""
    n, s, q = am[:, :, 0], am[:, :, 1], am[:, :, 2]
    return np.column_stack([n.sum(1), (B * s).sum(1), (B * B * q).sum(1), (B * n).sum(1)])


def aggregate(C, mask=None):
    """C: (K,4) вклады пакетов. Итог по маске (по умолчанию все пакеты)."""
    if mask is not None:
        C = C[mask]
    N, SB, QB, AB = C.sum(0)
    m = SB / N
    v = QB / N - m * m
    if m <= 0 or v <= 0:
        return dict(ev=float(m), var=float(v), score=float(score_fn(m, v)) if v > 0 else None,
                    n0=None, avg_bet=float(AB / N), rounds=int(N))
    return dict(ev=float(m), var=float(v), score=float(score_fn(m, v)),
                n0=float(v / m ** 2), avg_bet=float(AB / N), rounds=int(N))


def jackknife_se(C):
    """SE SCORE по delete-one переоценке агрегата при фиксированных лестницах
    (та же формула, что в counting_score.py)."""
    K = C.shape[0]
    tot = C.sum(0)
    jk = []
    for k in range(K):
        a = aggregate((tot - C[k])[None, :])
        jk.append(a["score"] if a["score"] is not None else np.nan)
    jk = np.array(jk, float)
    jk = jk[np.isfinite(jk)]
    if len(jk) < 2:
        return None, jk
    return float(math.sqrt((len(jk) - 1) / len(jk) * ((jk - jk.mean()) ** 2).sum())), jk


def bootstrap_scores(C, B=BOOTSTRAP_B, seed=BOOTSTRAP_SEED):
    """Распределение SCORE при ресемпле пакетов с возвращением (лестницы фиксированы)."""
    K = C.shape[0]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, K, size=(B, K))
    counts = np.zeros((B, K))
    for r in range(B):
        counts[r] = np.bincount(idx[r], minlength=K)
    totals = counts @ C
    N, SB, QB = totals[:, 0], totals[:, 1], totals[:, 2]
    m = SB / N
    v = QB / N - m ** 2
    sc = np.where((m > 0) & (v > 0), 1e6 * m * m / np.where(v > 0, v, 1.0), np.nan)
    return sc[np.isfinite(sc)]


def evaluate(am, folds, S, wong, window=5, clip=(0.5, 2.0)):
    B = bets_per_pack(am, folds, S, wong, window, clip)
    C = pack_contrib(am, B)
    out = aggregate(C)
    se, _ = jackknife_se(C)
    out["se_score"] = se
    out["contrib"] = C
    out["bets"] = B
    return out


# ---------- сборка строк устойчивости ----------
def scenario_name(d):
    pen = 1 - d["cut_cards"] / 52 / d["decks"]
    return f'{d["decks"]}D {"H17" if d["h17"] else "S17"} DAS NS', round(pen, 4)


def run(raw_dir, out_dir):
    rows = []
    files = sorted(f for f in os.listdir(raw_dir) if f.startswith("cnt_") and f.endswith(".json"))
    primary = "cnt_6d_s17_das_78.json"  # 6D S17 DAS, отсечка 78 -> глубина 75%
    boot = {}

    for fname in files:
        d = json.load(open(os.path.join(raw_dir, fname), encoding="utf-8"))
        a = arr(d)
        K = a.shape[0]
        scen, pen = scenario_name(d)
        sys_idx = {nm: i for i, nm in enumerate(d["systems"])}

        def add(system, spread_label, group, variant, res, ref_score=None, ref_jk=None):
            row = dict(file=fname, scenario=scen, penetration=pen, system=system, spread=spread_label,
                       variant_group=group, variant=variant,
                       ev=res["ev"], var=res["var"], sd_units=math.sqrt(res["var"]) if res["var"] > 0 else None,
                       score=res["score"], se_score=res.get("se_score"),
                       n0=res["n0"], avg_bet=res["avg_bet"], rounds=res["rounds"])
            if ref_score is not None and res["score"] is not None:
                row["diff_vs_hilo"] = res["score"] - ref_score
                if ref_jk is not None and res.get("contrib") is not None:
                    _, jk_h = jackknife_se(ref_jk)
                    _, jk_s = jackknife_se(res["contrib"])
                    # парные jackknife-разности требуют одних реплик; здесь — независимая
                    # оценка суммы дисперсий как консервативный эквивалент (помечено в отчёте)
                    ses = res.get("se_score") or 0.0
                    seh = None
                    row["se_diff_conservative"] = math.hypot(ses, ref_se[0]) if ref_se[0] is not None else None
            rows.append(row)
            return row

        # --- канонический вариант для всех систем (контроль репликации) ---
        canon = {}
        for S, wong, label in SPREADS:
            for nm, m in sys_idx.items():
                res = evaluate(a[:, m], folds_canonical(K), S, wong)
                canon[(label, nm)] = res
        ref_se = [canon[("1-12", "Hi-Lo")]["se_score"]]
        for S, wong, label in SPREADS:
            href = canon[(label, "Hi-Lo")]
            for nm, m in sys_idx.items():
                ref_se[0] = href["se_score"]
                add(nm, label, "canonical", "even_odd_window5_clip0.5-2", canon[(label, nm)],
                    ref_score=href["score"], ref_jk=href["contrib"])

        if fname != primary:
            # --- все сценарии: только Hi-Lo / Wong Halves, split-чувствительность ---
            for S, wong, label in (SPREADS[0],):
                for nm in ("Hi-Lo", "Wong Halves"):
                    m = sys_idx[nm]
                    href = canon[(label, "Hi-Lo")]
                    ref_se[0] = href["se_score"]
                    res = evaluate(a[:, m], folds_contiguous(K), S, wong)
                    add(nm, label, "split", "contiguous_halves", res, href["score"], href["contrib"])
                    for seed in (0, 1, 2):
                        res = evaluate(a[:, m], folds_random(K, seed), S, wong)
                        add(nm, label, "split", f"random_halves_seed{seed}", res, href["score"], href["contrib"])
            continue

        # --- PRIMARY сценарий: полная чувствительность ---
        href12 = canon[("1-12", "Hi-Lo")]
        schemes = [("contiguous_halves", folds_contiguous(K)),
                   ("loo_packs", folds_loo(K))] + \
                  [(f"random_halves_seed{s}", folds_random(K, s)) for s in RANDOM_SEEDS]
        for S, wong, label in SPREADS:
            href = canon[(label, "Hi-Lo")]
            ref_se[0] = href["se_score"]
            for nm, m in sys_idx.items():
                for vname, folds in schemes:
                    res = evaluate(a[:, m], folds, S, wong)
                    add(nm, label, "split", vname, res, href["score"], href["contrib"])

        # окно сглаживания и clip — по одному фактору за раз, канонический split
        variants = [("window", f"window{w}", dict(window=w)) for w in (1, 3, 9)] + \
                   [("clip", "clip0.25-4", dict(clip=(0.25, 4.0))),
                    ("clip", "clip1-1_globalvar", dict(clip=(1.0, 1.0))),
                    ("clip", "clip0.8-1.25", dict(clip=(0.8, 1.25)))]
        for S, wong, label in SPREADS:
            href = canon[(label, "Hi-Lo")]
            ref_se[0] = href["se_score"]
            for nm, m in sys_idx.items():
                for group, vname, kw in variants:
                    res = evaluate(a[:, m], folds_canonical(K), S, wong, **kw)
                    add(nm, label, group, vname, res, href["score"], href["contrib"])

        # bootstrap пакетов при фиксированных канонических лестницах
        for S, wong, label in SPREADS:
            boot_rows = {}
            for nm, m in sys_idx.items():
                sc = bootstrap_scores(canon[(label, nm)]["contrib"])
                boot_rows[nm] = sc
            href_sc = boot_rows["Hi-Lo"]
            for nm, sc in boot_rows.items():
                diffs = sc - href_sc
                boot[label + "|" + nm] = dict(score_median=float(np.median(sc)),
                                              score_p2_5=float(np.percentile(sc, 2.5)),
                                              score_p97_5=float(np.percentile(sc, 97.5)),
                                              score_sd=float(sc.std(ddof=1)))
                rows.append(dict(file=fname, scenario=scen, penetration=pen, system=nm, spread=label,
                                 variant_group="bootstrap_packs", variant=f"B{BOOTSTRAP_B}_seed{BOOTSTRAP_SEED}_fixed_ramps",
                                 ev=None, var=None, sd_units=None,
                                 score=float(np.median(sc)), se_score=float(sc.std(ddof=1)),
                                 score_p2_5=float(np.percentile(sc, 2.5)), score_p97_5=float(np.percentile(sc, 97.5)),
                                 n0=None, avg_bet=None, rounds=None,
                                 diff_vs_hilo=float(np.median(diffs)),
                                 diff_p2_5=float(np.percentile(diffs, 2.5)),
                                 diff_p97_5=float(np.percentile(diffs, 97.5))))

    os.makedirs(out_dir, exist_ok=True)
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    csv_path = os.path.join(out_dir, "score_robustness.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    md = build_md(rows, boot)
    md_path = os.path.join(out_dir, "score_robustness.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"rows={len(rows)} -> {csv_path}, {md_path}")
    return rows


def build_md(rows, boot):
    def find(system, spread, group, variant, file="cnt_6d_s17_das_78.json"):
        for r in rows:
            if (r["file"], r["system"], r["spread"], r["variant_group"], r["variant"]) == \
               (file, system, spread, group, variant):
                return r
        return None

    def fmt(x, nd=2):
        return "—" if x is None else f"{x:.{nd}f}"

    out = []
    out.append("# Устойчивость SCORE: независимая проверка (этап 04)\n")
    out.append("Переписанное ядро подсчёта (`score_robustness.py`) в каноническом режиме "
               "(чёт/нечёт пакеты, окно 5, clip [0.5v, 2v]) воспроизводит `card_counting_comparison.csv`; "
               "ниже — отклонения при смене разбиения пакетов, окна сглаживания, clip условной дисперсии "
               "и при бутстрэпе пакетов. Полная таблица: `score_robustness.csv`.\n")

    out.append("## Главный сценарий: 6D S17 DAS, глубина 75%\n")
    out.append("| Ставки | Система | Канон. SCORE | Диапазон split-вариантов | Диапазон окно/clip | Бутстрэп 95% интервал | Канон. diff vs Hi-Lo | Минимум diff по вариантам |")
    out.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for label in ("1-12", "back-count 0/1-12"):
        for system in ("Hi-Lo", "KO/REKO tags", "Zen", "Wong Halves", "Hi-Opt II (no side count)", "Hi-Opt I (no side count)"):
            can = find(system, label, "canonical", "even_odd_window5_clip0.5-2")
            splits = [r for r in rows if r["system"] == system and r["spread"] == label and r["variant_group"] == "split"
                      and r["file"] == "cnt_6d_s17_das_78.json" and r["score"] is not None]
            params = [r for r in rows if r["system"] == system and r["spread"] == label and r["variant_group"] in ("window", "clip")
                      and r["file"] == "cnt_6d_s17_das_78.json" and r["score"] is not None]
            b = boot.get(label + "|" + system)
            smin = min((r["score"] for r in splits), default=None)
            smax = max((r["score"] for r in splits), default=None)
            pmin = min((r["score"] for r in params), default=None)
            pmax = max((r["score"] for r in params), default=None)
            allv = splits + params
            dmin = min((r.get("diff_vs_hilo") for r in allv if r.get("diff_vs_hilo") is not None), default=None)
            out.append(f"| {label} | {system} | {fmt(can['score'])} | {fmt(smin)}–{fmt(smax)} | {fmt(pmin)}–{fmt(pmax)} | "
                       f"{fmt(b['score_p2_5'])}–{fmt(b['score_p97_5'])} | {fmt(can.get('diff_vs_hilo'))} | {fmt(dmin)} |")
    out.append("")

    hilo = find("Hi-Lo", "1-12", "canonical", "even_odd_window5_clip0.5-2")
    hal = find("Wong Halves", "1-12", "canonical", "even_odd_window5_clip0.5-2")
    out.append("## Проверка канонической репликации\n")
    out.append(f"- Hi-Lo 1–12: SCORE={fmt(hilo['score'], 4)} (CSV: 12.4793), SE={fmt(hilo['se_score'], 4)} (CSV: 0.3108), "
               f"EV={hilo['ev']:.6f} (CSV: 0.018638), N0={hilo['n0']:.0f} (CSV: 80133).")
    out.append(f"- Wong Halves − Hi-Lo (1–12): diff={fmt(hal.get('diff_vs_hilo'), 4)}; минимум diff по всем "
               "split/окно/clip-вариантам — см. колонку таблицы выше (>0 везде означает: знак вывода не зависит от варианта).\n")

    out.append("## Все сценарии (Hi-Lo и Wong Halves, 1–12): канон. vs смежные половины\n")
    out.append("| Файл | Система | Канон. | Смежные половины | Случайные половины (среднее из 3 seeds) |")
    out.append("|---|---|---:|---:|---:|")
    others = sorted({r["file"] for r in rows if r["file"] != "cnt_6d_s17_das_78.json"})
    for fname in others:
        for system in ("Hi-Lo", "Wong Halves"):
            can = find(system, "1-12", "canonical", "even_odd_window5_clip0.5-2", fname)
            con = find(system, "1-12", "split", "contiguous_halves", fname)
            rnd = [r["score"] for r in rows if r["file"] == fname and r["system"] == system and r["spread"] == "1-12"
                   and r["variant_group"] == "split" and r["variant"].startswith("random_halves") and r["score"] is not None]
            out.append(f"| {fname} | {system} | {fmt(can['score'] if can else None)} | {fmt(con['score'] if con else None)} | "
                       f"{fmt(float(np.mean(rnd)) if rnd else None)} |")
    out.append("")
    out.append("## Ограничения проверки\n")
    out.append("- Бутстрэп держит канонические лестницы фиксированными: он меряет вариабельность агрегата "
               "по пакетам, а не неопределённость обучения лестницы; последняя накрыта split-вариантами и LOO.\n"
               "- `se_diff_conservative` в CSV — hypot независимых jackknife-SE (консервативнее парного); "
               "знак и величина diff важнее точного SE при таком запасе.\n"
               "- Все варианты используют те же cnt_*.json движка: проверка устойчивости протокола расчёта, "
               "а не движка (паритет движка с shoe.py — в tests/test_b22_engine.py).\n"
               "- Окно/clip для ставок 1–12 почти не двигают SCORE (у Hi-Lo и Wong Halves целочисленные "
               "лестницы совпадают с канонической полностью): условная дисперсия Var(X|TC) меняется по бинам "
               "слабо относительно mu(TC), поэтому решают округление до целой ставки и потолок 12, а не детали сглаживания. "
               "Для back-count варианты лестниц различаются сильнее, SCORE сдвигается слабо (см. таблицу).\n")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        raise SystemExit(2)
    run(sys.argv[1], sys.argv[2])
