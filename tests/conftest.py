import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "Desktop_organized_supplement" / "03_code"
if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))
RESULTS = ROOT / "Desktop_organized_supplement" / "04_results"
KB = ROOT / "poker-knowledge"
