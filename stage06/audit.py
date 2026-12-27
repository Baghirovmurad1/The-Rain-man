"""Reproduce numerical baseline checks without modifying Stage 05 artifacts."""
import argparse
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--numerical", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = {"python": platform.python_version(), "platform": platform.platform(),
            "logical_cpus": os.cpu_count(),
            "compiler": subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
            "versions": {n: metadata.version(n) for n in ("numpy", "scipy", "pytest", "open_spiel", "pokerkit")}}
    if args.numerical:
        from stage05.verify_baseline import exact_values, threshold_iterations
        data["exact"] = exact_values()
        data["leduc_threshold"] = {m: threshold_iterations("leduc_poker", m) for m in ("cfr+", "cfr")}
    content = json.dumps(data, indent=2) + "\n"
    if args.output:
        args.output.write_text(content)
    else:
        print(content, end="")


if __name__ == "__main__":
    main()
