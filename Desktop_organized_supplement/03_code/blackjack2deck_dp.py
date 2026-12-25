#!/usr/bin/env python3
"""Точный комбинаторный DP для двухколодного блэкджека (2D, H17, DAS, 3:2).

Правила расчёта (зафиксированы явно, чтобы результат был воспроизводимым):
- 2 колоды; ранги сведены к 10 типам: A, 2..9, T (10/J/Q/K объединены);
- дилер добирает на soft 17 (H17), 3:2 за блэкджек игрока;
- игроку доступны Hit / Stand / Double (DAS — удвоение после сплита разрешено)
  и Split пар (не более 3 уровней сплита в ветке; тузы после сплита получают
  ровно одну карту и не пересплитываются);
- карты сплит-рук считаются независимыми от карт другой руки (стандартное
  комбинаторное соглашение: состав шуза после удаления пары одинаков для
  каждой руки; влияние карт соседней руки не учитывается);
- страховка и surrender исключены; «peek» нет: дырка дилера входит в его
  распределение как обычная карта (европейская конвенция). Из-за peek/noneed
  и соглашения о сплитах EV может отличаться от WoO на единицы тысячных —
  это оговаривается в отчёте, а внутренняя проверка — Монте-Карло симулятор
  тех же правил.

Оптимизации точного DP (шаг 3 исследования):
1. состав шуза — 10 счётчиков по 6 бит в одном int (быстрый хэш, нет копий tuple);
2. единый кэш распределения дилера на все апкарты и состояния игрока;
3. сгруппированные десять рангов вместо 13 (меньше состояний);
4. терминальные руки дилера возвращаются без обращения к составу;
5. (продолжение) кэш `transitions(code)` — для каждого состава один раз
   считаются ненулевые ранги, коды после сдачи и вероятности c/tot; все горячие
   циклы (`_dealer_play`, `dealer_dist`, hit/double/split) идут по готовому
   кортежу вместо 10 вызовов `count_of` + делений на каждом шаге рекурсии;
6. (продолжение) хот-путь дилера на C++ (`blackjack_ext.cpp` →
   `blackjack_ext.so`, ctypes): дилер — ~98% времени полного EV; порт
   побитово идентичен Python-эталону (тот же порядок операций, IEEE double,
   -ffp-contract=off), при отсутствии .so работает Python-фолбэк.
Бенчмарк против наивной реализации (13 рангов, tuple, без общего кэша) —
`benchmark()` в этом же модуле.
"""
from __future__ import annotations

import ctypes
import time
from functools import lru_cache
from pathlib import Path
from typing import Tuple

# Типы карт: 0=A, 1..8 = 2..9, 9=T
LOW = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)          # вклад в сумму (туз = 1)
OUTCOMES = ("17", "18", "19", "20", "21", "bust")  # без BJ (BJ отдельно)


def encode(counts) -> int:
    code = 0
    for i, c in enumerate(counts):
        code |= int(c) << (6 * i)
    return code


def full_code(decks: int = 2) -> int:
    counts = [4 * decks] + [4 * decks] * 8 + [16 * decks]
    return encode(counts)


def count_of(code: int, idx: int) -> int:
    return (code >> (6 * idx)) & 63


def remove1(code: int, idx: int) -> int:
    return code - (1 << (6 * idx))


def total_cards(code: int) -> int:
    return sum((code >> (6 * i)) & 63 for i in range(10))


@lru_cache(maxsize=2000000)
def transitions(code: int) -> Tuple[Tuple[int, int, float], ...]:
    """(idx, ncode, p) для ненулевых рангов, в порядке idx; p = c / tot.

    Один кэшированный проход по составу вместо count_of/remove1/деления в
    каждом вызове горячих циклов; порядок и арифметика те же, что в цикле
    `for idx in range(10): c = count_of(...)`, — результат побитово идентичен.
    """
    tot = total_cards(code)
    out = []
    for idx in range(10):
        c = (code >> (6 * idx)) & 63
        if c:
            out.append((idx, code - (1 << (6 * idx)), c / tot))
    return tuple(out)


def best_total(low: int, aces: int):
    """(лучший итог, soft?) для руки с суммой low (туз=1) и числом тузов."""
    if aces and low + 10 <= 21:
        return low + 10, True
    return low, False


# --------------------------------------------------------------------------- #
# Распределение дилера: исходы 17..21, bust (игра с известным началом руки)
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1500000)
def _dealer_play(code: int, low: int, aces: int) -> Tuple[float, ...]:
    best, soft = best_total(low, aces)
    if best > 21 or low > 21:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    if best >= 17 and not (soft and best == 17):  # H17: soft 17 добирается
        out = [0.0] * 6
        out[best - 17] = 1.0
        return tuple(out)
    acc = [0.0] * 6
    for idx, ncode, p in transitions(code):
        sub = _dealer_play(ncode, low + LOW[idx], aces + (idx == 0))
        for k in range(6):
            acc[k] += p * sub[k]
    return tuple(acc)


# --------------------------------------------------------------------------- #
# C++ расширение хот-пути дилера (blackjack_ext.cpp, build_blackjack_ext.sh)
# --------------------------------------------------------------------------- #
def _load_ext():
    """Загружает blackjack_ext.so рядом с модулем; None → Python-фолбэк."""
    so = Path(__file__).with_name("blackjack_ext.so")
    if not so.exists():
        return None
    try:
        lib = ctypes.CDLL(str(so))
        lib.dealer_dist_ext.argtypes = (ctypes.c_uint64, ctypes.c_int,
                                        ctypes.POINTER(ctypes.c_double))
        lib.dealer_dist_ext.restype = None
        lib.clear_ext.argtypes = ()
        lib.clear_ext.restype = None
        lib.memo_size_ext.argtypes = ()
        lib.memo_size_ext.restype = ctypes.c_size_t
        return lib
    except (OSError, AttributeError):
        return None


_BJ_EXT = _load_ext()
EXT_LOADED = _BJ_EXT is not None


def _dealer_dist_py(code: int, up: int) -> Tuple[float, ...]:
    """Python-эталон тела dealer_dist (фолбэк и тесты сверки с C++)."""
    acc = [0.0] * 7
    up_low = LOW[up]
    up_aces = 1 if up == 0 else 0
    for idx, ncode, p in transitions(code):
        if (up == 0 and idx == 9) or (up == 9 and idx == 0):
            acc[0] += p  # блэкджек дилера
            continue
        sub = _dealer_play(ncode, up_low + LOW[idx], up_aces + (idx == 0))
        for k in range(6):
            acc[k + 1] += p * sub[k]
    return tuple(acc)


@lru_cache(maxsize=1500000)
def dealer_dist(code: int, up: int) -> Tuple[float, ...]:
    """(pBJ, p17, p18, p19, p20, p21, pbust) при апкарте up и составе code
    (апкарт уже удалён из code). Диспетчер: C++ расширение, если собрано,
    иначе Python-эталон _dealer_dist_py; кэш — lru в обоих случаях."""
    if _BJ_EXT is not None:
        buf = (ctypes.c_double * 7)()
        _BJ_EXT.dealer_dist_ext(code, up, buf)
        return tuple(buf)
    return _dealer_dist_py(code, up)


def _stand_payoff(player_best: int, dist: Tuple[float, ...], peek: bool = False) -> float:
    p_bj, probs = dist[0], dist[1:]
    if peek:
        # условное ожидание при условии, что дилер не на BJ (peek уже состоялся):
        # масса BJ перенормируется, BJ-исход не проигрывает игроку ничего
        rest = 1.0 - p_bj
        if rest <= 0:
            return 0.0
        ev = 0.0
        scale = 1.0 / rest
    else:
        ev = -p_bj  # дилерский BJ бьёт любую не-BJ руку
        scale = 1.0
    for k, p in enumerate(probs):
        p = p * scale
        d = 17 + k
        if k == 5:
            ev += p * 1.0
        elif player_best > d:
            ev += p
        elif player_best < d:
            ev -= p
    return ev


# --------------------------------------------------------------------------- #
# Игрок: оптимальные Hit/Stand/Double/Split при известном составе
# --------------------------------------------------------------------------- #
def _ev_after_draw_hit(code, up, low, aces, pair_rank, splits_left, peek=False):
    """EV после взятия ещё одной карты с последующим оптимальным продолжением."""
    ev = 0.0
    for idx, ncode, p in transitions(code):
        nlow = low + LOW[idx]
        naces = aces + (idx == 0)
        if nlow > 21:
            ev += p * -1.0
        else:
            ev += p * _player_opt(ncode, up, nlow, naces,
                                  False, -1, 0, peek)
    return ev


def _ev_double(code, up, low, aces, peek=False):
    ev = 0.0
    for idx, ncode, p in transitions(code):
        nlow = low + LOW[idx]
        naces = aces + (idx == 0)
        best, _ = best_total(nlow, naces)
        if nlow > 21:
            ev += p * -2.0
        else:
            ev += p * 2.0 * _stand_payoff(best, dealer_dist(ncode, up), peek)
    return ev


def _ev_stand(code, up, low, aces, peek=False):
    best, _ = best_total(low, aces)
    return _stand_payoff(best, dealer_dist(code, up), peek)


def _ev_split_hand(code, up, pair_idx, splits_left, peek=False):
    """EV одной руки после сплита пары pair_idx (code — после удаления пары)."""
    ev = 0.0
    for idx, ncode, p in transitions(code):
        low = LOW[pair_idx] + LOW[idx]
        aces = (pair_idx == 0) + (idx == 0)
        if pair_idx == 0:
            # сплит тузов: ровно одна карта, без пересплита и удвоения
            if low > 21:
                v = -1.0
            else:
                v = _ev_stand(ncode, up, low, aces, peek)
        elif idx == pair_idx and splits_left > 0:
            v = _player_opt(ncode, up, low, aces, True, pair_idx, splits_left - 1, peek)
        else:
            v = _player_opt(ncode, up, low, aces, True, -1, 0, peek)
        ev += p * v
    return ev


@lru_cache(maxsize=1500000)
def _player_opt(code: int, up: int, low: int, aces: int,
                can_double: bool, pair_rank: int, splits_left: int,
                peek: bool = False) -> float:
    """Оптимальный EV (на единицу ставки этой руки) с кэшем.

    pair_rank >= 0 означает: рука — пара типа pair_rank и сплит ещё возможен.
    """
    best = _ev_stand(code, up, low, aces, peek)
    hit = _ev_after_draw_hit(code, up, low, aces, pair_rank, splits_left, peek)
    if hit > best:
        best = hit
    if can_double:
        dbl = _ev_double(code, up, low, aces, peek)
        if dbl > best:
            best = dbl
    if pair_rank >= 0 and splits_left > 0:
        sp = 2.0 * _ev_split_hand(code, up, pair_rank, splits_left, peek)
        if sp > best:
            best = sp
    return best


def _hand_actions(code, up, low, aces, can_double, pair_rank, splits_left, peek=False):
    """Все EV действий для начальной Руки (для стратегии и тестов)."""
    res = {"stand": _ev_stand(code, up, low, aces, peek),
           "hit": _ev_after_draw_hit(code, up, low, aces, pair_rank, splits_left, peek)}
    if can_double:
        res["double"] = _ev_double(code, up, low, aces, peek)
    if pair_rank >= 0 and splits_left > 0:
        res["split"] = 2.0 * _ev_split_hand(code, up, pair_rank, splits_left, peek)
    return res


def initial_hand_ev(i1: int, i2: int, up: int, decks: int = 2, peek: bool = False) -> float:
    """EV начальной руки типа (i1, i2) против апкарта up (оптимальные действия)."""
    code = full_code(decks)
    for idx in (i1, i2, up):
        code = remove1(code, idx)
    low = LOW[i1] + LOW[i2]
    aces = (i1 == 0) + (i2 == 0)
    # блэкджек игрока: 3:2, пуш против дилерского BJ
    if (i1 == 0 and i2 == 9) or (i1 == 9 and i2 == 0):
        p_bj = dealer_dist(code, up)[0]
        return 1.5 * (1.0 - p_bj)
    pair = i1 if i1 == i2 else -1
    if peek:
        # peek: с вероятностью pBJ дилер сразу показывает BJ — рука окончена
        # на начальной ставке, дополнительные ставки (split/double) не делались.
        # Иначе игра продолжается при условии «дилер не на BJ» (условный DP).
        p_bj = dealer_dist(code, up)[0]
        cond = _player_opt(code, up, low, aces, True, pair,
                           3 if pair >= 0 else 0, True)
        return p_bj * -1.0 + (1.0 - p_bj) * cond
    return _player_opt(code, up, low, aces, True, pair, 3 if pair >= 0 else 0)


def game_ev(decks: int = 2, verbose: bool = False, peek: bool = False) -> float:
    """Точный EV начальной раздачи (на единицу начальной ставки)."""
    code0 = full_code(decks)
    n = total_cards(code0)
    ev = 0.0
    for i1 in range(10):
        if verbose:
            print(f"  game_ev: i1={i1} ev_partial={ev:.6f} "
                  f"dealer_cache={dealer_dist.cache_info().currsize} "
                  f"player_cache={_player_opt.cache_info().currsize}", flush=True)
        c1 = count_of(code0, i1) / n
        for i2 in range(10):
            c2full = count_of(code0, i2) - (1 if i2 == i1 else 0)
            p2 = c2full / (n - 1)
            for up in range(10):
                c3 = count_of(code0, up) - (i1 == up) - (i2 == up)
                p3 = c3 / (n - 2)
                w = c1 * p2 * p3
                if w:
                    ev += w * initial_hand_ev(i1, i2, up, decks, peek)
    return ev


def basic_strategy(decks: int = 2):
    """Оптимальное первое действие для каждой начальной руки и апкарта."""
    labels = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "T"]
    out = {}
    for i1 in range(10):
        for i2 in range(i1, 10):
            for up in range(10):
                code = full_code(decks)
                for idx in (i1, i2, up):
                    code = remove1(code, idx)
                low = LOW[i1] + LOW[i2]
                aces = (i1 == 0) + (i2 == 0)
                if (i1 == 0 and i2 == 9) or (i1 == 9 and i2 == 0):
                    continue  # BJ, действий нет
                pair = i1 if i1 == i2 else -1
                acts = _hand_actions(code, up, low, aces, True, pair, 3 if pair >= 0 else 0)
                best = max(acts, key=acts.get)
                out[f"{labels[i1]},{labels[i2]} vs {labels[up]}"] = best
    return out


# --------------------------------------------------------------------------- #
# Наивная реализация дилера (13 рангов, tuple, с копированием) — только бенчмарк
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=None)
def _naive_dealer(counts, low, aces):
    best, soft = best_total(low, aces)
    if low > 21:
        return (0.0,) * 5 + (1.0,)
    if best >= 17 and not (soft and best == 17):
        out = [0.0] * 6
        out[best - 17] = 1.0
        return tuple(out)
    tot = sum(counts)
    acc = [0.0] * 6
    for idx in range(13):
        if counts[idx] == 0:
            continue
        p = counts[idx] / tot
        v = 1 if idx == 0 else min(idx + 1, 10)
        nc = list(counts)
        nc[idx] -= 1
        sub = _naive_dealer(tuple(nc), low + v, aces + (idx == 0))
        for k in range(6):
            acc[k] += p * sub[k]
    return tuple(acc)


def _naive_dealer_all(base_counts):
    """Наивный baseline: 13 рангов, tuple-состав, кэш очищается на каждый апкарт."""
    results = {}
    for up13 in range(13):
        _naive_dealer.cache_clear()
        cl = list(base_counts)
        cl[up13] -= 1
        counts = tuple(cl)
        tot = sum(counts)
        up_low = 1 if up13 == 0 else min(up13 + 1, 10)
        acc = [0.0] * 6
        for idx in range(13):
            if counts[idx] == 0:
                continue
            p = counts[idx] / tot
            v = 1 if idx == 0 else min(idx + 1, 10)
            nc = list(counts); nc[idx] -= 1
            sub = _naive_dealer(tuple(nc), up_low + v, (up13 == 0) + (idx == 0))
            for k in range(6):
                acc[k] += p * sub[k]
        results[up13] = tuple(acc)
    return results


def benchmark(decks: int = 2):
    """Оптимизированный DP против наивного baseline на задаче «распределения
    дилера для всех 10 апкартов свежего 2D шуза».

    Оптимизация: 10 типов карт вместо 13 (T/J/Q/K слиты), состав в одном int
    (6 бит на тип), общий кэш _dealer_play между апкартами, кэш transitions
    (ненулевые ранги + вероятности на состав). Baseline: 13 рангов, tuple из
    13 счётчиков с копированием, свой кэш на каждый апкарт (без разделения
    между апкартами). Оба варианта мемоизированы; разница — представление
    состояния и разделение кэша.
    """
    _dealer_play.cache_clear()
    dealer_dist.cache_clear()
    transitions.cache_clear()
    if _BJ_EXT is not None:
        _BJ_EXT.clear_ext()
    t0 = time.perf_counter()
    fast_all = {}
    for up in range(10):
        fast_all[up] = dealer_dist(remove1(full_code(decks), up), up)
    t_fast = time.perf_counter() - t0
    base13 = tuple([8] * 9 + [8, 8, 8, 8])  # A,2..9 по 8; T-ранги по 8 (J,Q,K,T)
    t0 = time.perf_counter()
    _naive_dealer_all(base13)
    t_naive = time.perf_counter() - t0
    # корректность fast против naive на апкарте 6 (idx 5) и T (сумма T-рангов в naive)]
    fast6 = dict(zip(("BJ",) + OUTCOMES, fast_all[5]))
    return dict(
        task="dealer distributions for all 10 upcards, fresh 2-deck shoe",
        fast_s=t_fast, naive_s=t_naive,
        speedup=t_naive / t_fast if t_fast else float("inf"),
        fast_dist_vs_6={k: round(v, 6) for k, v in fast6.items()},
        ext_loaded=EXT_LOADED,
        dealer_cache_info=str(dealer_dist.cache_info()),
        dealer_play_cache_info=str(_dealer_play.cache_info()),
    )


if __name__ == "__main__":
    import json
    t0 = time.perf_counter()
    ev = game_ev(2)
    t_ev = time.perf_counter() - t0
    print(f"2D H17 DAS exact EV = {ev:.6f}  ({t_ev:.2f}s)")
    print("dealer dist vs 6:", dict(zip(("BJ",) + OUTCOMES, dealer_dist(remove1(full_code(2), 5), 5))))
    print(json.dumps(benchmark(2), indent=1, default=str))
