# m2_line_funnel — LINE導線構築エージェントキット

短いヒアリングから、LINE公式アカウントの導線一式を設計して書き出す Claude Code スキルです。
**設計と文面づくりだけをします。LINE の API は呼ばず、何も送信・登録しません。**

## できること
- 導線図（SNS → LINE登録 → 登録特典 → 教育ステップ → セミナー／個別相談 → 販売 → 購入後フォロー）
- ステップ配信の文面（登録直後〜販売〜購入後まで、配信タイミング付き）
- セミナー・個別相談の着席リマインド
- タグと配信先の絞り込み（セグメント）の設計、キーワード応答、リッチメニューの設計
- 点検（空欄・時刻の順番・夜間・長さ・言い過ぎ表現）と、月の通数の見込み
- 書き出し：文面集 `copy.md`／配信表 `steps.csv`／汎用 `scenarios.json`／`richmenu.json`／`check_report.md`

## 中身

```
.claude/skills/line-funnel/
  SKILL.md                     エージェントの手順書（5工程）
  templates/questionnaire.md   ヒアリングの質問17個
  templates/step_patterns.md   1通ごとの役割と書き方（A〜F の6本・25通）
  templates/line_rules.md      通数の数え方・料金・規約で気をつけること
  scripts/make_skeleton.py     answers.json → plan.json（骨組み・本文は空欄）
  scripts/build_funnel.py      plan.json → 文面集・配信表・点検結果
examples/
  sample_answers.json          架空の講座のヒアリング結果
  sample_plan_skeleton.json    make_skeleton.py の出力
  sample_plan.json             本文を書き込んだ設計図
  sample_output/               build_funnel.py の出力（そのまま見られます）
```

## 入れ方
1. `.claude/skills/line-funnel` フォルダを、作業フォルダの `.claude/skills/` の下にコピーする
2. Claude Code を起動し直して「LINE導線を作って」と話しかける

必要なもの：Claude Code、Python 3.9 以上（標準ライブラリだけ）。APIキー・追加インストール・課金は不要です。

## 手で動かす場合

```
python3 .claude/skills/line-funnel/scripts/make_skeleton.py examples/sample_answers.json > plan.json
python3 .claude/skills/line-funnel/scripts/build_funnel.py examples/sample_plan.json --out ./out
python3 .claude/skills/line-funnel/scripts/build_funnel.py examples/sample_plan.json --out ./out --name-token "%name%"
```

build_funnel.py の終了コード：NG があれば 1、無ければ 0、入力の誤りは 2。

## 注意
- `examples/` の人物・商品・価格はすべて架空です
- 料金・通数の上限・規約は変わります。`templates/line_rules.md` は執筆時点の整理なので、本番前に LINE の公式ページで最新を確認してください
- `scenarios.json` は特定のツールの取り込み形式ではありません（汎用形式）。管理画面に手で入れるか、使うツールの形式に変換してください
- 本番に入れる前に、試し用のアカウントで自分1人に送って、時刻・名前の差し込み・リンクを確かめてください

## ライセンス
MIT License（LICENSE を参照）
