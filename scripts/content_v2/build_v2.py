#!/usr/bin/env python3
"""書き直したページ（content/v2/<lang>/<slug>.json）から本番の HTML を作り直す。

使い方:
  python3 scripts/content_v2/build_v2.py --apply          # 全部書き込む
  python3 scripts/content_v2/build_v2.py --check          # 書き込み結果とずれていれば exit 1
  python3 scripts/content_v2/build_v2.py --apply en/mount # 1ページだけ

Why: Gemini が作った長い本文は節の数も中身もばらばら。3つの骨組み（技・ポジション・考え方）に
そろえた短い本文を JSON で持ち、見出しの言葉はここで固定する。ほかのパッチが本文を上書きしないよう、
書き直したページには MARKER を入れ、各パッチはそれを見て飛ばす。

触るのは <main> の中身と <head> の題名・説明・構造化データだけ。共通ヘッダー・フッター・CSS は今のまま。
"""
from __future__ import annotations

import argparse
import csv
import html as htmllib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from locales import LANGS  # noqa: E402  言語の一覧は data/locales.json

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "content" / "v2"
SITE = "https://wiki.bjj-app.net"
MARKER = "<!-- z-content-v2 -->"

TITLE_MAX, DESC_MAX = 60, 155
FAQ_MAX, RELATED_MAX = 3, 4

# 骨組みごとの節（順番どおり）。見出しの言葉は言語ごとにここで固定する
SKELETONS: dict[str, list[str]] = {
    "submission": ["entry", "steps", "mistakes", "next"],
    "sweep": ["entry", "steps", "mistakes", "next"],
    "pass": ["entry", "steps", "mistakes", "next"],
    "takedown": ["entry", "steps", "mistakes", "next"],
    "escape": ["first", "steps", "mistakes", "next"],
    "position": ["shape", "top", "bottom", "from_here"],
    "idea": ["points", "how", "mistakes"],
    # 選手一覧。1人1行（名前と、確かめた実績・得意技）。個別の選手ページはここへ転送する
    "people": ["people"],
}
HEADINGS: dict[str, dict[str, str]] = {
    "en": {"entry": "How to get there", "first": "Protect yourself first", "steps": "Step by step",
           "mistakes": "Common mistakes", "next": "If they defend",
           "shape": "The position", "top": "On top", "bottom": "On the bottom: how to escape",
           "from_here": "Where to go next", "points": "Key points", "how": "How to do it",
           "people": "Athletes", "video": "Video", "faq": "FAQ", "related": "Related pages"},
    "ja": {"entry": "入り方", "first": "まず守ること", "steps": "手順",
           "mistakes": "よくある間違い", "next": "返されたときの次の一手",
           "shape": "形", "top": "上の人の狙い", "bottom": "下の人の狙いと逃げ方",
           "from_here": "ここからの技", "points": "要点", "how": "やり方",
           "people": "選手", "video": "動画", "faq": "よくある質問", "related": "関連ページ"},
    "pt": {"entry": "Como chegar", "first": "Proteja-se primeiro", "steps": "Passo a passo",
           "mistakes": "Erros comuns", "next": "Se ele defender",
           "shape": "A posição", "top": "Por cima", "bottom": "Por baixo: como escapar",
           "from_here": "Para onde ir depois", "points": "Pontos-chave", "how": "Como fazer",
           "people": "Atletas", "video": "Vídeo", "faq": "Perguntas frequentes", "related": "Páginas relacionadas"},
    "es": {"entry": "Cómo llegar", "first": "Primero, protégete", "steps": "Paso a paso",
           "mistakes": "Errores comunes", "next": "Si se defiende",
           "shape": "La posición", "top": "Arriba", "bottom": "Abajo: cómo escapar",
           "from_here": "Hacia dónde ir después", "points": "Puntos clave", "how": "Cómo hacerlo",
           "people": "Atletas", "video": "Video", "faq": "Preguntas frecuentes", "related": "Páginas relacionadas"},
}
# 技の種類ごとに「返されたときの次の一手」の言葉を変える
NEXT_HEADINGS = {
    "sweep": {"en": "If they post or base", "ja": "相手が耐えたときの次の一手", "pt": "Se ele fizer base", "es": "Si apoya o hace base"},
    "pass": {"en": "If they recover guard", "ja": "ガードを戻されたときの次の一手", "pt": "Se ele repuser a guarda", "es": "Si recupera la guardia"},
    "takedown": {"en": "If they sprawl or defend", "ja": "切られたときの次の一手", "pt": "Se ele defender", "es": "Si hace sprawl o se defiende"},
    "escape": {"en": "If it doesn't work", "ja": "うまくいかないときの次の一手", "pt": "Se não funcionar", "es": "Si no funciona"},
}
LIST_ROLES = {"steps": "ol", "mistakes": "ul", "points": "ul"}
# 技のページから技マップの「復習に入れる」へ（技マップのある言語だけ）。
# Why: 読んで終わりにせず、数日後に思い出す練習へつなげる。登録なしで使えるので案内は1文とボタンだけにする
REVIEW_KINDS = {"submission", "sweep", "pass", "takedown", "escape"}
REVIEW_TEXT = {
    "en": ("Want to remember this one? Add it to your reviews and recall it from memory a few days from now. "
           "Free, no sign-up.", "Add to my reviews"),
    "ja": ("覚えておきたい技は、復習に入れて数日後に思い出す練習ができます。無料・登録なしで使えます。", "この技を復習に入れる"),
    "pt": ("Quer lembrar desta técnica? Coloque nas suas revisões e relembre de memória daqui a alguns dias. "
           "Grátis e sem cadastro.", "Colocar nas revisões"),
}


# 技のページ（技マップのある言語）の案内は「復習に入れる」と、いちばん下の BJJ App の案内だけにする。
# Why: 測りたい行動を1つにするため、追従ボタンとシミュレーターの案内は外す（Fable 12/21）。
# 英語の技のページはシミュレーターの案内だけだったので、ほかのページと同じ下の案内を置く。
BOTTOM_CTA = {
    "en": ('<!-- z243-bottom-cta -->\n<div class="z243-bottom-cta wb-cta"><div>See your training as a heatmap</div>'
           '<div>Map weak positions. Track technique mastery. Free forever.</div>'
           '<a href="https://bjj-app.net/login?ref=wiki&page=bottom" '
           'onclick="window.gtag&&gtag(\'event\',\'wiki_cta_click\',{position:\'bottom\',lang:\'en\'})">'
           'Open BJJ App — Free →</a></div>'),
}
BOTTOM_RE = re.compile(r"(?:<!-- z243-bottom-cta -->\s*)?<div class=\"z243-bottom-cta[^\"]*\">[\s\S]*?</a>\s*</div>")
# 追従ボタン（patch_funnel_cta.py の float_cta_html）。技のページでは </main> のあとから外す
FLOAT_RE = re.compile(r"<!-- z243-float-cta -->[\s\S]*?\}\)\(\);</script>\n?")
# 追従ボタンを外したことを示す目印。check_locale_parity・patch_funnel_cta が読む
FLOAT_OPTOUT = "<!-- z243-float-optout -->"


def review_page(kind: str, lang: str) -> bool:
    return kind in REVIEW_KINDS and lang in REVIEW_TEXT


def review_block(lang: str, slug: str) -> str:
    text, btn = REVIEW_TEXT[lang]
    return (f'\n<div class="v2-review"><p>{esc(text)}</p>'
            f'<a class="v2-review-btn" href="technique-map.html?add={slug}&amp;ref=wiki_{slug}" '
            f'onclick="window.gtag&&gtag(\'event\',\'review_add_click\',{{technique:\'{slug}\',lang:\'{lang}\'}})">'
            f'{esc(btn)}</a></div>')
LINK_RE = re.compile(r"\[([^\]]+)\]\(([a-z0-9-]+)\)")


def esc(s: str) -> str:
    return htmllib.escape(s, quote=False)


def attr(s: str) -> str:
    return htmllib.escape(s, quote=True)


def redirected() -> set[str]:
    with open(REPO / "data" / "redirects.csv", encoding="utf-8") as f:
        gone = {r["slug"] for r in csv.DictReader(f)}
    # Why: redirects.csv に無い古い転送ページ（meta refresh だけのページ）もある。リンク先にしない
    for fp in (REPO / "en").glob("*.html"):
        if 'http-equiv="refresh"' in fp.read_text(encoding="utf-8", errors="ignore")[:6000]:
            gone.add(fp.stem)
    return gone


def glossary() -> dict[str, dict[str, str]]:
    p = REPO / "data" / "glossary.csv"
    if not p.exists():
        return {}
    with open(p, encoding="utf-8") as f:
        return {r["slug"]: r for r in csv.DictReader(f)}


def inline(text: str, lang: str, gone: set[str], errs: list[str]) -> str:
    """本文中の [言葉](slug) をページへのリンクにする。残っているページだけ。"""
    out, pos = [], 0
    for m in LINK_RE.finditer(text):
        out.append(esc(text[pos:m.start()]))
        slug = m.group(2)
        if slug in gone or not (REPO / lang / f"{slug}.html").exists():
            errs.append(f"link to missing or redirected page: {slug}")
        out.append(f'<a href="{slug}.html">{esc(m.group(1))}</a>')
        pos = m.end()
    out.append(esc(text[pos:]))
    return "".join(out)


def plain(text: str) -> str:
    return LINK_RE.sub(r"\1", text)


def validate(d: dict, lang: str, slug: str, gone: set[str]) -> list[str]:
    errs = []
    kind = d.get("kind")
    if kind not in SKELETONS:
        return [f"unknown kind {kind!r}"]
    if len(d["title"]) > TITLE_MAX:
        errs.append(f"title {len(d['title'])} > {TITLE_MAX}")
    if len(d["description"]) > DESC_MAX:
        errs.append(f"description {len(d['description'])} > {DESC_MAX}")
    # Why: normalize_layout.py は説明文の先頭50字が本文に無いと「要約の箱」を足す。冒頭の1文と説明文の頭をそろえる
    if plain(d["description"])[:50] not in plain(d["lede"]):
        errs.append("description must start like the lede (first 50 chars)")
    roles = [s["role"] for s in d["sections"]]
    if roles != SKELETONS[kind]:
        errs.append(f"sections {roles} != {SKELETONS[kind]}")
    for s in d["sections"]:
        if s["role"] == "steps" and not 3 <= len(s["items"]) <= 6:
            errs.append(f"steps {len(s['items'])} not 3-6")
        if s["role"] == "mistakes" and not 2 <= len(s["items"]) <= 3:
            errs.append(f"mistakes {len(s['items'])} not 2-3")
        if s["role"] == "people":
            for x in s["items"]:
                if not (isinstance(x, dict) and x.get("name") and x.get("line")):
                    errs.append(f"people item needs name and line: {x!r}")
        if "paras" in s and not 1 <= len(s["paras"]) <= 3:
            errs.append(f"{s['role']} paragraphs {len(s['paras'])} not 1-3")
    if len(d.get("faq", [])) > FAQ_MAX:
        errs.append("too many FAQ")
    rel = d.get("related", [])
    if len(rel) > RELATED_MAX:
        errs.append("too many related")
    for r in rel:
        if r in gone or r == slug or not (REPO / lang / f"{r}.html").exists():
            errs.append(f"related page not kept: {r}")
    return errs


H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)


def page_h1(slug: str, lang: str) -> str:
    fp = REPO / lang / f"{slug}.html"
    if not fp.exists():
        return ""
    m = H1_RE.search(fp.read_text(encoding="utf-8", errors="ignore"))
    if not m:
        return ""
    return htmllib.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()


def related_label(slug: str, lang: str, gloss: dict) -> str:
    g = gloss.get(slug)
    if g and g.get(lang):
        return g[lang]
    # Why: 用語集に無いページは slug を英語風に整形していたため、日本語・ポルトガル語のページに
    # 「Bjj Grip Fighting」のような英語が出ていた。行き先ページの h1（その言語）を使う
    h1 = page_h1(slug, lang)
    if h1:
        return h1
    if g and g.get("en"):
        return g["en"]
    return slug.replace("-", " ").title()


def build_main(old_main: str, d: dict, lang: str, slug: str, gone: set[str], gloss: dict,
               video: str | None, errs: list[str]) -> str:
    h = HEADINGS[lang]
    kind = d["kind"]
    # Why: 題名の上には古い型の飾り（空のバッジ・帯の札・2つ目のナビ・閉じていない div や article）と
    # 書き直す前の長い題名のパンくずが残っていた。目印のコメントだけ残し、パンくずは今の題名から作り直す
    old_pre = old_main[: old_main.find("<h1")]
    marks = [c for c in re.findall(r"<!--[\s\S]*?-->", old_pre) if c != MARKER]
    crumb = f'<div class="breadcrumb"><a href="index.html">BJJ Wiki</a> › {esc(d["h1"])}</div>'
    pre = "".join(m + "\n" for m in marks) + crumb + "\n"
    parts = [pre, MARKER, f"\n<h1>{esc(d['h1'])}</h1>",
             f'\n<p class="v2-lede">{inline(d["lede"], lang, gone, errs)}</p>']
    if video:
        # Why figure: normalize_layout.py は yt-wrap を本文の下へ動かす。動画は冒頭の1文の直下に置きたい
        parts.append(
            f'\n<figure class="v2-video"><div class="v2-frame">'
            f'<iframe src="https://www.youtube.com/embed/{video}?rel=0&amp;modestbranding=1" '
            f'title="{attr(d["h1"])}" width="560" height="315" loading="lazy" '
            f'allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture" '
            f'allowfullscreen></iframe></div></figure>')
    for s in d["sections"]:
        role = s["role"]
        head = h[role]
        if role == "next" and kind in NEXT_HEADINGS:
            head = NEXT_HEADINGS[kind][lang]
        parts.append(f'\n<h2>{esc(head)}</h2>')
        if role == "people":
            # Why: 選手ごとに id を付け、旧個別ページから来た人が名前で探せるようにする
            lis = "".join(f'\n<li id="{attr(x["id"])}"><strong>{esc(x["name"])}</strong><br>{inline(x["line"], lang, gone, errs)}</li>'
                          for x in s["items"])
            parts.append(f'\n<ul class="v2-list v2-people">{lis}\n</ul>')
        elif "items" in s:
            tag = LIST_ROLES.get(role, "ul")
            lis = "".join(f"\n<li>{inline(x, lang, gone, errs)}</li>" for x in s["items"])
            parts.append(f'\n<{tag} class="v2-list">{lis}\n</{tag}>')
        for p in s.get("paras", []):
            parts.append(f"\n<p>{inline(p, lang, gone, errs)}</p>")
        # 掘り下げ記事が同じ言語にあるときだけ、その見出しを案内する。
        if role == "mistakes":
            issue = f"second-look/{slug}"
            title = page_h1(issue, lang)
            if title:
                parts.append(f'\n<p><a href="{issue}.html">Second Look · {esc(title)}</a></p>')
        if role == "mistakes" and kind in REVIEW_KINDS and lang in REVIEW_TEXT:
            parts.append(review_block(lang, slug))
    faq = d.get("faq", [])
    if faq:
        qs = "".join(f'\n<div class="faq"><div class="faq-q">{esc(q["q"])}</div><p>{inline(q["a"], lang, gone, errs)}</p></div>'
                     for q in faq)
        parts.append(f'\n<div class="wb-faq">\n<h2>{h["faq"]}</h2>{qs}\n</div>')
    rel = d.get("related", [])
    if rel:
        links = "".join(f'\n<a href="{r}.html">{esc(related_label(r, lang, gloss))}</a>' for r in rel)
        parts.append(f'\n<div class="wb-related">\n<h2>{h["related"]}</h2>\n<div>{links}\n</div>\n</div>')
    if review_page(kind, lang):
        bottom = BOTTOM_RE.search(old_main)
        parts.append("\n" + (bottom.group(0).strip() if bottom else BOTTOM_CTA[lang]))
        parts.append("\n" + FLOAT_OPTOUT)
        return '<main id="main">\n' + "".join(parts) + "\n</main>"
    # 日本語の局面2ページだけに限定した導線試験。既存の登録案内・追従ボタンは維持。
    # 英語の既存実験や他言語・他ページの生成には触れない。
    if lang == "ja" and slug in {"closed-guard", "half-guard"} and kind == "position":
        ref = f"wiki_dy_ja_{slug.replace('-', '_')}"
        parts.append(
            '\n<!-- Dynamic Contextual CTA Banner (simulator) -->\n'
            '<div class="wb-cta">\n'
            '    <div><p>スパーリングシミュレーター（英語）</p></div>\n'
            f'    <a href="https://bjj-app.net/simulator?ref={ref}" '
            "onclick=\"window.gtag&&gtag('event','wiki_cta_click',{position:'dynamic_sim',lang:'ja'})\">"
            '登録なしで2局面を無料体験 →</a>\n'
            '  </div>'
        )
        bottom = BOTTOM_RE.search(old_main)
        if bottom:
            parts.append("\n" + bottom.group(0).strip())
        return '<main id="main">\n' + "".join(parts) + "\n</main>"
    # シミュレーターの案内と、その目印は今のまま残す
    # 残すのはシミュレーターの案内だけ（ほかの案内は simplify_pages.py が外す）
    cta = next((m for m in re.finditer(r"(?:<!--[^>]*-->\s*)?<div class=\"wb-cta\">[\s\S]*?</a>\s*</div>", old_main)
                if "/simulator?ref=wiki_dy_" in m.group(0)), None)
    if cta:
        parts.append("\n" + cta.group(0).strip())
    else:
        # シミュレーターの案内が無いページ（日本語・ポルトガル語）は、下の帯の案内を残す
        bottom = re.search(r"(?:<!-- z243-bottom-cta -->\s*)?<div class=\"z243-bottom-cta[^\"]*\">[\s\S]*?</a>\s*</div>", old_main)
        if bottom:
            parts.append("\n" + bottom.group(0).strip())
    if "<!-- z243-sim-optout -->" in old_main:
        parts.append("\n<!-- z243-sim-optout -->")
    return '<main id="main">\n' + "".join(parts) + "\n</main>"


def sub_meta(head: str, pattern: str, value: str) -> str:
    return re.sub(pattern, lambda m: m.group(1) + attr(value) + m.group(2), head, count=1)


def build_head(head: str, d: dict, lang: str, slug: str, video: str | None) -> str:
    t, desc = d["title"], d["description"]
    head = re.sub(r"<title>[^<]*</title>", f"<title>{esc(t)}</title>", head, count=1)
    for name in ("description",):
        head = sub_meta(head, rf'(<meta name="{name}" content=")[^"]*(")', desc)
    head = sub_meta(head, r'(<meta property="og:title" content=")[^"]*(")', t)
    head = sub_meta(head, r'(<meta property="og:description" content=")[^"]*(")', desc)
    head = sub_meta(head, r'(<meta property="og:image:alt" content=")[^"]*(")', t)
    head = sub_meta(head, r'(<meta name="twitter:title" content=")[^"]*(")', t)
    head = sub_meta(head, r'(<meta name="twitter:description" content=")[^"]*(")', desc)

    def fix_ld(m: re.Match) -> str:
        try:
            obj = json.loads(m.group(2))
        except json.JSONDecodeError:
            return m.group(0)
        typ = obj.get("@type")
        if typ == "Article":
            obj["headline"], obj["description"] = t, desc
        elif typ == "BreadcrumbList":
            items = obj.get("itemListElement", [])
            if items:
                items[-1]["name"] = d["h1"]
        elif typ == "VideoObject":
            obj["name"] = d["h1"]
            obj["description"] = desc
            if video:
                obj["embedUrl"] = f"https://www.youtube.com/embed/{video}"
                obj["thumbnailUrl"] = f"https://i.ytimg.com/vi/{video}/hqdefault.jpg"
        elif typ == "FAQPage":
            return ""  # 下で作り直す
        elif typ == "HowTo":
            # Why: 古い本文の手順が残ると、検索結果に書き直す前の文が出る。手順の節から作り直し、無ければ外す
            steps = next((s.get("items", []) for s in d["sections"] if s["role"] == "steps"), [])
            if not steps:
                return ""
            obj["name"], obj["description"] = d["h1"], desc
            obj["step"] = [{"@type": "HowToStep", "position": i, "text": plain(x)}
                           for i, x in enumerate(steps, 1)]
        else:
            return m.group(0)
        return m.group(1) + json.dumps(obj, ensure_ascii=False) + m.group(3)

    head = re.sub(r'(<script type="application/ld\+json">\s*)([\s\S]*?)(\s*</script>)', fix_ld, head)
    head = re.sub(r"\n\s*\n+", "\n", head)
    if video:
        if '"VideoObject"' in head:
            head = re.sub(r'(<meta property="og:video" content=")[^"]*(")',
                          lambda m: m.group(1) + f"https://www.youtube.com/embed/{video}" + m.group(2), head, count=1)
        else:
            # 動画の構造化データと og:video（check_videoobject_when_yt_embed / check_og_video_when_yt が見る）
            vo = {"@context": "https://schema.org", "@type": "VideoObject", "name": d["h1"], "description": desc,
                  "thumbnailUrl": f"https://i.ytimg.com/vi/{video}/hqdefault.jpg",
                  "uploadDate": "2026-12-17T00:00:00+09:00",
                  "embedUrl": f"https://www.youtube.com/embed/{video}", "inLanguage": lang}
            block = ("<!-- z260o-videoobject -->\n"
                     f'<script type="application/ld+json">{json.dumps(vo, ensure_ascii=False)}</script>\n'
                     f'<meta property="og:video" content="https://www.youtube.com/embed/{video}">\n'
                     '<meta property="og:video:type" content="text/html">\n'
                     '<meta property="og:video:width" content="560">\n'
                     '<meta property="og:video:height" content="315">\n')
            head = head.replace("</head>", block + "</head>", 1)
    faq = d.get("faq", [])
    if faq:
        ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": plain(q["a"])}}
            for q in faq]}
        block = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n'
        head = head.replace("</head>", block + "</head>", 1)
    return head


def page_video(html: str) -> str | None:
    m = re.search(r"youtube\.com/embed/([A-Za-z0-9_-]{6,})", html)
    return m.group(1) if m else None


def build_page(fp: Path, d: dict, gone: set[str], gloss: dict) -> tuple[str, list[str]]:
    lang, slug = fp.parent.name, fp.stem
    html = fp.read_text(encoding="utf-8")
    errs = validate(d, lang, slug, gone)
    video = d.get("video") or page_video(html)
    hi = html.find("<head>")
    he = html.find("</head>") + len("</head>")
    mi = html.find('<main id="main">')
    me = html.find("</main>") + len("</main>")
    if min(hi, mi) < 0 or he < len("</head>") or me < len("</main>"):
        return html, errs + ["page has no <head> or <main id=main>"]
    new_head = build_head(html[hi:he], d, lang, slug, video)
    new_main = build_main(html[mi:me], d, lang, slug, gone, gloss, video, errs)
    tail = html[me:]
    if review_page(d["kind"], lang):
        tail = FLOAT_RE.sub("", tail)
    return html[:hi] + new_head + html[he:mi] + new_main + tail, errs


def sources(only: list[str]) -> list[tuple[Path, Path]]:
    out = []
    for lang in LANGS:
        for js in sorted((SRC / lang).glob("*.json")) if (SRC / lang).exists() else []:
            key = f"{lang}/{js.stem}"
            if only and key not in only:
                continue
            out.append((js, REPO / lang / f"{js.stem}.html"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("pages", nargs="*", help="en/mount のように指定")
    a = ap.parse_args()
    gone, gloss = redirected(), glossary()
    bad = changed = 0
    pairs = sources(a.pages)
    for js, fp in pairs:
        d = json.loads(js.read_text(encoding="utf-8"))
        if not fp.exists():
            print(f"ERROR {js.relative_to(REPO)}: no page {fp.relative_to(REPO)}")
            bad += 1
            continue
        if fp.stem in gone:
            print(f"ERROR {js.relative_to(REPO)}: page is redirected")
            bad += 1
            continue
        old = fp.read_text(encoding="utf-8")
        new, errs = build_page(fp, d, gone, gloss)
        if errs:
            bad += 1
            print(f"ERROR {fp.relative_to(REPO)}: {'; '.join(errs)}")
            continue
        if new != old:
            changed += 1
            if a.apply:
                fp.write_text(new, encoding="utf-8")
            elif a.check:
                print(f"DRIFT {fp.relative_to(REPO)}: HTML differs from content/v2 (run build_v2.py --apply)")
    mode = "updated" if a.apply else "would update"
    print(f"content v2: {len(pairs)} pages, {mode}: {changed}, errors: {bad}")
    if a.check:
        return 1 if (bad or changed) else 0
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
