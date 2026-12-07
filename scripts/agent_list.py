"""CSVから、音声エージェントのプロンプトに入れる「催しの一覧」「相談の一覧」を作る。"""
import csv
import datetime
import pathlib
import re
import sys
from collections import OrderedDict

BASE = pathlib.Path(__file__).resolve().parent.parent
TODAY = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()
WD = "月火水木金土日"
WARDS = ["東区", "博多区", "中央区", "南区", "城南区", "早良区", "西区"]
CAT = {"健康・運動": "体を動かす", "健康講座": "健康や介護の話", "健康相談": "健康や介護の話",
       "介護・認知症": "健康や介護の話", "交流・趣味": "集まり・趣味", "学び・教養": "スマホや学び",
       "デジタル": "スマホや学び", "しごと・お金": "仕事・お金・暮らし", "暮らし・法律": "仕事・お金・暮らし",
       "暮らし・安全": "仕事・お金・暮らし"}


def jtime(t):
    if not t:
        return ""
    h, m = map(int, t.split(":"))
    if h == 12 and m == 0:
        return "正午"
    ap = "午前" if h < 12 else "午後"
    h2 = h if h < 12 else h - 12
    return f"{ap}{h2}時" + (f"{m}分" if m else "")


def jtrange(a, b):
    if not a:
        return "時間は記載なし"
    s = jtime(a)
    if b:
        e = jtime(b)
        if s[:2] == e[:2] and e != "正午":
            e = e[2:]
        s += "〜" + e
    return s


def jdate(d):
    dt = datetime.date.fromisoformat(d)
    return f"{dt.month}月{dt.day}日({WD[dt.weekday()]})"


def fee(r):
    if r["料金(円)"] == "":
        f = "記載なし"
    elif r["料金(円)"] == "0":
        f = "無料"
    else:
        f = f"{int(r['料金(円)']):,}円"
    if r["料金備考"] and "共通注記" not in r["料金備考"]:
        f += f"({r['料金備考']})"
    return f


def apply(r):
    if r["申込要否"] == "不要":
        return "いらない"
    parts = []
    parts.append(r["申込方法"] or "問い合わせ先へ")
    if r["申込締切日"]:
        parts.append(jdate(r["申込締切日"]) + "まで")
    if r["申込開始日"] and r["申込開始日"] > TODAY:
        parts.append(jdate(r["申込開始日"]) + "から受け付け")
    if r["定員"]:
        parts.append(f"{r['定員の決め方'] or ''}{r['定員']}人".replace("先着", "先着").strip())
    return "。".join(parts)


# 読みまちがえやすい会場名は、一覧の時点でひらがなにしておく(プロンプトの読み方の表だけでは守られないことがあった)
READ = {"大楠公民館": "おおぐす公民館", "長住公民館": "ながずみ公民館", "鶴田公民館": "つるた公民館",
        "香住丘公民館": "かすみがおか公民館", "筥松公民館": "はこまつ公民館", "香陵公民館": "こうりょう公民館",
        "香椎浜": "かしいはま", "西入部": "にしいるべ"}


def yomi(s):
    for k, v in READ.items():
        s = s.replace(k, v)
    return s


def place(r):
    return yomi(_place(r))


def _place(r):
    p = r["場所名称"] or "記載なし"
    if r["所在地表記"] and r["所在地表記"] not in p:
        ad = r["所在地表記"]
        if r["区"] and not ad.startswith(r["区"]):
            ad = r["区"] + ad
        p += f"({ad})"
    return p


def usable(r):
    if r["シニア関連"] != "はい":
        return False
    if r["申込締切日"] and r["申込締切日"] < TODAY:
        return False
    if r["開催形式"] == "常設":
        return True
    if not r["開始日"]:
        return False
    if r["開催形式"] in ("連続講座",):
        return r["開始日"] >= TODAY
    return (r["終了日"] or r["開始日"]) >= TODAY


# 一覧に出てくる年月(プロンプトの「年は、…」の文を作るのに使う)
MONTHS = set()


def lines(path, kind):
    rows = [r for r in csv.DictReader(open(path, encoding="utf-8-sig")) if usable(r)
            and not r["イベント名"].startswith("いきいきセンターふくおか")]
    groups = OrderedDict()
    for r in sorted(rows, key=lambda r: (WARDS.index(r["区"]) if r["区"] in WARDS else 9, r["開始日"] or "0", r["開始時間"])):
        if r["開催形式"] == "単発" and r["開始日"] < TODAY:
            continue
        key = (r["区"], r["イベント名"], r["場所名称"], r["開始時間"], r["終了時間"], r["開催形式"])
        groups.setdefault(key, []).append(r)
    out = []
    for (ward, *_), rs in groups.items():
        for x in rs:
            for k in ("開始日", "終了日"):
                if x[k] and x[k][:7] >= TODAY[:7]:
                    MONTHS.add(x[k][:7])
        r = rs[0]
        if r["開催形式"] == "常設":
            when = r["日程(要約)"] or "いつでも"
        elif r["開催形式"] in ("連続講座", "定期", "期間中毎日", "複数回"):
            when = (r["日程(要約)"] or f"{jdate(r['開始日'])}〜{jdate(r['終了日'])}") + f"({r['開催形式']}) " + jtrange(r["開始時間"], r["終了時間"])
        else:
            when = "、".join(jdate(x["開始日"]) for x in rs) + " " + jtrange(r["開始時間"], r["終了時間"])
        tg = r["対象(要約)"] or "記載なし"
        if r["上限年齢"]:
            tg += f"(上限{r['上限年齢']}歳)"
        s = (f"・[{ward or '区の記載なし'}] {when}|{r['イベント名']}|場所: {place(r)}|対象: {tg}|料金: {fee(r)}"
             f"|申し込み: {apply(r)}|問い合わせ: {r['連絡先名称']} {r['連絡先電話番号']}")
        if kind == "催し":
            s += f"|分類: {CAT.get(r['テーマ'], 'その他')}"
        out.append(s)
    return out


def ikiiki_lines():
    rows = [r for r in csv.DictReader(open(BASE / "out/consultations.csv", encoding="utf-8-sig"))
            if r["イベント名"].startswith("いきいきセンターふくおか")]
    out = []
    for r in rows:
        name = r["場所名称"].replace("いきいきセンターふくおか(", "").rstrip(")")
        sch = r["対象(要約)"].split("担当校区=")[-1].rstrip(")")
        ad = r["所在地表記"]
        out.append(f"・[{r['区']}] いきいきセンターふくおか {name}|担当校区: {sch}|場所: {yomi(ad)}|電話: {r['連絡先電話番号']}")
    return out


ev = lines(BASE / "out/events.csv", "催し")
co = lines(BASE / "out/consultations.csv", "相談")
(BASE / "agent").mkdir(exist_ok=True)
(BASE / "agent/events.txt").write_text("\n".join(ev), encoding="utf-8")
(BASE / "agent/consultations.txt").write_text("\n".join(co), encoding="utf-8")
ik = ikiiki_lines()
(BASE / "agent/ikiiki.txt").write_text("\n".join(ik), encoding="utf-8")
print("いきいき", len(ik), sum(map(len, ik)))
print(len(ev), len(co), sum(map(len, ev)), sum(map(len, co)))
(BASE / "agent/months.txt").write_text("\n".join(sorted(MONTHS)), encoding="utf-8")
