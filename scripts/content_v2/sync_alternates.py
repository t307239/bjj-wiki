#!/usr/bin/env python3
"""各ページの hreflang・og:locale:alternate・言語の切り替えを、その slug のページがある言語にそろえる。

  python3 scripts/content_v2/sync_alternates.py --apply
  python3 scripts/content_v2/sync_alternates.py --check   # ずれがあれば 1 で終わる（make verify）

Why: hreflang は各ページの <head> に直接書かれていて、言語を足すたびに全ページを手で直す必要があった。
言語の一覧（data/locales.json）と、実際にあるページから作り直す。対象は検索に出すページだけで、
転送ページと noindex のページは触らない。x-default は英語のページ。
言語の切り替え（lang-nav）は normalize_layout.py と同じ形。トップ・索引など normalize_layout.py が
触らないページもここでそろえる。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from locales import LANGS, LOCALES, SOURCE  # noqa: E402  言語の一覧は data/locales.json
from normalize_layout import FLAG  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SITE = "https://wiki.bjj-app.net"
REDIRECT_MARKER = "<!-- z262-redirect -->"
NOINDEX_RE = re.compile(r'<meta name="robots" content="[^"]*noindex')
HREFLANG_RE = re.compile(r'[ \t]*<link rel="alternate" hreflang="[^"]+" href="[^"]+">\n')
ALT_RE = re.compile(r'[ \t]*<meta property="og:locale:alternate" content="[^"]+">\n')
LANG_NAV_RE = re.compile(r'<nav class="lang-nav">[\s\S]*?</nav>')
LOCALE_RE = re.compile(r'([ \t]*<meta property="og:locale" content="[^"]+">\n)')
HREFLANG = {loc["code"]: loc["hreflang"] for loc in LOCALES}
OG = {loc["code"]: loc["og_locale"] for loc in LOCALES}


def indexable(fp: Path) -> bool:
    if not fp.exists():
        return False
    head = fp.read_text(encoding="utf-8", errors="ignore")[:6000]
    return REDIRECT_MARKER not in head and not NOINDEX_RE.search(head)


def want_blocks(slug: str, lang: str, have: list[str]) -> tuple[str, str]:
    links = []
    if SOURCE in have:
        links.append(f'<link rel="alternate" hreflang="x-default" href="{SITE}/{SOURCE}/{slug}.html">\n')
    links += [f'<link rel="alternate" hreflang="{HREFLANG[c]}" href="{SITE}/{c}/{slug}.html">\n' for c in have]
    alts = [f'<meta property="og:locale:alternate" content="{OG[c]}">\n' for c in have if c != lang]
    return "".join(links), "".join(alts)


def sync(html: str, slug: str, lang: str, have: list[str]) -> str:
    links, alts = want_blocks(slug, lang, have)
    hi = html.find("</head>")
    if hi < 0:
        return html
    head, rest = html[:hi], html[hi:]
    m = HREFLANG_RE.search(head)
    if m:
        pos = m.start()
        head = HREFLANG_RE.sub("", head)
        head = head[:pos] + links + head[pos:]
    if LOCALE_RE.search(head):
        head = ALT_RE.sub("", head)
        head = LOCALE_RE.sub(lambda m: m.group(1) + alts, head, count=1)
    nav = "".join(f'<a href="../{c}/{slug}.html"' + (' class="active" aria-current="page"' if c == lang else "")
                  + f">{FLAG[c]}</a>" for c in have)
    rest = LANG_NAV_RE.sub(lambda m: f'<nav class="lang-nav">{nav}</nav>', rest, count=1)
    return head + rest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--apply", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args()
    slugs = sorted({fp.stem for lang in LANGS for fp in (REPO / lang).glob("*.html")})
    pages = changed = 0
    drift: list[str] = []
    for slug in slugs:
        have = [c for c in LANGS if indexable(REPO / c / f"{slug}.html")]
        for lang in have:
            fp = REPO / lang / f"{slug}.html"
            old = fp.read_text(encoding="utf-8")
            if not HREFLANG_RE.search(old):
                continue
            pages += 1
            new = sync(old, slug, lang, have)
            if new != old:
                changed += 1
                if a.apply:
                    fp.write_text(new, encoding="utf-8")
                else:
                    drift.append(f"{lang}/{slug}.html")
    mode = "updated" if a.apply else "would update"
    print(f"alternates: {pages} pages, {mode}: {changed}")
    for d in drift[:20]:
        print(f"  DRIFT {d}: hreflang / og:locale:alternate differ (run sync_alternates.py --apply)")
    return 1 if (a.check and drift) else 0


if __name__ == "__main__":
    sys.exit(main())
