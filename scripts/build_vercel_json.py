#!/usr/bin/env python3
"""
build_vercel_json.py — data/redirects.csv から vercel.json の転送（308）を作る。

  python3 scripts/build_vercel_json.py --apply   # vercel.json を書く
  python3 scripts/build_vercel_json.py --check   # ずれがあれば exit 1（CI 用）

なぜ:
- Vercel では本物の転送（308）が出せる。GitHub Pages の meta refresh より検索エンジンに正しく伝わる。
- 3言語で slug が同じなので、言語部分を変数にして 1 slug = 1 行にする。
  vercel.json の redirects は上限 2,048 行のため、3言語を別々に書くと収まらない。
- GitHub Pages は vercel.json を読まないので、切り替え前の本番には影響しない。
- GitHub Pages は「.html なし」の URL（/en/armbar）も同じページを返すが、Vercel は 404 になる。
  642 ページの JSON-LD などに .html なしの URL が残っているので、.html 付きへ 308 で送って同じ動きにする。
  cleanUrls は正規 URL（.html 付き）そのものを変えてしまうので使わない。
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from locales import LANG_ALT  # noqa: E402  言語の一覧は data/locales.json

ROOT = Path(__file__).resolve().parent.parent
REDIRECTS_CSV = ROOT / "data" / "redirects.csv"
OUT = ROOT / "vercel.json"
MAX_REDIRECTS = 2048  # Vercel の vercel.json の上限
LANG_PATTERN = f":lang({LANG_ALT})"
# 直下の .html のうち、.html なしで開く必要がないもの（トップ・404・Search Console の確認用）
ROOT_PAGES_EXCLUDED = {"index", "404", "google9ef7b9e441cc36f8"}


def build() -> str:
    with REDIRECTS_CSV.open(encoding="utf-8") as fp:
        rows = sorted(csv.DictReader(fp), key=lambda r: r["slug"])
    redirects = [
        {
            "source": f"/{LANG_PATTERN}/{r['slug']}.html",
            "destination": f"/:lang/{r['destination']}.html",
            "permanent": True,
        }
        for r in rows
    ]
    # .html なしの URL を .html 付きへ（GitHub Pages と同じ動きにする）。
    # 言語フォルダの下にサブフォルダはないので、ドットとスラッシュを含まない名前だけを対象にする。
    redirects.append(
        {
            "source": f"/{LANG_PATTERN}/:slug([^./]+)",
            "destination": "/:lang/:slug.html",
            "permanent": True,
        }
    )
    # 直下のページ（about.html など）も同じ。言語フォルダの /en などと混ざらないよう、実在するページ名だけを並べる。
    root_pages = sorted(
        p.stem for p in ROOT.glob("*.html") if p.stem not in ROOT_PAGES_EXCLUDED
    )
    if root_pages:
        redirects.append(
            {
                "source": f"/:page({'|'.join(root_pages)})",
                "destination": "/:page.html",
                "permanent": True,
            }
        )
    if len(redirects) > MAX_REDIRECTS:
        sys.exit(f"redirects {len(redirects)} > {MAX_REDIRECTS}（Vercel の上限）")
    config = {
        "$schema": "https://openapi.vercel.sh/vercel.json",
        # ビルドなしの静的サイト。リポジトリ直下をそのまま公開する（公開しないものは .vercelignore）
        "framework": None,
        "installCommand": "",
        "buildCommand": "",
        "outputDirectory": ".",
        "cleanUrls": False,
        "redirects": redirects,
    }
    return json.dumps(config, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--apply", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = build()
    if a.apply:
        OUT.write_text(text, encoding="utf-8")
        # Python 3.11 の f-string は式の中にバックスラッシュを書けないため、先に数える
        rule_count = len(json.loads(text)["redirects"])
        print(f"vercel.json: {rule_count} redirects")
        return 0
    if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
        print("vercel.json が data/redirects.csv とずれています: python3 scripts/build_vercel_json.py --apply")
        return 1
    print("vercel.json OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
