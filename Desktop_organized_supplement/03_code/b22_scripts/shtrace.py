#!/usr/bin/env python3
"""Сверка shoe.py базы с b22_engine на потоке карт freebj.

AUDIT P0-6: пути больше не хардкодятся (/home/user/...).
Использование: python shtrace.py --engine /tmp/b22_engine \
    --shoe-py uploads/02_blackjack_B22_shoe.py --cards shoe_1M [--rounds 200000]
"""
import argparse, json, subprocess
import importlib.util


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", default="/tmp/b22_engine")
    p.add_argument("--shoe-py", required=True, help="путь к 02_blackjack_B22_shoe.py из uploads/")
    p.add_argument("--cards", required=True, help="поток карт freebj rc/shoe_1M")
    p.add_argument("--rounds", type=int, default=200000)
    a = p.parse_args()
    s = importlib.util.spec_from_file_location("shoe", a.shoe_py)
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    raw = open(a.cards).read()
    v = [10 if c == "T" else 1 if c == "A" else int(c) for c in raw if c in "123456789TA"]
    pos = 0

    def draw():
        nonlocal pos
        c = v[pos % len(v)]; pos += 1; return c

    j = json.loads(subprocess.run(
        [a.engine, "mode=replay", f"stream={a.cards}", f"rounds={a.rounds}",
         "boxes=2", "split=seq", "dealerall=0", "rsa=0"],
        capture_output=True, text=True, check=True).stdout)
    found = None
    for i, x in enumerate(j):
        p0 = pos; r = m.round2(draw)
        cs = [v[k % len(v)] for k in range(p0, pos)]
        if r != x["net"] or cs != x["cards"]:
            found = (i, cs, r, x); break
    print("rounds equal" if found is None else "FIRST DIFF", found)


if __name__ == "__main__":
    main()
