#!/usr/bin/env python3
"""
content_source/extract.py — 英語ページの「中身」だけを取り出して content/en/<slug>.json に置く

📖 これは何
  Wiki は英語・日本語・ポルトガル語を別々に AI で書いてきたため、同じページでも言語ごとに中身が違う。
  これからは英語を1つの元（source of truth）にして、ほかの言語はそこから作る。
  このスクリプトはその第一歩で、今の英語ページから「人が書いた中身」だけを取り出す。

  取り出すもの: タイトル・説明文・H1・本文（見出しごとの段落・リスト・表）・FAQ・動画・関連ページ
  取り出さないもの: ヘッダー・メニュー・案内ボタン・目次・ニュースレター・シェア・ギア案内など、
                   型紙（テンプレート）が毎回つけるもの

Why: 本文は飾り（インライン style・カードの div）を外し、p / ul / ol / table などの最小の HTML にする。
     飾りは型紙の仕事にして、元データは「何が書いてあるか」だけを持つ（引き算）。
     HTML ファイルはこのスクリプトでは1バイトも変えない。

Usage:
  python3 scripts/content_source/extract.py --write          # content/en/*.json を作り直す
  python3 scripts/content_source/extract.py --check          # 元データが今の HTML と合っているか（ずれたら exit 1）
  python3 scripts/content_source/extract.py --check --verbose
"""
from __future__ import annotations

import argparse
import hashlib
import html as htmllib
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from normalize_layout import SKIP_STEMS, Node, classify, parse, visible_text  # noqa: E402

LANG = "en"
SRC_DIR = REPO_ROOT / LANG
OUT_DIR = REPO_ROOT / "content" / LANG
SCHEMA_VERSION = 1

# 本文の中でも型紙がつける部品（元データには入れない）
TEMPLATE_CLASSES = {"page-summary", "page-meta", "meta", "inline-cta", "toc", "breadcrumb",
                    "reading-time", "last-updated", "cta-banner", "share-bar", "gear-box", "beehiiv-wrap",
                    "yt-search-btn"}
# 元データに残す最小のタグ。これ以外は外して中身だけ残す
KEEP_TAGS = {"p", "ul", "ol", "li", "strong", "em", "a", "table", "thead", "tbody", "tr", "th", "td",
             "h3", "h4", "blockquote", "code", "pre", "br"}
RENAME = {"b": "strong", "i": "em"}
SKIP_TEXT_TAGS = {"script", "style", "noscript", "template", "nav", "button", "form", "svg", "iframe"}
BLOCK_TAGS = {"p", "ul", "ol", "table", "h3", "h4", "blockquote", "pre"}
YT_RE = re.compile(r"youtube(?:-nocookie)?\.com/embed/([A-Za-z0-9_-]{11})")


def esc(s: str) -> str:
    return htmllib.escape(htmllib.unescape(s), quote=False)


def inline_html(raw: str, n: Node) -> str:
    """要素の中身を最小のタグだけ残した HTML にする（属性は a の href だけ）。"""
    out = []
    for c in n.children:
        if c.kind == "text":
            out.append(esc(raw[c.start:c.end]))
        elif c.kind != "el" or c.tag in ("script", "style", "svg", "button", "iframe", "img"):
            continue
        else:
            tag = RENAME.get(c.tag, c.tag)
            inner = inline_html(raw, c)
            if tag == "a":
                href = (c.attrs.get("href") or "").strip()
                out.append(f'<a href="{htmllib.escape(href)}">{inner}</a>' if href and inner.strip() else inner)
            elif tag == "br":
                out.append("<br>")
            elif tag in KEEP_TAGS and tag not in BLOCK_TAGS:
                out.append(f"<{tag}>{inner}</{tag}>" if inner.strip() else inner)
            else:
                out.append(inner)
    return re.sub(r"\s+", " ", "".join(out))


META_CLASSES = {"badge", "badges", "belt", "badge-cat", "badge-diff", "badge-belt"}


def take_meta(raw: str, n: Node, page: Page) -> bool:
    """分類バッジ・帯の色など、ページの属性。本文には入れず属性として持つ。"""
    cls = n.classes
    if not (cls & META_CLASSES):
        return False
    for d in [n] + [x for x in n.iter() if x.kind == "el"]:
        t = htmllib.unescape(visible_text(raw[d.start:d.end]))
        dc = d.classes
        belt = next((c[5:] for c in dc if c.startswith("belt-")), None)
        if belt:
            page.difficulty = page.difficulty or {"belt": None, "stars": None, "label": None}
            page.difficulty["belt"] = page.difficulty["belt"] or belt
        elif ("badge" in dc or "badge-cat" in dc) and "badge-diff" not in dc and "badge-belt" not in dc and t:
            if t not in page.category:
                page.category.append(t)
    return True


def difficulty(raw: str, n: Node) -> dict | None:
    """帯の色・星の数・難しさの言葉。帯の色と星は言語によらない値として持つ。"""
    seg = raw[n.start:n.end]
    belt = re.search(r'class="belt belt-([a-z]+)"', seg)
    stars = re.search(r'class="stars">([★☆]+)<', seg)
    label = re.search(r'class="diff-label">([^<]*)<', seg)
    if not (belt or stars):
        return None
    return {"belt": belt.group(1) if belt else None,
            "stars": stars.group(1).count("★") if stars else None,
            "label": htmllib.unescape(label.group(1).strip()) if label else None}


def block_html(raw: str, n: Node) -> str:
    tag = n.tag
    if tag in ("ul", "ol"):
        items = [inline_html(raw, li).strip() for li in n.children if li.kind == "el" and li.tag == "li"]
        items = [i for i in items if i]
        return f"<{tag}>" + "".join(f"<li>{i}</li>" for i in items) + f"</{tag}>" if items else ""
    if tag == "table":
        rows = []
        for tr in (d for d in n.iter() if d.kind == "el" and d.tag == "tr"):
            cells = [f"<{c.tag}>{inline_html(raw, c).strip()}</{c.tag}>"
                     for c in tr.children if c.kind == "el" and c.tag in ("th", "td")]
            if cells:
                rows.append("<tr>" + "".join(cells) + "</tr>")
        return "<table>" + "".join(rows) + "</table>" if rows else ""
    inner = inline_html(raw, n).strip()
    return f"<{tag}>{inner}</{tag}>" if inner else ""


class Page:
    def __init__(self, slug: str):
        self.slug = slug
        self.h1 = ""
        self.sections: list[dict] = [{"heading": None, "id": None, "blocks": []}]
        self.faq: list[dict] = []
        self.videos: list[str] = []
        self.related: list[str] = []
        self.difficulty: dict | None = None
        self.unanswered: list[str] = []
        self.category: list[str] = []

    def add_block(self, html: str):
        if html:
            self.sections[-1]["blocks"].append(html)

    def new_section(self, heading: str, sid: str | None):
        self.sections.append({"heading": heading, "id": sid, "blocks": []})


INLINE_TAGS = {"a", "strong", "b", "em", "i", "span", "code", "br", "small", "mark", "sup", "sub", "u"}
PROMO_RE = re.compile(r"weekly digest|newsletter|subscribe|instructionals from elite|bjj-app\.net|"
                      r"try (?:it )?free|download the app", re.I)
PROMO_MAX_CHARS = 400   # これより長い箱は本文とみなす（宣伝の箱は短い）
CARD_TITLE_MAX = 70     # 句点で終わらない短い1行は、カードの小見出しとして h4 にする


def _flush(buf: list[str], page: Page):
    html = re.sub(r"\s+", " ", "".join(buf)).strip()
    buf.clear()
    text = htmllib.unescape(re.sub(r"<[^>]+>", "", html)).strip()
    if not text or re.fullmatch(r"\d+\.?|```[a-z]*", text):
        return  # 手順の丸数字だけ・生成の残りかすは捨てる
    if len(text) <= CARD_TITLE_MAX and not re.search(r"[.!?。！？:：]$", text) and "<a " not in html:
        page.add_block(f"<h4>{html}</h4>")
    else:
        page.add_block(f"<p>{html}</p>")


def is_promo(raw: str, n: Node) -> bool:
    seg = raw[n.start:n.end]
    return len(visible_text(seg)) < PROMO_MAX_CHARS and bool(PROMO_RE.search(seg))


def walk_body(raw: str, n: Node, page: Page):
    """本文の木を上から順に歩き、見出しと段落ブロックを集める。
    文字と inline 要素（a / strong など）の続きは1つの段落にまとめる。"""
    buf: list[str] = []
    for c in n.children:
        if c.kind == "text":
            buf.append(esc(raw[c.start:c.end]))
            continue
        if c.kind != "el":
            continue
        cls = c.classes
        if c.tag in INLINE_TAGS and not (cls & (META_CLASSES | TEMPLATE_CLASSES)):
            tag = RENAME.get(c.tag, c.tag)
            inner = inline_html(raw, c)
            if tag == "a":
                href = (c.attrs.get("href") or "").strip()
                buf.append(f'<a href="{htmllib.escape(href)}">{inner}</a>' if href else inner)
            elif tag == "br":
                buf.append(" ")
            elif tag in ("strong", "em", "code"):
                buf.append(f"<{tag}>{inner}</{tag}>" if inner.strip() else inner)
            else:
                buf.append(inner)
            continue
        _flush(buf, page)
        if c.tag in ("script", "style", "noscript", "template", "nav", "button", "form", "svg"):
            continue
        if cls & TEMPLATE_CLASSES or c.attrs.get("id") == "toc":
            continue
        if take_meta(raw, c, page):
            continue
        if c.tag == "iframe":
            m = YT_RE.search(c.attrs.get("src") or "")
            if m and m.group(1) not in page.videos:
                page.videos.append(m.group(1))
            continue
        if c.tag == "h1":
            page.h1 = htmllib.unescape(visible_text(raw[c.start:c.end]))
            continue
        if c.tag == "h2":
            page.new_section(htmllib.unescape(visible_text(raw[c.start:c.end])), c.attrs.get("id"))
            continue
        if c.tag in BLOCK_TAGS:
            page.add_block(block_html(raw, c))
            continue
        if c.tag == "div" and ({"faq", "faq-section"} & cls) and walk_faq(raw, c, page):
            continue
        if "difficulty-bar" in cls:
            page.difficulty = difficulty(raw, c)
            continue
        if c.tag in ("div", "section", "aside") and count_h2(c) == 0 and is_promo(raw, c):
            continue
        walk_body(raw, c, page)
    _flush(buf, page)


def count_h2(n: Node) -> int:
    return sum(1 for d in n.iter() if d.kind == "el" and d.tag == "h2")


def _is_question(d: Node) -> bool:
    if "faq-q" in d.classes or d.tag in ("summary", "dt", "h3", "h4"):
        return True
    # <div><strong>問い</strong><p>答え</p></div> の形
    return d.tag in ("strong", "b") and d.parent is not None and d.parent.tag == "div"


def walk_faq(raw: str, n: Node, page: Page) -> bool:
    """FAQ を問いと答えの組にする。取れなければ False（本文として読む）。"""
    q = None
    q_node = None
    pairs = []
    for d in n.iter():
        if d.kind != "el" or d.tag in SKIP_TEXT_TAGS:
            continue
        if q_node is not None and _inside(d, q_node):
            continue
        if _is_question(d):
            if q:
                page.unanswered.append(q)
            q = re.sub(r"^Q[:：]\s*", "", htmllib.unescape(visible_text(raw[d.start:d.end])))
            q_node = d
        elif q and ("faq-a" in d.classes or d.tag in ("p", "dd")):
            if d.tag == "p" and _inside_class(d, n, "faq-a"):
                continue
            a = re.sub(r"^A[:：]\s*", "", inline_html(raw, d).strip())
            if a:
                pairs.append({"q": q, "a": a})
            q = None
            q_node = None
    if q:
        page.unanswered.append(q)
    page.faq.extend(pairs)
    return bool(pairs) or bool(page.unanswered)


def _inside(d: Node, anc: Node) -> bool:
    p = d.parent
    while p is not None:
        if p is anc:
            return True
        p = p.parent
    return False


def _inside_class(d: Node, stop: Node, cls: str) -> bool:
    p = d.parent
    while p is not None and p is not stop:
        if cls in p.classes:
            return True
        p = p.parent
    return False


def related_slugs(raw: str, n: Node) -> list[str]:
    out = []
    for d in n.iter():
        if d.kind == "el" and d.tag == "a":
            m = re.fullmatch(r"(?:\.\./en/|\./)?([a-z0-9-]+)\.html", (d.attrs.get("href") or "").strip())
            if m and m.group(1) not in out:
                out.append(m.group(1))
    return out


def dedupe_faq(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for f in items:
        key = (f["q"], f["a"])
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def jsonld_faq(raw: str) -> dict[str, str]:
    """FAQPage の構造化データにある問いと答え（画面に答えが出ていないページの補い用）。"""
    out = {}
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', raw, re.S):
        if "FAQPage" not in m.group(1):
            continue
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue
        for item in (data.get("mainEntity") or []) if isinstance(data, dict) else []:
            q = (item.get("name") or "").strip()
            a = ((item.get("acceptedAnswer") or {}).get("text") or "").strip()
            if q and a:
                out[q] = esc(a)
    return out


def meta(head: str, name: str, attr: str = "name") -> str:
    m = re.search(rf'<meta\s+{attr}="{name}"\s+content="([^"]*)"', head)
    return htmllib.unescape(m.group(1)) if m else ""


def find_main(root: Node) -> Node | None:
    for d in root.iter():
        if d.kind == "el" and d.tag == "main":
            return d
    return None


def extract(path: Path) -> dict | None:
    raw = path.read_text(encoding="utf-8")
    slug = path.stem
    low_head = raw[: raw.find("</head>")] if "</head>" in raw else raw[:5000]
    if 'http-equiv="refresh"' in low_head.lower():
        return None
    root = parse(raw)
    main = find_main(root)
    if main is None:
        return None
    page = Page(slug)
    for c in main.children:
        kind = classify(raw, c, slug)
        if kind == "body":
            wrap = Node("div", {}, 0, 0, None)
            wrap.children = [c]
            walk_body(raw, wrap, page)
        elif kind == "faq":
            if not walk_faq(raw, c, page):
                walk_body(raw, c, page)
        elif kind == "video":
            for d in c.iter():
                if d.kind == "el" and d.tag == "iframe":
                    m = YT_RE.search(d.attrs.get("src") or "")
                    if m and m.group(1) not in page.videos:
                        page.videos.append(m.group(1))
        elif kind == "related":
            for s in related_slugs(raw, c):
                if s not in page.related and s != slug:
                    page.related.append(s)
        # cta / newsletter / share / bottom / crosslinks / asset / drop_* は型紙が作るので取らない
    # 見出しだけで中身の無い節は落とさずに残す（どこが空かを見直しで使う）
    sections = [s for s in page.sections if s["heading"] or s["blocks"]]
    # 画面に問いだけ出ていて答えが抜けている FAQ は、構造化データの答えで補う（補った数を記録）
    filled = 0
    if page.unanswered:
        ld = jsonld_faq(raw)
        have = {f["q"] for f in page.faq}
        for q in page.unanswered:
            if q not in have and q in ld:
                page.faq.append({"q": q, "a": ld[q]})
                have.add(q)
                filled += 1
    title = re.search(r"<title>(.*?)</title>", raw, re.S)
    robots = meta(low_head, "robots")
    return {
        "schema": SCHEMA_VERSION,
        "slug": slug,
        "lang": LANG,
        "title": htmllib.unescape(title.group(1).strip()) if title else "",
        "description": meta(low_head, "description"),
        "noindex": "noindex" in robots.lower(),
        "h1": page.h1,
        "category": page.category,
        "difficulty": page.difficulty,
        "sections": sections,
        "faq": dedupe_faq(page.faq),
        "videos": page.videos,
        "related": page.related,
        "notes": {"faq_answers_from_jsonld": filled} if filled else {},
        "source_sha1": hashlib.sha1(raw.encode("utf-8")).hexdigest(),
    }


def _text_of(raw: str, n: Node, out: list[str]):
    for c in n.children:
        if c.kind == "text":
            out.append(raw[c.start:c.end])
        elif c.kind == "el" and c.tag not in SKIP_TEXT_TAGS:
            if c.classes & (TEMPLATE_CLASSES | META_CLASSES | {"difficulty-bar"}) or c.attrs.get("id") == "toc":
                continue
            if c.tag == "h2" and _is_video_label(raw, c):
                continue
            if c.tag in ("div", "section", "aside") and count_h2(c) == 0 and is_promo(raw, c):
                continue
            _text_of(raw, c, out)


def _is_video_label(raw: str, n: Node) -> bool:
    return "yt-label" in n.classes


def article_text(raw: str) -> str:
    """比較用: 今の HTML の本文のうち、元データに入るべき部分の見える文字（空白なし）。"""
    root = parse(raw)
    main = find_main(root)
    out: list[str] = []
    for c in main.children:
        kind = classify(raw, c, "")
        if kind not in ("body", "faq"):
            continue
        if c.kind == "text":
            out.append(raw[c.start:c.end])
        elif c.kind == "el" and c.tag not in SKIP_TEXT_TAGS:
            if c.classes & (TEMPLATE_CLASSES | META_CLASSES | {"difficulty-bar"}) or c.attrs.get("id") == "toc":
                continue
            wrap = Node("div", {}, 0, 0, None)
            wrap.children = [c]
            _text_of(raw, wrap, out)
    return re.sub(r"\s+", "", htmllib.unescape(visible_text(" ".join(out))))


def json_text(d: dict) -> str:
    parts = [d["h1"]]
    for s in d["sections"]:
        if s["heading"]:
            parts.append(s["heading"])
        parts.extend(s["blocks"])
    for f in d["faq"]:
        parts += [f["q"], f["a"]]
    return re.sub(r"\s+", "", htmllib.unescape(visible_text(" ".join(parts))))


def targets() -> list[Path]:
    return sorted(p for p in SRC_DIR.glob("*.html")
                  if p.stem not in SKIP_STEMS and not p.stem.startswith("_TEST"))


def coverage(src_text: str, got: str) -> float:
    """今の HTML の本文の文字のうち、元データに入っている割合（4文字ずつの並びで比べる）。"""
    if not src_text:
        return 1.0
    k = 4
    have = {got[i:i + k] for i in range(max(1, len(got) - k + 1))}
    grams = [src_text[i:i + k] for i in range(max(1, len(src_text) - k + 1))]
    return sum(g in have for g in grams) / len(grams)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--report", action="store_true", help="取り出し漏れの割合を全ページで出す")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--min-coverage", type=float, default=0.97)
    args = ap.parse_args()

    files = targets()
    made = skipped = drift = missing = 0
    low = []
    seen = set()
    for p in files:
        d = extract(p)
        if d is None:
            skipped += 1
            continue
        seen.add(d["slug"])
        out = OUT_DIR / f"{d['slug']}.json"
        text = json.dumps(d, ensure_ascii=False, indent=1) + "\n"
        if args.write:
            out.parent.mkdir(parents=True, exist_ok=True)
            if not out.exists() or out.read_text(encoding="utf-8") != text:
                out.write_text(text, encoding="utf-8")
            made += 1
        if args.check:
            if not out.exists():
                missing += 1
                if args.verbose:
                    print(f"missing: {out.relative_to(REPO_ROOT)}")
            elif out.read_text(encoding="utf-8") != text:
                drift += 1
                if args.verbose:
                    print(f"drift: {p.relative_to(REPO_ROOT)} は元データと違う（--write で取り直す）")
        if args.report:
            cov = coverage(article_text(p.read_text(encoding="utf-8")), json_text(d))
            if cov < args.min_coverage:
                low.append((cov, d["slug"]))
    extra = sorted(q.stem for q in OUT_DIR.glob("*.json") if q.stem not in seen) if OUT_DIR.exists() else []

    print(f"対象 {len(files)} / 元データ {len(seen)} / リダイレクト等で対象外 {skipped}")
    if args.write:
        print(f"書き出し {made} 件 → {OUT_DIR.relative_to(REPO_ROOT)}/")
    if args.report:
        print(f"取り出し率 {args.min_coverage:.0%} 未満: {len(low)} ページ")
        for cov, s in sorted(low)[:40]:
            print(f"  {cov:.1%} {s}")
    rc = 0
    if args.check:
        print(f"ずれ {drift} / 元データなし {missing} / HTML の無い元データ {len(extra)}")
        if extra and args.verbose:
            print("  " + ", ".join(extra[:20]))
        rc = 1 if (drift or missing or extra) else 0
    if args.report and low:
        rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
