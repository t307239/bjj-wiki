#!/usr/bin/env python3
"""
check_locale_parity.py — z176b: 先祖返り構造的防止 lint

何度も繰り返した先祖返り pattern:
  1. PT 先に修正 → EN/JA 忘れる (z175 cleanup, z150/z151 等)
  2. 新規パッチ追加 → 既存類似パッチを grep せず重複/衝突 (z175 vs legacy float)
  3. generator スクリプトを修正せず HTML だけ修正 → 翌日 generate.yml で先祖返り

本 lint は 「marker count parity」 を強制することで、3 locale 不揃いを即検出する:
  - en/, ja/, pt/ 配下の HTML で各 z### marker の出現数を比較
  - 3 locale 間で件数差が 5% を超えれば 🔴 fail
  - これにより「PT だけ修正して EN/JA 忘れる」が CI で必ず検知される

また、generator script (generate_bjj_wiki.py / fix_docs.py 等) と既存 HTML
出力の marker 一致もチェック:
  - generator が出力する marker は HTML にも存在するはず
  - HTML にあるが generator にない marker → 先祖返りで日次再注入で剥がれる

Usage:
    python3 scripts/check_locale_parity.py [--ci]
"""
from __future__ import annotations
import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path
import sys as _sys, os as _os  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from locales import LANGS as _LANGS  # noqa: E402  言語の一覧は data/locales.json

ROOT = Path(__file__).resolve().parent.parent
LANG_DIRS = list(_LANGS)

# z### marker 検出 regex (HTML 内のコメントマーカー)
MARKER_RE = re.compile(r"<!-- (z\d{3,}-[\w-]+) -->")

# z176c: 1% に縮小 (1556 × 1% = 16 ファイル)。
# 元 5% (78ファイルまで silent) は穴。
DIVERGENCE_THRESHOLD = 0.01

# z255: per-page Gemini 生成 marker は content drift 判定対象外。
# 各 page の specific content として個別 generation する設計のため、
# 全 page 同一 copy を要求する CTA marker とは判定基準が異なる。
# (locale parity count は引き続きチェック — en/ja/pt で同数を要求)
PER_PAGE_GENERATED_MARKERS = {
    "z248-depth",   # patch_content_depth.py: biomechanics/mistakes/variations/drilling per-page
    "z248-faq",     # 想定: page 個別 Gemini FAQ
    "z249-faq",     # alternative naming
}

# z262: locale parity チェックを完全免除する marker。
# 意図的に EN のみに存在する redirect stub page 等、
# 3 locale 均等を要求すると false positive になる marker を登録する。
LOCALE_EXEMPT_MARKERS = {
    "z262-redirect",  # fix_index_404_redirects.py: EN 向け redirect stub のみ (ja/pt は不要)
    "z243-sim-optout",  # normalize_layout.py: EN の局面ページだけ帯・追従ボタンを外した目印
    "z243-float-optout",  # content_v2/build_v2.py: 技のページ（技マップのある言語）だけ追従ボタンを外した目印
}
# z243-sim-optout があるページは、帯（bottom）と追従ボタン（float）を意図して外している。
# 数の比較では「あるもの」として数え、目印も帯も無いページ（入れ忘れ）だけを差として出す。
SIM_OPTOUT_COVERS = ("z243-bottom-cta", "z243-float-cta")
# z243-float-optout があるページ（技のページ。案内を「復習に入れる」と下の帯だけにした）は、
# 追従ボタンを意図して外している。数の比較では「あるもの」として数える。
FLOAT_OPTOUT_COVERS = ("z243-float-cta",)
# 検索に出さないページ（noindex。転送ページや古い重複）は数えない。
# Why: 絞り込みで検索に出すページが減ると、noindex の古いページ数件の差だけで 1% を超えてしまう。
#      帯や追従ボタンの入れ忘れが問題になるのは検索から来る人が見るページだけ。
NOINDEX_RE = re.compile(r'<meta\s+name=["\']robots["\']\s+content=["\'][^"\']*noindex', re.I)


def count_markers_per_lang() -> dict[str, dict[str, int]]:
    """{lang: {marker: count}}"""
    out: dict[str, dict[str, int]] = {lang: defaultdict(int) for lang in LANG_DIRS}
    for lang in LANG_DIRS:
        d = ROOT / lang
        if not d.exists():
            continue
        for fp in d.glob("*.html"):
            if fp.name in ("index.html", "404.html"):
                continue
            try:
                c = fp.read_text(encoding="utf-8")
            except Exception:
                continue
            if NOINDEX_RE.search(c[:4000]):
                continue
            found = {m.group(1) for m in MARKER_RE.finditer(c)}
            for m in MARKER_RE.finditer(c):
                out[lang][m.group(1)] += 1
            covered = set()
            if "z243-sim-optout" in found:
                covered.update(SIM_OPTOUT_COVERS)
            if "z243-float-optout" in found:
                covered.update(FLOAT_OPTOUT_COVERS)
            for mk in covered - found:
                out[lang][mk] += 1
    return out


def find_divergence(counts: dict[str, dict[str, int]]) -> list[dict]:
    """Find markers where en/ja/pt counts differ by >5%."""
    findings = []
    all_markers = set()
    for lang_counts in counts.values():
        all_markers.update(lang_counts.keys())

    for marker in sorted(all_markers):
        # z262: 完全免除 marker (EN-only redirect stub 等) — parity 判定対象外
        if marker in LOCALE_EXEMPT_MARKERS:
            continue
        # z255: per-page Gemini 生成 marker は count divergence も対象外
        # (incomplete deployment 中の WARNING で出して fail させない、
        #  完全 deploy 後は exception 解除する設計)
        if marker in PER_PAGE_GENERATED_MARKERS:
            continue
        per_lang = {lang: counts[lang].get(marker, 0) for lang in LANG_DIRS}
        max_count = max(per_lang.values())
        min_count = min(per_lang.values())
        if max_count == 0:
            continue
        diff_pct = (max_count - min_count) / max_count
        if diff_pct > DIVERGENCE_THRESHOLD:
            findings.append({
                "id": "LOCALE_PARITY_DIVERGENCE",
                "severity": "🔴",
                "marker": marker,
                "counts": per_lang,
                "diff_pct": round(diff_pct * 100, 1),
                "description": (
                    f"{marker}: en={per_lang['en']}, ja={per_lang['ja']}, pt={per_lang['pt']} "
                    f"(diff {round(diff_pct*100,1)}% > {int(DIVERGENCE_THRESHOLD*100)}%)"
                ),
            })

    # z255: WARNING として PER_PAGE markers の deployment 状況を表示
    # (sile fail でなく、user に「incomplete deployment 中」 を可視化)
    for marker in sorted(PER_PAGE_GENERATED_MARKERS & all_markers):
        per_lang = {lang: counts[lang].get(marker, 0) for lang in LANG_DIRS}
        if max(per_lang.values()) == 0:
            continue
        max_count = max(per_lang.values())
        min_count = min(per_lang.values())
        if max_count != min_count:
            findings.append({
                "id": "PER_PAGE_MARKER_INCOMPLETE",
                "severity": "🟡",
                "marker": marker,
                "counts": per_lang,
                "description": (
                    f"{marker} (per-page generated): en={per_lang['en']}, ja={per_lang['ja']}, pt={per_lang['pt']} "
                    f"— 3 locale 同 page で deploy するか、全 rollback して clean state へ"
                ),
            })
    return findings


def check_marker_content_consistency() -> list[dict]:
    """z176d (穴 #2): marker 内のコンテンツがロケール内で一貫しているか確認。

    例: z176-bottom-cta が EN 1556 件あるはずが、新しいコピーへ更新時に
    1500 件は新コピー、56 件は旧コピーのまま、という drift を検出する。

    各 marker × locale で content 部分 (タグ/属性除いた可視テキスト) を hash 化し、
    1 locale 内で hash 種類が 2 以上なら drift。
    """
    import hashlib
    findings = []
    # z226: float-cta は </script> で終わる、bottom-cta は </div> で終わる。
    # 旧 BLOCK_RE は greedy で float-cta block の </style>...<script> 内に
    # YouTube embed が CSS 追記された 17 ファイルで false positive を誘発していた。
    # 解決: 各 marker pattern 別に終端を厳密定義。
    #   - z###-float-cta: 最初の `})();</script>` まで (closure 終了)
    #   - z###-bottom-cta: 最初の `</div>\n` まで
    #   - その他: 旧 fallback (次 marker / footer / body)
    FLOAT_BLOCK_RE = re.compile(
        r"<!-- (z\d{3,}-float-cta) -->(.*?\}\)\(\);</script>)", re.DOTALL,
    )
    BOTTOM_BLOCK_RE = re.compile(
        r"<!-- (z\d{3,}-bottom-cta) -->(.*?</div>)\s*\n", re.DOTALL,
    )
    OTHER_BLOCK_RE = re.compile(
        r"<!-- (z\d{3,}-(?!float-cta|bottom-cta)[\w-]+) -->(.*?)(?=<!-- z\d|<footer|</body>|$)",
        re.DOTALL,
    )
    # 可視テキストのみ残すため HTML タグ・属性・空白を正規化
    TAG_RE = re.compile(r"<[^>]+>")
    WS_RE = re.compile(r"\s+")

    def normalize(html: str) -> str:
        text = TAG_RE.sub(" ", html)
        text = WS_RE.sub(" ", text).strip()
        return text

    # {marker: {lang: {content_hash: count}}}
    per_marker_lang_hash: dict = {}
    for lang in LANG_DIRS:
        d = ROOT / lang
        if not d.exists():
            continue
        for fp in d.glob("*.html"):
            if fp.name in ("index.html", "404.html"):
                continue
            try:
                c = fp.read_text(encoding="utf-8")
            except Exception:
                continue
            # z226: 3 種類の BLOCK_RE を順に適用
            for block_re in (FLOAT_BLOCK_RE, BOTTOM_BLOCK_RE, OTHER_BLOCK_RE):
                for m in block_re.finditer(c):
                    marker = m.group(1)
                    content = normalize(m.group(2))
                    if not content:
                        continue
                    h = hashlib.sha256(content.encode("utf-8")).hexdigest()[:10]
                    per_marker_lang_hash.setdefault(marker, {}).setdefault(lang, {}).setdefault(h, 0)
                    per_marker_lang_hash[marker][lang][h] += 1

    # 各 marker × locale で hash 種類を数える。複数あれば drift。
    for marker, lang_data in per_marker_lang_hash.items():
        # z262: 完全免除 marker は content drift 対象外
        if marker in LOCALE_EXEMPT_MARKERS:
            continue
        # z255: per-page Gemini 生成 marker は content drift 対象外
        if marker in PER_PAGE_GENERATED_MARKERS:
            continue
        for lang, hash_counts in lang_data.items():
            if len(hash_counts) > 1:
                # ノイズ低減: 最頻出を「正規」とし、それ以外の合計が >1% なら fail
                total = sum(hash_counts.values())
                sorted_h = sorted(hash_counts.items(), key=lambda x: -x[1])
                primary_hash, primary_count = sorted_h[0]
                drift_count = total - primary_count
                drift_pct = drift_count / total
                # 同じ marker 内のコピー差は drift。z176d: threshold=0 (any drift = fail)
                # 1 ファイルでも違うコピーがあれば検出する。
                findings.append({
                    "id": "MARKER_CONTENT_DRIFT",
                    "severity": "🔴",
                    "description": (
                        f"{marker} ({lang}): {len(hash_counts)} 種類のコピー存在 "
                        f"(主要 {primary_count} / 異なる {drift_count} = {round(drift_pct*100,1)}%) "
                        f"→ patch_*.py 再実行 or marker を bump (z### 番号上げ) で全更新"
                    ),
                })
    return findings


def find_orphan_markers(counts: dict[str, dict[str, int]]) -> list[dict]:
    """Markers in HTML output that no generator script produces.
    These will be erased on next regeneration → silent regression."""
    findings = []
    # All markers seen in HTML
    html_markers = set()
    for lang_counts in counts.values():
        html_markers.update(lang_counts.keys())

    # All markers produced by any generator script
    script_markers = set()
    for fp in (ROOT / "scripts").glob("*.py"):
        try:
            c = fp.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for m in MARKER_RE.finditer(c):
            script_markers.add(m.group(1))

    orphans = html_markers - script_markers
    for marker in sorted(orphans):
        # Estimate scope
        total = sum(counts[lang].get(marker, 0) for lang in LANG_DIRS)
        findings.append({
            "id": "ORPHAN_MARKER",
            "severity": "🟡",
            "marker": marker,
            "html_count": total,
            "description": (
                f"{marker}: HTML に {total} 件あるが、生成元スクリプトが見つからない "
                f"→ 次回 generate で剥がれる可能性 (script に再追加 or HTML から手動削除)"
            ),
        })
    return findings


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ci", action="store_true", help="CI mode: exit 1 if 🔴 > 0")
    args = parser.parse_args()

    counts = count_markers_per_lang()

    print("=" * 70)
    print("🛡️  Wiki locale parity check (z176b)")
    print("=" * 70)
    print()

    # Per-marker summary
    all_markers = set()
    for lc in counts.values():
        all_markers.update(lc.keys())
    print(f"Markers detected: {len(all_markers)}")
    for marker in sorted(all_markers):
        per_lang = {lang: counts[lang].get(marker, 0) for lang in LANG_DIRS}
        print(f"  {marker}: en={per_lang['en']:>5}, ja={per_lang['ja']:>5}, pt={per_lang['pt']:>5}")
    print()

    # Findings
    divergence = find_divergence(counts)
    orphans = find_orphan_markers(counts)
    content_drift = check_marker_content_consistency()
    all_findings = divergence + orphans + content_drift
    criticals = [f for f in all_findings if f["severity"] == "🔴"]
    warnings = [f for f in all_findings if f["severity"] == "🟡"]

    if criticals:
        print(f"🔴 Critical: {len(criticals)}")
        for f in criticals[:20]:
            print(f"  🔴 [{f['id']}] {f['description']}")
    if warnings:
        print(f"🟡 Warning:  {len(warnings)}")
        for f in warnings[:20]:
            print(f"  🟡 [{f['id']}] {f['description']}")
    if not all_findings:
        print("✅ Locale parity OK — all markers consistent across en/ja/pt")
        print("✅ All markers traceable to generator scripts (no orphans)")

    if args.ci and criticals:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
