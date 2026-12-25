"""Stage 04 compatibility entry point. Preserve the supplementary result directory."""
from pathlib import Path
import runpy
import sys

if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    if not any(arg == "--out" or arg.startswith("--out=") for arg in sys.argv[1:]):
        sys.argv.extend(["--out", str(here.parent / "04_results")])
    runpy.run_path(str(here.parents[1] / "code/b22/b22_reproduction.py"), run_name="__main__")
