#!/usr/bin/env python3
"""ヒアリングの答え（answers.json）から、LINE導線の設計図の骨組み（plan.json）を作る。

- 通信はしません。LINE の API も呼びません。ファイルを読んで、ファイルを書くだけです。
- 本文は【】の空欄で出ます。本文は Claude Code（または自分）が templates/step_patterns.md を見て書きます。

使い方:
  python3 make_skeleton.py answers.json > plan.json
"""
import json
import sys

# 標準の導線（順番＝読む人が通る順）。timing の書き方は build_funnel.py の説明を参照。
STANDARD = [
    {
        "id": "A", "name": "登録〜セミナー申込（教育）", "base": "registered",
        "audience_ratio": 1.0, "stop_if_tags": ["セミナー申込"],
        "steps": [
            ("A1", "登録直後：あいさつ＋登録特典の受け取り方", {"after_minutes": 0}, "greeting", ["登録済"]),
            ("A2", "10分後：自己紹介と、このLINEで届くもの", {"after_minutes": 10}, "step", []),
            ("A3", "翌日 19:15：教育1 よくある勘違い", {"day": 1, "at": "19:15"}, "step", []),
            ("A4", "2日後 19:15：教育2 やり方の全体像", {"day": 2, "at": "19:15"}, "step", []),
            ("A5", "3日後 19:15：教育3 事例と、セミナーの案内", {"day": 3, "at": "19:15"}, "step", []),
            ("A6", "4日後 12:15：セミナー案内（未申込のみ）", {"day": 4, "at": "12:15"}, "step", []),
            ("A7", "5日後 20:00：セミナー最後の案内（未申込のみ）", {"day": 5, "at": "20:00"}, "step", []),
        ],
    },
    {
        "id": "B", "name": "セミナー申込〜着席", "base": "seminar_start",
        "audience_ratio": "seminar_signup_rate", "stop_if_tags": [],
        "steps": [
            ("B1", "申込直後：申込完了＋日時＋入る方法", {"on_tag": "セミナー申込"}, "step", []),
            ("B2", "前日 20:00：前日リマインド＋事前の質問", {"day": -1, "at": "20:00"}, "step", []),
            ("B3", "当日 12:00：当日リマインド", {"day": 0, "at": "12:00"}, "step", []),
            ("B4", "1時間前：あと1時間", {"before_minutes": 60}, "step", []),
            ("B5", "10分前：参加URL", {"before_minutes": 10}, "step", []),
        ],
    },
    {
        "id": "C", "name": "セミナー後〜個別相談の予約", "base": "seminar_end",
        "audience_ratio": "seminar_signup_rate", "stop_if_tags": ["面談予約"],
        "steps": [
            ("C1", "終了直後：お礼＋アーカイブ＋個別相談の案内", {"after_minutes": 0}, "step", []),
            ("C2", "翌日 19:15：個別相談で何をするか", {"day": 1, "at": "19:15"}, "step", []),
            ("C3", "2日後 19:15：迷っている人へ（日程を決めるだけでよい）", {"day": 2, "at": "19:15"}, "step", []),
        ],
    },
    {
        "id": "D", "name": "個別相談の着席リマインド", "base": "consult_start",
        "audience_ratio": "consult_rate", "stop_if_tags": [],
        "steps": [
            ("D1", "予約直後：予約確定＋事前アンケート", {"on_tag": "面談予約"}, "step", []),
            ("D2", "前日 19:15：前日リマインド＋考えてきてほしい3つ", {"day": -1, "at": "19:15"}, "step", []),
            ("D3", "1時間前：あと1時間", {"before_minutes": 60}, "step", []),
            ("D4", "10分前：参加URL", {"before_minutes": 10}, "step", []),
        ],
    },
    {
        "id": "E", "name": "販売（締切まで）", "base": "deadline",
        "audience_ratio": "consult_rate", "stop_if_tags": ["購入"],
        "steps": [
            ("E1", "締切2日前 19:15：申込の案内とよくある質問", {"day": -2, "at": "19:15"}, "step", []),
            ("E2", "締切前日 19:15：締切の予告", {"day": -1, "at": "19:15"}, "step", []),
            ("E3", "締切当日 12:00：本日締切", {"day": 0, "at": "12:00"}, "step", []),
        ],
    },
    {
        "id": "F", "name": "購入後フォロー", "base": "purchased",
        "audience_ratio": "buy_rate", "stop_if_tags": [],
        "steps": [
            ("F1", "購入直後：お礼＋最初にやること1つ", {"on_tag": "購入"}, "step", []),
            ("F2", "翌日 19:15：つまずきやすい所と質問の窓口", {"day": 1, "at": "19:15"}, "step", []),
            ("F3", "7日後 19:15：進み具合の確認", {"day": 7, "at": "19:15"}, "step", []),
        ],
    },
]


def main():
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    with open(sys.argv[1], encoding="utf-8") as f:
        a = json.load(f)

    seqs = []
    for s in STANDARD:
        if s["id"] == "D" and not a.get("consult", {}).get("enabled", True):
            continue
        steps = []
        for sid, label, timing, kind, tags in s["steps"]:
            steps.append({
                "id": sid, "label": label, "timing": timing, "kind": kind,
                "bubbles": [{"type": "text", "text": "【本文：" + label + "】"}],
                "add_tags": tags,
            })
        seqs.append(dict(s, steps=steps))

    plan = {
        "meta": {
            "title": a.get("product_name", "【商品名】") + " LINE導線設計",
            "name_token": a.get("name_token", "{{name}}"),
            "timezone": "+09:00",
        },
        "product": {
            "seller": a.get("seller_name", "【発信者名】"),
            "name": a.get("product_name", "【商品名】"),
            "price": a.get("price", "【価格】"),
            "target": a.get("target", "【ターゲット】"),
            "pain": a.get("pain", "【いちばんの悩み】"),
            "goal": a.get("goal", "【目指す状態（約束ではなく目標）】"),
            "sales_url": a.get("sales_url", "【申込URL】"),
        },
        "bonus": {"name": a.get("bonus_name", "【登録特典名】"),
                  "format": a.get("bonus_format", "【特典の形式】"),
                  "keyword": a.get("bonus_keyword", "特典")},
        "events": {
            "seminar": a.get("seminar", {}),
            "consult": a.get("consult", {}),
            "deadline": a.get("deadline", "【締切 例 2026-12-10T23:59:00+09:00】"),
        },
        "funnel_map": [
            {"stage": "SNS", "what": "、".join(a.get("sns", ["【SNS】"])) + " の投稿・プロフィールから登録リンクへ"},
            {"stage": "LINE登録", "what": "経路ごとに別の登録リンク（またはQR）を用意し、流入タグを付ける"},
            {"stage": "登録特典", "what": a.get("bonus_name", "【登録特典名】") + " をキーワード応答で渡す"},
            {"stage": "教育ステップ", "what": "3通の教育（勘違い→全体像→事例）"},
            {"stage": "セミナー", "what": "申込→着席リマインド→参加"},
            {"stage": "個別相談", "what": "セミナー後に案内→予約→着席リマインド"},
            {"stage": "販売", "what": "相談で合う人にだけ案内。締切は実際の締切だけを書く"},
            {"stage": "購入後フォロー", "what": "最初の1つをやってもらう→質問窓口→進み具合の確認"},
        ],
        "tags": [],
        "keyword_replies": [],
        "rich_menu": {},
        "sequences": seqs,
        "assumptions": {
            "monthly_new_friends": a.get("monthly_new_friends", 100),
            "existing_friends": a.get("existing_friends", 0),
            "broadcasts_per_month": a.get("broadcasts_per_month", 0),
            "seminar_signup_rate": 0.3, "consult_rate": 0.1, "buy_rate": 0.03,
            "example_registered_at": a.get("example_registered_at", "【例 2026-12-01T20:00:00+09:00】"),
            "example_consult_at": a.get("example_consult_at", "【例 2026-12-08T20:00:00+09:00】"),
            "example_purchased_at": a.get("example_purchased_at", "【例 2026-12-09T21:00:00+09:00】"),
        },
    }
    json.dump(plan, sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == "__main__":
    main()
