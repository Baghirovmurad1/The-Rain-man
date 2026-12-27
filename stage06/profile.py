"""Profile the CPU core on a pinned Leduc task."""
import cProfile
import io
import json
from pathlib import Path
import pstats
from .tasks import task
from .game import compile_game
from .cpu import Solver


def main():
    g = compile_game(task("leduc"))
    solver = Solver(g)
    prof = cProfile.Profile()
    prof.enable()
    for _ in range(200):
        solver.step()
    prof.disable()
    buffer = io.StringIO()
    pstats.Stats(prof, stream=buffer).strip_dirs().sort_stats("cumulative").print_stats(25)
    out = Path("stage06/data/cpu_profile.txt")
    out.write_text(buffer.getvalue())
    print(out)


if __name__ == "__main__":
    main()
