#!/usr/bin/env python3
"""新しい言語のページの器（<lang>/<slug>.html）を、すでにある言語のページから作る。

  python3 scripts/content_v2/new_lang_pages.py --lang es --base pt --apply
  python3 scripts/content_v2/new_lang_pages.py --lang es --check   # 器が足りなければ 1 で終わる

Why: build_v2.py / build_hubs.py / build_tools.py は、すでにあるページの <head> と <main> を
元データから書き直すだけで、ページそのものは作らない。新しい言語を出すときは、近い言語の
ページを写して、その言語に固有の所（lang 属性・URL・og:locale・構造化データの言語・アプリの案内の文）
だけ差し替える。本文・題名・説明は、このあと build_v2 などが元データから書き直す。
ヘッダー・メニュー・フッターは normalize_layout.py、hreflang は sync_alternates.py が作り直す。

作るページ:
  - content/v2/<lang>/*.json があるページ（訳したページ）
  - トップ・索引・技の地図（HUB_PAGES）
スパーリングシミュレーターは有料版の入口で、案内の文が英語だけなので、新しい言語では作らない。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from locales import ALL_LOCALES  # noqa: E402  言語の一覧は data/locales.json

REPO = Path(__file__).resolve().parents[2]
SITE = "https://wiki.bjj-app.net"
HUB_PAGES = ("index", "techniques-az", "skill-tree")
REDIRECT_MARKER = "<!-- z262-redirect -->"
# 案内（アプリへの誘導）の文。両方の言語の templates/messages/<lang>.yml から差し替える
CTA_KEYS = ("cta_dynamic", "cta_bottom", "cta_float")
# 共通の部品のうち、messages の yml に無い古い文（免責の一文・トップの案内・フッター）。
# 写す元の言語 → 新しい言語。作ったあと、元の言語の文が残っていないかを目で確かめる
LEGACY_TEXT: dict[tuple[str, str], list[tuple[str, str]]] = {
    ("pt", "es"): [
        ("Pular para o conteúdo", "Saltar al contenido"),
        ("BJJ Wiki — A enciclopédia gratuita de técnicas de BJJ", "BJJ Wiki: la enciclopedia gratuita de técnicas de BJJ"),
        ("Política de Privacidade", "Política de privacidad"),
        (">Sobre</a>", ">Acerca de</a>"),
        ("📱 Acompanhe cada treino como os profissionais", "📱 Registra cada entrenamiento como los profesionales"),
        ("Grátis para sempre — mapa de calor, progresso técnico, sequências.",
         "Gratis para siempre: mapa de calor, progreso técnico y rachas."),
        ("Testar Grátis →", "Probar gratis →"),
        ("O conteúdo do BJJ Wiki é apenas para fins educacionais e não constitui instrução profissional.",
         "El contenido de BJJ Wiki es solo educativo y no constituye instrucción profesional."),
        ("O Jiu-Jitsu Brasileiro envolve riscos inerentes de lesão.",
         "El jiu-jitsu brasileño conlleva un riesgo de lesión."),
        ("Sempre treine sob a supervisão de um instrutor qualificado.",
         "Entrena siempre con la supervisión de un instructor cualificado."),
        ("O BJJ App Inc. não assume responsabilidade por lesões resultantes da aplicação das técnicas aqui descritas.",
         "BJJ App Inc. no se hace responsable de lesiones derivadas de aplicar las técnicas descritas aquí."),
        ("Pratique técnicas adequadas ao seu nível de experiência.",
         "Practica técnicas adecuadas a tu nivel de experiencia."),
        ("Iniciantes devem focar nos fundamentos e evitar finalizações avançadas",
         "Si estás empezando, céntrate en los fundamentos y evita las finalizaciones avanzadas"),
        ("sem orientação de um instrutor.", "sin la guía de un instructor."),
    ],
}
EMOJI_PREFIX = re.compile(r"^[\U0001F300-\U0001FAFF\u2600-\u27BF]\s*")


def locale(code: str) -> dict:
    for loc in ALL_LOCALES:
        if loc["code"] == code:
            return loc
    raise SystemExit(f"unknown locale: {code}（data/locales.json に足す）")


def messages(code: str) -> dict:
    return yaml.safe_load((REPO / "templates/messages" / f"{code}.yml").read_text(encoding="utf-8")) or {}


def text_pairs(base: str, lang: str) -> list[tuple[str, str]]:
    """案内の文の (元の言語, 新しい言語) の組。長い順に差し替える（短い文が長い文の一部を壊さないように）"""
    b, t = messages(base), messages(lang)
    pairs: list[tuple[str, str]] = []
    for key in CTA_KEYS:
        for k, v in (b.get(key) or {}).items():
            w = (t.get(key) or {}).get(k)
            if not isinstance(v, str) or not isinstance(w, str) or "{" in v:
                continue
            pairs.append((v, w))
            sv, sw = EMOJI_PREFIX.sub("", v), EMOJI_PREFIX.sub("", w)
            if sv != v:
                pairs.append((sv, sw))
    pairs += LEGACY_TEXT.get((base, lang), [])
    return sorted(set(pairs), key=lambda p: -len(p[0]))


def og_title(lang: str, slug: str) -> str:
    js = REPO / "content/v2" / lang / f"{slug}.json"
    if js.exists():
        return json.loads(js.read_text(encoding="utf-8"))["h1"]
    return "BJJ Wiki"


def convert(html: str, base: str, lang: str, slug: str, pairs: list[tuple[str, str]]) -> str:
    b, t = locale(base), locale(lang)
    html = html.replace(f'<html lang="{base}"', f'<html lang="{lang}"', 1)
    html = html.replace(f"{SITE}/{base}/", f"{SITE}/{lang}/").replace(f"../{base}/", f"../{lang}/")
    html = html.replace(f'<meta property="og:locale" content="{b["og_locale"]}"',
                        f'<meta property="og:locale" content="{t["og_locale"]}"')
    html = re.sub(rf'"inLanguage": ?"{base}(?:-[A-Z]{{2}})?"', f'"inLanguage": "{t["hreflang"]}"', html)
    # og:image は App の画像 API。題名と言語を新しい言語にする（API は lang=es も返すことを確かめた）
    title = quote(og_title(lang, slug))
    html = re.sub(r"(https://bjj-app\.net/api/og\?[^\"'\s]*?title=)[^&\"'\s]*(&(?:amp;)?lang=)" + base + r"\b",
                  lambda m: m.group(1) + title + m.group(2) + lang, html)
    html = html.replace(f"lang:'{base}'", f"lang:'{lang}'").replace(f'lang:"{base}"', f'lang:"{lang}"')
    # 「Brasil」付きのサイト名は、言語名を付けない形にそろえる
    html = html.replace("BJJ App Wiki Brasil", "BJJ App Wiki").replace("BJJ Wiki Brasil", "BJJ Wiki")
    for src, dst in pairs:
        html = html.replace(src, dst)
    return html


def wanted(lang: str) -> list[str]:
    slugs = [p.stem for p in sorted((REPO / "content/v2" / lang).glob("*.json"))]
    return slugs + [s for s in HUB_PAGES if s not in slugs]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lang", required=True)
    ap.add_argument("--base", default="pt", help="写す元の言語（文の作りが近い言語）")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--apply", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args()
    pairs = text_pairs(a.base, a.lang)
    (REPO / a.lang).mkdir(exist_ok=True)
    made = missing = bad = 0
    for slug in wanted(a.lang):
        fp = REPO / a.lang / f"{slug}.html"
        if fp.exists():
            continue
        src = REPO / a.base / f"{slug}.html"
        html = src.read_text(encoding="utf-8") if src.exists() else ""
        if not html or REDIRECT_MARKER in html:
            print(f"ERROR no page to copy: {src.relative_to(REPO)}")
            bad += 1
            continue
        if a.check:
            print(f"MISSING {fp.relative_to(REPO)}")
            missing += 1
            continue
        fp.write_text(convert(html, a.base, a.lang, slug, pairs), encoding="utf-8")
        made += 1
    print(f"new lang pages ({a.lang} from {a.base}): made {made}, missing {missing}, errors {bad}")
    return 1 if (missing or bad) else 0


if __name__ == "__main__":
    sys.exit(main())
