"""白地1列の新しいページの型で、content/en の元データからページを描く。

今は試し描きだけ。出力は build/preview/（git に入れない）。本番の HTML は変えない。
  python3 scripts/content_source/render.py armbar scissor-sweep
"""
import json, re, html, os, sys
from boilerplate import load, norm, topic_of, words, FAQ_TPL, is_filler

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', '..', 'build', 'preview')
DEFAULT_SLUGS = ['armbar', 'scissor-sweep', 'bjj-beginners-guide']
WORDS_PER_MIN = 220
RELATED_MAX = 4
EMOJI = re.compile(r'^[^\w(]+\s*')   # 見出し先頭の絵文字や記号
LABEL_LI = re.compile(r'<li>([A-Z][A-Z /&]+):</li>')

CSS = open(os.path.join(HERE, 'template.css')).read()

def clean_heading(h, topic):
    h = EMOJI.sub('', html.unescape(h or '')).strip()
    if topic:  # 「Common Mistakes in Beginners Guide」→「Common Mistakes」
        h = re.sub(r'\s+(in|for|of)\s+' + re.escape(topic) + r'$', '', h)
    return h

def split_labels(block):
    # <li>WHEN TO ATTEMPT:</li> のような見出し代わりの行を小見出しにする
    if not LABEL_LI.search(block): return block
    tag = 'ol' if block.startswith('<ol') else 'ul'
    def rep(m):
        return f'</{tag}><h3>{m.group(1).capitalize()}</h3><{tag}>'
    out = LABEL_LI.sub(rep, block)
    return re.sub(rf'<{tag}></{tag}>', '', out)

def fix_links(b):
    return b.replace('href="../en/', 'href="https://wiki.bjj-app.net/en/')

def page(d, cnt, docs):
    tp = topic_of(d)
    kept = dropped = 0
    secs = []
    for s in d['sections']:
        blocks = []
        for b in s['blocks']:
            if is_filler(b, tp, cnt): dropped += words(b); continue
            kept += words(b); blocks.append(fix_links(split_labels(b)))
        if blocks: secs.append((clean_heading(s['heading'], tp), blocks))
    faq = []
    for f in d['faq']:
        n = words(f['q'] + f['a'])
        # 型の質問と、ページ題名を丸ごと差し込んだ質問は外す
        if FAQ_TPL.match(f['q']) or (tp and tp in f['q']) or html.unescape(d['h1'] or '') in html.unescape(f['q']): dropped += n; continue
        kept += n; faq.append(f)
    title = html.unescape(d['h1'] or d['title'])
    # 見出しは短く（「Armbar: A White Belt's …」→「Armbar」）。長い説明は下の一文に任せる
    short = title.split(':')[0].strip() if ':' in title else title
    lede = html.unescape(d['description'] or '')
    eyebrow = ' · '.join(x for x in [', '.join(d['category'][:1]),
                                     (d['difficulty'] or {}).get('belt', '') and (d['difficulty']['belt'].capitalize() + ' belt')] if x)
    mins = max(1, round(kept / WORDS_PER_MIN))
    h = [f'<p class="eyebrow">{html.escape(eyebrow)}{" · " if eyebrow else ""}{mins} min read</p>',
         f'<h1>{html.escape(short)}</h1>', f'<p class="lede">{html.escape(lede)}</p>']
    first_video = d['videos'][0] if d['videos'] else None
    for i, (head, blocks) in enumerate(secs):
        if head: h.append(f'<h2>{html.escape(head)}</h2>')
        h += blocks
        if i == 0 and first_video:
            h.append(f'<div class="video"><a href="https://www.youtube.com/watch?v={first_video}"><span class="play"></span><span class="cap">Watch</span></a></div>')
    if faq:
        h.append('<h2>Questions</h2><div class="faq">')
        for f in faq:
            h.append(f'<details open><summary>{html.escape(html.unescape(f["q"]))}</summary><div>{fix_links(f["a"])}</div></details>')
        h.append('</div>')
    h.append('<section class="cta"><p class="cta-title">Try it live.</p>'
             '<p>Pick your next move in real sparring situations. Two are free.</p>'
             f'<a class="btn" href="https://bjj-app.net/simulator?ref=wiki_end_{d["slug"]}">Open the Sparring Simulator</a></section>')
    rel = [r for r in d['related'] if r in docs][:RELATED_MAX]
    if rel:
        h.append('<nav class="related"><p class="label">Related</p><ul>')
        for r in rel:
            h.append(f'<li><a href="https://wiki.bjj-app.net/en/{r}.html">{html.escape(html.unescape(docs[r]["h1"] or r).split(":")[0].strip())}</a></li>')
        h.append('</ul></nav>')
    body = '\n'.join(h)
    doc = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · BJJ Wiki (preview)</title><style>{CSS}</style></head>
<body><header><div class="bar"><a class="mark" href="index.html">BJJ Wiki</a>
<span class="tools"><span class="lang">EN</span><svg class="search" viewBox="0 0 24 24" aria-label="Search"><circle cx="11" cy="11" r="7" fill="none" stroke="#6e6e73" stroke-width="1.8"/><path d="M20 20l-4-4" fill="none" stroke="#6e6e73" stroke-width="1.8" stroke-linecap="round"/></svg></span></div></header>
<main>{body}</main>
<footer><p>BJJ Wiki</p></footer></body></html>'''
    return doc, kept, dropped

def main():
    docs, cnt = load()
    os.makedirs(OUT, exist_ok=True)
    for s in (sys.argv[1:] or DEFAULT_SLUGS):
        doc, kept, dropped = page(docs[s], cnt, docs)
        open(os.path.join(OUT, s + '.html'), 'w').write(doc)
        print(f'{s}: kept {kept} words, removed {dropped} words')

if __name__ == '__main__':
    main()
