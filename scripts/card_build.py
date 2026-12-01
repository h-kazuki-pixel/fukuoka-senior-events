"""おさそいカード(card/index.html)を、CSVの実データから作る。

  python3 scripts/card_build.py 2026-12-01
催しは、その日以降に参加できるもの(連続講座は始まっていないもの)と、申込締切を過ぎていないもの。
校区を選ぶと出す相談先は、いきいきセンターふくおか一覧から作る。
"""
import csv
import json
import pathlib
import re
import sys

BASE = pathlib.Path(__file__).resolve().parent.parent
FROM = sys.argv[1] if len(sys.argv) > 1 else "2026-12-01"
KEYS = ["ID", "イベント名", "テーマ", "シニア関連", "開始日", "終了日", "開始時間", "終了時間", "曜日(原文)", "日程(要約)",
        "開催形式", "場所名称", "所在地表記", "施設住所", "区", "最低年齢", "上限年齢", "料金(円)", "料金備考", "申込要否",
        "申込方法", "申込締切日", "連絡先名称", "連絡先電話番号"]


def usable(r):
    if r["申込締切日"] and r["申込締切日"] < FROM:
        return False
    if not r["開始日"]:
        return False
    if r["開催形式"] == "連続講座":
        return r["開始日"] >= FROM
    return (r["終了日"] or r["開始日"]) >= FROM


def main():
    ev = [r for r in csv.DictReader(open(BASE / "out/events.csv", encoding="utf-8-sig")) if usable(r)]
    ev.sort(key=lambda r: (r["開始日"], r["開始時間"]))
    events = [{k: r[k] for k in KEYS} for r in ev]
    ik = []
    for r in csv.DictReader(open(BASE / "out/consultations.csv", encoding="utf-8-sig")):
        if not r["ID"].startswith("fukuoka-ikiikicenter-"):
            continue
        m = re.search(r"担当校区=([^)]*)", r["対象(要約)"])
        name = re.search(r"\((.*)\)", r["場所名称"]).group(1)
        ik.append({"ward": r["区"], "name": name, "schools": m.group(1).split("・") if m else [],
                   "addr": r["所在地表記"], "tel": r["連絡先電話番号"],
                   "hours": r["日程(要約)"]})
    y, m_, d = FROM.split("-")
    t = (BASE / "card/template.html").read_text(encoding="utf-8")
    t = t.replace("__EVENTS__", json.dumps(events, ensure_ascii=False))
    t = t.replace("__IKIIKI__", json.dumps(ik, ensure_ascii=False))
    t = t.replace("__FROM_JP__", f"{int(m_)}月{int(d)}日").replace("__FROM__", FROM).replace("__N__", str(len(events)))
    (BASE / "card/index.html").write_text(t, encoding="utf-8")
    print(f"催し {len(events)}件 / いきいきセンター {len(ik)}か所 → card/index.html")


if __name__ == "__main__":
    main()
