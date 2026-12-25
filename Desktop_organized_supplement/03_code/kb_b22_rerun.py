#!/usr/bin/env python3
"""B22 (KB fix): confirmatory rerun of the two 6D S17 NDAS configurations.

WoO publishes EV=-0.00573, Var=1.295, Cov=0.478 for 6D S17 NDAS. The earlier
investigation (04_results/b22_protocol.json) found that published pair strategy
gives Var=1.2874/Cov=0.4736, while DAS pair decisions under NDAS rules give
Var=1.2956/Cov=0.4779. This script reruns both configurations with a fresh seed
at 400k shoes (SE_var ~2e-4, enough to separate the two hypotheses by ~30 SE).

  python kb_b22_rerun.py [out.json]
"""
import json, subprocess, sys, tempfile, os

H = os.path.dirname(os.path.abspath(__file__))
DASPAIRS = "P2v2:P,P2v3:P,P3v2:P,P3v3:P,P4v5:P,P4v6:P,P6v2:P"
WOO = dict(ev=-0.00573, var=1.295, cov=0.478)
COMMON = dict(boxes=2, threads=2, batches=100, decks=6, h17=0, das=0, ls=0, rsa=0,
              cut=78, shoes=400000, seed=777)


def run(engine, ov):
    args = [engine, "mode=stats"] + [f"{k}={v}" for k, v in COMMON.items()] + [f"ov={ov}"]
    out = subprocess.run(args, capture_output=True, text=True, check=True).stdout
    return json.loads(out.strip().splitlines()[-1])


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "../04_results/kb_b22_rerun.json")
    tmp = tempfile.mkdtemp()
    engine = os.path.join(tmp, "b22_engine")
    subprocess.run(["g++", "-O3", "-march=native", "-std=c++17", "-pthread",
                    os.path.join(H, "b22_engine.cpp"), "-o", engine], check=True)
    res = {}
    for name, ov in (("published_pairs", ""), ("das_pairs_under_ndas", DASPAIRS)):
        r = run(engine, ov)
        res[name] = dict(
            overrides=ov or "(none)",
            ev=r["ev_per_box"], se_ev=r["se_ev"], var=r["var_box"], se_var=r["se_var"],
            cov=r["cov_boxes"], se_cov=r["se_cov"], shoes=r["shoes"], rounds=r["rounds"],
            d_ev_se=(r["ev_per_box"] - WOO["ev"]) / r["se_ev"],
            d_var_se=(r["var_box"] - WOO["var"]) / r["se_var"],
            d_cov_se=(r["cov_boxes"] - WOO["cov"]) / r["se_cov"],
            moments_match_to_0_001=abs(r["var_box"] - WOO["var"]) <= 0.001 and abs(r["cov_boxes"] - WOO["cov"]) <= 0.001)
        m = res[name]
        print(f"{name}: EV {m['ev']:.5f}±{m['se_ev']:.5f} (d={m['d_ev_se']:+.1f} SE) "
              f"Var {m['var']:.4f}±{m['se_var']:.4f} (d={m['d_var_se']:+.1f} SE) "
              f"Cov {m['cov']:.4f}±{m['se_cov']:.4f} (d={m['d_cov_se']:+.1f} SE) match001={m['moments_match_to_0_001']}")
    doc = dict(question="B22", purpose="confirmatory rerun at fresh seed 777, 400k shoes per configuration",
               woo_row="6D S17 NDAS (no DAS, no surrender, no re-split aces)", woo=WOO,
               protocol=dict(engine="03_code/b22_engine.cpp mode=stats", **COMMON,
                             note="cut=78 cards (75% of 6D shoe dealt), 2 boxes, WoO 4-8D strategy tables in engine"),
               results=res,
               prior_4m_shoe_runs=dict(
                   published_pairs=dict(var=1.28735518, se_var=6.567e-05, cov=0.47355742, se_cov=0.00011338, ev=-0.0056373),
                   das_pairs_under_ndas=dict(var=1.29557601, se_var=7.717e-05, cov=0.47793139, se_cov=0.00012067, ev=-0.00586514)))
    json.dump(doc, open(out_path, "w"), ensure_ascii=False, indent=1)
    print("WROTE", out_path)


if __name__ == "__main__":
    main()
