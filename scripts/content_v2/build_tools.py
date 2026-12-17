#!/usr/bin/env python3
"""技の地図（{lang}/skill-tree.html）を元データから作り、シミュレーター（{lang}/sparring-simulator.html）の飾りを外す。

Why: 技の地図は「メールを入れると上級の技が開く」作りで、入れたアドレスはどこにも送られないのに
「確認メールを見て」と出ていた。下には「Skill Tree を覚えるのに何か月？」のような中身のない文が
並んでいた。技の名前は元データ（content/v2）から取り、帯ごとの一覧とチェックだけにする。チェックの
記録は前と同じキー（bjj_skill_tree_v2）でブラウザに残すので、これまでの記録は消えない。
シミュレーターは有料版の検証（BJJ App へのリンクと計測）がかかっているので、動きには触らず、
星の難易度や迷い込んだ目次など見た目のゴミだけ外す。

  python3 scripts/content_v2/build_tools.py --apply   書き込む
  python3 scripts/content_v2/build_tools.py --check   ずれがあれば 1 で終わる（make verify）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hubs import LANGS, MARKER, REPO, attr, esc, keep_cta, sub_meta  # noqa: E402

# 帯ごとの技。前の技の地図と同じ70の技（すべて残すページ）
BELTS = (
    ("white", ("rear-naked-choke", "armbar", "americana", "triangle-choke", "guillotine-choke",
               "closed-guard", "mount", "side-control", "shrimp-escape", "hip-escape", "guard-pass",
               "scissor-sweep", "hip-bump-sweep", "double-leg-takedown", "sprawl")),
    ("blue", ("kimura", "omoplata", "half-guard", "butterfly-guard", "back-mount", "bow-and-arrow-choke",
              "darce-choke", "anaconda-choke", "arm-triangle-choke", "arm-drag", "backtake", "torreando-pass",
              "knee-slice-pass", "tripod-sweep", "elevator-sweep", "single-leg-takedown", "ankle-lock",
              "toe-hold", "ezekiel-choke", "knee-on-belly")),
    ("purple", ("heel-hook", "inside-heel-hook", "outside-heel-hook", "berimbolo", "rubber-guard", "x-guard",
                "worm-guard", "de-la-riva-guard", "50-50-guard", "lasso-guard", "north-south-choke",
                "knee-bar", "calf-slicer", "deep-half-guard", "leg-drag-pass")),
    ("brown", ("reverse-de-la-riva", "granby-roll", "baseball-choke", "body-triangle", "loop-choke", "z-guard",
               "double-under-pass", "overhead-sweep", "wrist-lock", "seat-belt-control")),
    ("black", ("estima-lock", "monoplata", "straight-armbar", "clock-choke", "lapel-choke", "x-guard-sweep",
               "pendulum-sweep", "balloon-sweep", "sickle-sweep", "flower-sweep")),
)
TOTAL = sum(len(s) for _, s in BELTS)

TEXT = {
    "en": {
        "title": "BJJ Skill Tree: Check Off {n} Techniques by Belt",
        "desc": "Tick the techniques you can do, from white belt basics to black belt details. "
                "Your progress stays in this browser. Free, no sign-up.",
        "h1": "BJJ Skill Tree",
        "lede": "Tick the techniques you can already do. Your progress stays in this browser and is not sent anywhere.",
        "count": '<span id="st-count">0</span> of {n} done',
        "reset": "Clear all",
        "confirm": "Clear all checks?",
        "check": "Mark {name} as done",
        "belts": {"white": "White belt", "blue": "Blue belt", "purple": "Purple belt",
                  "brown": "Brown belt", "black": "Black belt"},
    },
    "ja": {
        "title": "柔術スキルツリー：帯ごとの{n}の技をチェック",
        "desc": "できるようになった技にチェックを入れて、白帯の基本から黒帯の細かい技までの進み具合を見られます。"
                "記録はこのブラウザの中だけに残ります。無料・登録不要。",
        "h1": "柔術スキルツリー",
        "lede": "できるようになった技にチェックを入れてください。記録はこのブラウザの中だけに残り、どこにも送られません。",
        "count": '{n}のうち <span id="st-count">0</span> できた',
        "reset": "チェックを全部外す",
        "confirm": "チェックを全部外しますか？",
        "check": "{name}をできたにする",
        "belts": {"white": "白帯", "blue": "青帯", "purple": "紫帯", "brown": "茶帯", "black": "黒帯"},
    },
    "pt": {
        "title": "Árvore de Habilidades BJJ: {n} técnicas por faixa",
        "desc": "Marque as técnicas que você já domina, do básico da faixa branca aos detalhes da faixa preta. "
                "O progresso fica só neste navegador. Grátis, sem cadastro.",
        "h1": "Árvore de Habilidades BJJ",
        "lede": "Marque as técnicas que você já consegue fazer. O progresso fica só neste navegador e não é enviado a lugar nenhum.",
        "count": '<span id="st-count">0</span> de {n} concluídas',
        "reset": "Desmarcar tudo",
        "confirm": "Desmarcar todas as técnicas?",
        "check": "Marcar {name} como concluída",
        "belts": {"white": "Faixa branca", "blue": "Faixa azul", "purple": "Faixa roxa",
                  "brown": "Faixa marrom", "black": "Faixa preta"},
    },
    "es": {
        "title": "Árbol de habilidades de BJJ: {n} técnicas por cinturón",
        "desc": "Marca las técnicas que ya dominas, del cinturón blanco al negro. "
                "Tu progreso queda solo en este navegador. Gratis y sin registro.",
        "h1": "Árbol de habilidades de BJJ",
        "lede": "Marca las técnicas que ya sabes hacer. Tu progreso queda solo en este navegador y no se envía a ningún sitio.",
        "count": '<span id="st-count">0</span> de {n} completadas',
        "reset": "Desmarcar todo",
        "confirm": "¿Desmarcar todas las técnicas?",
        "check": "Marcar {name} como completada",
        "belts": {"white": "Cinturón blanco", "blue": "Cinturón azul", "purple": "Cinturón morado",
                  "brown": "Cinturón marrón", "black": "Cinturón negro"},
    },
}

# チェックの記録。前と同じキーと形（{slug: true}）なので、これまでのチェックはそのまま残る
SCRIPT = """<script>
(function(){
  var KEY="bjj_skill_tree_v2";
  function load(){try{return JSON.parse(localStorage.getItem(KEY))||{}}catch(e){return {}}}
  function save(p){try{localStorage.setItem(KEY,JSON.stringify(p))}catch(e){}}
  var boxes=document.querySelectorAll('.v2-st input[type=checkbox]');
  function paint(){
    var p=load(),all=0;
    boxes.forEach(function(b){b.checked=!!p[b.dataset.slug];if(b.checked)all++;});
    document.querySelectorAll('.v2-st').forEach(function(ul){
      var n=ul.querySelectorAll('input:checked').length;
      var c=document.getElementById('st-'+ul.dataset.belt);
      if(c)c.textContent=n+' / '+ul.querySelectorAll('input').length;
    });
    var t=document.getElementById('st-count');if(t)t.textContent=all;
  }
  boxes.forEach(function(b){b.addEventListener('change',function(){
    var p=load();if(b.checked)p[b.dataset.slug]=true;else delete p[b.dataset.slug];save(p);paint();
    if(window.gtag)gtag('event',b.checked?'technique_checked':'technique_unchecked',{technique:b.dataset.slug});
  });});
  var r=document.getElementById('st-reset');
  if(r)r.addEventListener('click',function(){if(confirm(r.dataset.confirm)){save({});paint();}});
  paint();
})();
</script>"""


def names(lang: str) -> dict[str, str]:
    out = {}
    for _, slugs in BELTS:
        for s in slugs:
            fp = REPO / "content" / "v2" / lang / f"{s}.json"
            out[s] = json.loads(fp.read_text(encoding="utf-8"))["h1"]
    return out


def skill_main(old_main: str, lang: str) -> str:
    t, nm = TEXT[lang], names(lang)
    parts = [
        f'\n<div class="breadcrumb"><a href="index.html">BJJ Wiki</a> › {esc(t["h1"])}</div>\n',
        MARKER,
        f'\n<h1>{esc(t["h1"])}</h1>\n<p class="v2-lede">{esc(t["lede"])}</p>\n',
        f'<p class="v2-st-total">{t["count"].format(n=TOTAL)}'
        f' <button type="button" class="v2-st-reset" id="st-reset" data-confirm="{attr(t["confirm"])}">'
        f'{esc(t["reset"])}</button></p>\n',
    ]
    for belt, slugs in BELTS:
        parts.append(f'\n<h2>{esc(t["belts"][belt])} <span class="v2-st-n" id="st-{belt}">0 / {len(slugs)}</span></h2>\n')
        parts.append(f'<ul class="v2-st" data-belt="{belt}">\n')
        for s in slugs:
            label = attr(t["check"].format(name=nm[s]))
            parts.append(f'<li><input type="checkbox" data-slug="{s}" aria-label="{label}">'
                         f'<a href="{s}.html">{esc(nm[s])}</a></li>\n')
        parts.append("</ul>\n")
    parts.append(keep_cta(old_main))
    parts.append("\n" + SCRIPT + "\n")
    return '<main id="main">' + "".join(parts) + "</main>"


def skill_head(head: str, lang: str) -> str:
    t = TEXT[lang]
    title, desc = t["title"].format(n=TOTAL), t["desc"]
    if len(title) > 60 or len(desc) > 155:
        raise SystemExit(f"{lang}/skill-tree: title {len(title)} / description {len(desc)} too long")
    head = re.sub(r"<title>[^<]*</title>", f"<title>{esc(title)}</title>", head, count=1)
    head = sub_meta(head, r'(<meta name="description" content=")[^"]*(")', desc)
    for p in ("og:title", "og:image:alt"):
        head = sub_meta(head, rf'(<meta property="{p}" content=")[^"]*(")', title)
    head = sub_meta(head, r'(<meta property="og:description" content=")[^"]*(")', desc)
    head = sub_meta(head, r'(<meta name="twitter:title" content=")[^"]*(")', title)
    head = sub_meta(head, r'(<meta name="twitter:description" content=")[^"]*(")', desc)
    head = sub_meta(head, r'(<meta name="theme-color" content=")[^"]*(")', "#ffffff")
    # 技の地図と関係のない動画と、画面にない質問の構造化データを外す
    head = re.sub(r'<meta property="og:video[^"]*" content="[^"]*">\n?', "", head)
    head = head.replace("<!-- z255jjjj-videoobject -->\n", "")
    # 前の画面用の CSS（チェックカードやメール入力の枠）はもう使わない
    head = head.replace("<!-- skill-tree-ui -->\n", "")
    head = re.sub(r"<style>(?:(?!</style>)[\s\S])*?(?:\.tech-card|\.gate-banner|\.belt-section)[\s\S]*?</style>\n?", "", head)

    def fix_ld(m: re.Match) -> str:
        try:
            obj = json.loads(m.group(2))
        except json.JSONDecodeError:
            return m.group(0)
        typ = obj.get("@type")
        if typ in ("FAQPage", "HowTo", "VideoObject"):
            return ""
        if typ == "BreadcrumbList":
            items = obj.get("itemListElement", [])
            if items:
                items[-1]["name"] = t["h1"]
            return m.group(1) + json.dumps(obj, ensure_ascii=False) + m.group(3)
        return m.group(0)

    head = re.sub(r'(<script type="application/ld\+json">\s*)([\s\S]*?)(\s*</script>)\n?', fix_ld, head)
    return head


def build_skill(lang: str) -> tuple[Path, str, str]:
    fp = REPO / lang / "skill-tree.html"
    html = fp.read_text(encoding="utf-8")
    hi, he = html.find("<head>"), html.find("</head>") + len("</head>")
    mi, me = html.find('<main id="main">'), html.find("</main>") + len("</main>")
    if min(hi, mi) < 0:
        raise SystemExit(f"{fp}: no <head> or <main id=main>")
    new = html[:hi] + skill_head(html[hi:he], lang) + html[he:mi] + skill_main(html[mi:me], lang) + html[me:]
    return fp, html, new


def build_sim(lang: str) -> tuple[Path, str, str]:
    """シミュレーターは動きに触らず、見た目のゴミだけ外す。"""
    fp = REPO / lang / "sparring-simulator.html"
    html = fp.read_text(encoding="utf-8")
    new = re.sub(r'\s*<div class="hero-badge">[^<]*</div>', "", html)
    new = re.sub(r'\n?<div class="difficulty-bar">[\s\S]*?</div>\n', "\n", new, count=1)
    # 結果画面の中に迷い込んだ目次（見出しが1つしかない）
    new = re.sub(r'\s*<div id="toc" class="toc">\s*<div class="toc-title">[^<]*</div>\s*'
                 r'<ul class="toc-list" id="toc-list"></ul>\s*</div>', "", new)
    # 登録欄を外したあとに残った「毎週お届け」の一文
    new = re.sub(r'\n\s*<p style="margin:0 0 16px;color:#1d1d1f;font-size:\.9rem">[^<]*</p>', "", new)
    # 有料版の案内は残す。リンクと計測はそのままで、色だけ地の色に合わせる
    new = new.replace(
        '<div class="sim-unlock" style="margin-top:1.5rem;padding:1.25rem;border:2px solid #eab308;'
        'border-radius:14px;background:#f5f5f7;text-align:center">', '<div class="sim-unlock v2-sim-unlock">')
    new = new.replace('<div style="font-weight:700;color:#fde68a;font-size:1.05rem;margin-bottom:.35rem">',
                      '<div class="v2-sim-unlock-title">')
    new = new.replace('<div style="font-size:.9rem;color:#1d1d1f;margin-bottom:1rem">', '<div class="v2-sim-unlock-body">')
    new = new.replace('style="display:inline-block;background:#eab308;color:#1d1d1f;padding:12px 26px;'
                      'border-radius:10px;text-decoration:none;font-weight:700" ', 'class="v2-sim-unlock-btn" ')
    return fp, html, new


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--apply", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args()
    changed = []
    for lang in LANGS:
        for build in (build_skill, build_sim):
            if build is build_sim and not (REPO / lang / "sparring-simulator.html").exists():
                continue  # シミュレーターは有料版の入口で案内が英語だけ。新しい言語では作らない
            fp, old, new = build(lang)
            if old != new:
                changed.append(fp.relative_to(REPO))
                if a.apply:
                    fp.write_text(new, encoding="utf-8")
    print(f"tool pages: {len(LANGS) * 2}, {'updated' if a.apply else 'would update'}: {len(changed)}")
    for c in changed:
        print("  ", c)
    return 1 if (a.check and changed) else 0


if __name__ == "__main__":
    sys.exit(main())
