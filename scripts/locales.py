"""サイトの言語の一覧を data/locales.json から読む。

Why: 言語の一覧が 60 近いスクリプトにばらばらに書かれていて、言語を足すたびに全部を直す必要があった。
新しく書くスクリプトと、ページを作るスクリプトはここから読む。古いチェック用スクリプトの書き換えは
docs/design/TRANSLATIONS.md の「言語を足すとき」に一覧がある。
"""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
_DATA = json.loads((REPO / "data" / "locales.json").read_text(encoding="utf-8"))

SOURCE: str = _DATA["source"]
# Why: 言語を足すときは訳を何回かに分けて入れる。訳し終わるまではページを作らず、訳だけを確かめたいので
# "draft": true の言語はページを作る一覧（LANGS）に入れず、DRAFTS に分ける
ALL_LOCALES: list[dict] = _DATA["locales"]
LOCALES: list[dict] = [loc for loc in ALL_LOCALES if not loc.get("draft")]
LANGS: tuple[str, ...] = tuple(loc["code"] for loc in LOCALES)
# 訳している途中の言語（ページはまだ作らない。訳の形と古さだけ確かめる）
DRAFTS: tuple[str, ...] = tuple(loc["code"] for loc in ALL_LOCALES if loc.get("draft"))
# 英語から訳す言語（元の言語を除く）
TARGETS: tuple[str, ...] = tuple(c for c in LANGS if c != SOURCE)
# URL の言語部分にそのまま使う正規表現（例: en|ja|pt）
LANG_ALT: str = "|".join(LANGS)

assert SOURCE == LANGS[0], "data/locales.json: 元の言語を先頭に置く（ページの並び順と既定の言語に使う）"
