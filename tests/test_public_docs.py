"""Check local navigation in maintained entry-point documentation."""
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\[[^\]\n]*\]\(([^\s)]+)\)")
HTML_LOCAL = re.compile(r'\b(?:src|href)="([^"\s]+)"')


@pytest.mark.parametrize("name", ["README.md", "CONTRIBUTING.md", "assistant/README_RU.md", "uploads/README.md"])
def test_entrypoint_local_links(name):
    path = ROOT / name
    text = path.read_text(encoding="utf-8")
    missing = []
    for target in LINK.findall(text) + HTML_LOCAL.findall(text):
        url = urlsplit(target.strip("<>"))
        if url.scheme or url.netloc or not url.path:
            continue
        local = path.parent / unquote(url.path)
        if not local.exists():
            missing.append(target)
    assert not missing, f"{name}: missing local links: {missing}"
