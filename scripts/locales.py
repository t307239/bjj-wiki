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
LOCALES: list[dict[str, str]] = _DATA["locales"]
LANGS: tuple[str, ...] = tuple(loc["code"] for loc in LOCALES)
# 英語から訳す言語（元の言語を除く）
TARGETS: tuple[str, ...] = tuple(c for c in LANGS if c != SOURCE)
# URL の言語部分にそのまま使う正規表現（例: en|ja|pt）
LANG_ALT: str = "|".join(LANGS)

assert SOURCE == LANGS[0], "data/locales.json: 元の言語を先頭に置く（ページの並び順と既定の言語に使う）"
