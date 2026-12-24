#!/usr/bin/env python3
"""Generate SHA-256 manifests for data/, results/ and references/.

    python3 code/experiments/checksums.py
    sha256sum -c data/SHA256SUMS.txt
"""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def digest(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest(paths, target: Path):
    lines = []
    for p in sorted(paths):
        rel = p.relative_to(ROOT).as_posix()
        lines.append(f"{digest(p)}  {rel}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{target.relative_to(ROOT)}: {len(lines)} entries")


def main():
    data_files = [p for p in (ROOT / "data").rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"]
    result_files = [p for p in (ROOT / "results").rglob("*") if p.is_file()]
    ref_files = [p for p in (ROOT / "references").rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"]
    manifest(data_files + result_files, ROOT / "data" / "SHA256SUMS.txt")
    manifest(ref_files, ROOT / "references" / "SHA256SUMS.txt")


if __name__ == "__main__":
    main()
