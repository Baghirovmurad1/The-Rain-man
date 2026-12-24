#!/usr/bin/env python3
"""Stage 04.2, Block 1: baseline measurements (accuracy, time, peak RSS).

Reruns the deterministic key computations and records wall time and peak
resident memory of this process.  The full 69-test suite and the external
OpenSpiel/PokerKit suites are run separately (see STAGE04_2_REPLICATION.md):
    python -m pytest tests -q
    python -m open_spiel.python.algorithms.cfr_test
    python -m unittest pokerkit.tests.test_lookups
"""
import json, resource, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def measure(name, fn):
    t0 = time.perf_counter()
    val = fn()
    dt = time.perf_counter() - t0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    print(f"{name}: {dt:.2f}s peak_rss={rss:.0f}MiB -> {str(val)[:90]}", flush=True)
    return dict(time_s=dt, peak_rss_mib=rss, value=val)


def main():
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    res = {}

    import icm_exact as icm
    res["exact_icm_50_30_20"] = measure(
        "exact_icm", lambda: icm.exact_icm([50, 30, 20], [70, 30]))

    def gr_small():
        return icm.gr_icm([5, 3, 2], [70, 30, 0])
    res["gr_icm_5_3_2"] = measure("gr_icm(5,3,2)", gr_small)

    def gr_report():
        return icm.gr_icm_error_report([5, 3, 2], [70, 30, 0])
    res["gr_icm_error_report"] = measure("gr_error_report", gr_report)

    def dealer_vs6():
        import blackjack2deck_dp as bj
        d = bj.dealer_dist(bj.remove1(bj.full_code(2), 5), 5)
        return dict(zip(("BJ",) + bj.OUTCOMES, d))
    res["dealer_dist_vs6_2d"] = measure("dealer_dist_vs6", dealer_vs6)

    def cfr100():
        import leduc3p_cfr as L
        T = L.build_leduc_3p()
        _, h = L.run_full_cfr(T, "cfr", 100, checkpoints={100})
        return h[100]
    res["leduc3p_cfr_nashconv_at_100"] = measure("leduc3p CFR100", cfr100)

    # recorded artifacts cross-check (accuracy baseline)
    import icm_exact as _icm
    rdir = Path(__file__).resolve().parents[1] / "04_results"
    poker = json.loads((rdir / "poker_experiments_supplement.json").read_text(encoding="utf-8"))
    block = poker["icm"]
    replay = _icm.exact_icm(block["stacks"], block["payouts"])
    max_delta = max(abs(a - b) for a, b in zip(replay, block["icm"]))
    res["recorded_icm_block_max_delta"] = dict(value=max_delta)
    print("recorded ICM block max_delta:", max_delta)

    if out_path:
        out_path.write_text(json.dumps(res, indent=1), encoding="utf-8")
        print("WROTE", out_path)


if __name__ == "__main__":
    main()
