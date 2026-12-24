# Second Look ｜ 柔術用語の表記と見分け方

第1号・第2号の編集用。日本語の技名は [Wikiの用語集](../data/glossary.csv) を優先し、未収録の言葉は国内の教則と選手の解説で確認する。英語は本文での表記を示す。教則名・引用は出典のつづりを保つ。

## 回転してバックを狙う場面

| 日本語 | 英語 | 見分け方・使い方 |
| --- | --- | --- |
| **ベリンボロ** | **berimbolo** | デラヒーバなどから体を反転させ、相手の腰の下を回って背中を狙う。見出しでは Berimbolo。 |
| デラヒーバガード | De La Riva guard | 相手の脚に外から脚を巻きつけるガード。本文ではデラヒーバ、英語では初出後に DLR と略してよい。 |
| クラブライド | crab ride | ここでは相手の背後から脚を掛け、腰や脚の動きを制御する形。ベリンボロから移ることも、別の入り方もある。 |
| バックテイク | back take | 背後を取る動作。背後を取った後に保つ状態はバックコントロール（back control）。 |

国内の用例は [大柳敬人の教則](https://bjj-lab.com/products/berimbolo-system-by-keito-oyanagi) と [シェイ・モンテギューのセミナー](https://bjj-lab.com/collections/bjj-lab-lounges/products/crabride-seminar-by-shay-montague) を参照。英語表記は [Mikey Musumeci の教則](https://bjjfanatics.com/products/the-berimbolo-system-part-2-by-mikey-musumeci)、動作の概要は [BJJ Heroes](https://www.bjjheroes.com/techniques/the-berimbolo) でも確認できる。

「ベルンボロ」「ベルリンボロ」は、今回の資料では独立した技名として確認できない。本文では「ベリンボロ」に統一する。「トップボロ」「ラダーボロ」など、教則で名前の付いた派生技はそのまま残す。

## 第2号で使い分ける3つのフック

| 表記 | この場面での役割 | 確認箇所 |
| --- | --- | --- |
| クラブライドのフック（crab hooks） | 相手の両脚を制御し、膝の上に引き込む。 | [PJ Barch 1:45](https://www.youtube.com/watch?v=-0xdWKfbbYE&t=105s) |
| トップフック（top hook） | Espen が左脚を上からかぶせ、かかとで相手の腰を横へ引く。この場面での本人の呼び方。 | [Espen Mathiesen 3:24](https://www.youtube.com/watch?v=yBPqsi4NfGQ&t=204s) |
| バックのフック（back hooks） | 背後から相手の脚の内側に足を入れ、バックを固める。片足と両足を区別する。 | [PJ 2:10](https://www.youtube.com/watch?v=-0xdWKfbbYE&t=130s)・[再実演 3:35](https://www.youtube.com/watch?v=-0xdWKfbbYE&t=215s) |

PJ の解説では、クラブライドを保ってシートベルトを取り、その後でバックのフックを入れる。Espen のトップフックは腰を動かすための片脚で、両足を入れた時点は未確認。両者が逆の順序を選んだとは判定できない。

## 手の位置

| 日本語 | 英語 | 何を見ればよいか |
| --- | --- | --- |
| ボディロック | body lock | 胴を両腕で抱え、手を組んでいるか。左右の腰を別々につかむ場合は、そのまま書く。 |
| シートベルト | seatbelt | 一方の腕を肩越し、もう一方を反対側の脇下に通し、胸の前で手を組む。資料によっては seat belt とも書く。 |
| アームドラッグ | arm drag | 相手の腕を引き、自分と相手の位置をずらす。上腕をつかんだ瞬間だけなら「上腕をつかむ」と書く。 |

[元の相談](https://www.reddit.com/r/bjj/comments/1yeyjd6/comment/19tx95ntch90k/) にある double waist grip だけでは、両手を組んでいたかは分からない。[PJ の入り方](https://www.youtube.com/watch?v=-0xdWKfbbYE&t=61s) と [Espen の腕の使い方](https://www.youtube.com/watch?v=yBPqsi4NfGQ&t=214s) を分けて見る。

## 公開前の確認

1. 自動字幕で見慣れない語が出たら、教則の原題・目次と照合する。新しい技名か誤変換かを判断できない場合は保留する。
2. フックを比べるときは「どこに掛けて何を動かしたか」を書く。解説の時刻と映像上の接触時刻を区別する。元映像の通常再生と該当箇所を確認済み。隠れた足の位置と正確な接触時刻は未確認。
3. リポジトリのルートで `node --test scripts/test_second_look_02.cjs` を実行する。既知の誤表記は日本語版の連載記事で検出する。動作の意味と選手固有の呼称は原典で確認する。
