# 訳の管理と、言語を足すとき

英語（`content/v2/en`）が元で、日本語・ポルトガル語・スペイン語はその訳を別ファイルで持っている。
英語を直しても訳は自動では変わらないので、どの英語から訳したかを記録して、ずれたら止める。

## 何を見ているか

| 元（英語） | 訳 |
| --- | --- |
| `content/v2/en/<slug>.json`（本文） | `content/v2/<言語>/<slug>.json` |
| `data/glossary.csv` の `en` 列（技の名前） | 同じ行の各言語の列 |
| `templates/messages/en.yml`（メニューなど） | `templates/messages/<言語>.yml` |

- 訳した時点の英語を、項目ごとの短いハッシュで `data/translations.lock.json` に残している。文そのものは持たない。
- 形（ページの種類・動画・関連ページ・節の並び・段落や手順の数・本文中のリンク先）は、訳でも英語と同じでなければならない。どの言葉にリンクを付けるかは言語で変わってよい。
- `templates/messages` の `cta_sim.*` は英語のページにだけ出すので訳さない。
- ページを作るスクリプトの中の画面の言葉（見出し・メニュー・フッター）は、言語の一覧のすべての言語があるかを確かめる。

`make verify` と CI（GHA Regression Guard）で `scripts/content_v2/translations.py --check` が走る。

## 英語を直したとき

1. `content/v2/en/<slug>.json` を直す。
2. `make translations-todo` で、訳し直す所が今の英語つきで出る（`--todo --json` なら JSON。訳を頼むときに渡す）。
   - `STALE`: 英語が変わった。出た項目だけ訳し直せばよい。
   - `SHAPE`: 段落や手順の数、関連ページ、リンク先などが英語とちがう。英語に合わせる。
   - `MISSING`: 訳のファイルがない。
3. 訳を直したら記録する: `make translations-stamp PAGES="ja/<slug> pt/<slug>"`
   - 技の名前は `ja/glossary:<slug>`、メニューなどは `ja/messages`。
   - 言語ごと全部なら `PAGES=ja`。
4. いつもの流れ（`build_v2.py --apply` ほか）で HTML を作り直し、`make verify`。

訳を直さずに記録だけすると、古い訳が新しいものとして扱われる。記録は訳し直したあとにする。
英語の打ち間違いだけを直したときなど、訳を変えなくてよいときは、確かめたうえで記録だけしてよい。

## 言語の一覧

`data/locales.json` が正本。ページを作るスクリプトはここから読む:
`build_v2.py`・`build_hubs.py`・`build_tools.py`（`build_hubs.py` から）・`normalize_layout.py`・`apply_redirects.py`・`build_vercel_json.py`・`patch_sitemap.py`・`translations.py`。

## 言語を足すとき（例: スペイン語）

訳はいくつかの PR に分けて入れる。訳し終わるまではページを作らないので、まず「訳している途中」の言語として足す。

1. `data/locales.json` に1行足し、`"draft": true` を付ける（`code`・`hreflang`・`og_locale`）。
   - `draft` の言語は `LANGS`（ページを作る一覧）に入らず、`DRAFTS` に入る。sitemap・転送・メニュー・hreflang には出ない。
   - `translations.py --check` は、訳した分の形と古さだけを確かめる。まだ訳していないページは問題にしない。
2. 技の名前（`data/glossary.csv` の列）と `templates/messages/es.yml` を訳して `--stamp es` で記録する。（スペイン語はここまで済み）
3. 本文を訳す。確かめやすい大きさ（20〜50ページずつ）に分けて PR にし、訳したら `--stamp es/<slug>` で記録する。
4. 全部訳したら `"draft": true` を外す。`--check` が、スクリプトの中の画面の言葉（`UI`）と訳していないページ（`MISSING`）を出すので、出す PR で埋める（見出しは `build_v2.py` の `HEADINGS`、索引とトップは `build_hubs.py`、スキルツリーは `build_tools.py`、メニュー・フッター・旗は `normalize_layout.py`）。
5. ページを作る（スペイン語は PR #47 でこの順に流した）:
   1. `python3 scripts/content_v2/new_lang_pages.py --lang es --base pt --apply` — 訳のある slug とトップ・索引・スキルツリーの器を、近い言語のページから写して作る。言語の名前・og:image・計測のラベルと、写し元の言葉で残る所（`LEGACY_TEXT` に足す）を置き換える。
   2. `python3 scripts/apply_redirects.py --apply` — まとめたページの転送ページを新しい言語にも作る。
   3. `python3 scripts/content_v2/build_v2.py --apply` を2回 — 2回目で、関連ページの名前が新しい言語の見出しになる。
   4. `build_hubs.py --apply`・`build_tools.py --apply`・`python3 scripts/normalize_layout.py --apply`
   5. `python3 scripts/content_v2/sync_alternates.py --apply` — 全ページの hreflang・og:locale:alternate・言語の切り替えを、その slug のページがある言語にそろえる。
   6. `python3 scripts/patch_sitemap.py`・`python3 scripts/build_vercel_json.py --apply`
   7. 手で: ルートの `index.html`（言語を選ぶ所・hreflang）、`404.html`（切り替え・言語の判定・言葉）、`about.html`。
   8. 写し元の言語の言葉が残っていないか、ページを開いて確かめる。
6. チェック用のスクリプトは `from locales import LANGS` で一覧を読む。言語ごとの言葉を持つもの（`verify_single_pass.py` の `REL_TECH_PATTERNS` など）は新しい言語の分を足す。
7. スパーリング・シミュレーターは英語・日本語・ポルトガル語だけ（有料への案内があるので広げない）。ないページの言語には hreflang も切り替えも出さない。

## スペイン語の言葉の決めごと

中南米とスペインのどちらでも通じる言葉にする（tú で書く。vosotros・jalar・coger など地域でしか使わない言葉は避ける）。

| 英語 | スペイン語 |
| --- | --- |
| collar（道着の襟） | cuello / cuello del gi |
| lapel | solapa |
| collar tie | collar tie（ページで最初だけ「collar tie (agarre de nuca)」） |
| pull guard | sentarse en guardia（最初だけ「(pull guard)」） |
| submission | finalización |
| sweep / takedown | barrido / derribo |
| roll（動詞・名詞） | rodar / ronda・sparring |
| tap | dar el tap |
| crossface | cross-face |
| gi / no-gi | gi / no-gi（kimono は使わない） |

技の名前は `data/glossary.csv` の `es` 列が正本。heel hook・underhook・berimbolo など英語のまま使われている言葉は訳さない。
