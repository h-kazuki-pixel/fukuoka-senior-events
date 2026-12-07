"""data/*.py に書いた読み取り結果から、CSV・JSON-LDを作り、検査する。

data/<号>.py の書き方:
  ISSUE = "2026-11-15"
  ROWS = [ E(n="名称", ds=["2026-12-03"], wd="木", ...), ... ]

E() のキー:
  n 名称 / th テーマ / kind 催し|相談
  ds 開催日のリスト(ISO)。fmt が「単発」なら日ごとに1行に展開する。
     「連続講座」「複数回」は1行にまとめ、開始日=最初、終了日=最後。
  dr (開始日, 終了日) 期間だけ分かる連続講座や「毎週○曜日」のとき。ds の代わりに使う。
  wd 原文の曜日。ds と同じ数の「木,金」形式か、1つ(全日同じ曜日)。期間ものは始まりの曜日。
  sched 日程(要約) / fmt 単発|連続講座|複数回|期間中毎日|定期 / cnt 回数(原文にあるときだけ)
  t1 t2 開始・終了時刻(HH:MM)
  pl 場所名称 / ad 所在地表記 / ward 区
  tg 対象(要約) / age 最低年齢 / amax 上限年齢(書かなければ tg の「～NN歳」から読む) / cap 定員 / capm 先着|抽選|選考|なし
  fee 料金(円) / feen 料金備考 / ap 要|不要 / apm 申込方法 / aps 申込開始日 / ape 申込締切日
  org 連絡先名称 / tel 電話 / pg 掲載面 / art 記事名 / note 備考
"""
import csv
import datetime
import importlib.util
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import eiyou  # noqa: E402
import ikiiki  # noqa: E402
import facilities  # noqa: E402

BASE = pathlib.Path(__file__).resolve().parent.parent
DATA = BASE / "data"
OUT = BASE / "out"
WD = "月火水木金土日"
WARDS = ["東区", "博多区", "中央区", "南区", "城南区", "早良区", "西区"]
SRC_URL = "https://data.bodik.jp/dataset/401307_08shiseidayori"
REIWA = {"2026": "令和8年", "2027": "令和9年"}

COLS = ["ID", "種別", "イベント名", "テーマ", "シニア関連", "シニア関連の根拠", "開始日", "終了日", "開始時間", "終了時間", "曜日(原文)", "日程(要約)",
        "開催形式", "回数", "場所名称", "所在地表記", "区", "施設ID", "施設名称(照合先)", "施設住所", "緯度", "経度", "位置の出典", "対象(要約)", "最低年齢", "上限年齢", "定員",
        "定員の決め方", "料金(円)", "料金備考", "申込要否", "申込方法", "申込開始日", "申込締切日", "連絡先名称",
        "連絡先電話番号", "出典号", "掲載面", "記事名", "備考"]

SENIOR_RE = re.compile(r"シニア|高齢|100プラザ|オトナビ|R60|長寿|敬老|老人")


def E(**k):
    return k


# シニア関連の判定。参加できる年齢(最低年齢・上限年齢)とは別の軸。
CONTENT_RE = re.compile(r"フレイル|介護予防|脳トレ|よかトレ|転倒|認知|物忘れ|MCI|口腔|噛む|骨|生活習慣病|糖尿病|高血圧|"
                        r"後見|相続|遺言|終活|老い|人生100年|百寿|ラジオ体操|健康体操")
HEALTH_THEMES = ("健康講座", "健康相談")


def max_age(r):
    if r.get("amax"):
        return str(r["amax"])
    m = re.search(r"～\s*(\d+)\s*歳", r.get("tg") or "")
    return m.group(1) if m else ""


def senior(r):
    age = r.get("age")
    if age and int(age) >= 50:
        return "はい", f"対象が{age}歳以上"
    m = SENIOR_RE.search(" ".join([r.get("tg") or "", r["n"], r.get("pl") or "", r.get("org") or "", r.get("art") or ""]))
    if m:
        return "はい", f"対象・名称・会場・主催に「{m.group(0)}」"
    if r.get("th") == "介護・認知症":
        return "はい", "テーマが介護・認知症"
    m = CONTENT_RE.search(" ".join([r["n"], r.get("note") or "", r.get("art") or ""]))
    if m:
        return "はい", f"内容に「{m.group(0)}」"
    if r.get("th") in HEALTH_THEMES:
        return "はい", f"テーマが{r['th']}(年齢を問わない健康の学び)"
    return "いいえ", "対象・内容にシニア向けの手がかりなし"


def load():
    mods = []
    for p in sorted(DATA.glob("i*.py")):
        spec = importlib.util.spec_from_file_location(p.stem, p)
        m = importlib.util.module_from_spec(spec)
        m.__dict__["E"] = E
        spec.loader.exec_module(m)
        mods.append(m)
    return mods


def issue_label(issue):
    y, mo, d = issue.split("-")
    return f"{REIWA[y]}{int(mo)}月{int(d)}日号"


def expand(issue, r):
    fmt = r.get("fmt", "単発")
    ds = r.get("ds")
    if not ds and not r.get("dr"):
        yield r, "", "", r.get("wd", "")
        return
    if r.get("dr"):
        yield r, r["dr"][0], r["dr"][1], r.get("wd", "")
        return
    wds = (r.get("wd") or "").split(",")
    if fmt == "単発" and ds and len(ds) > 1:
        for i, d in enumerate(ds):
            w = wds[i] if len(wds) == len(ds) else wds[0]
            yield r, d, d, w
    else:
        yield r, ds[0], ds[-1], (r.get("wd") or "")


problems = []


def check(rowid, r, start, end, wd_text):
    if not start and r.get("fmt") == "常設":
        return
    for d, label in ((start, "開始日"), (end, "終了日")):
        try:
            datetime.date.fromisoformat(d)
        except Exception:
            problems.append(f"{rowid} {label}が日付でない: {d}")
            return
    if start > end:
        problems.append(f"{rowid} 開始日が終了日より後")
    # 曜日: ds の各日と原文の曜日
    ds = r.get("ds") or [start]
    wds = [w for w in (r.get("wd") or "").split(",") if w]
    if wds:
        if len(wds) == len(ds):
            pairs = zip(ds, wds)
        else:
            pairs = [(start, wds[0])]
        for d, w in pairs:
            real = WD[datetime.date.fromisoformat(d).weekday()]
            if w[0] not in "月火水木金土日":
                continue
            if real != w[0]:
                problems.append(f"{rowid} 曜日の不一致 {d} 計算={real} 原文={w}")
    tel = r.get("tel", "")
    if tel and not re.fullmatch(r"0\d{1,4}-\d{1,4}-\d{3,4}|0120-\d{3}-\d{3}|0\d0-\d{4}-\d{4}", tel):
        problems.append(f"{rowid} 電話番号の形: {tel}")
    for k in ("t1", "t2"):
        v = r.get(k)
        if v and not re.fullmatch(r"\d{2}:\d{2}", v):
            problems.append(f"{rowid} 時刻の形 {k}={v}")
    if r.get("ward") and r["ward"] not in WARDS:
        problems.append(f"{rowid} 区の値: {r['ward']}")


def place(rows):
    """会場を施設データと照合して、施設ID・施設名称・住所・緯度経度・位置の出典を入れる。"""
    m = facilities.Matcher()
    for r in rows:
        for k in ("施設ID", "施設名称(照合先)", "施設住所", "緯度", "経度", "位置の出典"):
            r[k] = ""
        if r["ID"].startswith("fukuoka-ikiikicenter-"):
            addr = "福岡県福岡市" + r["所在地表記"]
            g = facilities.geocode(addr)
            r.update({"施設ID": r["ID"], "施設名称(照合先)": r["場所名称"], "施設住所": addr})
            if g:
                r.update({"緯度": g[0], "経度": g[1], "位置の出典": facilities.GSI_LABEL})
            continue
        f, how = m.match(r["場所名称"], r["区"])
        if not f:
            if facilities.is_online(r["場所名称"]):
                r["位置の出典"] = facilities.ONLINE_LABEL
                continue
            if not r["場所名称"] or r["場所名称"].startswith("会場は"):
                r["位置の出典"] = facilities.UNKNOWN_LABEL
                continue
            addr, _src = facilities.chome_address(r["場所名称"], r["区"], r["所在地表記"])
            g = facilities.geocode_chome(addr) if addr else None
            if g:
                r.update({"緯度": g[0], "経度": g[1], "位置の出典": facilities.CHOME_LABEL})
            continue
        r.update({"施設ID": f["id"], "施設名称(照合先)": f["name"], "施設住所": f["addr"],
                  "緯度": f["lat"], "経度": f["lon"], "位置の出典": f["pos_src"]})


def main():
    rows = []
    for m in load():
        issue = m.ISSUE
        n = 0
        extra = eiyou.rows(issue) if issue.endswith("-15") else []
        for r in list(m.ROWS) + extra:
            for rr, start, end, wd in expand(issue, r):
                n += 1
                rid = f"fukuoka-shiseidayori-{issue.replace('-', '')}-{n:03d}"
                check(rid, rr, start, end, wd)
                kind = rr.get("kind", "催し")
                rows.append({
                    "ID": rid, "種別": kind, "イベント名": rr["n"], "テーマ": rr.get("th", ""), "シニア関連": senior(rr)[0],
                    "シニア関連の根拠": senior(rr)[1],
                    "開始日": start, "終了日": end, "開始時間": rr.get("t1", ""), "終了時間": rr.get("t2", ""),
                    "曜日(原文)": wd, "日程(要約)": rr.get("sched", ""), "開催形式": rr.get("fmt", "単発"),
                    "回数": rr.get("cnt", ""), "場所名称": rr.get("pl", ""), "所在地表記": rr.get("ad", ""),
                    "区": rr.get("ward", ""), "施設ID": "", "緯度": "", "経度": "", "対象(要約)": rr.get("tg", ""),
                    "最低年齢": rr.get("age") or "", "上限年齢": max_age(rr), "定員": rr.get("cap", ""), "定員の決め方": rr.get("capm", ""),
                    "料金(円)": rr.get("fee", ""), "料金備考": rr.get("feen", ""), "申込要否": rr.get("ap", ""),
                    "申込方法": rr.get("apm", ""), "申込開始日": rr.get("aps", ""), "申込締切日": rr.get("ape", ""),
                    "連絡先名称": rr.get("org", ""), "連絡先電話番号": rr.get("tel", ""),
                    "出典号": issue_label(issue), "掲載面": rr.get("pg", ""), "記事名": rr.get("art", ""),
                    "備考": rr.get("note", ""),
                })
    # 市政だより以外の出典: いきいきセンターふくおか一覧
    for n, rr in enumerate(ikiiki.rows(), 1):
        rid = f"fukuoka-ikiikicenter-20240520-{n:03d}"
        check(rid, rr, "", "", "")
        rows.append({
            "ID": rid, "種別": "相談", "イベント名": rr["n"], "テーマ": rr["th"], "シニア関連": senior(rr)[0],
            "シニア関連の根拠": senior(rr)[1], "開始日": "", "終了日": "", "開始時間": rr["t1"], "終了時間": rr["t2"],
            "曜日(原文)": "", "日程(要約)": rr["sched"], "開催形式": rr["fmt"], "回数": "", "場所名称": rr["pl"],
            "所在地表記": rr["ad"], "区": rr["ward"], "施設ID": "", "緯度": "", "経度": "", "対象(要約)": rr["tg"],
            "最低年齢": "", "上限年齢": "", "定員": "", "定員の決め方": "", "料金(円)": rr["fee"], "料金備考": "",
            "申込要否": rr["ap"], "申込方法": "", "申込開始日": "", "申込締切日": "", "連絡先名称": rr["org"],
            "連絡先電話番号": rr["tel"], "出典号": "いきいきセンターふくおか一覧(令和6年5月20日現在)", "掲載面": "",
            "記事名": rr["art"], "備考": rr["note"],
        })
    place(rows)
    OUT.mkdir(exist_ok=True)
    ev = [r for r in rows if r["種別"] == "催し"]
    co = [r for r in rows if r["種別"] == "相談"]
    for name, data in (("events.csv", ev), ("consultations.csv", co)):
        with open(OUT / name, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            w.writerows(data)
    print(f"催し {len(ev)} 行 / 相談 {len(co)} 行")
    if problems:
        print("検査で見つかった問題:", len(problems))
        for p in problems:
            print("  ", p)
    else:
        print("検査: 問題なし")
    return rows


if __name__ == "__main__":
    main()
