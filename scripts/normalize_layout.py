#!/usr/bin/env python3
"""
normalize_layout.py — 全 Wiki ページを1つのレイアウト（ページの枠）にそろえる

📖 これは何
  Wiki のページは何本もの生成・パッチスクリプトが継ぎ足して作ってきたため、
  - 途中の余分な </div> で本文の枠（.container / <main>）が閉じ、後半の節が画面の全幅に出る
  - ヘッダーが2つ（header と nav.nav）、関連動画・ニュースレター・アプリ案内が2つずつ
  - FAQ・関連リンク・動画・案内の並び順がページごとにばらばら
  という崩れが約3,400ページにあった。このスクリプトは各ページの本文を切り出し、
  templates/archetypes/technique.html.j2 と同じ「枠」に入れ直す。

🧱 枠（全ページ共通）
  <body>
    GTM noscript / skip-link / 読了バー
    <div class="container">
      <header>ロゴ・言語切替</header>
      <nav class="site-menu">ホーム・A-Z・スキルツリー・ニュース・選手</nav>
      <main id="main">
        本文（元の順番のまま。上のボタン・目次もここ）
        関連動画 → 案内（シミュレーター等） → FAQ → 関連リンク → 競技・安全・ギア
        → シェア → ニュースレター → 下の帯（z243-bottom-cta）
      </main>
      <footer>…</footer>
    </div>
    トップへ戻る / 追従ボタン（z243-float-cta） / script・style

Why: 元の HTML の文字列をそのまま切り出して並べ替える（BeautifulSoup で書き出し直さない）。
     書き出し直すと属性の引用符や & の表記が全ページで変わり、正規表現で HTML を読む
     check_*.py が誤検知するため。<head> は1バイトも変えない。

安全策:
  - 何度流しても同じ結果（2回目は0件）
  - 本文の文字が減るのは「同じ案内・同じニュースレターの重複」を消したときだけ。
    想定外に 3% 超減ったページは書き込まずに報告する
  - リダイレクト用ページ・noindex の固定ページ・特殊ページ（index など）は触らない

Usage:
  python3 scripts/normalize_layout.py --dry-run            # 件数だけ
  python3 scripts/normalize_layout.py --apply              # 全ページ
  python3 scripts/normalize_layout.py --apply --lang en --limit 20
  python3 scripts/normalize_layout.py --check              # 崩れが残っていれば exit 1（CI 用）
"""
from __future__ import annotations

import argparse
import html as htmllib
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from locales import LANG_ALT, LANGS  # noqa: E402  言語の一覧は data/locales.json

REPO_ROOT = Path(__file__).resolve().parent.parent

# 一覧・固定・対話ページは独自レイアウトなので対象外
SKIP_STEMS = {
    "index", "techniques-az", "athletes", "athletes-az", "compare", "newsletter",
    "404", "about", "privacy", "news", "skill-tree", "sparring-simulator", "technique-map",
}

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "source", "track", "wbr", "param", "keygen"}
# <p> が開いているときにこれらが始まると、ブラウザは <p> を閉じる
P_CLOSERS = {"address", "article", "aside", "blockquote", "details", "div", "dl",
             "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3",
             "h4", "h5", "h6", "header", "hr", "main", "menu", "nav", "ol", "p", "pre",
             "section", "table", "ul"}

# Why: 12/17 にニュースのページをやめてトップへ転送にしたので、メニューから外した
MENU = {
    "en": [("index.html", "Home"), ("techniques-az.html", "A-Z Index"),
           ("skill-tree.html", "Skill Tree"), ("athletes.html", "Athletes")],
    "ja": [("index.html", "ホーム"), ("techniques-az.html", "技一覧"),
           ("skill-tree.html", "スキルツリー"), ("athletes.html", "選手")],
    "pt": [("index.html", "Início"), ("techniques-az.html", "Índice A-Z"),
           ("skill-tree.html", "Árvore de Habilidades"), ("athletes.html", "Atletas")],
    "es": [("index.html", "Inicio"), ("techniques-az.html", "Índice A-Z"),
           ("skill-tree.html", "Árbol de habilidades"), ("athletes.html", "Atletas")],
}
MENU_ARIA = {"en": "Site menu", "ja": "サイトメニュー", "pt": "Menu do site", "es": "Menú del sitio"}


def _load_menu_from_messages() -> None:
    """templates/messages/{lang}.yml の nav.menu を正とする（テンプレートと同じ文言にするため）。
    PyYAML が無い環境では上の既定値を使う。"""
    try:
        import yaml  # type: ignore
    except ImportError:
        return
    for lc in LANGS:
        fp = REPO_ROOT / "templates" / "messages" / f"{lc}.yml"
        try:
            menu = (yaml.safe_load(fp.read_text(encoding="utf-8")) or {}).get("nav", {}).get("menu") or {}
        except (OSError, yaml.YAMLError):
            continue
        items = [(i["href"], i["label"]) for i in menu.get("items", []) if "href" in i and "label" in i]
        if items:
            MENU[lc] = items
        if menu.get("aria"):
            MENU_ARIA[lc] = menu["aria"]


_load_menu_from_messages()
SKIP_TEXT = {"en": "Skip to content", "ja": "コンテンツへスキップ", "pt": "Pular para o conteúdo", "es": "Saltar al contenido"}
FLAG = {"en": "🇺🇸 EN", "ja": "🇯🇵 JA", "pt": "🇧🇷 PT", "es": "🇪🇸 ES"}
FOOTER = {
    "en": ("BJJ Wiki — The free BJJ technique encyclopedia", "Privacy Policy"),
    "ja": ("BJJ Wiki — 無料の柔術技術百科事典", "プライバシーポリシー"),
    "pt": ("BJJ Wiki — A enciclopédia gratuita de técnicas de BJJ", "Política de Privacidade"),
    "es": ("BJJ Wiki: la enciclopedia gratuita de técnicas de BJJ", "Política de privacidad"),
}

# 末尾ブロックの並び（本文のあと）。アプリの案内は1つだけ、ページのいちばん最後に置く（白地1列の型）
TAIL_ORDER = ["video", "faq", "related", "crosslinks", "share", "newsletter", "cta", "bottom"]

# ─── 題名の下の要約の箱 ───
# Why: 読者が最初の数行で「このページで何がわかるか」をつかめるように（競合 BJJ More と同じ作り）。
#      文章は各ページの meta description（検索結果に出る説明文）をそのまま使う。新しく文を作らない。
SUMMARY_LABEL = {"en": "In short", "ja": "要点", "pt": "Em resumo", "es": "En resumen"}
SUMMARY_MIN_CHARS = 50       # これより短い説明文は要約として弱いので箱を出さない
SUMMARY_DUP_PROBE = 50       # 説明文の先頭がこの文字数ぶん本文にすでにあれば、同じ文を2回見せない
# 検索向けの決まり文句だけの説明文（「〜の完全ガイド。BJJ Wiki で解説」「レベル243向け」等）は
# 要約にならないので箱を出さない。途中で切れた説明文（… で終わる）も出さない。
SUMMARY_BOILERPLATE_RE = re.compile(r"BJJ Wiki|\b(level|nível)\s*\d+|レベル\s*\d+|すべての側面", re.I)
JA_CHAR_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")

# ─── フッターの Instagram ───
INSTAGRAM_URL = "https://www.instagram.com/bjj_app/"
INSTAGRAM_LINK = (f'<p style="margin-top:8px"><a href="{INSTAGRAM_URL}" target="_blank" '
                  f'rel="noopener noreferrer" style="color:var(--muted)">Instagram @bjj_app</a></p>')

# ─── 英語の局面ページ（PR #5 でシミュレーターへの案内を入れたページ）───
# Why: 本文の下にアプリの宣伝が5つ（動画カード内の登録リンク・案内の帯・下の帯・追従ボタン…）
#      並んでいた。読み終えた人に出す案内をシミュレーター1つにそろえる。題名の下のボタン
#      （wiki_in_）と、すでにある本文下のボタン（wiki_dy_）の行き先は変えない。
SIM_PAGE_PROBE = "/simulator?ref=wiki_in_"
SIM_OPTOUT_MARKER = "<!-- z243-sim-optout -->"   # patch_funnel_cta / check_locale_parity が読む目印
APP_REF_RE = re.compile(r"[^a-z0-9_]")


def sim_dynamic_cta(slug: str) -> str:
    """本文下のシミュレーター案内。templates/archetypes/technique.html.j2 と同じ HTML。

    Why: ボタンの地は --accent2（明るい灰色）なので文字は暗い色にする。白文字だと読めなかった。"""
    ref = ("wiki_dy_" + APP_REF_RE.sub("_", slug.lower().replace("-", "_")))[:50]
    return (
        "<!-- Dynamic Contextual CTA Banner (simulator) -->\n"
        '<div style="background:var(--card,#18181b);border:1px solid rgba(233,69,96,0.3);border-radius:12px;'
        'padding:20px 24px;margin:32px 0;display:flex;align-items:center;justify-content:space-between;gap:16px;'
        'flex-wrap:wrap">\n'
        "    <div>\n"
        '      <p style="margin:0 0 4px;font-size:.95rem;font-weight:700;color:#e2e2ee">'
        "🧠 They react. What's your next move?</p>\n"
        '      <p style="margin:0;font-size:.82rem;color:#7a7a9a">'
        "Play real sparring situations and pick your move. 2 free, no signup.</p>\n"
        "    </div>\n"
        f'    <a href="https://bjj-app.net/simulator?ref={ref}" target="_blank" rel="noopener noreferrer" '
        "onclick=\"window.gtag&&gtag('event','wiki_cta_click',{position:'dynamic_sim',lang:'en'})\" "
        'style="flex-shrink:0;background:var(--accent2,#e94560);color:#1c1c1e;padding:10px 20px;border-radius:8px;'
        'text-decoration:none;font-size:.85rem;font-weight:700;white-space:nowrap">Try the Simulator →</a>\n'
        "  </div>"
    )


def page_description(head: str) -> str:
    m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', head, re.I)
    return htmllib.unescape(m.group(1)).strip() if m else ""


def summary_box(lang: str, desc: str, body_text: str) -> str | None:
    """要約の箱の HTML。作れないページ（説明文が無い・短い・本文と同じ・言語違い）は None。"""
    desc = re.sub(r"\s+", " ", desc)
    if len(desc) < SUMMARY_MIN_CHARS:
        return None
    if (lang == "ja") != bool(JA_CHAR_RE.search(desc)):
        return None  # 日本語ページに英語の説明文が入っている等。違う言語の要約は出さない
    if SUMMARY_BOILERPLATE_RE.search(desc) or desc.endswith(("...", "…")):
        return None
    probe = desc[:SUMMARY_DUP_PROBE].lower()
    if probe in body_text.lower():
        return None
    return (f'<div class="page-summary"><p class="page-summary-label">{SUMMARY_LABEL[lang]}</p>'
            f"<p>{htmllib.escape(desc, quote=False)}</p></div>")


def ugc_box_ranges(raw: str, n: Node) -> list[tuple[int, int]]:
    """動画カードの中の「先生の動画 URL を BJJ App に保存」の小さな箱の位置（局面ページだけ消す）。"""
    out = []
    for d in n.iter():
        if d.kind != "el" or d.tag != "a" or not re.search(r"page=[\w-]+-ugc\b", d.attrs.get("href") or ""):
            continue
        box = d.parent
        while box is not None and box is not n and box.tag != "div":
            box = box.parent
        if box is None or box is n or not box.closed or len(visible_text(raw[box.start:box.end])) > 200:
            continue
        a = box.start
        while a > n.start and raw[a - 1] in " \t":
            a -= 1
        if a > n.start and raw[a - 1] == "\n":
            a -= 1
        out.append((a, box.end))
    return out

VIDEO_HEADINGS = ("related video", "関連動画", "vídeo relacionado", "video relacionado", "video tutorials")
FAQ_HEADINGS = ("faq", "frequently asked", "more questions", "common bjj problems", "よくある質問",
                "もっと質問", "よくある悩み", "perguntas frequentes", "mais perguntas",
                "problemas comuns no bjj", "preguntas frecuentes")
RELATED_HEADINGS = ("related techniques", "関連テクニック", "técnicas relacionadas", "related guides",
                    "関連ガイド", "guias relacionados", "related articles", "関連記事",
                    "artigos relacionados", "dig deeper", "深掘り", "aprofunde-se",
                    "related pages", "関連ページ", "páginas relacionadas")  # 後ろ3つ: content_v2 の見出し
NEWSLETTER_WORDS = ("newsletter", "ニュースレター")
RELATED_CLASSES = {"related-section", "athletes-section", "related", "related-links", "cross-links"}
CTA_CLASSES = {"cta-banner", "app-cta-wrap", "app-cta", "cta", "cta-box", "skill-cta"}


# ─────────────────────────────── 文字位置つきの木 ───────────────────────────────

class Node:
    __slots__ = ("tag", "attrs", "start", "stag_end", "end", "closed", "children", "parent", "kind", "text",
                 "suffix")

    def __init__(self, tag, attrs, start, stag_end, parent, kind="el"):
        self.tag, self.attrs, self.start, self.stag_end = tag, attrs, start, stag_end
        self.end, self.closed, self.children, self.parent, self.kind = stag_end, False, [], parent, kind
        self.text = ""
        self.suffix = None

    @property
    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def iter(self):
        for c in self.children:
            yield c
            yield from c.iter()


class OffsetParser(HTMLParser):
    """ブラウザと同じように「閉じタグは同名の開いている要素まで閉じる・無ければ無視」で木を作る。
    各要素の元の文字位置を持つので、元の文字列をそのまま切り出せる。"""

    def __init__(self, raw: str):
        super().__init__(convert_charrefs=False)
        self.raw = raw
        self.line_starts = [0]
        for m in re.finditer("\n", raw):
            self.line_starts.append(m.end())
        self.root = Node("#root", {}, 0, 0, None)
        self.stack = [self.root]

    def _pos(self) -> int:
        line, col = self.getpos()
        return self.line_starts[line - 1] + col

    def _close(self, node: Node, end: int, explicit: bool):
        node.end, node.closed = end, explicit

    def handle_starttag(self, tag, attrs):
        start = self._pos()
        text = self.get_starttag_text() or ""
        stag_end = start + len(text)
        if tag in P_CLOSERS:
            # ボタン範囲内で開いている <p> を閉じる（ブラウザの暗黙の </p>）
            for i in range(len(self.stack) - 1, 0, -1):
                if self.stack[i].tag == "p":
                    while len(self.stack) > i:
                        self._close(self.stack.pop(), start, False)
                    break
                if self.stack[i].tag in ("button", "div", "section", "main", "article", "li", "td"):
                    break
        node = Node(tag, {k: (v or "") for k, v in attrs}, start, stag_end, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag in VOID:
            node.closed = True
        else:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        start = self._pos()
        text = self.get_starttag_text() or ""
        node = Node(tag, {k: (v or "") for k, v in attrs}, start, start + len(text), self.stack[-1])
        node.closed = True
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        start = self._pos()
        gt = self.raw.find(">", start)
        end = gt + 1 if gt != -1 else len(self.raw)
        names = [n.tag for n in self.stack]
        if tag not in names[1:]:
            return  # 対応する開きタグが無い閉じタグ（ブラウザも無視する）
        while True:
            n = self.stack.pop()
            if n.tag == tag:
                self._close(n, end, True)
                break
            self._close(n, start, False)

    def handle_data(self, data):
        if not data.strip() or self.stack[-1].tag in ("script", "style"):
            return
        start = self._pos()
        node = Node("#text", {}, start, start + len(data), self.stack[-1], kind="text")
        node.closed = True
        self.stack[-1].children.append(node)

    def handle_entityref(self, name):
        self.handle_data("&" + name + ";")

    def handle_charref(self, name):
        self.handle_data("&#" + name + ";")

    def handle_comment(self, data):
        start = self._pos()
        end = self.raw.find("-->", start)
        end = end + 3 if end != -1 else len(self.raw)
        node = Node("#comment", {}, start, end, self.stack[-1], kind="comment")
        node.end, node.closed, node.text = end, True, data
        self.stack[-1].children.append(node)

    def close_all(self):
        self.close()
        while len(self.stack) > 1:
            self._close(self.stack.pop(), len(self.raw), False)


def parse(raw: str) -> Node:
    p = OffsetParser(raw)
    p.feed(raw)
    p.close_all()
    return p.root


# ─────────────────────────────── ブロックの判定 ───────────────────────────────

def slice_of(raw: str, n: Node) -> str:
    s = raw[n.start:n.end]
    if n.kind == "text":
        return s.strip()  # 前後の改行は並べ直しのたびに増えるので落とす
    if n.suffix is not None:
        return s + n.suffix
    if n.kind == "el" and not n.closed and n.tag not in VOID:
        s += f"</{n.tag}>"  # 元は外側の閉じタグで暗黙に閉じていた。移動しても形が崩れないよう閉じる
    return s


def visible_text(html: str) -> str:
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    html = re.sub(r"<!--.*?-->", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def chars(html: str) -> int:
    """見える文字の数（空白は数えない）。並べ替えで空白の入り方が変わっても比べられるように。"""
    return len(re.sub(r"\s+", "", visible_text(html)))


def first_heading(raw: str, n: Node) -> str:
    if n.tag in ("h2", "h3"):
        return visible_text(raw[n.start:n.end]).lower()
    for d in n.iter():
        if d.tag in ("h2", "h3", "h4"):
            return visible_text(raw[d.start:d.end]).lower()
    return ""


def links(raw: str, n: Node) -> list[str]:
    return [d.attrs.get("href", "") for d in ([n] + list(n.iter())) if d.tag == "a"]


def count_tag(n: Node, tag: str) -> int:
    return sum(1 for d in n.iter() if d.tag == tag)


def is_lang_switch(raw: str, n: Node, slug: str) -> bool:
    hrefs = [h for h in links(raw, n) if h]
    return bool(hrefs) and all(re.fullmatch(r"(\.\./)?(" + LANG_ALT + ")/" + re.escape(slug) + r"\.html", h) for h in hrefs)


def classify(raw: str, n: Node, slug: str) -> str:
    """ブロックの種類を返す。末尾の並びに入らないものは 'body'（元の順番のまま）。"""
    if n.kind == "comment":
        return "comment"
    if n.kind == "text":
        # 文章生成の残りかす（```html という囲み記号）が本文にそのまま出ているものは消す
        if re.fullmatch(r"\s*```[a-z]*\s*", raw[n.start:n.end]):
            return "drop_junk"
        return "body"
    cls = n.classes
    if n.tag in ("script", "style", "link", "noscript", "template"):
        return "asset"
    if n.tag == "nav" and ({"nav", "site-menu"} & cls):
        return "drop_nav"  # 2つ目のヘッダー（ロゴ＋メニュー＋言語）。共通ヘッダーに統合
    if n.tag in ("div", "nav") and ({"lang-switch", "lang-links", "lang-nav"} & cls) and is_lang_switch(raw, n, slug):
        return "drop_nav"
    if n.tag == "div" and "z243-bottom-cta" in cls:
        return "bottom"
    if n.tag == "div" and "share-bar" in cls:
        return "share"
    if n.tag not in ("div", "section", "aside", "details", "h2", "h3"):
        return "body"
    if "inline-cta" in cls or n.attrs.get("id") in ("toc",) or "toc" in cls:
        return "body"
    # 本文の大きな入れ物（h2 が2つ以上ある）は本文
    if count_tag(n, "h2") >= 2:
        return "body"
    head = first_heading(raw, n)
    seg = raw[n.start:n.end]
    low = seg.lower()
    text = visible_text(seg)
    if {"yt-wrap", "yt-section"} & cls:
        return "video"
    if n.tag == "div" and "yt-search-btn" in low and count_tag(n, "h2") == 0 and len(text) < 600:
        return "video"  # 「YouTube で探す」カード（見出しは埋め込み動画の側にある）
    if "beehiiv-wrap" in cls or (len(text) < 400 and ("beehiiv.com" in low or any(w in head for w in NEWSLETTER_WORDS))):
        return "newsletter"
    if n.tag in ("div", "section") and any(h in head for h in FAQ_HEADINGS):
        return "faq"
    if "faq-section" in cls or n.attrs.get("id") == "faq":
        return "faq"
    if (RELATED_CLASSES & cls) or (n.tag in ("div", "section") and any(h in head for h in RELATED_HEADINGS)):
        return "related"
    if "wc-section-box" in cls and any(h in head for h in RELATED_HEADINGS):
        return "related"
    if {"gear-box", "yoga-box"} & cls:
        return "crosslinks"
    if len(text) < 300 and "ibjjf-rules.html" in low and "adcc-rules.html" in low:
        return "crosslinks"
    if len(text) < 300 and "bjj-injury-prevention.html" in low and "bjj-warm-up-routine.html" in low:
        return "crosslinks"
    hrefs = [h for h in links(raw, n) if h and not h.startswith("#")]
    if (n.tag == "div" and hrefs and len(text) < 260 and len(hrefs) <= 2
            and all("bjj-app.net" in h for h in hrefs)
            and ((CTA_CLASSES & cls) or "-dynamic" in low or "wiki_dy_" in low or "simulator" in low)):
        return "cta"
    if n.tag in ("h2", "h3") and any(h in head for h in VIDEO_HEADINGS):
        return "video_heading"
    if n.tag in ("h2", "h3") and any(h in head for h in RELATED_HEADINGS):
        return "related_heading"
    return "body"


def cta_rank(raw: str, n: Node) -> int:
    low = raw[n.start:n.end].lower()
    if "/simulator" in low:
        return 0
    if "-dynamic" in low or "wiki_dy_" in low:
        return 1
    if "cta-banner" in n.classes:
        return 2
    return 3


def crosslink_type(raw: str, n: Node) -> str:
    low = raw[n.start:n.end].lower()
    for c in ("gear-box", "yoga-box"):
        if c in n.classes:
            return c
    if "ibjjf-rules.html" in low:
        return "competition"
    return "safety"


def iframe_srcs(n: Node) -> tuple:
    return tuple(sorted(d.attrs.get("src", "").split("?")[0] for d in n.iter() if d.tag == "iframe"))


# ─────────────────────────────── 組み立て ───────────────────────────────

class Unit:
    """並べ替えの単位。前に付くコメント（マーカー）と要素を一緒に動かす。"""

    def __init__(self, kind: str, nodes: list[Node], html: str | None = None):
        self.kind, self.nodes, self.html = kind, nodes, html

    @property
    def main(self) -> Node:
        return self.nodes[-1]


def is_wrapper(c: Node) -> bool:
    return c.kind == "el" and (c.tag == "main" or (c.tag == "div" and "container" in c.classes))


def is_landmark(c: Node, allow_header: bool = True) -> bool:
    """ページの骨組みにあたる要素。箱の中に入り込んでいたら外へ出す。"""
    if c.kind == "comment":
        return "z243-float-cta" in c.text or "z243-bottom-cta" in c.text
    if c.kind != "el":
        return False
    return (is_wrapper(c) or c.tag == "footer" or (allow_header and c.tag == "header")
            or (c.tag == "nav" and ({"nav", "site-menu"} & c.classes))
            or c.attrs.get("id") in ("back-to-top", "z243-float")
            or (c.tag == "div" and "z243-bottom-cta" in c.classes))


def find_landmark(n: Node, through_closed: bool = False) -> Node | None:
    # 閉じた箱の中の <header> は記事内の見出し枠のこともあるので、閉じ忘れの箱の中だけ骨組みとみなす
    for c in n.children:
        if is_landmark(c, allow_header=not through_closed):
            return c
        if c.kind == "el" and c.tag not in VOID and c.children:
            hit = find_landmark(c, through_closed or c.closed)
            if hit is not None:
                return hit
    return None


def flatten(n: Node, out: list[Node]):
    flatten_list(n.children, out)


def flatten_list(nodes: list[Node], out: list[Node]):
    for c in nodes:
        if is_wrapper(c):
            flatten(c, out)
            continue
        lm = find_landmark(c, c.closed) if (c.kind == "el" and c.tag not in VOID and c.children) else None
        if lm is None:
            out.append(c)
            continue
        # 箱（例: 余分な </div> のせいで <main> の外に出た節）がフッターなどを飲み込んでいる。
        # 骨組みの手前で箱を閉じ、骨組みから後ろは外に出して並べ直す
        chain, p = [], lm.parent
        while p is not c:
            chain.append(p)
            p = p.parent
        chain.append(c)
        cut = Node(c.tag, c.attrs, c.start, c.stag_end, c.parent)
        cut.end, cut.closed = lm.start, True
        cut.suffix = "".join(f"</{x.tag}>" for x in chain)
        cut.children = [x for x in c.children if x.start < lm.start]
        out.append(cut)
        hoisted, x = [], lm
        while x is not c:
            sibs = x.parent.children
            hoisted.extend(sibs[sibs.index(x) + (0 if x is lm else 1):])
            x = x.parent
        flatten_list(hoisted, out)


def demote_card_headings(raw: str, n: Node) -> list[tuple[int, int, str]]:
    """節の見出し（h2）の下にあるカードの見出しまで h2 になっていると、目次が
    「よくある間違い / 焦りすぎ / 力任せ…」と細切れになる。カードの中の h2 を h3 にする。
    本文の入れ物（h2 が直下に並ぶもの）は触らない。"""
    h2s = [d for d in n.iter() if d.tag == "h2"]
    if len(h2s) < 2:
        return []
    edits = []
    for h in h2s[1:]:
        if h.parent is n:
            continue
        edits.append((h.start + 1, h.start + 3, "h3"))  # "<h2" の h2 部分
        if h.closed:
            close_at = raw.rfind("</h2", h.start, h.end)
            if close_at != -1:
                edits.append((close_at + 2, close_at + 4, "h3"))
    return edits


def _ancestors(n: Node, stop: Node):
    x = n.parent
    while x is not None:
        yield x
        if x is stop:
            return
        x = x.parent


def build_header(lang: str, slug: str) -> str:
    links_html = []
    for lc in LANGS:
        if not (REPO_ROOT / lc / f"{slug}.html").exists():
            continue
        cur = ' class="active" aria-current="page"' if lc == lang else ""
        links_html.append(f'<a href="../{lc}/{slug}.html"{cur}>{FLAG[lc]}</a>')
    menu = "".join(f'<a href="{href}">{label}</a>' for href, label in MENU[lang])
    return (
        "  <header>\n"
        f'    <a href="../{lang}/index.html" class="logo">🥋 BJJ Wiki</a>\n'
        f'    <nav class="lang-nav">{"".join(links_html)}</nav>\n'
        "  </header>\n"
        f'  <nav class="site-menu" aria-label="{MENU_ARIA[lang]}">{menu}</nav>'
    )


def build_footer(lang: str) -> str:
    tag, priv = FOOTER[lang]
    return (f"<footer>\n  <p>{tag}</p>\n  <p style=\"margin-top:8px\"><a href=\"../privacy.html\" "
            f"style=\"color:var(--muted)\">{priv}</a></p>\n</footer>")


def normalize(html: str, lang: str, slug: str) -> tuple[str, dict]:
    """1ページを共通の枠に入れ直す。戻り値: (新しい HTML, 内訳)

    Why: 箱からはみ出した節を外へ出すと、2回目に初めて正しく分類できるページがある
    （約10ページ）。変わらなくなるまで（最大3回）繰り返し、何度流しても同じ結果にする。"""
    total: dict = {"dropped": [], "dropped_chars": 0, "added_chars": 0}
    cur = html
    for _ in range(3):
        nxt, st = normalize_once(cur, lang, slug)
        if "skipped" in st:
            return cur, st
        if nxt == cur:
            break
        if cur is not html:
            # 2回目以降に作り直した共通ヘッダー・メニューは1回目で数えたので数え直さない
            shell = [(d, c) for d, c in st["drop_log"] if d in ("header", "nav")]
            st["dropped"] = [d for d in st["dropped"] if d not in ("header", "nav")]
            st["dropped_chars"] -= sum(c for _, c in shell)
            st["added_chars"] = 0
        total["dropped"] += st["dropped"]
        total["dropped_chars"] += st["dropped_chars"]
        total["added_chars"] += st["added_chars"]
        cur = nxt
    return cur, total


def normalize_once(html: str, lang: str, slug: str) -> tuple[str, dict]:
    m = re.search(r"<body[^>]*>", html, re.I)
    end = html.rfind("</body>")
    if not m or end == -1:
        return html, {"skipped": "no body"}
    prefix, raw, suffix = html[: m.end()], html[m.end():end], html[end:]
    root = parse(raw)

    flat: list[Node] = []
    flatten(root, flat)

    pre, shell_progress, header, footers, back_top, floats, assets = [], [], None, [], [], [], []
    skip_link = None
    units: list[Unit] = []
    pending_comments: list[Node] = []
    stats = {"dropped": [], "drop_log": [], "dropped_chars": 0, "added_chars": 0}

    def drop(label: str, nodes) -> None:
        c = sum(chars(raw[x.start:x.end]) for x in nodes)
        stats["dropped"].append(label)
        stats["drop_log"].append((label, c))
        stats["dropped_chars"] += c
    seen_content = False
    # simplify_pages.py が題名の下のボタン（wiki_in_）を外したあとも局面ページとして扱う
    is_sim = lang == "en" and (SIM_PAGE_PROBE in raw or SIM_OPTOUT_MARKER in raw)

    for n in flat:
        if n.kind == "comment":
            txt = n.text.strip()
            if txt == "z243-sim-optout":
                continue  # 毎回 </main> の直前に置き直す
            if "z243-float-cta" in txt:
                if not is_sim:
                    floats.append(n)
            elif not seen_content and "Google Tag Manager" in txt:
                pre.append(n)
            else:
                pending_comments.append(n)
            continue
        cls = n.classes
        if n.tag == "noscript" and not seen_content:
            pre.append(n)
            continue
        if n.tag == "a" and "skip-link" in cls:
            if skip_link is None:
                skip_link = n
            else:
                drop("skip_dup", [n])
            continue
        if n.tag == "div" and (n.attrs.get("id") in ("read-progress", "progressBar") or "progress-bar" in cls):
            shell_progress.append(n)
            continue
        if n.tag == "header" and header is None:
            header = n
            drop("header", [n])  # 共通ヘッダーで作り直す
            pending_comments = []
            continue
        if n.tag == "footer":
            if footers:
                drop("footer_dup", [n])
            footers.append(n)
            continue
        if n.tag == "button" and (n.attrs.get("id") in ("back-to-top", "backToTop")):
            back_top.append(n)
            continue
        if n.tag == "div" and n.attrs.get("id") == "z243-float":
            if is_sim:
                drop("float_sim", [n])
            else:
                floats.append(n)
            continue
        kind = classify(raw, n, slug)
        if kind == "asset" and is_sim and n.tag in ("script", "style"):
            seg = raw[n.start:n.end]
            if "z243_float_dismissed" in seg or ("@keyframes slideUp" in seg and len(seg) < 200):
                drop("float_sim", [n])  # 追従ボタン専用の script/style
                continue
        if kind == "asset":
            assets.extend(pending_comments + [n]) if n.tag in ("script", "style", "link", "template") else assets.append(n)
            if n.tag in ("script", "style", "link", "template"):
                pending_comments = []
            continue
        if kind == "drop_junk":
            drop("code_fence", [n])
            continue
        if kind == "drop_nav":
            drop("nav", [n])
            pending_comments = []
            continue
        seen_content = True
        units.append(Unit(kind, pending_comments + [n]))
        pending_comments = []
    trailing_comments = pending_comments

    # 見出しと中身の2つ組（「関連動画」h2 + カード、「関連テクニック」h2 + リスト）を1つにする
    merged: list[Unit] = []
    i = 0
    while i < len(units):
        u = units[i]
        if u.kind in ("video_heading", "related_heading") and i + 1 < len(units):
            nxt = units[i + 1]
            seg = raw[nxt.main.start:nxt.main.end].lower()
            if u.kind == "video_heading" and ("yt-search-btn" in seg or "youtube.com/results" in seg or "<iframe" in seg):
                merged.append(Unit("video_pair", u.nodes + nxt.nodes))
                i += 2
                continue
            if u.kind == "related_heading" and nxt.main.tag in ("ul", "ol", "div"):
                merged.append(Unit("related", u.nodes + nxt.nodes))
                i += 2
                continue
        if u.kind in ("video_heading", "related_heading"):
            u.kind = "body"
        merged.append(u)
        i += 1
    units = merged

    # 重複をまとめる
    has_embed = any(u.kind == "video" and iframe_srcs(u.main) for u in units)
    kept: list[Unit] = []
    seen_iframes, seen_cross, related_sets = set(), set(), []
    best_cta = min((cta_rank(raw, u.main) for u in units if u.kind == "cta"), default=None)
    cta_kept = newsletter_kept = share_kept = False
    for u in units:
        k = u.kind
        if k == "video":
            src = iframe_srcs(u.main)
            if src and src in seen_iframes:
                drop("video_dup", u.nodes); continue
            seen_iframes.add(src)
        elif k == "video_pair":
            if has_embed:
                # 埋め込み動画があるときは「関連動画」の見出しを重ねず、検索カードだけ残す
                drop("video_heading_dup", [x for x in u.nodes if x.tag in ("h2", "h3")])
                u = Unit("video", [x for x in u.nodes if x.tag not in ("h2", "h3")])
            else:
                u = Unit("video", u.nodes)
        elif k == "cta" and is_sim:
            seg = raw[u.main.start:u.main.end]
            if cta_kept or "/simulator?ref=wiki_dy_" not in seg:
                drop("cta_sim", u.nodes); continue
            cta_kept = True
        elif k == "bottom" and is_sim:
            drop("bottom_sim", u.nodes); continue
        elif k == "cta":
            if cta_kept or cta_rank(raw, u.main) != best_cta:
                drop("cta_dup", u.nodes); continue
            cta_kept = True
        elif k == "newsletter":
            if newsletter_kept:
                drop("newsletter_dup", u.nodes); continue
            newsletter_kept = True
        elif k == "share":
            if share_kept:
                drop("share_dup", u.nodes); continue
            share_kept = True
        elif k == "crosslinks":
            t = crosslink_type(raw, u.main)
            if t in seen_cross:
                drop("crosslinks_dup", u.nodes); continue
            seen_cross.add(t)
        elif k == "related":
            hs = set(links(raw, u.main))
            if hs and any(hs <= prev for prev in related_sets):
                drop("related_dup", u.nodes); continue
            related_sets.append(hs)
        kept.append(u)
    if is_sim and not cta_kept:
        block = sim_dynamic_cta(slug)
        stats["added_chars"] += chars(block)
        kept.append(Unit("cta", [], html=block))
    # 埋め込みより前に検索カードがあった場合も、埋め込みを先にする
    kept.sort(key=lambda u: (0 if u.kind != "video" else (0 if iframe_srcs(u.main) else 1)) if u.kind == "video" else 0)

    body_units = [u for u in kept if u.kind not in TAIL_ORDER]
    tail_units = sorted((u for u in kept if u.kind in TAIL_ORDER),
                        key=lambda u: TAIL_ORDER.index(u.kind))
    # 並べ替えは安定ソート（同じ種類の中では元の順番）
    video_units = [u for u in tail_units if u.kind == "video"]
    video_units.sort(key=lambda u: 0 if iframe_srcs(u.main) else 1)
    tail_units = video_units + [u for u in tail_units if u.kind != "video"]

    def emit(u: Unit) -> str:
        if u.html is not None:
            return u.html
        parts = []
        for n in u.nodes:
            s = slice_of(raw, n)
            if n.kind == "el":
                cuts = ugc_box_ranges(raw, n) if is_sim else []
                edits = [e for e in demote_card_headings(raw, n)
                         if not any(a <= e[0] < b for a, b in cuts)]
                for a, b in cuts:
                    drop("ugc_sim", [])
                    stats["dropped_chars"] += chars(raw[a:b])
                    stats["drop_log"][-1] = ("ugc_sim", chars(raw[a:b]))
                    edits.append((a, b, ""))
                for a, b, rep in sorted(edits, reverse=True):
                    s = s[: a - n.start] + rep + s[b - n.start:]
            parts.append(s)
        return "\n".join(parts)

    # 題名の下の要約の箱（h1 の直後。h1 が飾りの箱 .hero の中にあるときは箱の直後）
    summary_html = None
    if 'class="page-summary"' not in raw:
        summary_html = summary_box(lang, page_description(prefix), visible_text(raw))
    body_parts = []
    placed = summary_html is None
    for u in body_units:
        s = emit(u)
        if not placed and u.html is None:
            h1 = next((d for n in u.nodes if n.kind == "el"
                       for d in ([n] + list(n.iter())) if d.kind == "el" and d.tag == "h1"), None)
            if h1 is not None:
                inside_hero = h1 is not u.main and any(
                    "hero" in a.classes for a in _ancestors(h1, u.main))
                close = s.find("</h1>")
                if inside_hero or close == -1:
                    s = s + "\n" + summary_html
                else:
                    s = s[: close + 5] + "\n" + summary_html + s[close + 5:]
                stats["added_chars"] += chars(summary_html)
                placed = True
        body_parts.append(s)

    lang_ = lang
    out = ["\n"]
    for n in pre:
        out.append(slice_of(raw, n) + "\n")
    if skip_link is not None:
        out.append(slice_of(raw, skip_link))
    else:
        added = f'<a class="skip-link" href="#main">{SKIP_TEXT[lang_]}</a>'
        stats["added_chars"] += chars(added)
        out.append(added)
    out.append("\n")
    for n in shell_progress[:1]:
        out.append(slice_of(raw, n) + "\n")
    out.append('<div class="container">\n')
    hdr = build_header(lang_, slug)
    stats["added_chars"] += chars(hdr)
    out.append(hdr + "\n")
    out.append('<main id="main">\n')
    out.append("\n".join(body_parts))
    out.append("\n")
    out.append("\n".join(emit(u) for u in tail_units))
    if is_sim:
        out.append("\n" + SIM_OPTOUT_MARKER)
    out.append("\n</main>\n")
    if footers:
        ftr = slice_of(raw, footers[0])
    else:
        ftr = build_footer(lang_)
        stats["added_chars"] += chars(ftr)
    if "instagram.com/bjj_app" not in ftr:
        at = ftr.rfind("</footer>")
        line = ftr.rfind("\n", 0, at) + 1
        if ftr[line:at].strip():
            ftr = ftr[:at] + "\n    " + INSTAGRAM_LINK + "\n" + ftr[at:]  # </footer> が行の途中にある
        else:
            ftr = ftr[:line] + "    " + INSTAGRAM_LINK + "\n" + ftr[line:]
        stats["added_chars"] += chars(INSTAGRAM_LINK)
    out.append(ftr)
    out.append("\n</div>\n")
    # 枠の外に置くもの（トップへ戻る・追従ボタン・script/style）は元の順番のまま。
    # Why: 追従ボタンの直後にはそれ専用の style/script があり、check_locale_parity は
    # マーカーから最初の })();</script> までを1つの塊として比べている。
    outside = sorted(back_top[:1] + floats + assets + trailing_comments, key=lambda n: n.start)
    for n in outside:
        out.append(slice_of(raw, n) + ("" if n.kind == "comment" and "z243-float-cta" in n.text else "\n"))
    new_body = "".join(out)

    return prefix + new_body + suffix, stats


# ─────────────────────────────── 検査 ───────────────────────────────

def escaped_h2(body_raw: str) -> list[str]:
    """枠（.container か <main>）の外にある h2 の見出し。崩れの目印。"""
    root = parse(body_raw)
    out = []
    for d in root.iter():
        if d.tag != "h2":
            continue
        p, inside = d.parent, False
        while p is not None and p.tag != "#root":
            if p.tag == "main" or (p.tag == "div" and "container" in p.classes):
                inside = True
                break
            p = p.parent
        if not inside:
            out.append(visible_text(body_raw[d.start:d.end])[:40])
    return out


def layout_problems(html: str) -> list[str]:
    m = re.search(r"<body[^>]*>", html, re.I)
    end = html.rfind("</body>")
    if not m or end == -1:
        return []
    raw = html[m.end():end]
    probs = [f"h2 outside main: {h}" for h in escaped_h2(raw)]
    if raw.count('class="site-menu"') != 1:
        probs.append("site-menu missing")
    return probs


def eligible(fp: Path) -> bool:
    """作り直してよいページか。一覧・固定ページ・リダイレクト用ページは触らない。"""
    if fp.parent.name not in LANGS or fp.stem in SKIP_STEMS or fp.stem.startswith("_"):
        return False
    text = fp.read_text(encoding="utf-8", errors="ignore")
    return 'http-equiv="refresh"' not in text[:6000] and "<h1" in text


def target_pages(lang: str | None) -> list[Path]:
    return [fp for lc in ([lang] if lang else LANGS)
            for fp in sorted((REPO_ROOT / lc).glob("*.html")) if eligible(fp)]


def main() -> int:
    ap = argparse.ArgumentParser(description="Wiki ページを共通レイアウトにそろえる")
    ap.add_argument("--lang", choices=LANGS)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true", help="崩れが残っていれば exit 1")
    ap.add_argument("--max-text-loss", type=float, default=0.5, help="重複の削除以外で本文の文字がこれ以上(%%)変わるページは書き込まない")
    ap.add_argument("files", nargs="*", type=Path)
    a = ap.parse_args()

    pages = [p.resolve() for p in a.files if eligible(p.resolve())] if a.files else target_pages(a.lang)
    if a.limit:
        pages = pages[: a.limit]

    if a.check:
        bad = []
        for fp in pages:
            probs = layout_problems(fp.read_text(encoding="utf-8"))
            if probs:
                bad.append((fp, probs))
        print(f"layout check: {len(pages)} pages, {len(bad)} with problems")
        for fp, probs in bad[:20]:
            print(f"  {fp.relative_to(REPO_ROOT)}: {probs[:3]}")
        return 1 if bad else 0

    if not (a.apply or a.dry_run):
        print("--apply か --dry-run を付けてください", file=sys.stderr)
        return 1

    changed = held = 0
    drops: dict[str, int] = {}
    for fp in pages:
        html = fp.read_text(encoding="utf-8")
        lang = fp.parent.name
        new, st = normalize(html, lang, fp.stem)
        if new == html:
            continue
        # 消すと決めた重複・作り直すヘッダー以外で、本文の文字が減っていないか
        before, after = chars(html.split("<body", 1)[1]), chars(new.split("<body", 1)[1])
        unexpected = before - st["dropped_chars"] + st["added_chars"] - after
        loss = unexpected * 100 / max(before, 1)
        if abs(loss) > a.max_text_loss:
            held += 1
            print(f"HOLD {fp.relative_to(REPO_ROOT)}: unexpected text change {-loss:+.2f}% drops={st['dropped']}")
            continue
        for d in st["dropped"]:
            if d not in ("header",):
                drops[d] = drops.get(d, 0) + 1
        changed += 1
        if a.apply:
            fp.write_text(new, encoding="utf-8")
    mode = "updated" if a.apply else "would update"
    print(f"{mode}: {changed} / {len(pages)} pages, held: {held}")
    print("removed duplicates:", dict(sorted(drops.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
