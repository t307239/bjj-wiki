# 英語の元データ（content/en）

英語ページの本文だけを JSON に取り出したもの。全言語を英語1つの元から作り直すための第1段階。
この段階では HTML を一切変えない。見た目は今のまま。

- `make content` … 英語 HTML から `content/en/<slug>.json` を書き出す
- `make content-check` … 元データが HTML とずれていないか、本文の取りこぼしがないか確かめる

## 入れるもの / 入れないもの

入れる: タイトル、説明、見出し、本文（段落・リスト・表）、FAQ、動画 ID、関連ページ、カテゴリ、難易度

入れない: ヘッダー・メニュー・フッター、要約ボックス、目次、宣伝やニュースレター枠、シェアボタン、道具紹介など、ページの飾り。
これらは描き直すときにテンプレート側で決める。

## 取り出し率

`--report` は HTML の本文と JSON の文章を 4 文字単位で比べ、97% 未満のページを出す。
2026-12-17 時点で 1,549 ページ中 4 ページ（95.9〜96.8%）。残りは FAQ のグループ見出しや「Q:」の付け方の差で、本文の欠けではない。

## 注意

- `source_sha1` は元にした HTML の指紋。HTML が後から変わると `--check` がずれを出す。
- 定期の enrich_sections が HTML を直すため、今は CI で止めない。元データを正にする段階で CI に入れる。

## 新しい型の試し描き（白地1列）

- `make preview` … 腕十字など3ページを `build/preview/` に描く（git に入れない、本番は変えない）
- `make preview PAGES="mount-escape closed-guard"` … ページを選んで描く
- 型: 白地1列（本文幅 680px）、見出しは短く、絵文字なし、アプリへの案内はページ最後に1つ、関連は4つまで
- スタイルは `template.css`

## 使い回しの文章（boilerplate.py）

過去の品質スコア用パッチ（`scripts/archive/patch_quality_boost.py`）が、見出しの少ないページに
型の節（Common Mistakes / Training Tips など）と型の FAQ を足していた。
トピック名を X に置き換えて数えると英語全体の 28.6%。試し描きではこれを外して描く。
`python3 scripts/content_source/boilerplate.py` で数を出せる。
