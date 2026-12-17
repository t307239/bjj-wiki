"""使い回しの文章を見つける。

過去の品質スコア用パッチ（scripts/archive/patch_quality_boost.py）が、見出しの少ないページに
「Common Mistakes」「Training Tips」などの型の節と型の FAQ を足した。トピック名だけ差し替えた同じ文章なので、
トピック名を X に置き換えて数え、20ページ以上に出る文章を使い回しとみなす。
"""
import json, re, glob, collections
import os
SRC = os.path.join(os.path.dirname(__file__), '..', '..', 'content', 'en')
TPL = re.compile(r'^(Common Mistakes in|Training Tips for|Learning Progression for|Recommended Drills for|Competition Applications of|Key Concepts of|Overview of) (.+)$')
FAQ_TPL = re.compile(r'^(How long does it take to learn|Is .+ effective for beginners|How often should I drill|What positions connect to)', re.I)
TAG = re.compile(r'<[^>]+>')

def norm(s, topic):
    t = re.sub(r'\s+', ' ', TAG.sub(' ', s)).strip()
    if topic: t = t.replace(topic, 'X')
    return t.lower()

def topic_of(d):
    for s in d['sections']:
        m = TPL.match(s['heading'] or '')
        if m: return m.group(2)
    return None

def load():
    docs = {}
    for f in glob.glob(SRC + '/*.json'):
        d = json.load(open(f)); docs[d['slug']] = d
    cnt = collections.Counter()
    for d in docs.values():
        tp = topic_of(d)
        for s in d['sections']:
            for b in s['blocks']: cnt[norm(b, tp)] += 1
    return docs, cnt

def words(s): return len(TAG.sub(' ', s).split())

PROMO = re.compile(r'weekly, free|newsletter|subscribe', re.I)
BOILER_MIN_PAGES = 20  # 20ページ以上に同じ文がある＝使い回し


def is_filler(block, topic, cnt):
    return cnt[norm(block, topic)] >= BOILER_MIN_PAGES or bool(PROMO.search(block))


if __name__ == '__main__':
    docs, cnt = load()
    tot = boil = 0; pages30 = 0; tplpages = 0; faqtpl = 0
    for d in docs.values():
        tp = topic_of(d); tplpages += bool(tp)
        w = b = 0
        for s in d['sections']:
            for x in s['blocks']:
                n = words(x); w += n
                if cnt[norm(x, tp)] >= 20: b += n
        for f in d['faq']:
            n = words(f['q'] + ' ' + f['a']); w += n
            if FAQ_TPL.match(f['q']): b += n; faqtpl += 1
        tot += w; boil += b
        if w and b / w > .3: pages30 += 1
    print(f'pages {len(docs)} words {tot} boiler {boil} ({boil/tot:.1%}) pages>30% {pages30} templated-heading pages {tplpages} templated faq {faqtpl}')
