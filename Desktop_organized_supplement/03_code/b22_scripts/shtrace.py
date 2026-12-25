"""Legacy entry point for the shared replay check."""
from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).resolve().parents[3] / "code/b22/scripts/shtrace.py"), run_name="__main__")
