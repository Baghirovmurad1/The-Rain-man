#!/usr/bin/env python3
"""Stage 04.2 Block 3: single-process memory/time measurement for game_ev(2).

Runs the full two-deck EV in ONE process (no per-upcard subprocesses) and
reports peak RSS and cache sizes, to quantify the memory cost that the
per-upcard subprocess design in run_blackjack2deck.py avoids.
"""
import resource, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blackjack2deck_dp as bj


def main():
    peek = "--peek" in sys.argv
    t0 = time.perf_counter()
    ev = bj.game_ev(2, verbose=True, peek=peek)
    dt = time.perf_counter() - t0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    print(f"RESULT peek={peek} EV={ev:.10f} time={dt:.1f}s peak_rss={rss:.0f}MiB")
    print("dealer_dist", bj.dealer_dist.cache_info())
    print("dealer_play", bj._dealer_play.cache_info())
    print("player_opt", bj._player_opt.cache_info())
    print("split_cached", bj._ev_split_hand_cached.cache_info())


if __name__ == "__main__":
    main()
