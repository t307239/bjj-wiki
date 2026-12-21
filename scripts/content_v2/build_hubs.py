#!/usr/bin/env python3
"""トップ（{lang}/index.html）と技の索引（{lang}/techniques-az.html）の本文を、残すページの元データから作る。

Why: 2回の絞り込みで残すページは200ほどになったが、トップは「1,500以上」のまま、転送先と同じリンクが
並び、索引は書き直す前の長い題名や英語の名前のままだった。元データ（content/v2）を正にして一覧を作れば、
ページを足したり外したりしても一覧がずれない。

  python3 scripts/content_v2/build_hubs.py --apply   書き込む
  python3 scripts/content_v2/build_hubs.py --check   ずれがあれば 1 で終わる（make verify）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from locales import LANGS  # noqa: E402  言語の一覧は data/locales.json

REPO = Path(__file__).resolve().parents[2]
SITE = "https://wiki.bjj-app.net"
MARKER = "<!-- z-content-v2 -->"

# 並べる順。トップでは型ごとに見出しを立てる
KIND_ORDER = ("position", "pass", "sweep", "submission", "escape", "takedown", "idea")
KIND_HEADINGS = {
    "en": {"position": "Positions and guards", "pass": "Guard passes", "sweep": "Sweeps",
           "submission": "Submissions", "escape": "Escapes", "takedown": "Takedowns",
           "idea": "Training and concepts", "more": "More"},
    "ja": {"position": "ポジションとガード", "pass": "パスガード", "sweep": "スイープ",
           "submission": "極め技", "escape": "エスケープ", "takedown": "テイクダウン",
           "idea": "練習と考え方", "more": "そのほか"},
    "pt": {"position": "Posições e guardas", "pass": "Passagens de guarda", "sweep": "Raspagens",
           "submission": "Finalizações", "escape": "Saídas", "takedown": "Quedas",
           "idea": "Treino e conceitos", "more": "Mais"},
    "es": {"position": "Posiciones y guardias", "pass": "Pases de guardia", "sweep": "Barridos",
           "submission": "Finalizaciones", "escape": "Escapes", "takedown": "Derribos",
           "idea": "Entrenamiento y conceptos", "more": "Más"},
}
MORE_LINKS = {
    "en": [("techniques-az", "All pages A to Z"), ("technique-map", "Technique map"), ("athletes", "Athletes"),
           ("skill-tree", "Skill tree"), ("sparring-simulator", "Sparring simulator")],
    "ja": [("techniques-az", "すべてのページ（A〜Z）"), ("technique-map", "技マップ"), ("athletes", "選手"),
           ("skill-tree", "スキルツリー"), ("sparring-simulator", "スパーリングシミュレーター")],
    "pt": [("techniques-az", "Todas as páginas de A a Z"), ("technique-map", "Mapa de técnicas"), ("athletes", "Atletas"),
           ("skill-tree", "Árvore de habilidades"), ("sparring-simulator", "Simulador de sparring")],
    "es": [("techniques-az", "Todas las páginas de la A a la Z"), ("athletes", "Atletas"),
           ("skill-tree", "Árbol de habilidades"), ("sparring-simulator", "Simulador de sparring")],
}

INDEX_TEXT = {
    "en": {"h1": "BJJ Wiki",
           "title": "BJJ Wiki: Free Guides to {n} BJJ Techniques",
           "lede": "Short, free guides to {n} Brazilian Jiu-Jitsu techniques and training ideas, in English, Japanese, Portuguese and Spanish. Each page explains one thing in a few steps."},
    "ja": {"h1": "BJJ Wiki",
           "title": "BJJ Wiki：柔術の技と考え方{n}ページの無料ガイド",
           "lede": "ブラジリアン柔術の技と練習の考え方{n}ページを、無料で短く解説します。英語・日本語・ポルトガル語・スペイン語で読めます。1ページに1つのことを、少ない手順でまとめました。"},
    "pt": {"h1": "BJJ Wiki",
           "title": "BJJ Wiki: guias grátis de {n} técnicas de BJJ",
           "lede": "Guias curtos e grátis de {n} técnicas e ideias de treino de Jiu-Jitsu Brasileiro, em inglês, japonês, português e espanhol. Cada página explica uma coisa em poucos passos."},
    "es": {"h1": "BJJ Wiki",
           "title": "BJJ Wiki: guías gratis de {n} técnicas de BJJ",
           "lede": "Guías breves y gratuitas de {n} técnicas e ideas de entrenamiento de jiu-jitsu brasileño, en inglés, japonés, portugués y español. Cada página explica una sola cosa en pocos pasos."},
}
AZ_TEXT = {
    "en": {"h1": "All pages A to Z",
           "title": "BJJ Techniques A to Z: All {n} Pages",
           "lede": "Every page on BJJ Wiki in alphabetical order: {n} techniques and training ideas.",
           "crumb": "A to Z"},
    "ja": {"h1": "すべてのページ（A〜Z）",
           "title": "柔術の技A〜Z：全{n}ページの一覧",
           "lede": "BJJ Wiki の全{n}ページを、英語の名前のアルファベット順に並べました。小さい文字が英語の名前です。",
           "crumb": "すべてのページ"},
    "pt": {"h1": "Todas as páginas de A a Z",
           "title": "Técnicas de BJJ de A a Z: todas as {n} páginas",
           "lede": "Todas as páginas do BJJ Wiki em ordem alfabética: {n} técnicas e ideias de treino.",
           "crumb": "A a Z"},
    "es": {"h1": "Todas las páginas de la A a la Z",
           "title": "Técnicas de BJJ de la A a la Z: las {n} páginas",
           "lede": "Todas las páginas de BJJ Wiki en orden alfabético: {n} técnicas e ideas de entrenamiento.",
           "crumb": "De la A a la Z"},
}
DESC = {
    "en": "Short, free guides to {n} Brazilian Jiu-Jitsu techniques and training ideas, in English, Japanese, Portuguese and Spanish.",
    "ja": "ブラジリアン柔術の技と練習の考え方{n}ページを、無料で短く解説します。英語・日本語・ポルトガル語・スペイン語で読めます。",
    "pt": "Guias curtos e grátis de {n} técnicas e ideias de treino de Jiu-Jitsu Brasileiro, em inglês, japonês, português e espanhol.",
    "es": "Guías breves y gratuitas de {n} técnicas e ideas de entrenamiento de jiu-jitsu brasileño, en inglés, japonés, portugués y español.",
}
AZ_DESC = {
    "en": "Every page on BJJ Wiki in alphabetical order: {n} techniques and training ideas.",
    "ja": "BJJ Wiki の全{n}ページを、英語の名前のアルファベット順に並べました。",
    "pt": "Todas as páginas do BJJ Wiki em ordem alfabética: {n} técnicas e ideias de treino.",
    "es": "Todas las páginas de BJJ Wiki en orden alfabético: {n} técnicas e ideas de entrenamiento.",
}


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attr(s: str) -> str:
    return esc(s).replace('"', "&quot;")


def load_pages() -> dict[str, list[dict]]:
    """言語ごとの残すページ（選手一覧を除く）。英語の h1 も持たせて、3言語で並びをそろえる"""
    en = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (REPO / "content/v2/en").glob("*.json")}
    out: dict[str, list[dict]] = {}
    for lang in LANGS:
        rows = []
        for p in sorted((REPO / "content/v2" / lang).glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("kind") not in KIND_ORDER:
                continue
            en_h1 = en.get(p.stem, d)["h1"]
            rows.append({"slug": p.stem, "kind": d["kind"], "h1": d["h1"], "en_h1": en_h1})
        rows.sort(key=lambda r: r["en_h1"].casefold())
        out[lang] = rows
    return out


def hub_list(rows: list[dict], label) -> str:
    # label は HTML を返す（日本語の索引だけ英語名を小さく添える）
    lis = "".join(f'\n<li><a href="{r["slug"]}.html">{label(r)}</a></li>' for r in rows)
    return f'\n<ul class="v2-hub">{lis}\n</ul>'


def keep_cta(old_main: str) -> str:
    """今の案内（アプリへの入口）は1つだけ、そのまま残す"""
    for pat in (r'<div class="inline-cta">[\s\S]*?</a>\s*</div>',
                r'(?:<!-- z243-bottom-cta -->\s*)?<div class="z243-bottom-cta[^"]*">[\s\S]*?</a>\s*</div>'):
        m = re.search(pat, old_main)
        if m:
            return "\n" + m.group(0).strip()
    return ""


def index_main(old_main: str, lang: str, rows: list[dict]) -> str:
    t = INDEX_TEXT[lang]
    h = KIND_HEADINGS[lang]
    n = len(rows)
    parts = [MARKER, f"\n<h1>{esc(t['h1'])}</h1>", f'\n<p class="v2-lede">{esc(t["lede"].format(n=n))}</p>',
             keep_cta(old_main)]
    for kind in KIND_ORDER:
        group = [r for r in rows if r["kind"] == kind]
        if group:
            parts.append(f'\n<h2 id="{kind}">{esc(h[kind])}</h2>')
            parts.append(hub_list(group, lambda r: esc(r["h1"])))
    more = "".join(f'\n<a href="{s}.html">{esc(lbl)}</a>' for s, lbl in MORE_LINKS[lang]
                   if (REPO / lang / f"{s}.html").exists())
    parts.append(f'\n<div class="wb-related">\n<h2>{esc(h["more"])}</h2>\n<div>{more}\n</div>\n</div>')
    return '<main id="main">\n' + "".join(parts) + "\n</main>"


def az_label(lang: str):
    if lang == "ja":
        return lambda r: esc(r["h1"]) if r["h1"] == r["en_h1"] else \
            f'{esc(r["h1"])}<span class="v2-en">{esc(r["en_h1"])}</span>'
    return lambda r: esc(r["h1"])


def az_key(lang: str, r: dict) -> str:
    # Why: 日本語の題名は漢字まじりで読みが取れない。英語の名前の頭文字で並べ、かっこで英語名を見せる
    name = r["en_h1"] if lang == "ja" else r["h1"]
    c = name[:1].upper()
    c = {"Á": "A", "Ç": "C", "É": "E", "Í": "I", "Ó": "O", "Ú": "U"}.get(c, c)
    return c if c.isalpha() else "#"


def az_main(old_main: str, lang: str, rows: list[dict]) -> str:
    t = AZ_TEXT[lang]
    n = len(rows)
    key = lambda r: (az_key(lang, r) == "#", az_key(lang, r),
                     (r["en_h1"] if lang == "ja" else r["h1"]).casefold())
    rows = sorted(rows, key=key)
    letters: list[str] = []
    for r in rows:
        c = az_key(lang, r)
        if c not in letters:
            letters.append(c)
    crumb = f'<div class="breadcrumb"><a href="index.html">BJJ Wiki</a> › {esc(t["crumb"])}</div>'
    jump = " ".join(f'<a href="#az-{c if c != "#" else "num"}">{c}</a>' for c in letters)
    parts = [crumb, "\n", MARKER, f"\n<h1>{esc(t['h1'])}</h1>",
             f'\n<p class="v2-lede">{esc(t["lede"].format(n=n))}</p>',
             f'\n<p class="v2-az-jump">{jump}</p>']
    label = az_label(lang)
    for c in letters:
        group = [r for r in rows if az_key(lang, r) == c]
        parts.append(f'\n<h2 id="az-{c if c != "#" else "num"}">{c}</h2>')
        parts.append(hub_list(group, label))
    parts.append(keep_cta(old_main))
    return '<main id="main">\n' + "".join(parts) + "\n</main>"


def sub_meta(head: str, pattern: str, value: str) -> str:
    return re.sub(pattern, lambda m: m.group(1) + attr(value) + m.group(2), head, count=1)


def build_head(head: str, lang: str, slug: str, title: str, desc: str, h1: str, rows: list[dict]) -> str:
    head = re.sub(r"<title>[^<]*</title>", f"<title>{esc(title)}</title>", head, count=1)
    head = sub_meta(head, r'(<meta name="description" content=")[^"]*(")', desc)
    for p in ("og:title", "og:image:alt"):
        head = sub_meta(head, rf'(<meta property="{p}" content=")[^"]*(")', title)
    head = sub_meta(head, r'(<meta property="og:description" content=")[^"]*(")', desc)
    head = sub_meta(head, r'(<meta name="twitter:title" content=")[^"]*(")', title)
    head = sub_meta(head, r'(<meta name="twitter:description" content=")[^"]*(")', desc)
    head = sub_meta(head, r'(<meta name="theme-color" content=")[^"]*(")', "#ffffff")

    def fix_ld(m: re.Match) -> str:
        try:
            obj = json.loads(m.group(2))
        except json.JSONDecodeError:
            return m.group(0)
        typ = obj.get("@type")
        if typ == "ItemList":
            obj["name"] = h1
            obj["url"] = f"{SITE}/{lang}/{slug}.html"
            obj["numberOfItems"] = len(rows)
            obj["itemListElement"] = [{"@type": "ListItem", "position": i, "name": r["h1"],
                                       "url": f"{SITE}/{lang}/{r['slug']}.html"} for i, r in enumerate(rows, 1)]
        elif typ in ("Article", "CollectionPage", "WebPage"):
            for k in ("headline", "name"):
                if k in obj:
                    obj[k] = title
            if "description" in obj:
                obj["description"] = desc
        elif typ == "WebSite":
            obj["description"] = desc
        elif typ == "BreadcrumbList":
            items = obj.get("itemListElement", [])
            if items and slug != "index":
                items[-1]["name"] = h1
        elif typ in ("FAQPage", "HowTo", "VideoObject"):
            # Why: 索引に残っていた、画面にない質問・手順と関係のない動画の構造化データ
            return ""
        else:
            return m.group(0)
        return m.group(1) + json.dumps(obj, ensure_ascii=False) + m.group(3)

    head = re.sub(r'(<script type="application/ld\+json">\s*)([\s\S]*?)(\s*</script>)', fix_ld, head)
    head = re.sub(r'<meta property="og:video[^"]*" content="[^"]*">\n?', "", head)
    head = re.sub(r"<!-- z255jjjj-videoobject -->\n?", "", head)
    return re.sub(r"\n\s*\n+", "\n", head)


def drop_tail(html: str) -> str:
    """本文（main）とフッターのあいだを空にする。

    Why: 索引の本文のあとに、書き直す前の飾り（2つ目のアプリの案内・関係のない動画・共有ボタン・
    ニュースレターの登録・自動で作った質問）が残っていた。トップと同じく、本文のすぐあとをフッターにする。"""
    me = html.find("</main>") + len("</main>")
    fo = html.find("<footer", me)
    if me < len("</main>") or fo < 0:
        return html
    return html[:me] + "\n" + html[fo:]


def build(lang: str, slug: str, rows: list[dict]) -> tuple[Path, str, str]:
    fp = REPO / lang / f"{slug}.html"
    html = fp.read_text(encoding="utf-8")
    hi, he = html.find("<head>"), html.find("</head>") + len("</head>")
    mi, me = html.find('<main id="main">'), html.find("</main>") + len("</main>")
    if min(hi, mi) < 0:
        raise SystemExit(f"{fp}: no <head> or <main id=main>")
    n = len(rows)
    if slug == "index":
        t = INDEX_TEXT[lang]
        title, desc, h1 = t["title"].format(n=n), DESC[lang].format(n=n), t["h1"]
        main = index_main(html[mi:me], lang, rows)
    else:
        t = AZ_TEXT[lang]
        title, desc, h1 = t["title"].format(n=n), AZ_DESC[lang].format(n=n), t["h1"]
        main = az_main(html[mi:me], lang, rows)
    if len(title) > 60 or len(desc) > 155:
        raise SystemExit(f"{fp}: title {len(title)} / description {len(desc)} too long")
    new = html[:hi] + build_head(html[hi:he], lang, slug, title, desc, h1, rows) + html[he:mi] + main + html[me:]
    return fp, html, drop_tail(new)


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--apply", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args()
    pages = load_pages()
    changed = []
    for lang in LANGS:
        for slug in ("index", "techniques-az"):
            fp, old, new = build(lang, slug, pages[lang])
            if old != new:
                changed.append(fp.relative_to(REPO))
                if a.apply:
                    fp.write_text(new, encoding="utf-8")
    print(f"hub pages: {len(LANGS) * 2}, {'updated' if a.apply else 'would update'}: {len(changed)}")
    for c in changed:
        print("  ", c)
    return 1 if (a.check and changed) else 0


if __name__ == "__main__":
    sys.exit(main())
