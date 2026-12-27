"""Validate saved study records and compute paired crossed-bootstrap summaries."""
import argparse
import json
from pathlib import Path

import numpy as np

from .error_separation import summarize
from .strategic_study import atomic_json, seed_for


def analyze(config, models, targets, draws=5000):
    if draws < 1:
        raise ValueError("positive bootstrap count required")
    # Also checks complete model and target grids.
    summarize(config, models, targets)
    nr, nt = config["replicates"], config["tasks"]
    rng = np.random.default_rng(seed_for(config["seed"], "separation_bootstrap", 0))
    ri = rng.integers(0, nr, (draws, nr))
    ti = rng.integers(0, nt, (draws, nt))

    def stats(a):
        a = np.asarray(a, dtype=float)
        if a.shape != (nr, nt) or not np.isfinite(a).all():
            raise ValueError("invalid crossed observations")
        boot = a[ri[:, :, None], ti[:, None, :]].mean(axis=(1, 2))
        return {"mean": float(a.mean()), "ci95": np.quantile(boot, [.025, .975]).tolist(),
                "replicate_means": a.mean(axis=1).tolist()}

    def check_quality(q):
        gains = np.asarray(q["gains"], dtype=float)
        x = q["exploitability"]
        if (gains.shape != (2,) or not np.isfinite(gains).all() or
            not np.isfinite(x) or gains.min() < -1e-8 or
            not np.isclose(x, gains.sum()/2, atol=1e-8)):
            raise ValueError("inconsistent zero-sum quality")

    for m in models:
        check_quality(m["reference"])
        if [c["iterations"] for c in m["checkpoints"]] != config["checkpoints"]:
            raise ValueError("incomplete checkpoints")
        for c in m["checkpoints"]:
            check_quality(c["source"])
    for t in targets:
        check_quality(t["reference"])

    out = {}
    for w in config["widths"]:
        tg = {t["task"]: t for t in targets if t["width"] == w}
        for n in config["sizes"]:
            ms = {m["replicate"]: m for m in models if m["width"] == w and m["boards"] == n}
            for step in config["checkpoints"]:
                matrices = {k: np.empty((nr, nt)) for k in
                            ("source_mccfr", "source_reference", "target_reference",
                             "source_reference_transfer", "sampled_transfer")}
                for r in range(nr):
                    m = ms[r]
                    cp = next(c for c in m["checkpoints"] if c["iterations"] == step)
                    for t in range(nt):
                        matches = [s for s in tg[t]["scores"] if s["replicate"] == r
                                   and s["boards"] == n and s["iterations"] == step]
                        if len(matches) != 1:
                            raise ValueError("missing or duplicate score")
                        s = matches[0]
                        if s["missing_preflop_infosets"] < 0 or s["missing_preflop_infosets"] > s["preflop_infosets"]:
                            raise ValueError("invalid missing information count")
                        vals = (cp["source"]["exploitability"], m["reference"]["exploitability"],
                                tg[t]["reference"]["exploitability"], s["source_reference_transfer"],
                                s["sampled_transfer"])
                        for k, v in zip(matrices, vals):
                            matrices[k][r, t] = v
                matrices["source_training_gap"] = matrices["source_mccfr"] - matrices["source_reference"]
                matrices["board_transfer_gap"] = matrices["source_reference_transfer"] - matrices["target_reference"]
                matrices["paired_training_delta"] = matrices["sampled_transfer"] - matrices["source_reference_transfer"]
                out[f"{w}/{n}/{step}"] = {k: stats(v) for k, v in matrices.items()}
    return {"schema": "rainman.hu_error_separation_analysis/1", "bootstrap_draws": draws,
            "intervals": "crossed resampling of training replicates and target tasks; exploratory",
            "by_width_boards_iterations": out}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    d = args.directory
    c = json.loads((d / "config.json").read_text())
    models = [json.loads(p.read_text()) for p in sorted((d / "models").glob("*.json"))]
    targets = [json.loads(p.read_text()) for p in sorted((d / "targets").glob("*.json"))]
    atomic_json(d / "analysis.json", analyze(c, models, targets))


if __name__ == "__main__":
    main()
