"""Small pinned benchmark tasks. NLHE continuations are forced showdowns."""
from .cards import parse
from .preflop import build, Checkdown
from .game import from_open_spiel


def task(name):
    if name in ("kuhn", "leduc"):
        import pyspiel
        return from_open_spiel(pyspiel.load_game(name + "_poker"))
    if name in ("river", "turn"):
        import sys
        from pathlib import Path
        folder = str(Path(__file__).resolve().parents[1] / "code" / "experiments")
        if folder not in sys.path:
            sys.path.insert(0, folder)
        import run_solver_benchmark
        return from_open_spiel(run_solver_benchmark.load(name))
    if name == "hu":
        ranges = [{parse("AsKs"): 1, parse("AhAd"): 1},
                  {parse("QcQd"): 1, parse("JcJd"): 1}]
        return build((10000, 10000), ranges, Checkdown(board=parse("2c7d9hJsTc"), samples=None),
                     max_raises=2)
    if name in ("six_chip", "six_icm"):
        hands = ["AsKs", "QhQd", "JcJd", "ThTd", "9c9d", "8c8d"]
        ranges = [{parse(h): 1} for h in hands]
        ranges[0][parse("AcKc")] = 1
        prizes = [50, 30, 20] if name == "six_icm" else None
        return build((10000,)*6, ranges, Checkdown(board=parse("2c3d4h5s6c"), samples=None, prizes=prizes),
                     max_raises=1)
    raise ValueError("unknown task")
