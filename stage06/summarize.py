"""Derive uncertainty intervals from saved lifecycle runs."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import numpy as np


def summarize(path):
    raw = path.read_bytes()
    data = json.loads(raw)
    out = []
    pairs = sorted({(r["task"], r["method"]) for r in data["runs"]})
    for task, method in pairs:
        runs = [r for r in data["runs"] if (r["task"], r["method"]) == (task, method)]
        for threshold in (1., .1, .02):
            hits = []
            for run in runs:
                for row in run["rows"]:
                    q = row["average"]
                    if q.get("exploitability", q["nash_conv"]) <= threshold:
                        hits.append(row["elapsed_s"])
                        break
            interval = None
            if hits:
                resampled = np.random.default_rng(20261227).choice(hits, (10000, len(hits)))
                interval = np.quantile(np.median(resampled, axis=1), [.025, .975]).tolist()
            out.append({"task": task, "method": method, "threshold": threshold,
                        "reached": len(hits), "runs": len(runs),
                        "median_s_conditional_on_hit": statistics.median(hits) if hits else None,
                        "bootstrap_ci95_conditional_on_hit": interval})
    return {"schema": "rainman.summary/1", "source_sha256": hashlib.sha256(raw).hexdigest(),
            "note": "First observed checkpoint; intervals from two repeats are exploratory.",
            "threshold_metric": data["threshold_metric"], "results": out}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    args.output.write_text(json.dumps(summarize(args.source), indent=2) + "\n")


if __name__ == "__main__":
    main()
