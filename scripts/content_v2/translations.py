#!/usr/bin/env python3
"""英語の元データを直したとき、訳が古いまま残らないようにする。

使い方:
  python3 scripts/content_v2/translations.py --check          # 古い訳・足りない訳・形のずれがあれば exit 1（make verify）
  python3 scripts/content_v2/translations.py --todo           # 訳し直す所を、今の英語つきで一覧にする
  python3 scripts/content_v2/translations.py --todo --json    # 同じ一覧を JSON で（訳を頼むときに渡す）
  python3 scripts/content_v2/translations.py --stamp ja/armbar pt/armbar   # 訳し直したあとに記録する
  python3 scripts/content_v2/translations.py --stamp ja       # その言語を全部記録する（まとめて訳し直したとき）

見ているもの（英語が元、ほかの言語はその訳）:
  - content/v2/<lang>/<slug>.json   ページの本文
  - data/glossary.csv               技の名前（列 = 言語）
  - templates/messages/<lang>.yml   メニューなどの言葉

Why: 日本語とポルトガル語は英語から訳したものを別ファイルで持っている。英語を直しても訳は自動では
変わらないので、言語を増やすほど直し漏れが増える。そこで「どの英語を元に訳したか」を項目ごとの
短いハッシュで data/translations.lock.json に残し、今の英語と比べる。文そのものは持たないので
ロックファイルは小さく、比べるのに git の履歴も要らない（CI の浅い clone でも動く）。

形（ページの種類・動画・関連ページ・節の並び・段落や手順の数・本文中のリンク先）は訳でも英語と
同じでなければならない。これは訳の古さとは別に、毎回そのまま英語と比べる。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from locales import DRAFTS, LANGS, SOURCE, TARGETS  # noqa: E402

# 訳を確かめる言語。訳している途中の言語（DRAFTS）も、あるファイルだけは形と古さを確かめる
CHECKED = TARGETS + DRAFTS

REPO = Path(__file__).resolve().parents[2]
PAGES = REPO / "content" / "v2"
GLOSSARY = REPO / "data" / "glossary.csv"
MESSAGES = REPO / "templates" / "messages"
LOCK = REPO / "data" / "translations.lock.json"

# 訳さずに英語と同じ値を持つ項目（ページの形）。ほかの文字列はすべて訳す文として扱う
STRUCT_KEYS = {"kind", "video", "related", "role", "id"}
# messages の中で訳さない項目（URL・色・言語切り替えのラベル）
MSG_STRUCT_KEYS = {"href", "cta_href", "color", "url", "flag"}
# Why: シミュレーターの案内は英語のページにだけ出す（有料版の入口が英語だけのため）。訳は持たない
MSG_SOURCE_ONLY = ("cta_sim.",)
LINK_RE = re.compile(r"\[([^\]]+)\]\(([a-z0-9-]+)\)")
HASH_LEN = 10


def h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:HASH_LEN]


# ---------------------------------------------------------------- 取り出し

def walk(o, path: str, struct_keys: set[str]):
    """(path, 値, 形の項目か) を順に返す。"""
    if isinstance(o, dict):
        for k, v in o.items():
            p = f"{path}.{k}" if path else k
            if k in struct_keys:
                yield p, v, True
            else:
                yield from walk(v, p, struct_keys)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk(v, f"{path}[{i}]", struct_keys)
    elif isinstance(o, str):
        yield path, o, False
    else:
        yield path, o, True


def page_units(lang: str) -> dict[str, dict]:
    """ページごとに {texts: {path: 文}, shape: 形} を返す。"""
    out = {}
    d = PAGES / lang
    for js in sorted(d.glob("*.json")) if d.exists() else []:
        obj = json.loads(js.read_text(encoding="utf-8"))
        texts, shape = {}, []
        for p, v, is_struct in walk(obj, "", STRUCT_KEYS):
            if is_struct:
                shape.append((p, v))
            else:
                texts[p] = v
                # Why: リンク先は訳でも同じページを指す。どの言葉にリンクを付けるかは言語で変わってよい
                shape.append((p, sorted(set(m.group(2) for m in LINK_RE.finditer(v)))))
        out[f"page:{js.stem}"] = {"texts": texts, "shape": shape, "file": js}
    return out


def glossary_units() -> dict[str, dict[str, dict]]:
    by_lang: dict[str, dict[str, dict]] = {lang: {} for lang in LANGS + DRAFTS}
    if not GLOSSARY.exists():
        return by_lang
    with open(GLOSSARY, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for lang in LANGS + DRAFTS:
                v = (r.get(lang) or "").strip()
                if v:
                    by_lang[lang][f"glossary:{r['slug']}"] = {"texts": {"name": v}, "shape": [], "file": GLOSSARY}
    return by_lang


def message_units(lang: str) -> dict[str, dict]:
    fp = MESSAGES / f"{lang}.yml"
    if not fp.exists():
        return {}
    try:
        import yaml  # type: ignore
    except ImportError:
        # Why: PyYAML が無い環境（enrich_sections の定期実行など）でもページの確認は止めない。CI では入れて確かめる
        print(f"NOTE {fp.relative_to(REPO)}: PyYAML が無いので飛ばした")
        return {}
    obj = yaml.safe_load(fp.read_text(encoding="utf-8")) or {}
    texts, shape = {}, []
    for p, v, is_struct in walk(obj, "", MSG_STRUCT_KEYS):
        if p.startswith(MSG_SOURCE_ONLY):
            continue
        (shape.append((p, v)) if is_struct else texts.__setitem__(p, v))
    return {"messages": {"texts": texts, "shape": shape, "file": fp}}


def all_units() -> dict[str, dict[str, dict]]:
    gl = glossary_units()
    units = {}
    for lang in LANGS + DRAFTS:
        u = page_units(lang)
        u.update(gl[lang])
        u.update(message_units(lang))
        units[lang] = u
    return units


# ---------------------------------------------------------------- 比べる

def load_lock() -> dict:
    if LOCK.exists():
        return json.loads(LOCK.read_text(encoding="utf-8"))
    return {}


def save_lock(lock: dict) -> None:
    """1行1ページで書く（差分を読みやすくするため）。"""
    lines = ["{"]
    langs = [lg for lg in CHECKED if lg in lock]
    for i, lang in enumerate(langs):
        lines.append(f'  {json.dumps(lang)}: {{')
        keys = sorted(lock[lang])
        for j, key in enumerate(keys):
            comma = "," if j < len(keys) - 1 else ""
            body = json.dumps(lock[lang][key], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            lines.append(f"    {json.dumps(key)}: {body}{comma}")
        lines.append("  }" + ("," if i < len(langs) - 1 else ""))
    lines.append("}")
    LOCK.write_text("\n".join(lines) + "\n", encoding="utf-8")


def hashes(unit: dict) -> dict[str, str]:
    return {p: h(t) for p, t in unit["texts"].items()}


def compare(units: dict, lock: dict) -> list[dict]:
    """問題の一覧を返す。kind: missing / orphan / shape / unstamped / stale"""
    src = units[SOURCE]
    issues = []
    for lang in CHECKED:
        tgt = units[lang]
        recorded = lock.get(lang, {})
        for key, su in src.items():
            tu = tgt.get(key)
            if tu is None:
                # Why: 訳している途中の言語は、まだ訳していないページがあってよい（ページを作らないので出ない）
                if lang in DRAFTS:
                    continue
                issues.append({"lang": lang, "key": key, "kind": "missing"})
                continue
            if su["shape"] != tu["shape"]:
                diff = sorted({p for p, _ in su["shape"]} ^ {p for p, _ in tu["shape"]}
                              | {p for (p, v), (q, w) in zip(su["shape"], tu["shape"]) if p == q and v != w})
                issues.append({"lang": lang, "key": key, "kind": "shape", "paths": diff[:8]})
                continue
            rec = recorded.get(key)
            if rec is None:
                issues.append({"lang": lang, "key": key, "kind": "unstamped"})
                continue
            now = hashes(su)
            changed = sorted(p for p in now if rec.get(p) != now[p])
            removed = sorted(p for p in rec if p not in now)
            if changed or removed:
                issues.append({"lang": lang, "key": key, "kind": "stale", "paths": changed + removed,
                               "source": {p: su["texts"][p] for p in changed}})
        for key in tgt:
            if key not in src:
                issues.append({"lang": lang, "key": key, "kind": "orphan"})
        for key in recorded:
            if key not in src and key not in tgt:
                issues.append({"lang": lang, "key": key, "kind": "orphan"})
    return issues


LABEL = {
    "missing": "訳がない",
    "orphan": "英語の元がない",
    "shape": "形が英語とちがう",
    "unstamped": "どの英語から訳したか記録がない",
    "stale": "英語が変わった",
}


def where(key: str, lang: str) -> str:
    kind, _, name = key.partition(":")
    if kind == "page":
        return f"content/v2/{lang}/{name}.json"
    if kind == "glossary":
        return f"data/glossary.csv の {name} の {lang} 列"
    return f"templates/messages/{lang}.yml"


def report(issues: list[dict], with_text: bool) -> None:
    for it in issues:
        print(f"{it['kind'].upper():9} {where(it['key'], it['lang'])}: {LABEL[it['kind']]}"
              + (f"（{', '.join(it['paths'][:6])}{' ほか' if len(it['paths']) > 6 else ''}）" if it.get("paths") else ""))
        if with_text and it.get("source"):
            for p, t in it["source"].items():
                print(f"    {p}: {t}")


# ---------------------------------------------------------------- 画面の言葉

# ページを作るスクリプトの中にある、言語ごとの画面の言葉（見出し・メニューなど）。
# Why: data/locales.json に言語を足したとき、ここが足りないと作る途中で止まる。先にどこが足りないかを出す
UI_DICTS = {
    "content_v2/build_v2.py": ["HEADINGS", "NEXT_HEADINGS.*"],
    "content_v2/build_hubs.py": ["KIND_HEADINGS", "MORE_LINKS", "INDEX_TEXT", "AZ_TEXT", "DESC", "AZ_DESC"],
    "content_v2/build_tools.py": ["TEXT"],
    "normalize_layout.py": ["MENU", "MENU_ARIA", "SKIP_TEXT", "FLAG", "FOOTER", "SUMMARY_LABEL"],
}


def ui_issues() -> list[str]:
    import importlib.util

    out = []
    scripts = REPO / "scripts"
    for rel, names in UI_DICTS.items():
        fp = scripts / rel
        spec = importlib.util.spec_from_file_location(f"_ui_{fp.stem}", fp)
        mod = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(fp.parent))
        try:
            spec.loader.exec_module(mod)  # type: ignore[union-attr]
        finally:
            sys.path.pop(0)
        for name in names:
            base, _, star = name.partition(".")
            obj = getattr(mod, base)
            groups = obj.items() if star else [(None, obj)]
            for sub, d in groups:
                lack = [lg for lg in LANGS if lg not in d]
                if lack:
                    label = f"{base}[{sub!r}]" if sub else base
                    out.append(f"scripts/{rel} の {label} に {', '.join(lack)} がない")
    return out


# ---------------------------------------------------------------- 記録

def stamp(units: dict, lock: dict, targets: list[str]) -> int:
    src = units[SOURCE]
    bad = n = 0
    for t in targets:
        lang, _, name = t.partition("/")
        if lang not in CHECKED:
            print(f"ERROR {t}: {lang} は訳す言語ではない（{', '.join(CHECKED)}）")
            bad += 1
            continue
        if name:
            key = name if (":" in name or name == "messages") else f"page:{name}"
            keys = [key]
        else:
            # 言語ごと記録するときは、訳のあるものだけ（訳している途中の言語では全部はそろっていない）
            keys = [k for k in src if k in units[lang]]
        for key in keys:
            su, tu = src.get(key), units[lang].get(key)
            if su is None or tu is None:
                print(f"ERROR {lang}/{key}: 英語か訳のどちらかがない")
                bad += 1
                continue
            if su["shape"] != tu["shape"]:
                print(f"ERROR {lang}/{key}: 形が英語とちがうので記録しない（先に直す）")
                bad += 1
                continue
            lock.setdefault(lang, {})[key] = hashes(su)
            n += 1
        # 英語の元がなくなった記録は消す
        if not name:
            for key in [k for k in lock.get(lang, {}) if k not in src]:
                del lock[lang][key]
    save_lock(lock)
    print(f"translations: stamped {n}, errors {bad}")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--todo", action="store_true")
    g.add_argument("--stamp", nargs="+", metavar="LANG[/SLUG]")
    ap.add_argument("--json", action="store_true", help="--todo の結果を JSON で出す")
    a = ap.parse_args()

    units, lock = all_units(), load_lock()
    if a.stamp:
        return stamp(units, lock, a.stamp)

    issues = compare(units, lock)
    ui = ui_issues()
    for line in ui:
        print(f"UI        {line}")
    if a.todo and a.json:
        for it in issues:
            it["file"] = where(it["key"], it["lang"])
        print(json.dumps(issues, ensure_ascii=False, indent=1))
        return 0
    report(issues, with_text=a.todo)
    total = sum(len(u) for lang, u in units.items() if lang != SOURCE)
    draft = f"（訳している途中: {', '.join(DRAFTS)}）" if DRAFTS else ""
    print(f"translations: {len(CHECKED)} languages{draft}, {total} items, problems: {len(issues) + len(ui)}")
    if (issues or ui) and a.check:
        print("→ 訳し直す所: python3 scripts/content_v2/translations.py --todo"
              "（直したら --stamp ja/<slug> で記録。詳しくは docs/design/TRANSLATIONS.md）")
    return 1 if ((issues or ui) and a.check) else 0


if __name__ == "__main__":
    sys.exit(main())
