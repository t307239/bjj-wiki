# スパーリングシミュレーターの「1局面クイズ」投稿（X / Instagram）

目的: 2/1 の判断（有料の案内を50人以上が見て、1件でも払うか）までに、シミュレーターを見る人を増やす。
型: 1つの局面と3つの選択肢を見せ、答えは出さない。「答えはシミュレーターで」と誘導する。

## 作り方
```bash
python3 scripts/sns_simulator_cards.py          # 全部
python3 scripts/sns_simulator_cards.py --only closed_guard_attack
```
- 文面は `sns/simulator_posts.json`。局面を足すときはここに1件足して再実行する。
- 出力は `sns/simulator_cards/<id>/`（Instagram 3枚 + X 1枚）。

## 計測（ref）
- リール・ストーリーはそれぞれ `ref=ig_reel` / `ref=ig_story` を使う。
- Instagram はキャプションのリンクが押せないので、プロフィールのリンクを `https://bjj-app.net/simulator?ref=ig_bio` にする。
- X は投稿ごとに `?ref=x_<id>` を付ける。
- 件数は bjj-app の `simulator_events`（ref 別、offer_view のユニーク anon_id）で見る。

## 頻度
- Instagram: 月・水・金の3回（カルーセル3枚）。
- Instagram リール: 週1本（土曜）。ストーリー: クイズの当日に投票、2日後に割合。
- X: 同じ日に1回（画像1枚 + リンク）。X は後回しの方針。
- 5局面で約2週間。3週目からは同じ局面を「多かった答え」付きで出し直す（答えそのものは出さない）。

## 投稿案（最初の5本）

### 1. Closed guard（無料の局面）— 12/18(金)
画像: `simulator_cards/closed_guard_attack/`

Instagram:
```
Closed guard. They posture up and break your grip. 3 minutes left, tied 0-0.

A, B or C? Drop it in the comments.

Two of these work. One gets your guard passed. Play it free in the simulator (no signup), link in bio.

#bjj #brazilianjiujitsu #jiujitsu #bjjlifestyle #grappling
```
X:
```
Closed guard. They posture up and break your grip. Tied 0-0, 3 min left.

A, B or C?

Play it free, no signup: https://bjj-app.net/simulator?ref=x_closed_guard_attack
#BJJ
```

### 2. Half guard（無料の局面）— 12/21(月)
画像: `simulator_cards/half_guard_bottom/`

Instagram:
```
Bottom half guard. They have the crossface and you're getting flattened. Down 2 points.

A, B or C?

One of these loses you the match on points. Try it free in the simulator, link in bio.

#bjj #halfguard #brazilianjiujitsu #jiujitsu #grappling
```
X:
```
Bottom half guard, crossface on, down 2.

A, B or C?

Try it free: https://bjj-app.net/simulator?ref=x_half_guard_bottom
#BJJ
```

### 3. Back control（Pro の局面）— 12/23(水)
画像: `simulator_cards/back_control/`

Instagram:
```
You've got the back. Hooks in, seatbelt locked, 90 seconds left. They two-on-one your choking arm.

A, B or C?

One of these gives up the best position in BJJ. This spot is in Simulator Pro. Two spots are free to try, link in bio.

#bjj #backcontrol #brazilianjiujitsu #jiujitsu #grappling
```
X:
```
Back control, 90 seconds left, they're two-on-one on your choking arm.

A, B or C?

https://bjj-app.net/simulator?ref=x_back_control
#BJJ
```

### 4. Mount escape（Pro の局面）— 12/25(金)
画像: `simulator_cards/mount_escape/`

Instagram:
```
Stuck under high mount, arms pinned, down 4 with two minutes left.

A, B or C?

One of these leaves your arms exposed. Link in bio to play it.

#bjj #mountescape #brazilianjiujitsu #jiujitsu #grappling
```
X:
```
High mount, arms pinned, down 4, two minutes left.

A, B or C?

https://bjj-app.net/simulator?ref=x_mount_escape
#BJJ
```

### 5. Standing（Pro の局面）— 12/28(月)
画像: `simulator_cards/standing_takedown/`

Instagram:
```
Collar-and-elbow tie. Match starts in 3 seconds.

A, B or C?

Only two of these are the right call. Link in bio.

#bjj #takedown #brazilianjiujitsu #jiujitsu #grappling
```
X:
```
Collar-and-elbow tie, 3 seconds to go. What's your first move?

A, B or C?

https://bjj-app.net/simulator?ref=x_standing_takedown
#BJJ
```

## 週1本の短い動画（リール）
カルーセルとは別に、週1本、シミュレーターの画面を15〜30秒見せる。毎週土曜を目安にする。

台本（例: closed guard、約20秒）:
| 秒 | 画面 | 文字（画面に重ねる） |
|---|---|---|
| 0〜3 | 局面の説明文が出たところ | Closed guard. They posture up. What's your move? |
| 3〜8 | 3つの選択肢を指でなぞる | A, B or C? |
| 8〜12 | 1つを選ぶ（わざと外れを選ぶ） | I picked C... |
| 12〜17 | 結果と解説が出る | Guard passed. Bench press is a setup, not a move. |
| 17〜20 | 局面一覧（鍵の付いた局面が見える） | 2 spots free. Link in bio. |

作り方:
1. 携帯で `https://bjj-app.net/simulator?ref=ig_reel` を開き、画面収録で1局面を解く（声なし）。
2. Instagram のリール編集で長さを20秒前後に切り、上の文字を重ねる。音は Instagram の音源から静かなものを選ぶ。
3. キャプションは「A, B or C? Comment yours. Link in bio.」とハッシュタグ3〜5個。
- 外れを選んで見せるのは、正解を出さずに「自分ならどうする」を考えてもらうため。
- 個人情報が映らないよう、ログインしていない状態で収録する。

## 2日後のストーリー（答えの割合）
1. クイズを出した日に、同じ局面をストーリーでも出し、クイズスタンプではなく投票スタンプ（A / B / C）を付ける。
2. 2日後、投票とコメントの割合を1枚のストーリーで出す。例:
   `Closed guard: A 48% · B 31% · C 21%. Were you right? Play it in the simulator → link in bio`
3. 正解はここでも出さない。ストーリーにリンクスタンプ（`https://bjj-app.net/simulator?ref=ig_story`）を付ける。
- 投票が少ない間（合計10票未満）は割合ではなく「Most of you picked A」のように書く。

## コメントへの返信の型
正解を言わずに、シミュレーターへ案内する。1つの投稿で同じ文を繰り返さない。
- A/B/C だけのコメント: `Solid pick. The sim tells you if it holds up, link in bio.`
- 理由付きのコメント: `Good read on the hips. Curious what you'd do if they post a hand, try it in the sim.`
- 「答えは？」: `Not giving it away. It's free to play, link in bio.`
- 反論や別の技の提案: `Fair, that's not one of the three here, but it'd be a good spot to add. Mind if I use it?`
- 「アプリ？有料？」: `The simulator is free for 2 spots, no signup. The rest is in Pro.`
- 返すのは投稿から24時間以内を目安にする。

## 注意
- 投稿・プロフィールの変更・自動投稿の有効化は、としきさんが中身を見て OK を出してから。
- 古い `scripts/auto_post_x.py` は使わない。X の開発者アカウントは 2026-11-21 に停止しており、X API はリンク付き投稿が1件 $0.20 かかる。
