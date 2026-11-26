---
name: line-funnel
description: 短いヒアリング（商品・価格・ターゲット・特典・セミナー日程など）から、LINE公式アカウントの導線一式（導線図・ステップ配信の文面と配信時刻・リッチメニュー・タグ設計・セミナー/個別相談の着席リマインド）を設計し、Markdownの文面集とCSV/JSONの配信表に書き出す。「LINE導線を作って」「ステップ配信を設計して」「LINEのシナリオを書いて」「着席リマインドを作って」で使う。LINEのAPIは呼ばず、何も送信しない。
---

# line-funnel：LINE導線構築エージェント

## このスキルがすること・しないこと
- する：ヒアリング → 設計図（plan.json）づくり → 文面を書く → 点検 → 文面集（copy.md）と配信表（steps.csv）、取り込み用の汎用JSONを書き出す
- しない：LINEのAPIを呼ぶ、配信を予約する、友だちに送る、ツールに登録する。**送信・登録は必ず人が管理画面で、中身を読んでから行う。**

## 手順（この順に進める）

### 1 ヒアリング
`templates/questionnaire.md` の質問を、1回に3問ずつ聞く。分からない項目は【】で空けたまま進めてよい。
答えは作業フォルダの `line_funnel/answers.json` に書く（形は キット直下の `examples/sample_answers.json` と同じ）。

### 2 骨組みを作る

```
python3 .claude/skills/line-funnel/scripts/make_skeleton.py line_funnel/answers.json > line_funnel/plan.json
```

標準の6本の流れ（A 教育／B セミナー着席／C 相談の案内／D 相談の着席／E 販売／F 購入後）と、配信の時刻が入る。本文は【本文：〜】の空欄。
個別相談をしない商品なら answers.json の `consult.enabled` を false にする（D が消える）。

### 3 本文を書く
`templates/step_patterns.md` の「1通ごとの役割」と「書き方の決まり」を読んでから、plan.json の各 `bubbles[].text` を書く。あわせて `tags`・`segments`・`keyword_replies`・`rich_menu` を埋める（例：キット直下の `examples/sample_plan.json`）。

決まり（守れないときは書かずに質問する）：
- 収入・実績・お客様の声を作らない。本人の実績が分からなければ【発信者の実績】と空ける
- 期限・人数の限定は、本当にあるものだけ書く
- 「必ず」「誰でも」「確実に」で効果を約束しない
- 【】は「あとで埋める所」専用。見出しの飾りに使わない（点検で空欄として数える）
- 名前の差し込みは plan.json の `meta.name_token`（初期値 `{{name}}`）だけを使う

### 4 点検して書き出す

```
python3 .claude/skills/line-funnel/scripts/build_funnel.py line_funnel/plan.json --out line_funnel/out
```

- 終了コード 1（NG あり）なら、表示された NG を直して、0 になるまでくり返す
- 「注意」は理由を確かめて、残すなら残す理由を本人に伝える
- 使うツールの名前の記号が違うときは `--name-token "%name%"` のように置き換えて出す

### 5 本人に渡す
次の4つを伝えて終わる。
1. `out/copy.md`（文面集）と `out/steps.csv`（配信表）の場所
2. `out/check_report.md` の「月の通数の見込み」と、収まりそうなプラン（料金は必ず公式で確認してもらう）
3. 【】の一覧（埋めてもらう所）
4. 「送信・登録はまだ何もしていません。試し用アカウントで自分1人に送って確かめてから、本番に入れてください」

## 参考
- `templates/line_rules.md`：通数の数え方・料金・規約で気をつけること（設計の前に必ず読む）
- `templates/step_patterns.md`：1通ごとの役割、書き方
- `templates/questionnaire.md`：ヒアリングの質問
