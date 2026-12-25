"""Smoke tests for b22_engine.cpp: compile, JSON schema, strategy marking,
6:5 distributions, and a deterministic card-by-card check vs uploads shoe.py."""
import importlib.util
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENGINE_SRC = ROOT / "Desktop_organized_supplement/03_code/b22_engine.cpp"
SHOE_PY = ROOT / "uploads/02_blackjack_B22_shoe.py"


@pytest.fixture(scope="session")
def engine(tmp_path_factory):
    if shutil.which("g++") is None:
        pytest.skip("g++ not available")
    exe = tmp_path_factory.mktemp("b22") / "b22_engine"
    subprocess.run(["g++", "-O2", "-std=c++17", "-pthread", str(ENGINE_SRC), "-o", str(exe)],
                   check=True, capture_output=True, text=True)
    return str(exe)


def run_stats(engine, *args):
    out = subprocess.run([engine, "mode=stats", *args], capture_output=True, text=True, check=True).stdout
    return json.loads(out.strip().splitlines()[-1])


def test_base_strategy_marked_optimal(engine):
    d = run_stats(engine, "decks=6", "das=1", "shoes=5000", "seed=1", "batches=10")
    assert d["strategy_optimal"] == 1
    assert d["strategy_table"]
    assert -0.02 < d["ev_per_box"] < 0.01
    assert sum(d["dist_box1"].values()) == pytest.approx(d["rounds"], rel=1e-9)
    assert sum(d["dist_round"].values()) == pytest.approx(d["rounds"], rel=1e-9)


def test_six_to_five_distribution_not_empty(engine):
    # AUDIT: раньше dist печатался только при bj==1.5, для 6:5 был пуст.
    d = run_stats(engine, "decks=6", "das=1", "bj=1.2", "shoes=5000", "seed=1", "batches=10")
    assert d["strategy_optimal"] == 0
    assert d["dist_box1"], "dist_box1 пуст для 6:5"
    assert sum(d["dist_box1"].values()) == pytest.approx(d["rounds"], rel=1e-9)
    assert sum(d["dist_round"].values()) == pytest.approx(d["rounds"], rel=1e-9)


def test_enhc_and_two_deck_tables_marked(engine):
    d = run_stats(engine, "decks=6", "das=1", "enhc=1", "shoes=3000", "seed=1", "batches=10")
    assert d["strategy_optimal"] == 1 and "ENHC" in d["strategy_table"]
    d2 = run_stats(engine, "decks=2", "h17=1", "das=1", "cut=26", "shoes=3000", "seed=1", "batches=10")
    assert d2["strategy_optimal"] == 1 and "2D" in d2["strategy_table"]
    d1 = run_stats(engine, "decks=1", "das=1", "cut=26", "shoes=3000", "seed=1", "batches=10")
    assert d1["strategy_optimal"] == 0 and "partial" in d1["strategy_table"]


def test_engine_replay_matches_shoe_py(engine, tmp_path):
    # shtrace-style deterministic check: same card stream, same nets/cards per round.
    rng = random.Random(7)
    stream = "".join(rng.choice("23456789TTTTA") for _ in range(60000))
    cards_file = tmp_path / "stream.txt"
    cards_file.write_text(stream)
    spec = importlib.util.spec_from_file_location("shoe", SHOE_PY)
    shoe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shoe)
    v = [10 if c == "T" else 1 if c == "A" else int(c) for c in stream if c in "123456789TA"]
    pos = 0

    def draw():
        nonlocal pos
        c = v[pos % len(v)]
        pos += 1
        return c

    out = subprocess.run([engine, "mode=replay", f"stream={cards_file}", "rounds=300",
                          "boxes=2", "split=seq", "dealerall=0", "rsa=0"],
                         capture_output=True, text=True, check=True).stdout
    replay = json.loads(out)
    assert len(replay) == 300
    for x in replay:
        p0 = pos
        r = shoe.round2(draw)
        cs = [v[k % len(v)] for k in range(p0, pos)]
        assert r == x["net"] and cs == x["cards"]
