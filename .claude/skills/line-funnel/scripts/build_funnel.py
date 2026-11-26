#!/usr/bin/env python3
"""LINE導線の設計図（plan.json）から、文面集・配信表・取り込み用ファイル・点検結果を作る。

通信はしません。LINE の API を呼ばず、何も送信しません。ファイルを書くだけです。

使い方:
  python3 build_funnel.py plan.json --out ./line_out
  python3 build_funnel.py plan.json --out ./line_out --name-token "%name%"   # 名前の差し込み記号を置換

出力（--out の中）:
  copy.md          文面集（Notion やドキュメントに貼れる Markdown）
  steps.csv        配信表（1吹き出し＝1行。Excel で開けるよう BOM 付き UTF-8）
  scenarios.json   汎用のシナリオ形式（各ツールに取り込むときの元データ）
  richmenu.json    リッチメニューの設計（領域と動作）
  check_report.md  点検結果と、月の通数の見込み

終了コード: 0 = NG なし / 1 = NG あり / 2 = 入力の誤り

timing の書き方（どれか1つ）:
  {"after_minutes": 10}          基準の時刻から10分後
  {"before_minutes": 60}         基準の時刻の60分前（セミナー・面談のリマインド）
  {"day": 1, "at": "19:15"}      基準の日から1日後の 19:15（-1 なら前日）
  {"on_tag": "セミナー申込"}       そのタグが付いた直後

base（順番の基準）:
  registered / seminar_start / seminar_end / consult_start / deadline / purchased
"""
import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, timedelta

# 料金表は変わります。必ず LINE ヤフー for Business の公式ページで最新を確認し、
# plan.json の "quota_plans" で上書きしてください（ここは初期値）。
DEFAULT_QUOTA_PLANS = [
    {"name": "コミュニケーションプラン", "monthly_fee": "0円", "free_messages": 200},
    {"name": "ライトプラン", "monthly_fee": "5,000円（税別）", "free_messages": 5000},
    {"name": "スタンダードプラン", "monthly_fee": "15,000円（税別）", "free_messages": 30000},
]

# 通数に数えない種類（あいさつメッセージ、キーワードへの応答＝reply）
FREE_KINDS = {"greeting", "reply"}

# 言い過ぎ・誤認のおそれがある言い回し（景品表示法・各種ガイドラインの観点）
RISKY = [
    ("必ず稼げ", "収入の約束に読めます。「目指す」「〜した例があります」に"),
    ("絶対に稼げ", "収入の約束に読めます"),
    ("確実に", "効果の断定に読めます"),
    ("誰でも", "「誰でも」は誤認のおそれ。対象を具体的に"),
    ("100%", "効果の断定に読めます"),
    ("元本保証", "金融商品と誤認されるおそれ"),
    ("不労所得が手に入", "約束に読めます。「目指す」に"),
    ("今だけ", "実際に期限・数量があるときだけ使う（無い限定は有利誤認のおそれ）"),
    ("残りわずか", "実数の根拠があるときだけ使う"),
]
NIGHT_START, NIGHT_END = 22 * 60 + 30, 7 * 60  # 22:30〜7:00 は夜間として注意


def parse_dt(s):
    if not isinstance(s, str) or "【" in s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def base_times(plan):
    ev = plan.get("events", {})
    asm = plan.get("assumptions", {})
    sem = ev.get("seminar", {}) or {}
    slots = sem.get("slots") or []
    s_start = parse_dt(slots[0]) if slots else None
    s_end = s_start + timedelta(minutes=int(sem.get("minutes", 90))) if s_start else None
    return {
        "registered": parse_dt(asm.get("example_registered_at")),
        "seminar_start": s_start,
        "seminar_end": s_end,
        "consult_start": parse_dt(asm.get("example_consult_at")),
        "deadline": parse_dt(ev.get("deadline")),
        "purchased": parse_dt(asm.get("example_purchased_at")),
    }


def resolve(timing, base_dt):
    """(例の送信日時 or None, 基準からの分 or None, 日本語の説明)"""
    if "on_tag" in timing:
        return None, 0, "タグ「%s」が付いた直後" % timing["on_tag"]
    if "after_minutes" in timing:
        m = int(timing["after_minutes"])
        lab = "直後" if m == 0 else "%d分後" % m
        return (base_dt + timedelta(minutes=m) if base_dt else None), m, lab
    if "before_minutes" in timing:
        m = int(timing["before_minutes"])
        return (base_dt - timedelta(minutes=m) if base_dt else None), -m, "%d分前" % m
    if "day" in timing and "at" in timing:
        d = int(timing["day"])
        hh, mm = [int(x) for x in timing["at"].split(":")]
        lab = {0: "当日", -1: "前日", 1: "翌日"}.get(d, ("%d日後" % d) if d > 0 else ("%d日前" % -d))
        lab += " " + timing["at"]
        if base_dt is None:
            return None, None, lab
        t = (base_dt + timedelta(days=d)).replace(hour=hh, minute=mm, second=0, microsecond=0)
        return t, int((t - base_dt).total_seconds() // 60), lab
    raise ValueError("timing の形が分かりません: %r" % timing)


def ratio(seq, asm):
    r = seq.get("audience_ratio", 1.0)
    if isinstance(r, str):
        r = asm.get(r, 0)
    return float(r)


def sub_name(text, token_from, token_to):
    return text.replace(token_from, token_to) if token_to else text


def main():
    ap = argparse.ArgumentParser(description="LINE導線の設計図から文面集・配信表を作る（送信しない）")
    ap.add_argument("plan")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name-token", default=None, help="名前の差し込み記号をこれに置き換える（例 %%name%%）")
    args = ap.parse_args()

    try:
        with open(args.plan, encoding="utf-8") as f:
            plan = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print("plan.json を読めません: %s" % e, file=sys.stderr)
        sys.exit(2)

    os.makedirs(args.out, exist_ok=True)
    meta = plan.get("meta", {})
    tok = meta.get("name_token", "{{name}}")
    asm = plan.get("assumptions", {})
    bases = base_times(plan)
    ng, warn, info = [], [], []
    rows, seq_out = [], []
    per_person = {}
    seen_text = {}

    for seq in plan.get("sequences", []):
        b = seq.get("base", "registered")
        if b not in bases:
            ng.append("%s：base「%s」は使えません" % (seq.get("id"), b))
            continue
        bdt = bases[b]
        prev = None
        steps_out = []
        counted = 0
        for st in seq.get("steps", []):
            sid = st.get("id", "?")
            try:
                when, off, lab = resolve(st.get("timing", {}), bdt)
            except (ValueError, TypeError) as e:
                ng.append("%s：%s" % (sid, e))
                continue
            kind = st.get("kind", "step")
            bubbles = st.get("bubbles", [])
            if not bubbles:
                ng.append("%s：本文がありません" % sid)
            if len(bubbles) > 3:
                warn.append("%s：吹き出しが%d個。管理画面の配信は1回3個まで（APIは5個まで）" % (sid, len(bubbles)))
            if when and prev and when < prev:
                ng.append("%s：前のステップより早い時刻になっています（%s）" % (sid, when.strftime("%m/%d %H:%M")))
            if when:
                prev = when
                mins = when.hour * 60 + when.minute
                if mins >= NIGHT_START or mins < NIGHT_END:
                    warn.append("%s：%s は夜間です。ブロックされやすい時間帯" % (sid, when.strftime("%H:%M")))
            if b == "registered" and when and bases["seminar_start"] and when > bases["seminar_start"] \
                    and "セミナー" in st.get("label", ""):
                warn.append("%s：例の登録日時だと、セミナー開始後に案内が届きます。日程か刻みを見直す" % sid)
            if kind not in FREE_KINDS:
                counted += 1
            msgs = []
            for i, bub in enumerate(bubbles, 1):
                text = bub.get("text", "")
                if bub.get("type", "text") == "text":
                    n = len(text)
                    if n > 5000:
                        ng.append("%s-%d：%d字。テキストは1吹き出し5,000字まで" % (sid, i, n))
                    elif n > 500:
                        warn.append("%s-%d：%d字。スマホで長く見えます（目安300字前後）" % (sid, i, n))
                    if re.search(r"【本文[:：]", text):
                        ng.append("%s-%d：本文が空欄のままです" % (sid, i))
                    for w, why in RISKY:
                        if w in text:
                            ng.append("%s-%d：「%s」…%s" % (sid, i, w, why))
                    key = text.strip()
                    if key and key in seen_text:
                        warn.append("%s-%d：%s と同じ本文です" % (sid, i, seen_text[key]))
                    seen_text.setdefault(key, "%s-%d" % (sid, i))
                else:
                    n = 0
                out_text = sub_name(text, tok, args.name_token)
                msgs.append(dict(bub, text=out_text))
                rows.append({
                    "sequence_id": seq.get("id"), "sequence_name": seq.get("name"),
                    "step_id": sid, "label": st.get("label", ""), "base": b,
                    "timing": lab, "offset_minutes": "" if off is None else off,
                    "example_send_at": when.strftime("%Y-%m-%d %H:%M") if when else "",
                    "stop_if_tags": " / ".join(seq.get("stop_if_tags", [])),
                    "bubble_no": i, "bubble_type": bub.get("type", "text"),
                    "text": out_text, "chars": n,
                    "add_tags": " / ".join(st.get("add_tags", [])),
                    "counts_toward_quota": "no" if kind in FREE_KINDS else ("yes" if i == 1 else "same-send"),
                })
            steps_out.append({
                "id": sid, "label": st.get("label", ""), "timing": st.get("timing"),
                "offset_minutes_from_base": off, "kind": kind,
                "messages": msgs, "add_tags": st.get("add_tags", []),
            })
        per_person[seq.get("id")] = (seq.get("name"), counted, ratio(seq, asm))
        seq_out.append({
            "id": seq.get("id"), "name": seq.get("name"), "base": b,
            "stop_if_tags": seq.get("stop_if_tags", []), "steps": steps_out,
        })

    # 【】の空欄
    blob = json.dumps(plan, ensure_ascii=False)
    blanks = sorted(set(re.findall(r"【[^】]{1,40}】", blob)))
    blanks = [x for x in blanks if not x.startswith("【本文")]

    # 月の通数の見込み（上限に近い見積もり：途中で止まる人も全部受け取る前提）
    newf = int(asm.get("monthly_new_friends", 0))
    est_lines, total = [], 0
    for sid, (name, cnt, r) in per_person.items():
        people = round(newf * r)
        sub = people * cnt
        total += sub
        est_lines.append("- %s %s：1人%d通 × %d人 = %s通" % (sid, name, cnt, people, format(sub, ",")))
    bc = int(asm.get("broadcasts_per_month", 0)) * (int(asm.get("existing_friends", 0)) + newf)
    total += bc
    est_lines.append("- 一斉配信：%d回 × %s人 = %s通" % (
        int(asm.get("broadcasts_per_month", 0)), format(int(asm.get("existing_friends", 0)) + newf, ","),
        format(bc, ",")))
    plans = plan.get("quota_plans") or DEFAULT_QUOTA_PLANS
    fit = next((p for p in plans if p["free_messages"] >= total), None)

    # --- 書き出し ---
    with open(os.path.join(args.out, "steps.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["step_id"])
        w.writeheader()
        w.writerows(rows)

    with open(os.path.join(args.out, "scenarios.json"), "w", encoding="utf-8") as f:
        json.dump({
            "format": "line-funnel-kit/generic-v1",
            "note": "汎用形式です。LINE公式アカウントの管理画面やOSSツールに入れるときは、各ツールの形式に合わせて手で入れるか変換してください。このファイル自体は何も送信しません。",
            "name_token": args.name_token or tok,
            "tags": plan.get("tags", []),
            "keyword_replies": [dict(k, text=sub_name(k.get("text", ""), tok, args.name_token))
                                for k in plan.get("keyword_replies", [])],
            "sequences": seq_out,
        }, f, ensure_ascii=False, indent=2)

    with open(os.path.join(args.out, "richmenu.json"), "w", encoding="utf-8") as f:
        json.dump(plan.get("rich_menu", {}), f, ensure_ascii=False, indent=2)

    p = plan.get("product", {})
    L = ["# " + meta.get("title", "LINE導線設計"), ""]
    L += ["- 商品：%s（%s）" % (p.get("name"), p.get("price")),
          "- 対象：%s" % p.get("target"),
          "- 登録特典：%s" % plan.get("bonus", {}).get("name"),
          "- 名前の差し込み：`%s`" % (args.name_token or tok), ""]
    L += ["## 導線図", "", "```"]
    fm = plan.get("funnel_map", [])
    for i, s in enumerate(fm):
        L.append("[%s] %s" % (s.get("stage"), s.get("what")))
        if i < len(fm) - 1:
            L.append("   ↓")
    L += ["```", ""]
    if plan.get("tags"):
        L += ["## タグ", ""]
        for t in plan["tags"]:
            L.append("- %s：%s（付け方：%s）" % (t.get("name"), t.get("when", ""), t.get("how", "")))
        L.append("")
    if plan.get("segments"):
        L += ["## 配信先の絞り込み（セグメント）", ""]
        for s in plan["segments"]:
            L.append("- %s：%s" % (s.get("name"), s.get("condition")))
        L.append("")
    rm = plan.get("rich_menu", {})
    if rm.get("areas"):
        L += ["## リッチメニュー", "", "- サイズ：%s／メニューバーの文字：%s" % (rm.get("size"), rm.get("chat_bar_text")), ""]
        for a in rm["areas"]:
            L.append("- %s %s → %s：%s" % (a.get("pos"), a.get("label"), a.get("action"), a.get("value")))
        L.append("")
    for so in seq_out:
        L += ["## %s %s" % (so["id"], so["name"]), ""]
        if so["stop_if_tags"]:
            L += ["> 止める条件：タグ「%s」が付いたら、以降は送らない" % "」「".join(so["stop_if_tags"]), ""]
        for st in so["steps"]:
            r0 = next((r for r in rows if r["step_id"] == st["id"]), {})
            ex = r0.get("example_send_at")
            L.append("### %s %s" % (st["id"], st["label"]))
            L.append("")
            L.append("- タイミング：%s%s" % (r0.get("timing", ""), "（例 %s）" % ex if ex else ""))
            if st["add_tags"]:
                L.append("- 送ったら付けるタグ：%s" % " / ".join(st["add_tags"]))
            if st["kind"] in FREE_KINDS:
                L.append("- 通数：数えない（%s）" % ("あいさつメッセージ" if st["kind"] == "greeting" else "応答"))
            L.append("")
            for i, m in enumerate(st["messages"], 1):
                if m.get("type", "text") == "text":
                    L += ["吹き出し%d" % i, "", "```text", m["text"], "```", ""]
                else:
                    L += ["吹き出し%d：%s（%s）" % (i, m.get("type"), m.get("note", "")), ""]
    if plan.get("keyword_replies"):
        L += ["## キーワード応答（通数に数えない）", ""]
        for k in plan["keyword_replies"]:
            L += ["### 「%s」と送られたら" % k.get("keyword"), ""]
            if k.get("add_tags"):
                L += ["- 付けるタグ：%s" % " / ".join(k["add_tags"]), ""]
            L += ["```text", sub_name(k.get("text", ""), tok, args.name_token), "```", ""]
    with open(os.path.join(args.out, "copy.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))

    R = ["# 点検結果", "", "- NG：%d件／注意：%d件" % (len(ng), len(warn)), ""]
    R += ["## NG（直すまで使わない）", ""] + (["- " + x for x in ng] or ["- なし"]) + [""]
    R += ["## 注意", ""] + (["- " + x for x in warn] or ["- なし"]) + [""]
    R += ["## 月の通数の見込み（多めの見積もり）", "",
          "- 前提：月の新しい友だち %s人、既存の友だち %s人" % (format(newf, ","), format(int(asm.get("existing_friends", 0)), ",")),
          "- あいさつメッセージとキーワード応答は数えていません"] + est_lines
    R += ["- 合計：約%s通／月" % format(total, ","), ""]
    R.append("- 収まるプラン（初期値の料金表で計算・必ず公式で最新を確認）：%s" % (
        "%s（%s・%s通まで）" % (fit["name"], fit["monthly_fee"], format(fit["free_messages"], ","))
        if fit else "上位プランの追加メッセージが必要（従量。公式の料金表で計算）"))
    R += ["", "## 埋める所（【】）", ""] + (["- " + x for x in blanks] or ["- なし"]) + [""]
    with open(os.path.join(args.out, "check_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(R))

    print("ステップ %d本／吹き出し %d個／NG %d件／注意 %d件／月の通数見込み 約%s通" % (
        sum(len(s["steps"]) for s in seq_out), len(rows), len(ng), len(warn), format(total, ",")))
    for x in ng:
        print("NG   " + x)
    for x in warn:
        print("注意 " + x)
    print("出力：%s/{copy.md, steps.csv, scenarios.json, richmenu.json, check_report.md}" % args.out)
    sys.exit(1 if ng else 0)


if __name__ == "__main__":
    main()
