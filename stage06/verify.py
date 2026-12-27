"""Verify Stage 06 files. Use --write only when intentionally sealing a release."""
import argparse
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "stage06/data/SHA256SUMS"


def files():
    paths = [p for p in (ROOT / "stage06").rglob("*")
             if p.is_file() and "__pycache__" not in p.parts and p != MANIFEST
             and not p.name.endswith(".partial.json")]
    paths += [ROOT / "tests/test_stage06.py", ROOT / "tests/test_stage06_strategic.py",
              ROOT / "tests/test_stage06_transfer.py",
              ROOT / "tests/test_stage06_exact_preflop_average.py",
              ROOT / "tests/test_stage06_sampled_hu.py", ROOT / "tests/test_stage06_scaling.py",
              ROOT / "tests/test_stage06_layered_metrics.py", ROOT / "tests/test_stage06_study.py",
              ROOT / "tests/test_stage06_error_separation.py", ROOT / "tests/test_stage06_depth_study.py", ROOT / "tests/test_stage06_action_grid.py", ROOT / "tests/test_stage06_multi_size.py",
              ROOT / ".github/workflows/stage06.yml"]
    return sorted(paths)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    lines = [hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.relative_to(ROOT).as_posix()
             for f in files()]
    content = "\n".join(lines) + "\n"
    if args.write:
        MANIFEST.write_text(content, encoding="utf-8")
    elif not MANIFEST.exists() or MANIFEST.read_text(encoding="utf-8") != content:
        raise SystemExit("Stage 06 checksum mismatch")
    print(f"Verified {len(lines)} files" if not args.write else f"Wrote {len(lines)} checksums")


if __name__ == "__main__":
    main()
