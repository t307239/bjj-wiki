#!/usr/bin/env python3
"""
route_cta_to_simulator.py — 英語ページの一部のボタンをスパーリングシミュレーターへ向ける。

Why: 有料版（Simulator Pro）の判断は「案内を50人以上が見て1件でも払うか」(2027-02-01)。
Wiki 英語 1,565 ページのボタンはすべて /login 行きで、/simulator への導線は1ページだけだった。
  - 下の帯（-dynamic）: 登録の実績が0件なので、全125ページで /simulator に向けても失うものがない。
  - 上のボタン（-inline）: 登録の主な入口なので、シミュレーターの5局面に近いページだけ向ける。
ref は bjj-app の SimEventBodySchema（^[a-z][a-z0-9_]*$, 50字まで）に合わせる。
何度流しても同じ結果になる（書き換え済みのページは一致しない）。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SIM_URL = "https://bjj-app.net/simulator"
REF_MAX_LEN = 50

# シミュレーターの局面（closed guard / half guard / back / mount / standing）に近いページ
SIM_SLUG_RE = re.compile(
    r"(closed-guard|half-guard|back-control|back-take|back-attack|rear-naked|seatbelt"
    r"|mount|takedown|double-leg|single-leg-takedown|wrestling|guard-pull"
    r"|sparring|rolling|live-training)"
)

INLINE_TITLE = "🧠 Could you pick the right move in live sparring?"
INLINE_BODY = "Try the Sparring Simulator: 2 real positions free, no signup."
DYNAMIC_HEADING = "🧠 They react. What's your next move?"
DYNAMIC_BODY = "Play real sparring situations and pick your move. 2 free, no signup."
BUTTON_TEXT = "Try the Simulator →"

INLINE_RE = re.compile(
    r'<div class="inline-cta">\s*<div class="inline-cta-text">.*?</div>\s*'
    r'<a class="inline-cta-btn" href="https://bjj-app\.net/login\?ref=wiki&(?:amp;)?page=(?P<slug>[a-z0-9-]+)-inline"[^>]*>[^<]*</a>\s*</div>',
    re.DOTALL,
)
DYNAMIC_RE = re.compile(
    r'(?P<indent>[ \t]*)<!-- Dynamic Contextual CTA Banner -->\s*'
    r'<div style="(?P<style>[^"]*)">\s*<div>.*?</div>\s*'
    r'<a href="https://bjj-app\.net/login\?ref=wiki&(?:amp;)?page=(?P<slug>[a-z0-9-]+)-dynamic"[^>]*style="(?P<btnstyle>[^"]*)"[^>]*>[^<]*</a>\s*</div>',
    re.DOTALL,
)


def make_ref(prefix: str, slug: str) -> str:
    ref = f"wiki_{prefix}_{slug.replace('-', '_')}"[:REF_MAX_LEN].rstrip("_")
    assert re.fullmatch(r"[a-z][a-z0-9_]*", ref), ref
    return ref


def inline_block(slug: str) -> str:
    ref = make_ref("in", slug)
    return (
        '<div class="inline-cta">\n'
        '  <div class="inline-cta-text">\n'
        f'    <p class="inline-cta-title">{INLINE_TITLE}</p>\n'
        f'    <p class="inline-cta-body">{INLINE_BODY}</p>\n'
        "  </div>\n"
        f'  <a class="inline-cta-btn" href="{SIM_URL}?ref={ref}" target="_blank" rel="noopener noreferrer" '
        "onclick=\"window.gtag&&gtag('event','wiki_cta_click',{position:'inline_sim',lang:'en'})\">"
        f"{BUTTON_TEXT}</a>\n"
        "</div>"
    )


def dynamic_block(m: re.Match[str]) -> str:
    indent, slug = m.group("indent"), m.group("slug")
    ref = make_ref("dy", slug)
    return (
        f"{indent}<!-- Dynamic Contextual CTA Banner (simulator) -->\n"
        f'{indent}<div style="{m.group("style")}">\n'
        f"{indent}  <div>\n"
        f'{indent}    <p style="margin:0 0 4px;font-size:.95rem;font-weight:700;color:#e2e2ee">{DYNAMIC_HEADING}</p>\n'
        f'{indent}    <p style="margin:0;font-size:.82rem;color:#7a7a9a">{DYNAMIC_BODY}</p>\n'
        f"{indent}  </div>\n"
        f'{indent}  <a href="{SIM_URL}?ref={ref}" target="_blank" rel="noopener noreferrer" '
        f"onclick=\"window.gtag&&gtag('event','wiki_cta_click',{{position:'dynamic_sim',lang:'en'}})\" "
        f'style="{m.group("btnstyle")}">{BUTTON_TEXT}</a>\n'
        f"{indent}</div>"
    )


def main() -> int:
    dry = "--dry-run" in sys.argv
    n_inline = n_dynamic = n_files = 0
    for fp in sorted((REPO_ROOT / "en").glob("*.html")):
        html = fp.read_text(encoding="utf-8")
        new = html
        if SIM_SLUG_RE.search(fp.stem):
            new, k = INLINE_RE.subn(
                lambda m: inline_block(m.group("slug")) if m.group("slug") == fp.stem else m.group(0), new
            )
            n_inline += sum(1 for m in INLINE_RE.finditer(html) if m.group("slug") == fp.stem)
        new, k = DYNAMIC_RE.subn(dynamic_block, new)
        n_dynamic += k
        if new != html:
            n_files += 1
            if not dry:
                fp.write_text(new, encoding="utf-8")
    print(f"files changed: {n_files} / inline: {n_inline} / dynamic: {n_dynamic}{' (dry run)' if dry else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
