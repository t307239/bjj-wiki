#!/usr/bin/env python3
"""柔術の技マップ（{lang}/technique-map.html）を作る。

Why: 技マップは「授業で習った技を書いて、日をあけて思い出す」ための画面。登録なしで誰でも使えるよう、
記録はブラウザ（localStorage）だけに残す静的なページにした。画面の中身は assets/technique-map/ の
app.js・app.css・data.js が描き、このスクリプトは Wiki の枠（head・ヘッダー・フッター）と、
技のページへの対応表（?add=slug で来たときの名前と出だし）を作る。

枠は同じ言語の skill-tree.html から取る（Wiki の共通の head とヘッダーをそのまま使うため）。
広告と右下の案内は、書く・思い出す画面の邪魔になるので外す。

言語は英語・日本語・ポルトガル語だけ（技マップのデータがこの3つ）。

  python3 scripts/content_v2/build_map.py --apply   書き込む
  python3 scripts/content_v2/build_map.py --check   ずれがあれば 1 で終わる（make verify）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hubs import MARKER, REPO, attr, esc, sub_meta  # noqa: E402

MAP_LANGS = ("en", "ja", "pt")
SLUG = "technique-map"
ASSETS = REPO / "assets" / SLUG
SITE = "https://wiki.bjj-app.net"
# 技マップの「技」にあたるページの種類（ポジションや考え方のページは対応させない）
TECH_KINDS = {"submission", "pass", "sweep", "escape", "takedown"}
# 技マップに同じ技がなく、ページからも決められないときの「どこから」の初期値（本人があとで選び直せる）
KIND_FROM = {"submission": "cg.b", "sweep": "cg.b", "pass": "og.t", "escape": "sc.b", "takedown": "stand.a"}
# Wiki のポジションのページ → 技マップのポジション。技のページの related に最初に出るポジションを
# 「どこから」にする。Why: 腕十字のページはマウントからの説明なのに、種類ごとの決め打ちだと
# クローズドガードが出て、読んだ直後に違う形が出ると信用を落とすため（Fable 12/21）。
# 技マップにない形（X ガード・50/50 など）は載せず、名前の一致か KIND_FROM に任せる。
POS_PAGE = {
    "closed-guard": "cg", "rubber-guard": "cg",
    "open-guard": "og", "sitting-guard": "og",
    "half-guard": "hg", "deep-half-guard": "hg", "quarter-guard": "hg", "lockdown": "hg", "z-guard": "hg",
    "butterfly-guard": "bf", "de-la-riva-guard": "dlr", "reverse-de-la-riva": "dlr",
    "spider-guard": "sp", "lasso-guard": "sp", "bjj-k-guard-guide": "kg",
    "side-control": "sc", "knee-on-belly": "kob", "mount": "m", "s-mount": "m", "modified-mount": "m",
    "north-south": "ns", "back-mount": "bk", "body-triangle": "bk", "seat-belt-control": "bk",
    "turtle-position": "tu", "front-headlock": "tu",
}
# ポジションの型ごとに、技の種類からどちら側の技かを決める。ガードでは極め・スイープ・
# エスケープ（ガードを保つ）は下、パスは上。押さえ込み・背中・亀では極めは上、エスケープは下。
GUARDS = {"cg", "og", "hg", "bf", "dlr", "sp", "kg", "slx"}
SIDE_GUARD = {"submission": "b", "sweep": "b", "pass": "t", "escape": "b"}
SIDE_TOP = {"submission": "t", "escape": "b"}
# パスとスイープの related には行き着く先（サイド・バックなど）も並ぶので、始まりになるガードだけを見る。
# 投げは立ちから始まるので、ページのポジション（投げたあとの形）は使わない。
FROM_GUARD_ONLY = {"pass", "sweep"}
# related では決まらない技だけ、ページの説明に合わせて決める（足関節は足の絡みから、
# バックテイクは亀から、スプロールは立ちで受ける形）
FROM_OVERRIDE = {
    "inside-heel-hook": "ag.t", "outside-heel-hook": "ag.t", "toe-hold": "ag.t", "knee-bar": "ag.t",
    "estima-lock": "ag.t", "backtake": "tu.t", "sprawl": "stand.a",
}

TEXT = {
    "en": {
        "title": "BJJ Technique Map: Review What You Learned in Class",
        "desc": "Write down techniques from class and recall them days later. See each position from top and bottom with "
                "the counters. Free, no sign-up, saved in your browser.",
        "h1": "BJJ Technique Map",
        "lede": "Write down what you learned in class, then recall it from memory a few days later.",
        "views": ("Home", "Map", "Positions"), "viewsLabel": "View",
        "search": "Search techniques or positions", "gi": ("Gi and no-gi", "Gi", "No-gi"), "giLabel": "Gi or no-gi",
        "onlyMine": "Only my map", "toMap": "See all techniques and the flow map →", "see3d": "See it in 3D",
        "export": "Export my notes", "copy": "Copy", "import": "Import notes", "importGo": "Import",
        "how": ("How it works", ("After class, write down the technique and its key points in your own words.", "You recall it once the same day and again a day later, before the map shows your notes. The gaps then grow to 3, 6, 14, 30 and 60 days.", "Open any position to see its techniques from top and bottom, with the counter to each one.", "Your notes stay in this browser. Export them to move to another phone or computer.")),
        "close": "Close", "noscript": "This map needs JavaScript. Turn it on in your browser settings to use it.",
        "canvas": "3D view of positions and how techniques connect", "exported": "Exported notes",
    },
    "ja": {
        "title": "柔術の技マップ：習った技を書いて、日をあけて復習する",
        "desc": "授業で習った技を書いて、日をあけて思い出す練習ができます。ポジションごとに上と下の両方から技と返しを"
                "見られます。無料・登録なしで、記録はこのブラウザに残ります。",
        "h1": "柔術の技マップ",
        "lede": "習った技を書いて、日をあけて思い出します。",
        "views": ("ホーム", "全体図", "ポジション"), "viewsLabel": "表示",
        "search": "技やポジションを探す", "gi": ("道着あり・ノーギ両方", "道着あり", "ノーギ"), "giLabel": "道着の有無",
        "onlyMine": "自分の地図だけ", "toMap": "技の一覧と流れ図を見る →", "see3d": "立体で見る",
        "export": "記録を書き出す", "copy": "コピー", "import": "記録を読み込む", "importGo": "読み込む",
        "how": ("使い方", ("授業のあと、習った技と大事な点を自分の言葉で書きます。", "書いた日に一度、翌日にもう一度、メモを見る前に思い出します。そのあとは3日、6日、14日、30日、60日と間をあけていきます。", "ポジションを開くと、上と下の両方から使える技と、それぞれへの返しが見られます。", "記録はこのブラウザに残ります。別のスマホやパソコンに移すときは書き出してください。")),
        "close": "閉じる", "noscript": "技マップを使うには、ブラウザの設定で JavaScript をオンにしてください。",
        "canvas": "ポジションと技のつながりを立体で表した図", "exported": "書き出した記録",
    },
    "pt": {
        "title": "Mapa de Técnicas de BJJ: Revise o que Aprendeu",
        "desc": "Anote as técnicas da aula e relembre dias depois. Veja cada posição por cima e por baixo, com as "
                "respostas. Grátis, sem cadastro, salvo no seu navegador.",
        "h1": "Mapa de Técnicas de BJJ",
        "lede": "Anote o que aprendeu na aula e relembre de memória alguns dias depois.",
        "views": ("Início", "Mapa", "Posições"), "viewsLabel": "Visualização",
        "search": "Buscar técnicas ou posições", "gi": ("Com e sem kimono", "Com kimono", "Sem kimono"),
        "giLabel": "Com ou sem kimono",
        "onlyMine": "Só o meu mapa", "toMap": "Ver todas as técnicas e o mapa →", "see3d": "Ver em 3D",
        "export": "Exportar anotações", "copy": "Copiar", "import": "Importar anotações", "importGo": "Importar",
        "how": ("Como funciona", ("Depois da aula, anote a técnica e os detalhes principais com as suas palavras.", "Você relembra no mesmo dia e de novo no dia seguinte, antes de o mapa mostrar a anotação. Depois o intervalo cresce para 3, 6, 14, 30 e 60 dias.", "Abra uma posição para ver as técnicas por cima e por baixo, com a resposta para cada uma.", "Suas anotações ficam neste navegador. Exporte para levar a outro celular ou computador.")),
        "close": "Fechar", "noscript": "Este mapa precisa de JavaScript. Ative-o nas configurações do navegador.",
        "canvas": "Visão em 3D das posições e de como as técnicas se ligam", "exported": "Anotações exportadas",
    },
}
LOCALE = {"en": "en_US", "ja": "ja_JP", "pt": "pt_BR"}
FLAG = {"en": "🇺🇸 EN", "ja": "🇯🇵 JA", "pt": "🇧🇷 PT"}


def ver(name: str) -> str:
    """キャッシュを外すための短い印（中身が変わったら変わる）"""
    return hashlib.sha256((ASSETS / name).read_bytes()).hexdigest()[:8]


def norm(name: str) -> str:
    """英語の技の名前をくらべる形にする。Wiki は「Guillotine Choke」、技マップは「Guillotine」のように
    種類の語があったりなかったりするので、括弧と種類の語を外してから文字だけにする"""
    s = re.sub(r"\([^)]*\)", "", name.lower()).replace("torreando", "toreando")
    s = re.sub(r"\b(choke|pass|sweep|takedown)\b", "", s)
    return re.sub(r"[^a-z0-9]", "", s)


def map_techs() -> list[tuple[str, str, str]]:
    """data.js の技の行から（ポジション.側、日本語名、英語名）を取り出す"""
    out = []
    for m in re.finditer(r"^    \['(\w+)', '(\w)', '\w+', '([^'|]*)\|([^'|]*)\|", (ASSETS / "data.js").read_text(encoding="utf-8"),
                         re.M):
        out.append((f"{m.group(1)}.{m.group(2)}", m.group(3), m.group(4)))
    if len(out) < 50:
        raise SystemExit(f"data.js: only {len(out)} techniques parsed")
    return out


def page_from(en: dict) -> str | None:
    """技のページの related で最初に出るポジションと技の種類から「ポジション.側」を決める"""
    if en["kind"] == "takedown":
        return None
    for slug in en.get("related", []):
        pos = POS_PAGE.get(slug)
        if not pos or (en["kind"] in FROM_GUARD_ONLY and pos not in GUARDS):
            continue
        side = (SIDE_GUARD if pos in GUARDS else SIDE_TOP).get(en["kind"])
        return f"{pos}.{side}" if side else None
    return None


def default_from(en: dict, hits: list[tuple[str, str]], known: set[str]) -> str:
    """「どこから」の初期値。順に：ページのポジションと同じ所にある同名の技／ページのポジション
    （技マップにその側の技があるときだけ）／同名の技の最初／種類ごとの決め打ち"""
    want = page_from(en)
    if want:
        same = [ps for ps, _ in hits if ps.split(".")[0] == want.split(".")[0]]
        if same:
            return same[0]
        if want in known:
            return want
    return hits[0][0] if hits else KIND_FROM[en["kind"]]


def wiki_table(lang: str) -> dict:
    """Wiki の技のページと技マップの技の対応。pages は ?add=slug で使う名前と出だし、
    byKey は技マップの技（b:ポジション.側.日本語名）から Wiki のページを引く"""
    techs = map_techs()
    known = {ps for ps, _, _ in techs}
    by_norm: dict[str, list[tuple[str, str]]] = {}
    for ps, ja, en in techs:
        by_norm.setdefault(norm(en), []).append((ps, ja))
    pages, by_key = {}, {}
    for fp in sorted((REPO / "content" / "v2" / "en").glob("*.json")):
        en = json.loads(fp.read_text(encoding="utf-8"))
        if en.get("kind") not in TECH_KINDS:
            continue
        lp = REPO / "content" / "v2" / lang / fp.name
        if not lp.exists() or not (REPO / lang / f"{fp.stem}.html").exists():
            continue
        h1 = json.loads(lp.read_text(encoding="utf-8"))["h1"]
        hits = by_norm.get(norm(en["h1"]), [])
        pages[fp.stem] = {"n": h1, "f": FROM_OVERRIDE.get(fp.stem) or default_from(en, hits, known)}
        for ps, ja in hits:
            by_key[f"b:{ps}.{ja}"] = fp.stem
    return {"pages": pages, "byKey": by_key}


def app_markup(t: dict) -> str:
    v, g = t["views"], t["gi"]
    return f'''<div class="bm home" id="bm">
<div class="bm-hd band">
  <div>
    <h1 id="h1">{esc(t["h1"])}</h1>
    <p class="lead" id="lead">{esc(t["lede"])}</p>
  </div>
  <div class="tools">
    <div class="seg" id="views" role="group" aria-label="{attr(t["viewsLabel"])}">
      <button type="button" data-v="home" aria-pressed="true">{esc(v[0])}</button>
      <button type="button" data-v="all" aria-pressed="false">{esc(v[1])}</button>
      <button type="button" data-v="pos" aria-pressed="false">{esc(v[2])}</button>
    </div>
    <div class="sbox" id="sbox">
      <input id="q" type="search" placeholder="{attr(t["search"])}" aria-label="{attr(t["search"])}" autocomplete="off">
      <div class="found" id="found" hidden></div>
    </div>
    <select id="gi" aria-label="{attr(t["giLabel"])}">
      <option value="all">{esc(g[0])}</option>
      <option value="gi">{esc(g[1])}</option>
      <option value="nogi">{esc(g[2])}</option>
    </select>
    <button type="button" class="btn" id="onlyMine" aria-pressed="false">{esc(t["onlyMine"])}</button>
  </div>
</div>
<nav class="posnav band" aria-label="{attr(v[2])}" hidden><div id="chips"></div></nav>
<section class="band bm-main" id="home">
  <section class="lrn" id="lrn" aria-live="polite"></section>
  <div class="a2hs" id="a2hs" role="note" hidden><p id="a2hsText"></p><button type="button" class="btn sm" id="a2hsX">{esc(t["close"])}</button></div>
  <div class="hmf">
    <button type="button" class="lk" id="toMap">{esc(t["toMap"])}</button>
  </div>
</section>
<section class="band bm-main" id="allv" hidden>
  <div class="ow">
    <div class="rm" id="rm"></div>
    <aside class="pn empty" id="pn" aria-live="polite"></aside>
  </div>
  <div class="ft">
    <p class="note" id="noteAll"></p>
    <button type="button" class="lk" id="open3d">{esc(t["see3d"])}</button>
  </div>
</section>
<section class="band bm-main" id="top" hidden>
  <div class="mm" id="mm">
    <svg id="wires" aria-hidden="true"></svg>
    <section class="ctr" id="ctr" aria-live="polite"></section>
    <section class="col" id="colL"></section>
    <section class="col" id="colR"></section>
  </div>
</section>
<div class="bm-ft band">
  <div class="foot">
    <div class="legend" id="legend"></div>
    <p class="store" id="store"></p>
    <div class="row"><button type="button" class="btn sm" id="xpBtn" aria-expanded="false" aria-controls="xp">{esc(t["export"])}</button><button type="button" class="btn sm" id="imBtn" aria-expanded="false" aria-controls="im">{esc(t["import"])}</button></div>
    <div class="xp" id="xp" hidden>
      <textarea id="xpText" readonly aria-label="{attr(t["exported"])}"></textarea>
      <div class="row"><button type="button" class="btn sm" id="xpCopy">{esc(t["copy"])}</button></div>
    </div>
    <div class="imp" id="im" hidden>
      <textarea id="imText"></textarea>
      <div class="row"><button type="button" class="btn sm" id="imGo">{esc(t["importGo"])}</button></div>
    </div>
    <p class="note" id="note"></p>
  </div>
</div>
<div class="toast" id="toast" role="status" hidden></div>
<div class="ov" id="ov" hidden role="dialog" aria-modal="true" aria-labelledby="ovTitle">
  <div class="ovh">
    <h2 id="ovTitle">{esc(t["see3d"])}</h2>
    <p id="ovHint"></p>
    <button type="button" class="btn" id="close3d">{esc(t["close"])}</button>
  </div>
  <div class="st3" id="st3">
    <canvas id="c3" aria-label="{attr(t["canvas"])}"></canvas>
    <div id="lb3"></div>
    <div class="msg" id="msg3" hidden></div>
  </div>
</div>
<div class="rvo" id="rv" hidden role="dialog" aria-modal="true" aria-labelledby="rvTitle"></div>
</div>'''


def how_markup(t: dict) -> str:
    # Why: アプリ本体は JS で描くため、検索エンジンと JS なしの人にも中身が伝わる短い説明を静的に置く
    head, steps = t["how"]
    items = "".join(f"<li>{esc(x)}</li>" for x in steps)
    return f'<section class="bm-how"><h2>{esc(head)}</h2><ol>{items}</ol></section>'


def build_main(lang: str) -> str:
    t = TEXT[lang]
    table = json.dumps(wiki_table(lang), ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    return (
        '<main id="main">\n'
        f'<div class="breadcrumb"><a href="index.html">BJJ Wiki</a> › {esc(t["h1"])}</div>\n'
        f"{MARKER}\n"
        f"{app_markup(t)}\n"
        f"{how_markup(t)}\n"
        f'<noscript><p>{esc(t["noscript"])}</p></noscript>\n'
        f'<script type="application/json" id="bm-wiki">{table}</script>\n'
        f'<script src="/assets/{SLUG}/data.js?v={ver("data.js")}" defer></script>\n'
        f'<script src="/assets/{SLUG}/app.js?v={ver("app.js")}" defer></script>\n'
        "</main>"
    )


def build_head(head: str, lang: str) -> str:
    t = TEXT[lang]
    title, desc = t["title"], t["desc"]
    if len(title) > 60 or len(desc) > 160:
        raise SystemExit(f"{lang}/{SLUG}: title {len(title)} / description {len(desc)} too long")
    url = f"{SITE}/{lang}/{SLUG}.html"
    head = re.sub(r"<title>[^<]*</title>", f"<title>{esc(title)}</title>", head, count=1)
    head = sub_meta(head, r'(<meta name="description" content=")[^"]*(")', desc)
    for p in ("og:title", "og:image:alt"):
        head = sub_meta(head, rf'(<meta property="{p}" content=")[^"]*(")', title)
    head = sub_meta(head, r'(<meta property="og:description" content=")[^"]*(")', desc)
    head = sub_meta(head, r'(<meta name="twitter:title" content=")[^"]*(")', title)
    head = sub_meta(head, r'(<meta name="twitter:description" content=")[^"]*(")', desc)
    head = sub_meta(head, r'(<meta property="og:url" content=")[^"]*(")', url)
    og_img = f"https://bjj-app.net/api/og?mode=technique&category=technique&title={quote(t['h1'])}&lang={lang}"
    head = re.sub(r'(<meta (?:property="og:image"|name="twitter:image") content=")[^"]*(")',
                  lambda m: m.group(1) + og_img.replace("&", "&amp;") + m.group(2), head)
    # 言語はこの3つだけ（スペイン語の技マップはまだない）
    head = re.sub(r'<meta property="og:locale:alternate" content="es_ES">\n', "", head)
    head = re.sub(r'<link rel="alternate" hreflang="es" href="[^"]*">\n', "", head)
    head = re.sub(r'(<link rel="(?:canonical|alternate)"(?: hreflang="[^"]+")? href="https://wiki\.bjj-app\.net/\w+/)skill-tree(\.html")',
                  rf"\g<1>{SLUG}\2", head)
    # 書く・思い出す画面なので広告は載せない
    head = re.sub(r'<link rel="preconnect" href="https://pagead2\.googlesyndication\.com">\n', "", head)
    head = re.sub(r'<script async src="https://pagead2\.googlesyndication\.com/[^"]*"[^>]*></script>\n', "", head)
    head = re.sub(r"<style>\s*/\* YouTube embed \*/[\s\S]*?</style>\n?", "", head)
    # ホーム画面に追加したとき、Wiki のトップではなく技マップが開くように専用の manifest を使う
    head = head.replace('<link rel="manifest" href="/manifest.json">',
                        f'<link rel="manifest" href="/assets/{SLUG}/manifest-{lang}.json">')
    head = head.replace('<link rel="stylesheet" href="/wiki-v2.css">',
                        f'<link rel="stylesheet" href="/wiki-v2.css">\n<link rel="stylesheet" href="/assets/{SLUG}/app.css?v={ver("app.css")}">')

    def fix_ld(m: re.Match) -> str:
        obj = json.loads(m.group(2))
        if obj.get("@type") == "BreadcrumbList":
            items = obj["itemListElement"]
            items[-1]["name"] = t["h1"]
            items[-1]["item"] = url
            return m.group(1) + json.dumps(obj, ensure_ascii=False) + m.group(3)
        return ""  # 技マップの画面にない構造化データは載せない

    head = re.sub(r'(<script type="application/ld\+json">\s*)([\s\S]*?)(\s*</script>)', fix_ld, head)
    return head


def build_body_top(top: str, lang: str) -> str:
    """ヘッダーの言語の切り替えを、技マップのある3言語にする"""
    nav = "".join(
        f'<a href="../{lg}/{SLUG}.html"' + (' class="active" aria-current="page"' if lg == lang else "") + f">{FLAG[lg]}</a>"
        for lg in MAP_LANGS)
    new, n = re.subn(r'<nav class="lang-nav">[\s\S]*?</nav>', f'<nav class="lang-nav">{nav}</nav>', top, count=1)
    if n != 1:
        raise SystemExit(f"{lang}: no lang-nav in skill-tree.html")
    return new


def build_page(lang: str) -> str:
    src = (REPO / lang / "skill-tree.html").read_text(encoding="utf-8")
    hi, he = src.find("<head>"), src.find("</head>") + len("</head>")
    mi, me = src.find('<main id="main">'), src.find("</main>") + len("</main>")
    fi = src.find("<!-- z243-float-cta -->")
    if min(hi, mi, fi) < 0:
        raise SystemExit(f"{lang}/skill-tree.html: shell markers not found")
    return (src[:hi] + build_head(src[hi:he], lang) + build_body_top(src[he:mi], lang) + build_main(lang)
            + src[me:fi] + "</body>\n</html>\n")


def build_manifest(lang: str) -> str:
    t = TEXT[lang]
    base = json.loads((REPO / "manifest.json").read_text(encoding="utf-8"))
    out = {
        "name": t["h1"], "short_name": t["h1"] if len(t["h1"]) <= 12 else "BJJ Map",
        "description": t["lede"], "start_url": f"/{lang}/{SLUG}.html", "scope": f"/{lang}/{SLUG}",
        "display": "standalone", "theme_color": "#ffffff", "background_color": "#ffffff",
        "icons": base["icons"], "lang": lang,
    }
    return json.dumps(out, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--apply", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args()
    changed = []
    for lang in MAP_LANGS:
        for fp, new in ((REPO / lang / f"{SLUG}.html", build_page(lang)),
                        (ASSETS / f"manifest-{lang}.json", build_manifest(lang))):
            old = fp.read_text(encoding="utf-8") if fp.exists() else ""
            if old != new:
                changed.append(fp.relative_to(REPO))
                if a.apply:
                    fp.write_text(new, encoding="utf-8")
    print(f"technique map: {len(MAP_LANGS) * 2} files, {'updated' if a.apply else 'would update'}: {len(changed)}")
    for c in changed:
        print("  ", c)
    return 1 if (a.check and changed) else 0


if __name__ == "__main__":
    sys.exit(main())
