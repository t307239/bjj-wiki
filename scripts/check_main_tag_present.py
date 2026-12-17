#!/usr/bin/env python3
"""
check_main_tag_present.py — z255jjjj-WW Round5: WCAG <main> landmark lint
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
import sys as _sys, os as _os  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from locales import LANGS as _LANGS  # noqa: E402  言語の一覧は data/locales.json
LANGS = list(_LANGS)
NOINDEX_RE = re.compile(r'name=["\']robots["\'][^>]*content=["\'][^"\']*noindex')


def main() -> int:
    miss: list[str] = []
    for lang in LANGS:
        for fp in (REPO_ROOT / lang).glob("*.html"):
            try:
                html = fp.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            if NOINDEX_RE.search(html[:600]):
                continue
            if not re.search(r'<main[\s>]', html, re.IGNORECASE):
                miss.append(f"{lang}/{fp.name}")
    print(f"❌ Missing <main> landmark: {len(miss)}")
    for s in miss[:6]:
        print(f"   {s}")
    if not miss:
        print("\n✅ All indexable pages have a <main> landmark.")
    if "--ci" in sys.argv:
        return 1 if miss else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
