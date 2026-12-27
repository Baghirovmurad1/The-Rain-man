"""Small held-out public-board experiment for restricted river values."""
import json
from pathlib import Path
import random
import time
import numpy as np
from .cards import DECK, parse, rank_board, normalize_range
from .continuation import river_game, hand_values
from .game import compile_game
from .cpu import Solver


def features(hand, board, opponent, player, pot, bet):
    opponent = normalize_range(opponent, board)
    rank = rank_board(hand, board)
    mass = sum(w for h, w in opponent.items() if not set(h) & set(hand))
    if not mass:
        raise ValueError("no compatible opponent")
    score = 0.0
    for h, w in opponent.items():
        if set(h) & set(hand):
            continue
        other = rank_board(h, board)
        score += w * ((rank > other) - (rank < other)) / mass
    checkdown = score * pot / 2
    hi, lo = sorted((c//4+2 for c in hand), reverse=True)
    x = [1., checkdown, pot, bet, score, float(player), mass, float(rank[0]),
         hi/14, lo/14, float(hand[0] % 4 == hand[1] % 4),
         score*bet, player*score, float(rank[0])*bet]
    return x, checkdown


def dataset(seed=20261227, boards=30, iterations=60):
    rng = random.Random(seed)
    ranges = [{parse(h): w for h, w in (("AsKs", 1), ("AhAd", 1), ("JcJd", 1), ("8c7c", .5))},
              {parse(h): w for h, w in (("QcQd", 1), ("KhQh", 1), ("TcTd", 1), ("9s8s", .5))}]
    dead = {c for r in ranges for h in r for c in h}
    deck = [c for c in DECK if c not in dead]
    seen, rows = set(), []
    for i in range(boards):
        while True:
            board = tuple(sorted(rng.sample(deck, 5)))
            if board not in seen:
                seen.add(board)
                break
        pot, bet = rng.choice(((2, 1), (4, 2), (6, 2)))
        game = compile_game(river_game(board, ranges, pot, bet), constant_sum=0)
        solver = Solver(game)
        for _ in range(iterations):
            solver.step()
        values = hand_values(game, solver.average(), board, ranges)
        split = "train" if i < boards*0.6 else "validation" if i < boards*0.8 else "test"
        for player in range(2):
            for hand, v in values[player].items():
                x, baseline = features(hand, board, ranges[1-player], player, pot, bet)
                rows.append({"board": list(board), "hand": list(hand), "player": player, "pot": pot,
                             "bet": bet, "split": split, "features": x, "baseline": baseline,
                             "target": v["conditional"]})
    return rows


def run():
    started = time.perf_counter()
    rows = dataset()
    data_s = time.perf_counter()-started
    def split(name):
        r = [x for x in rows if x["split"] == name]
        return np.array([x["features"] for x in r]), np.array([x["target"] for x in r]), np.array([x["baseline"] for x in r])
    x, y, _ = split("train")
    xv, yv, _ = split("validation")
    xt, yt, baseline = split("test")
    scale = x.std(axis=0)
    scale[scale < 1e-12] = 1
    center = x.mean(axis=0)
    center[0] = 0
    def transform(a):
        return (a-center)/scale
    x, xv, xt = map(transform, (x, xv, xt))
    candidates = []
    for alpha in (.01, .1, 1., 10.):
        coef = np.linalg.solve(x.T @ x + alpha*np.eye(x.shape[1]), x.T @ y)
        candidates.append((float(np.mean((xv @ coef-yv)**2)), alpha, coef))
    _, alpha, coef = min(candidates, key=lambda c: c[0])
    t0 = time.perf_counter()
    pred = xt @ coef
    infer_s = time.perf_counter()-t0
    def errors(p):
        return {"rmse": float(np.sqrt(np.mean((p-yt)**2))), "bias": float(np.mean(p-yt))}
    test_rows = [r for r in rows if r["split"] == "test"]
    by_hand = []
    for player, hand in sorted({(r["player"], tuple(r["hand"])) for r in test_rows}):
        idx = [i for i, r in enumerate(test_rows) if r["player"] == player and tuple(r["hand"]) == hand]
        by_hand.append({"player": player, "hand": list(hand), "n": len(idx),
                        "rmse": float(np.sqrt(np.mean((pred[idx]-yt[idx])**2))),
                        "bias": float(np.mean(pred[idx]-yt[idx]))})
    calibration = []
    for idx in np.array_split(np.argsort(pred), 4):
        calibration.append({"n": len(idx), "prediction": float(pred[idx].mean()),
                            "target": float(yt[idx].mean())})
    return {"schema": "rainman.river_values/1", "seed": 20261227, "boards": 30,
            "iterations": 60, "split_unit": "public board", "data_s": data_s,
            "inference_s": infer_s, "ridge_alpha": alpha, "center": center.tolist(),
            "scale": scale.tolist(), "coefficients": coef.tolist(),
            "test_model": errors(pred), "test_checkdown": errors(baseline),
            "test_by_hand": by_hand, "test_calibration": calibration,
            "inference_scope": "matrix multiply after feature construction", "rows": rows}


if __name__ == "__main__":
    out = Path("stage06/data/river_values.json")
    out.write_text(json.dumps(run(), indent=2, allow_nan=False) + "\n")
    print(out)
