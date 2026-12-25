#!/usr/bin/env python3
"""PS16 (абстракция ставок) на уровне сохранённых стратегий.

Было: poker_supplement_experiments.abstraction() решала абстрактные игры
TensorCFR'ом в памяти, переводила политику в полную игру (ставки 1 и 2 при
банке 2) и писала в JSON только итоговые числа. Воспроизвести перевод без
повторного решения было нельзя: сами стратегии нигде не сохранялись.

Стало (этот скрипт):
  generate  -- решает абстрактные игры (OpenSpiel CFR+, 20000 итераций,
              детерминированно, без torch) и полную игру, сохраняет ПОЛНЫЕ
              поведенческие стратегии всех трёх игр в один JSON, а также
              переведённые в полную игру политики;
  verify    -- НЕ решает ничего заново: загружает сохранённые стратегии,
              заново выводит перевод из абстрактных политик и сравнивает
              бит-в-бит с сохранённым переводом, затем считает
              exploitability двумя независимыми оценщиками (Tree на
              матрице последовательностей и OpenSpiel TabularPolicy /
              nash_conv) и сверяет с сохранёнными числами.

  python ps16_saved_strategies.py generate ../04_results/ps16_saved_strategies.json
  python ps16_saved_strategies.py verify   ../04_results/ps16_saved_strategies.json

Утверждение PS16: решение с одной ставкой внутри игры с двумя имеет
exploitability ~0,10-0,12 в полной игре при ~1e-7 в своей абстракции.
"""
import argparse
import json
import sys

import numpy as np
import pyspiel

import run_solver_benchmark as rb
from poker_supplement_experiments import river_efg

CFR_ITERATIONS = 20000
TOL = 1e-9


def solve_policy(game, iterations=CFR_ITERATIONS):
    """Детерминированный CFR+ (OpenSpiel, C++): средняя политика -> Tree format."""
    T = rb.Tree(game)
    s = pyspiel.CFRPlusSolver(game)
    for _ in range(iterations):
        s.evaluate_and_update_policy()
    return T, T.from_policy(s.average_policy())


def policy_to_json(T, pol):
    """Полная поведенческая стратегия: по каждому infoset — ключ, действия, вероятности."""
    out = [[], []]
    for p in (0, 1):
        for k, i in T.keys[p].items():
            st = T.rep[p][i]
            out[p].append(dict(
                infoset=k,
                suffix=k.rsplit("-", 1)[-1],
                actions=[st.action_to_string(a) for a in T.acts[p][i]],
                action_ids=[int(a) for a in T.acts[p][i]],
                probs=[float(x) for x in pol[p][i]],
            ))
    return out


def policy_from_json(T, saved):
    """saved[p] -> политика в порядке T.keys[p]; проверяет покрытие и действия."""
    pol = [[], []]
    for p in (0, 1):
        by_key = {e["infoset"]: e for e in saved[p]}
        assert len(by_key) == len(saved[p]), "дубли infoset в сохранённой стратегии"
        assert set(by_key) == set(T.keys[p]), f"покрытие infoset игрока {p} не совпадает с деревом"
        for k, i in T.keys[p].items():
            e = by_key[k]
            assert e["action_ids"] == [int(a) for a in T.acts[p][i]], f"действия не совпали в {k}"
            w = np.asarray(e["probs"], float)
            assert len(w) == len(T.acts[p][i]) and np.all(w >= 0) and abs(w.sum() - 1.0) < 1e-9, \
                f"вероятности в {k} не нормированы: {w}"
            pol[p].append(w)
    return pol


def translate(S, abstract_pol, F, small, off):
    """Тот же перевод, что в poker_supplement_experiments.abstraction():
    ответ на незнакомый размер ставки трактуется как ответ на единственный
    известный; незнакомая ветка ставки получает вероятность 0.
    Вход — уже сохранённая (или загруженная) абстрактная политика."""
    pol = [F.uniform(0), F.uniform(1)]
    name = lambda T, p: {k.rsplit("-", 1)[-1]: i for k, i in T.keys[p].items()}
    for p in (0, 1):
        src, dst = name(S, p), name(F, p)
        for k, i in dst.items():
            q = k.replace("b%g" % off, "b%g" % small)
            assert q in src, f"нет абстрактного infoset {q} для полного {k}"
            w = np.asarray(abstract_pol[p][src[q]], float)
            assert len(w) == len(S.acts[p][src[q]])
            if len(F.acts[p][i]) == 3:
                assert len(w) == 2, (k, len(w))
                w = np.array([w[0], w[1], 0.0] if small < off else [w[0], 0.0, w[1]])
            elif len(F.acts[p][i]) == 2:
                assert len(w) == 2, (k, len(w))
            else:
                raise AssertionError(f"неожиданное число действий {len(F.acts[p][i])} в {k}")
            pol[p][i] = w
    return pol


def openspiel_eval(game, T, pol):
    """Независимый оценщик: OpenSpiel TabularPolicy + expected_returns/nash_conv."""
    mapping = {}
    for p in (0, 1):
        for k, i in T.keys[p].items():
            mapping[k] = [(int(a), float(pr)) for a, pr in zip(T.acts[p][i], pol[p][i])]
    policy = pyspiel.TabularPolicy(mapping)
    v = pyspiel.expected_returns(game.new_initial_state(), policy, -1, True)
    nc = pyspiel.nash_conv(game, policy)
    return dict(value=float(v[0]), nash_conv=float(nc), exploitability=float(nc) / 2)


def full_eval(game, T, pol):
    ev = T.evaluate(pol)
    ev = {k: float(x) for k, x in ev.items()}
    ev["openspiel"] = openspiel_eval(game, T, pol)
    return ev


def generate(out_path, iterations=CFR_ITERATIONS):
    games = {}
    Fgame = river_efg([1.0, 2.0])
    F = rb.Tree(Fgame)
    full_lp_value = float(F.lp())

    Tf, pol_full = solve_policy(Fgame, iterations)
    assert Tf.keys == F.keys
    data = dict(
        meta=dict(
            claim="PS16: абстракция ставок (одно известное колесо ставки внутри игры с двумя размерами)",
            solver=f"OpenSpiel CFRPlusSolver, {iterations} итераций, детерминированно (без семплинга и без torch)",
            translator="ответ на незнакомый размер ставки = ответ на единственный известный; вероятность незнакомой ветки ставки = 0"
                       " (тот же перевод, что в poker_supplement_experiments.abstraction())",
            full_game="river, банк 2, ставки 1 и 2, без рейзов и рейка (river_efg из poker_supplement_experiments.py)",
            full_game_lp_value=full_lp_value,
            note="verify не перерешивает игры: стратегии берутся только из этого файла",
        ),
        full_game=dict(bets=[1.0, 2.0], infosets=[len(x) for x in F.par], nseq=F.nseq,
                       policy=policy_to_json(F, pol_full),
                       evaluation=full_eval(Fgame, F, pol_full)),
        abstractions=[],
    )

    # Бывший результат poker_supplement_experiments (TensorCFR, 5000 шагов) — для таблицы было/стало.
    was = {1.0: dict(own=7.144013974488828e-07, full=0.10302343356450792),
           2.0: dict(own=4.098285510088784e-07, full=0.12322198224207716)}

    for small, off in ((1.0, 2.0), (2.0, 1.0)):
        g = river_efg([small])
        S, a = solve_policy(g, iterations)
        translated = translate(S, a, F, small, off)
        own_ev = full_eval(g, S, a)
        full_ev = full_eval(Fgame, F, translated)
        games[small] = dict(own_exploitability=own_ev["exploitability"],
                            full_exploitability=full_ev["exploitability"])
        data["abstractions"].append(dict(
            abstract_bet=small, off_tree_bet=off,
            infosets=[len(x) for x in S.par], nseq=S.nseq,
            abstract_policy=policy_to_json(S, a),
            translated_policy=policy_to_json(F, translated),
            own_evaluation=own_ev,
            full_evaluation=full_ev,
            was_tensor_cfr_5000=was[small],
            # Формулы как в poker_supplement_experiments.abstraction():
            # loss_p1_side = vf + br1 (выигрыш лучшего ответа P2 сверх равновесного -vf),
            # loss_p2_side = br0 - vf (выигрыш лучшего ответа P1 сверх vf).
            loss_p1_side=float(full_lp_value + full_ev["br1"]),
            loss_p2_side=float(full_ev["br0"] - full_lp_value),
        ))
        print(f"bet={small:g}: own exploitability={own_ev['exploitability']:.3e} "
              f"(было {was[small]['own']:.3e}), full={full_ev['exploitability']:.6f} (было {was[small]['full']:.6f})")

    leaf = F.evaluate(pol_full)
    print(f"full game: value={leaf['value']:.9f} lp={full_lp_value:.9f} exploitability={leaf['exploitability']:.3e}")
    assert leaf["exploitability"] < 1e-6

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("saved", out_path)


def verify(path):
    """Пересчёт только из сохранённых стратегий; решения не вызываются."""
    data = json.load(open(path, encoding="utf-8"))

    Fgame = river_efg([1.0, 2.0])
    F = rb.Tree(Fgame)

    # Полная игра: сохранённая равновесная стратегия.
    pol_full = policy_from_json(F, data["full_game"]["policy"])
    ev = F.evaluate(pol_full)
    for k in ("value", "nash_conv", "exploitability"):
        assert abs(ev[k] - data["full_game"]["evaluation"][k]) < TOL, (k, ev[k])
    os_ev = openspiel_eval(Fgame, F, pol_full)
    assert abs(os_ev["value"] - ev["value"]) < TOL and abs(os_ev["nash_conv"] - ev["nash_conv"]) < TOL
    print(f"[full] сохранённая стратегия: value={ev['value']:.9f} exploitability={ev['exploitability']:.3e} "
          f"(Tree vs OpenSpiel |dvalue|={abs(os_ev['value']-ev['value']):.2e})")

    results = []
    for row in data["abstractions"]:
        small, off = row["abstract_bet"], row["off_tree_bet"]
        g = river_efg([small])
        S = rb.Tree(g)

        # 1) Абстрактная политика из файла -> собственная exploitability.
        a = policy_from_json(S, row["abstract_policy"])
        own = S.evaluate(a)
        assert abs(own["exploitability"] - row["own_evaluation"]["exploitability"]) < TOL
        os_own = openspiel_eval(g, S, a)
        assert abs(os_own["exploitability"] - own["exploitability"]) < TOL

        # 2) Перевод заново из сохранённой абстрактной политики == сохранённый перевод.
        translated = translate(S, a, F, small, off)
        saved_translated = policy_from_json(F, row["translated_policy"])
        for p in (0, 1):
            for w1, w2 in zip(translated[p], saved_translated[p]):
                assert np.max(np.abs(w1 - w2)) < 1e-12, "перевод не воспроизводится из сохранённой абстрактной политики"

        # 3) Exploitability переведённой стратегии в полной игре: Tree и OpenSpiel.
        full = F.evaluate(translated)
        assert abs(full["exploitability"] - row["full_evaluation"]["exploitability"]) < TOL
        assert abs(full["value"] - row["full_evaluation"]["value"]) < TOL
        os_full = openspiel_eval(Fgame, F, translated)
        assert abs(os_full["exploitability"] - full["exploitability"]) < TOL
        assert abs(os_full["value"] - full["value"]) < TOL

        loss1 = data["meta"]["full_game_lp_value"] + full["br1"]
        loss2 = full["br0"] - data["meta"]["full_game_lp_value"]
        assert abs(loss1 - row["loss_p1_side"]) < TOL and abs(loss2 - row["loss_p2_side"]) < TOL
        results.append(dict(abstract_bet=small, own=own["exploitability"], full=full["exploitability"],
                            loss_p1_side=loss1, loss_p2_side=loss2))
        print(f"[bet={small:g}] own={own['exploitability']:.3e} full={full['exploitability']:.6f} "
              f"loss P1/P2={loss1:.6f}/{loss2:.6f} (Tree==OpenSpiel, перевод бит-в-бит из файла)")

    print("PS16 VERIFY PASS: стратегии только из файла, решения не перевычислялись")
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["generate", "verify"])
    ap.add_argument("path")
    ap.add_argument("--iterations", type=int, default=CFR_ITERATIONS)
    a = ap.parse_args()
    if a.mode == "generate":
        generate(a.path, a.iterations)
    else:
        verify(a.path)


if __name__ == "__main__":
    main()
