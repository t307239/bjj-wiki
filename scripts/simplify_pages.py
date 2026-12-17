#!/usr/bin/env python3
"""
simplify_pages.py — 記事ページを白地1列の型に合わせて「引き算」する

📖 これは何
  normalize_layout.py で共通の枠に入れたあとの記事ページから、読むのに要らないものを外す。
  見た目（白地・1列・余白）は wiki-v2.css が受け持ち、このスクリプトは HTML 側を軽くする。

✂️ 外すもの（3言語とも）
  - シェアの帯・ニュースレター・おすすめギア・競技ルール/安全の案内・「Dig Deeper」
  - 題名の下のアプリ案内（inline-cta）・目次の箱・読了時間・動画カードの中の登録案内
  - アプリ案内は1ページ1つに減らす（局面ページはシミュレーター、ほかは下の帯）
  - <main> の中の style 属性（黒地用の色が直書きされている）。display:none だけは残す
  - h2/h3 の先頭の絵文字
✂️ 外すもの（英語だけ）
  - 過去の品質スコア用パッチが足した型の節（Common Mistakes in X など）と型の FAQ
    ただし外すと本文が SHORT_PAGE_WORDS 語を切るページは今の文章を残す（書き直すまで）

Why: 一度に全ページを変えても戻せるよう、元の HTML の文字列を切り貼りするだけにしている
     （normalize_layout.py と同じ。書き出し直すと check_*.py が誤検知する）。
     何度流しても同じ結果になる。<head> は theme-color の色だけ変える。

Usage:
  python3 scripts/simplify_pages.py --dry-run
  python3 scripts/simplify_pages.py --apply [--lang en] [files...]
  python3 scripts/simplify_pages.py --check        # 外し残しがあれば exit 1（CI 用）
  python3 scripts/simplify_pages.py --build-signatures   # 型の文章の一覧を作り直す
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import normalize_layout as nl  # noqa: E402

REPO_ROOT = nl.REPO_ROOT
SIG_FILE = REPO_ROOT / "scripts" / "content_source" / "filler_signatures.txt"

THIN_MIN_WORDS = 120        # 箱を外すと <main> がこれより短くなるページ（en/pt）は箱を残す
SHORT_PAGE_WORDS = 300       # 型の節を外したあと本文がこれより短くなるページは今の文章を残す
FILLER_SHARE = 0.7           # 節の文章のうち、型の文章がこれ以上なら節ごと外す
SIG_MIN_PAGES = 20           # 20ページ以上に同じ文がある＝型の文章
THEME_COLOR = "#ffffff"

# patch_quality_boost.py が足した節の見出し（英語のみ。日本語・ポルトガル語には足されていない）
TPL_HEADING = re.compile(r"^(Common Mistakes in|Training Tips for|Learning Progression for|Recommended Drills for|"
                         r"Competition Applications of|Key Concepts of|Overview of) (.+)$")
FAQ_TPL = re.compile(r"^(How long does it take to learn|Is .+ effective for beginners|How often should I drill|"
                     r"What positions connect to)", re.I)
DIG_DEEPER = ("dig deeper", "深掘り", "aprofunde-se")
DROP_CLASSES = {"inline-cta", "toc", "page-meta"}
LEAD_EMOJI = re.compile("^(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]+\\s*)+")


def text_of(raw: str, n) -> str:
    return nl.visible_text(raw[n.start:n.end])


def words(s: str) -> int:
    return len(s.split())


def norm_line(s: str, topic: str | None) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    if topic:
        s = s.replace(topic, "X")
    return s.lower()


def sig(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:16]


def lines_of(raw: str, sec) -> list[str]:
    """節の文章の単位（段落・箇条・小見出し）。入れ子の箱は中の単位だけ数える。"""
    out = []
    for d in sec.iter():
        if d.kind == "el" and d.tag in ("p", "li", "h3", "h4"):
            if any(a.tag in ("p", "li") for a in nl._ancestors(d, sec) if a is not sec):
                continue
            t = text_of(raw, d)
            if t:
                out.append(t)
    return out


def tpl_sections(raw: str, main):
    """型の見出しの節（h2 が1つだけの section/div）。(節, トピック名)"""
    for d in main.iter():
        if d.kind != "el" or d.tag not in ("section", "div"):
            continue
        h2s = [x for x in d.iter() if x.tag == "h2"]
        if len(h2s) != 1:
            continue
        m = TPL_HEADING.match(text_of(raw, h2s[0]))
        if m:
            yield d, m.group(2)


def load_sigs() -> set[str]:
    if not SIG_FILE.exists():
        return set()
    return {ln.strip() for ln in SIG_FILE.read_text().splitlines() if ln.strip() and not ln.startswith("#")}


def body_bounds(html: str):
    m = re.search(r"<body[^>]*>", html, re.I)
    end = html.rfind("</body>")
    if not m or end == -1:
        return None
    return m.end(), end


def find_main(root):
    return next((d for d in root.iter() if d.kind == "el" and d.tag == "main"), None)


def with_comments(main, node) -> int:
    """要素の直前にある説明コメント（<!-- Related Techniques ... -->）も一緒に消す。開始位置を返す。"""
    sibs = main.children
    i = sibs.index(node)
    start = node.start
    while i > 0 and sibs[i - 1].kind == "comment":
        i -= 1
        start = sibs[i].start
    return start


def add_class(tag_text: str, cls: str) -> str:
    m = re.search(r'\sclass="([^"]*)"', tag_text)
    if m:
        if cls in m.group(1).split():
            return tag_text
        return tag_text[: m.end(1)] + " " + cls + tag_text[m.end(1):]
    return re.sub(r"^<([a-zA-Z0-9]+)", lambda x: f'<{x.group(1)} class="{cls}"', tag_text, count=1)


def simplify(html: str, lang: str, slug: str, sigs: set[str]) -> tuple[str, dict]:
    new, st = _simplify(html, lang, slug, sigs, cut_blocks=True)
    if lang in ("en", "pt") and main_words(new) < THIN_MIN_WORDS:
        # Why: 本文がもともと短いページは、案内や横の箱を外すと check_thin_content_indexable（100語）に
        #      かかる。書き直すまでは箱を残し、色の直書きと絵文字だけ外す
        new, st = _simplify(html, lang, slug, sigs, cut_blocks=False)
        st["thin_kept"] = True
    return new, st


def main_words(html: str) -> int:
    m = re.search(r"<main[^>]*>([\s\S]*?)</main>", html)
    return len(nl.visible_text(m.group(1)).split()) if m else 0


def _simplify(html: str, lang: str, slug: str, sigs: set[str], cut_blocks: bool) -> tuple[str, dict]:
    st = {"removed": Counter(), "filler_kept_short": False, "thin_kept": False}
    bb = body_bounds(html)
    if not bb:
        return html, st
    b0, b1 = bb
    raw = html[b0:b1]
    root = nl.parse(raw)
    main = find_main(root)
    if main is None:
        return html, st

    cuts: list[tuple[int, int]] = []          # 消す範囲
    subs: list[tuple[int, int, str]] = []     # 置き換え
    is_sim = nl.SIM_PAGE_PROBE in raw or "/simulator?ref=wiki_dy_" in raw

    def cut(a: int, b: int, label: str):
        if not cut_blocks:
            return
        cuts.append((a, b))
        st["removed"][label] += 1

    kids = [c for c in main.children if c.kind == "el"]
    has_embed = any(nl.iframe_srcs(c) for c in kids if "yt-wrap" in c.classes or "yt-section" in c.classes)
    related_seen = False
    tail_kinds = {}
    for c in kids:
        kind = nl.classify(raw, c, slug)
        tail_kinds[id(c)] = kind
        cls = c.classes
        head = nl.first_heading(raw, c)
        if (DROP_CLASSES & cls) or c.attrs.get("id") == "toc":
            cut(with_comments(main, c), c.end, "chrome")
        elif kind in ("share", "newsletter", "crosslinks"):
            cut(with_comments(main, c), c.end, kind)
        elif kind == "related":
            # 関連リンクの箱は1つ（2つ目以降の「関連テクニック」「Dig Deeper」は外す）
            if related_seen:
                cut(with_comments(main, c), c.end, "dig_deeper" if any(h in head for h in DIG_DEEPER) else "related_dup")
            else:
                related_seen = True
        elif kind == "cta":
            seg = raw[c.start:c.end]
            if not (is_sim and "/simulator?ref=wiki_dy_" in seg):
                cut(with_comments(main, c), c.end, "cta")
        elif kind == "video":
            if has_embed and not nl.iframe_srcs(c):
                cut(with_comments(main, c), c.end, "video_search")  # 埋め込み動画があれば検索カードは要らない
                continue
            for a, b in nl.ugc_box_ranges(raw, c):
                cut(a, b, "ugc")
    # 案内は1つ: 本文下のシミュレーター案内があるページ（英語）は下の帯を外し、局面ページの目印を付ける。
    # Why: 目印があると normalize_layout.py が追従ボタンを外し、check_locale_parity も「意図して外した」と数える
    sim_kept = lang == "en" and any(
        tail_kinds[id(c)] == "cta" and "/simulator?ref=wiki_dy_" in raw[c.start:c.end] for c in kids)
    if sim_kept:
        for c in kids:
            if tail_kinds[id(c)] == "bottom":
                cut(with_comments(main, c), c.end, "bottom")
        if nl.SIM_OPTOUT_MARKER not in raw:
            at = raw.rfind("</main>", main.start, main.end)
            subs.append((at, at, nl.SIM_OPTOUT_MARKER + "\n"))
    # 型の節と型の FAQ（英語）
    if lang == "en":
        fill_cuts = []
        for sec, topic in tpl_sections(raw, main):
            ls = lines_of(raw, sec)
            tot = sum(words(x) for x in ls)
            hit = sum(words(x) for x in ls if sig(norm_line(x, topic)) in sigs)
            if tot and hit / tot >= FILLER_SHARE:
                fill_cuts.append((sec.start, sec.end, "tpl_section"))
        head_html = html[:b0]
        # Why: class 属性が2つ付いた要素（class="faq-item" class="wc-card-info"）があるので開始タグの文字で見る
        faq_items = [d for d in main.iter() if d.kind == "el" and 'class="faq-item"' in raw[d.start:d.stag_end]]
        by_parent: dict[int, list] = {}
        for it in faq_items:
            q = next((x for x in it.iter() if x.tag in ("h3", "h4", "summary")), None)
            qt = text_of(raw, q) if q is not None else ""
            if FAQ_TPL.match(qt) and qt[:40] not in head_html:
                by_parent.setdefault(id(it.parent), []).append(it)
        for items in by_parent.values():
            parent = items[0].parent
            all_items = [d for d in parent.children if d.kind == "el" and 'class="faq-item"' in raw[d.start:d.stag_end]]
            if len(items) == len(all_items) and parent is not main:
                fill_cuts.append((parent.start, parent.end, "tpl_faq"))
            else:
                fill_cuts.extend((it.start, it.end, "tpl_faq") for it in items)
        if fill_cuts:
            # 外したあとの本文の長さ（本文の箱と FAQ だけ数える）
            body_words = 0
            all_cuts = cuts + [(a, b) for a, b, _ in fill_cuts]
            for c in kids:
                if tail_kinds[id(c)] not in ("body", "faq"):
                    continue
                seg = raw[c.start:c.end]
                for a, b in sorted(all_cuts, reverse=True):
                    if c.start <= a and b <= c.end:
                        seg = seg[: a - c.start] + seg[b - c.start:]
                    elif a <= c.start and c.end <= b:
                        seg = ""
                        break
                body_words += words(nl.visible_text(seg))
            if body_words < SHORT_PAGE_WORDS:
                st["filler_kept_short"] = True
            else:
                for a, b, label in fill_cuts:
                    cut(a, b, label)

    def inside_cut(p: int) -> bool:
        return any(a <= p < b for a, b in cuts)
    inside_cut_early = inside_cut

    # style 属性と見出しの絵文字
    # Why: 絵文字を外すと同じ見出しが2つになるページがある（「❓ よくある質問」と「よくある質問」）。
    #      そのときは外さない（check_duplicate_faq_heading が重複を見る）
    h2_texts = Counter(text_of(raw, d).strip() for d in main.iter()
                       if d.kind == "el" and d.tag == "h2" and not inside_cut_early(d.start))
    for d in main.iter():
        if d.kind != "el" or inside_cut(d.start):
            continue
        stag = raw[d.start:d.stag_end]
        new = stag
        sm = re.search(r'\sstyle\s*=\s*"([^"]*)"', new) or re.search(r"\sstyle\s*=\s*'([^']*)'", new)
        if sm:
            keep = "display:none" if re.search(r"display\s*:\s*none", sm.group(1)) else ""
            new = new[: sm.start()] + (f' style="{keep}"' if keep else "") + new[sm.end():]
        in_cta = any("wb-cta" in (a.attrs.get("class") or "") or tail_kinds.get(id(a)) in ("cta", "bottom")
                     for a in nl._ancestors(d, main))
        if d.tag in ("h2", "h3") or (in_cta and d.tag in ("div", "p")):
            first = next((x for x in d.children), None)
            if first is not None and first.kind == "text":
                t = raw[first.start:first.end]
                lead = len(t) - len(t.lstrip())
                m = LEAD_EMOJI.match(t[lead:])
                stripped = text_of(raw, d)[len(m.group(0)):].strip() if m else ""
                if m and d.tag == "h2" and h2_texts.get(stripped):
                    m = None
                if m and m.end() < len(t) - lead:
                    subs.append((first.start + lead, first.start + lead + m.end(), ""))
                    st["removed"]["emoji"] += 1
        if new != stag:
            subs.append((d.start, d.stag_end, new))
            st["removed"]["style"] += 1

    # 見た目用の目印（関連リンクと最後の案内）
    for c in kids:
        if inside_cut(c.start):
            continue
        kind = tail_kinds[id(c)]
        mark = {"related": "wb-related", "cta": "wb-cta", "bottom": "wb-cta", "faq": "wb-faq"}.get(kind)
        if mark:
            idx = next((i for i, s in enumerate(subs) if s[0] == c.start), None)
            stag = subs[idx][2] if idx is not None else raw[c.start:c.stag_end]
            new = add_class(stag, mark)
            if new != stag:
                if idx is not None:
                    subs[idx] = (c.start, c.stag_end, new)
                else:
                    subs.append((c.start, c.stag_end, new))

    edits = [(a, b, "") for a, b in cuts] + [s for s in subs if not inside_cut(s[0])]
    # 範囲の重なりを除く（外側の削除を優先）
    edits.sort(key=lambda e: (e[0], -(e[1] - e[0])))
    merged = []
    for e in edits:
        if merged and e[0] < merged[-1][1]:
            continue
        merged.append(e)
    out = raw
    for a, b, rep in reversed(merged):
        # 消した行の改行だけが残らないよう、前の空白行も詰める
        if rep == "" and b - a > 0:
            while a > 0 and out[a - 1] in " \t":
                a -= 1
            if a > 0 and out[a - 1] == "\n" and b < len(out) and out[b] == "\n":
                a -= 1
        out = out[:a] + rep + out[b:]
    head = html[:b0]
    head = re.sub(r'(<meta name="theme-color" content=")[^"]*(")', r"\g<1>" + THEME_COLOR + r"\2", head, count=1)
    return head + out + html[b1:], st


def build_signatures() -> int:
    counts: Counter = Counter()
    for fp in nl.target_pages("en"):
        html = fp.read_text(encoding="utf-8")
        bb = body_bounds(html)
        if not bb:
            continue
        raw = html[bb[0]:bb[1]]
        root = nl.parse(raw)
        main = find_main(root)
        if main is None:
            continue
        seen = set()
        for sec, topic in tpl_sections(raw, main):
            for ln in lines_of(raw, sec):
                seen.add(sig(norm_line(ln, topic)))
        counts.update(seen)
    keep = sorted(s for s, c in counts.items() if c >= SIG_MIN_PAGES)
    SIG_FILE.write_text("# 型の節の文章（トピック名を X にして sha1 の先頭16桁）。simplify_pages.py --build-signatures で作る\n"
                        + "\n".join(keep) + "\n")
    print(f"signatures: {len(keep)} (from {len(counts)} lines)")
    return 0


BOTTOM_CTA_BLOCK = re.compile(r"(<!-- z\d{3,}-bottom-cta -->\s*)(<div[\s\S]*?</div>)(\s*\n)")


def restyle_bottom_cta(html: str) -> str:
    """記事以外のページ（一覧・シミュレーター・転送用の空ページなど）にあるアプリの案内も同じ形にそろえる。

    Why: check_locale_parity は z243-bottom-cta の文言が言語ごとに1種類であることを見る。
         記事だけ絵文字を外すと、記事以外のページとの差が「文言のずれ」として出る。
    """
    def fix(m: re.Match) -> str:
        block = m.group(2)
        block = re.sub(r'\sstyle\s*=\s*"[^"]*"', "", block)
        block = re.sub(r"(<div[^>]*>)\s*" + LEAD_EMOJI.pattern.lstrip("^"), r"\1", block)
        first = re.match(r"<div[^>]*>", block).group(0)
        block = add_class(first, "wb-cta") + block[len(first):]
        return m.group(1) + block + m.group(3)
    return BOTTOM_CTA_BLOCK.sub(fix, html)


# 白地にそろえるときの色の置き換え先（wiki-v2.css の :root と同じ値）
LIGHT_CARD = "#f5f5f7"
LIGHT_BORDER = "#e5e5ea"
LIGHT_TEXT = "#1d1d1f"
LIGHT_MUTED = "#6e6e73"
HEX_COLOR = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
DARK_GRADIENT = re.compile(r"linear-gradient\([^()]*(?:\([^()]*\)[^()]*)*\)")


def _rgb(hexcol: str) -> tuple[int, int, int]:
    h = hexcol[1:]
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def light_equivalent(hexcol: str) -> str:
    """暗い地の色を白地の色に置き換える。色みのある強調色（星の橙・ボタンの緑など）はそのまま。

    Why: 一覧やシミュレーターのページは色を style 属性や <style> に直書きしていて、
         wiki-v2.css の色の変数を変えても黒地のまま残る。明るさと彩度で役割を推し量って置き換える。
    """
    r, g, b = _rgb(hexcol)
    lightness = (r + g + b) / 3 / 255
    chroma = (max(r, g, b) - min(r, g, b)) / 255
    if hexcol.lower() in TOKENS:
        return hexcol            # ボタンの文字など。色つきの地の上で使われている
    if lightness < 0.11:
        return LIGHT_CARD        # 黒に近い地 → 薄い灰の面
    if lightness < 0.3 and chroma < 0.2:
        return LIGHT_BORDER      # 暗い灰（枠線・区切り）→ 細い線の色
    if lightness > 0.72 and chroma < 0.25:
        return LIGHT_TEXT        # 黒地の上の明るい文字 → 濃い文字
    if 0.3 <= lightness <= 0.72 and chroma < 0.15:
        return LIGHT_MUTED       # 灰色の補足文字
    return hexcol


TOKENS = ("#fff", "#ffffff", LIGHT_CARD, LIGHT_BORDER, LIGHT_TEXT, LIGHT_MUTED)
CSS_DECL = re.compile(r"([a-zA-Z-]+)(\s*:\s*)([^;\"'{}<>]*#[0-9a-fA-F]{3,6}[^;\"'{}<>]*)")


def light_for_property(prop: str, hexcol: str) -> str:
    """CSS の項目名がわかるときは、地の色か文字の色かで置き換え先を決める。"""
    if hexcol.lower() in TOKENS:
        return hexcol
    r, g, b = _rgb(hexcol)
    lightness = (r + g + b) / 3 / 255
    chroma = (max(r, g, b) - min(r, g, b)) / 255
    prop = prop.lower()
    if prop.startswith(("background", "border", "outline", "box-shadow")):
        if lightness < 0.11:
            return LIGHT_CARD
        if lightness < 0.3 and chroma < 0.2:
            return LIGHT_BORDER
        return hexcol            # 明るい地（白帯の札など）や色つきの地はそのまま
    if prop in ("color", "fill", "stroke", "caret-color"):
        if chroma < 0.25 and (lightness > 0.72 or lightness < 0.15):
            return LIGHT_TEXT    # 黒地の上の明るい文字も、明るい札の上の黒い文字も濃い文字に
        if 0.15 <= lightness <= 0.72 and chroma < 0.15:
            return LIGHT_MUTED
        return hexcol
    return light_equivalent(hexcol)


def _recolor_css(text: str) -> str:
    def decl(m: re.Match) -> str:
        prop, sep, val = m.group(1), m.group(2), m.group(3)
        if prop.lower().startswith("background"):
            val = DARK_GRADIENT.sub(_grad, val)
        return prop + sep + HEX_COLOR.sub(lambda c: light_for_property(prop, c.group(0)), val)
    # 項目名つきの色と、項目名のない色（JS の変数など）を1回の走査で置き換える（二重に置き換えない）
    out, pos = [], 0
    for m in CSS_DECL.finditer(text):
        out.append(HEX_COLOR.sub(lambda c: light_equivalent(c.group(0)), text[pos:m.start()]))
        out.append(decl(m))
        pos = m.end()
    out.append(HEX_COLOR.sub(lambda c: light_equivalent(c.group(0)), text[pos:]))
    return "".join(out)


def _grad(m: re.Match) -> str:
    cols = HEX_COLOR.findall(m.group(0))
    if cols and all(light_equivalent(c) in (LIGHT_CARD, LIGHT_BORDER) for c in cols):
        return LIGHT_CARD
    return m.group(0)


def recolor_dark(html: str) -> str:
    """記事以外のページの直書きの色を白地に合わせる（何度かけても同じ結果）。"""
    # 黒い地に白い文字の組（黒帯の札など）は意味のある黒なので、濃い文字色の地として残す
    html = re.sub(r"(background(?:-color)?\s*:\s*)(#[0-9a-fA-F]{3,6})(\s*;\s*color\s*:\s*#fff(?:fff)?\b)",
                  lambda m: m.group(1) + (LIGHT_TEXT if light_equivalent(m.group(2)) in (LIGHT_CARD, LIGHT_BORDER) else m.group(2)) + m.group(3),
                  html)
    head_end = html.find("</head>")
    # <head> は <style> の中だけ直す（theme-color は simplify 側で白にしている）
    head, body = (html[:head_end], html[head_end:]) if head_end != -1 else ("", html)
    head = re.sub(r"<style[^>]*>[\s\S]*?</style>", lambda m: _recolor_css(m.group(0)), head)
    return head + _recolor_css(body)


# ルート直下の独自スタイルのページ（wiki-v2.css を読まず、黒地の :root を直書きしている）
ROOT_PAGES = ("about.html", "privacy.html", "404.html", "athletes.html")
# 変数名ごとの白地の値（wiki-v2.css の :root と同じ）
ROOT_VARS = {"bg": "#ffffff", "surface": LIGHT_CARD, "card": LIGHT_CARD, "border": LIGHT_BORDER,
             "text": LIGHT_TEXT, "muted": LIGHT_MUTED, "accent": "#0071e3", "accent2": "#0071e3"}
ROOT_BLOCK = re.compile(r":root\{([^}]*)\}")


def restyle_root_page(html: str) -> str:
    """ルート直下のページを白地にする（何度かけても同じ結果）。

    Why: recolor_dark だけだと --bg が薄い灰になり、面（--surface）と地の区別が消える。
         変数は名前で役割がわかるので、名前ごとに白地の値へ置き換えてから残りの直書きの色を直す。
    """
    def fix_vars(m: re.Match) -> str:
        body = re.sub(r"--([a-zA-Z0-9-]+)\s*:\s*([^;]+)",
                      lambda d: f"--{d.group(1)}:{ROOT_VARS.get(d.group(1), d.group(2).strip())}", m.group(1))
        return ":root{" + body + "}"
    return recolor_dark(ROOT_BLOCK.sub(fix_vars, html, count=1))


# 日本語・ポルトガル語のページに残った英語の見出し（テンプレートや Gemini が英語のまま入れたもの）
# Why: 見出しは決まった言い回しなので、本文を書き直さなくても対訳で置き換えられる。
#      生成や毎日の追記のあとにも simplify が走るので、ここに置けば戻らない。
HEADING_JA = {
    "Grips &amp; Mechanics": "組み手と体の使い方", "White Belt Warnings": "白帯が気をつけること",
    "Drill Progressions": "段階的な練習", "When to Use &amp; Counters": "使う場面と相手の返し",
    "Technical Execution": "動き方", "Foundational Concepts": "基本の考え方",
    "Application in Sparring": "スパーリングでの使い方", "Setup": "準備", "Finishing": "仕上げ",
    "Execution": "動き方", "Understand Fundamentals": "基本を理解する",
    "Refine Under Pressure": "圧力の中で磨く", "Practice Drills": "ドリルで練習する",
    "Apply in Rolling": "スパーで使う", "Key Principles": "大事な原則", "Variations": "バリエーション",
    "Fundamentals": "基本", "Advanced Applications": "応用", "Related Articles": "関連記事",
    "Pro Tips": "上達のコツ", "Key Takeaways": "要点", "FAQ": "よくある質問",
}
LABEL_JA = {"WHEN TO ATTEMPT:": "使う場面:", "ATTEMPT WHEN TO:": "使う場面:", "PRIMARY COUNTERS:": "主な返し:"}
HEADING_PT = {
    "Grips &amp; Mechanics": "Pegadas e Mecânica", "White Belt Warnings": "Alertas para Faixa Branca",
    "Drill Progressions": "Progressão de Drills", "When to Use &amp; Counters": "Quando Usar e Contra-ataques",
    "Technical Execution": "Execução Técnica", "Foundational Concepts": "Conceitos Fundamentais",
    "Application in Sparring": "Aplicação no Sparring", "Setup": "Preparação", "Finishing": "Finalização",
    "Execution": "Execução", "Understand Fundamentals": "Entenda os Fundamentos",
    "Refine Under Pressure": "Refine Sob Pressão", "Practice Drills": "Pratique os Drills",
    "Apply in Rolling": "Aplique no Rola", "Key Principles": "Princípios-Chave", "Timing": "Tempo",
    "Related Articles": "Artigos Relacionados", "Related Guides": "Guias Relacionados",
    "Pro Tips": "Dicas Avançadas", "Key Takeaways": "Pontos-Chave", "Top Picks": "Melhores Escolhas",
    "Track Your BJJ Progress": "Registre Seu Progresso no BJJ",
}
LABEL_PT = {"WHEN TO ATTEMPT:": "Quando tentar:", "PRIMARY COUNTERS:": "Principais contra-ataques:"}
_HEAD_TAG = re.compile(r"(<(h[23])(?:\s[^>]*)?>)([^<]+)(</\2>)")
_LABEL_LI = re.compile(r"(<li>)([A-Z][A-Z ]+:)(</li>)")


def localize_headings(html: str, lang: str) -> str:
    """ja/pt の英語のままの見出し（h2/h3）と項目名（li）を対訳に置き換える（何度かけても同じ結果）。
    完全一致した文字列だけを置き換えるので、商品名などほかの英語には触れない。
    """
    heads = {"ja": HEADING_JA, "pt": HEADING_PT}.get(lang)
    if not heads:
        return html
    labels = LABEL_JA if lang == "ja" else LABEL_PT
    html = _HEAD_TAG.sub(lambda m: m.group(1) + heads.get(m.group(3).strip(), m.group(3)) + m.group(4), html)
    return _LABEL_LI.sub(lambda m: m.group(1) + labels.get(m.group(2), m.group(2)) + m.group(3), html)


def all_lang_html() -> list[Path]:
    return [fp for lang in nl.LANGS for fp in sorted((REPO_ROOT / lang).glob("*.html"))]


def main_cli() -> int:
    ap = argparse.ArgumentParser(description="記事ページを白地1列の型に合わせて引き算する")
    ap.add_argument("--lang", choices=nl.LANGS)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--build-signatures", action="store_true")
    ap.add_argument("files", nargs="*", type=Path)
    a = ap.parse_args()
    if a.build_signatures:
        return build_signatures()
    sigs = load_sigs()
    pages = [p.resolve() for p in a.files if nl.eligible(p.resolve())] if a.files else nl.target_pages(a.lang)
    changed, kept_short, total = [], 0, Counter()
    for fp in pages:
        html = fp.read_text(encoding="utf-8")
        new, st = simplify(html, fp.parent.name, fp.stem, sigs)
        kept_short += st["filler_kept_short"]
        if new == html:
            continue
        changed.append(fp)
        total.update(st["removed"])
        if a.apply:
            fp.write_text(new, encoding="utf-8")
    # 記事以外も含めてアプリの案内の見た目をそろえる（ファイル指定のときはそのファイルだけ）
    extra = [p.resolve() for p in a.files] if a.files else [p for p in all_lang_html() if not a.lang or p.parent.name == a.lang]
    for fp in extra:
        html = fp.read_text(encoding="utf-8")
        new = localize_headings(restyle_bottom_cta(html), fp.parent.name)
        if not nl.eligible(fp) and "http-equiv=\"refresh\"" not in html:
            new = recolor_dark(new)
        if new == html:
            continue
        if fp not in changed:
            changed.append(fp)
        total["bottom_restyle"] += 1
        if a.apply:
            fp.write_text(new, encoding="utf-8")
    # ルート直下のページ（言語やファイルの指定がないときだけ）
    if not a.files and not a.lang:
        for name in ROOT_PAGES:
            fp = REPO_ROOT / name
            if not fp.exists():
                continue
            html = fp.read_text(encoding="utf-8")
            new = restyle_root_page(html)
            if new == html:
                continue
            changed.append(fp)
            total["root_restyle"] += 1
            if a.apply:
                fp.write_text(new, encoding="utf-8")
    if a.check:
        print(f"simplify check: {len(pages)} pages, {len(changed)} not simplified")
        for fp in changed[:20]:
            print("  ", fp.relative_to(REPO_ROOT))
        return 1 if changed else 0
    mode = "updated" if a.apply else "would update"
    print(f"{mode}: {len(changed)} / {len(pages)} pages; short pages kept as is: {kept_short}")
    print("removed:", dict(sorted(total.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main_cli())
