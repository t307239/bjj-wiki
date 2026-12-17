#!/usr/bin/env python3
"""
apply_redirects.py — まとめたページを転送ページにし、サイト内リンクを転送先へ書き換える。

元データ: data/redirects.csv（slug, destination, round）。設計は docs/design/PAGE_DESIGN.md 3章。

  python3 scripts/apply_redirects.py --apply   # 転送ページを書き、リンクを直す
  python3 scripts/apply_redirects.py --check   # ずれがあれば exit 1（CI 用）

なぜ:
- GitHub Pages は 301 を出せないので、既存の z262 形式（noindex + meta refresh + canonical）の
  転送ページを置く。z262 は各 lint とサイトマップ生成が「転送ページ」として除外する。
- サイト内リンクを転送先へ直接向けることで、転送を挟まず、評価が転送先に集まる。
- 定期の生成・パッチ類が転送ページに中身を足し戻さないよう、--check で毎回確かめる。
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from locales import LANG_ALT, LANGS  # noqa: E402  言語の一覧は data/locales.json

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://wiki.bjj-app.net"
MARKER = "<!-- z262-redirect -->"
REDIRECTS_CSV = ROOT / "data" / "redirects.csv"
# 履歴の記録で、書き換えると過去の配信内容が変わるもの
SKIP_TEXT_FILES = {"feed.xml", "feed-ja.xml", "feed-pt.xml", "sitemap.xml"}

# href="…" の中の内部リンク。前置き（サイトURL / ../ / / と言語）と slug を分けて取る。
HREF_RE = re.compile(
    r'(?P<q>(?:href=|link:\s*|wikiLink:\s*)(?P<qc>["\']))(?P<pre>(?:' + re.escape(SITE) + r')?/?(?:\.\./)?(?:(?P<lang>' + LANG_ALT + r')/)?)'
    r'(?P<slug>[a-z0-9][a-z0-9-]*)\.html(?P<rest>[#?][^"\']*)?(?P=qc)'
)
# href 以外（JSON-LD など）に出る絶対 URL
ABS_RE = re.compile(re.escape(SITE) + r'/(?P<lang>' + LANG_ALT + r')/(?P<slug>[a-z0-9][a-z0-9-]*)\.html')
SELF_MARK = "#z-redirect-self"
SELF_RE = re.compile(r'<a\b[^>]*href=["\']' + re.escape(SELF_MARK) + r'["\'][^>]*>(?P<text>.*?)</a>', re.S)


def load_map() -> dict[str, str]:
    with REDIRECTS_CSV.open(encoding="utf-8") as fp:
        return {r["slug"]: r["destination"] for r in csv.DictReader(fp)}


def stub(lang: str, dest: str) -> str:
    url = f"{SITE}/{lang}/{dest}.html"
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="UTF-8">
  <meta name="robots" content="noindex, follow">
  {MARKER}
  <meta http-equiv="refresh" content="0; url={url}">
  <link rel="canonical" href="{url}">
  <title>Redirecting to {url}</title>
</head>
<body>
  <p>Redirecting to <a href="{url}">{url}</a></p>
  <script>window.location.replace("{url}");</script>
</body>
</html>
"""


def page_slug(fp: Path) -> tuple[str | None, str]:
    """(言語, slug)。言語フォルダ外なら言語は None。"""
    lang = fp.parent.name if fp.parent.name in LANGS and fp.parent.parent == ROOT else None
    return lang, fp.stem


def rewrite(text: str, red: dict[str, str], file_lang: str | None, self_slug: str) -> tuple[str, int]:
    n = 0

    def href_sub(m: re.Match) -> str:
        nonlocal n
        slug = m.group("slug")
        if slug not in red:
            return m.group(0)
        lang = m.group("lang") or file_lang
        # 言語フォルダ外の裸のリンク（例: ルートの closed-guard.html）は別のページなので触らない
        if lang is None:
            return m.group(0)
        n += 1
        if red[slug] == self_slug and lang == file_lang and not m.group("rest"):
            return f'{m.group("q")}{SELF_MARK}{m.group("qc")}'
        return f'{m.group("q")}{m.group("pre")}{red[slug]}.html{m.group("rest") or ""}{m.group("qc")}'

    text = HREF_RE.sub(href_sub, text)

    def abs_sub(m: re.Match) -> str:
        nonlocal n
        slug = m.group("slug")
        if slug not in red:
            return m.group(0)
        n += 1
        return f'{SITE}/{m.group("lang")}/{red[slug]}.html'

    text = ABS_RE.sub(abs_sub, text)

    # 書き換えで自分自身へのリンクになったものは、文字だけ残す
    def self_sub(m: re.Match) -> str:
        nonlocal n
        n += 1
        return m.group("text")

    text = SELF_RE.sub(self_sub, text)
    return text, n


def run(apply: bool) -> int:
    red = load_map()
    problems: list[str] = []
    stubs_written = links_fixed = files_changed = 0

    for dest in set(red.values()):
        if dest in red:
            problems.append(f"chain: {dest} は転送元にも入っている")
    for lang in LANGS:
        for slug, dest in red.items():
            if not (ROOT / lang / f"{dest}.html").exists():
                problems.append(f"missing dest: {lang}/{dest}.html")

    # 1) 転送ページ
    for lang in LANGS:
        for slug, dest in red.items():
            fp = ROOT / lang / f"{slug}.html"
            want = stub(lang, dest)
            have = fp.read_text(encoding="utf-8") if fp.exists() else ""
            if have != want:
                if apply:
                    fp.write_text(want, encoding="utf-8")
                    stubs_written += 1
                else:
                    problems.append(f"stub drift: {lang}/{slug}.html")

    # 2) サイト内リンク
    targets = [p for p in ROOT.glob("*.html")]
    for lang in LANGS:
        targets += list((ROOT / lang).glob("*.html"))
    targets += [ROOT / "llms.txt"]
    for fp in targets:
        if not fp.exists() or fp.name in SKIP_TEXT_FILES:
            continue
        lang, slug = page_slug(fp)
        if lang and slug in red:
            continue  # 転送ページそのもの
        text = fp.read_text(encoding="utf-8")
        new, n = rewrite(text, red, lang, slug)
        if n and new != text:
            if apply:
                fp.write_text(new, encoding="utf-8")
                files_changed += 1
                links_fixed += n
            else:
                problems.append(f"link to redirected page: {fp.relative_to(ROOT)} ({n})")

    if apply:
        print(f"redirects: {len(red)} slugs x {len(LANGS)} langs, stubs written {stubs_written}, "
              f"links fixed {links_fixed} in {files_changed} files, problems {len(problems)}")
    else:
        print(f"redirect check: {len(red)} slugs, {len(problems)} problems")
    for p in problems[:30]:
        print("  " + p)
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--apply", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args()
    return run(apply=a.apply)


if __name__ == "__main__":
    sys.exit(main())
