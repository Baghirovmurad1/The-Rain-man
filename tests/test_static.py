"""Static checks: Stage 02 validator and the Desktop SHA-256 manifest."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_stage2_validate():
    r = subprocess.run([sys.executable, str(ROOT / "stage2/validate_stage2.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "38 PS records" in r.stdout and "82 scope cards" in r.stdout


def test_sha256sums():
    if shutil.which("sha256sum") is None:
        pytest.skip("sha256sum not available")
    desktop = ROOT / "Desktop_organized_supplement"
    r = subprocess.run(["sha256sum", "-c", "00_admin/SHA256SUMS.txt"],
                       cwd=desktop, capture_output=True, text=True)
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
