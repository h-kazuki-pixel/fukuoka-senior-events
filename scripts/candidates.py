"""記事から、収録の候補を拾い、催しと相談に分ける。

収録の基準(SCHEMA v0.2 案):
  シニア: 対象が50歳以上、または見出し・対象にシニア・高齢者向けの語がある
  健康:   見出しに健康づくり・運動・介護予防・認知症などの語がある
  相談:   見出しに「相談」があり、高齢者・介護・認知症・健康(乳幼児向けを除く)に関係する
除外:
  対象が子ども・親子・妊婦だけのもの、職員やボランティアの募集、展示や施設のお知らせ、
  競技としてのスポーツ教室(テニスなど。運動の種類で判断)
出力: work/candidates.jsonl  (judge: シニア/健康/相談、why: 判断の根拠)
"""
import json
import pathlib
import re

BASE = pathlib.Path(__file__).resolve().parent.parent
arts = [json.loads(l) for l in open(BASE / "work/articles.jsonl", encoding="utf-8")]

LABELS = "日時|場所|問い合わせ|対象|定員|料金|申し込み|託児|場所・問い合わせ|持参|費用|内容"


def field(body, name):
    m = re.search(r"(?:^|　)" + name + r"\s(.+?)(?=　(?:" + LABELS + r")\s|$)", body, re.M)
    return m.group(1).strip() if m else ""


SENIOR_WORDS = ["シニア", "高齢", "100プラザ", "オトナビ", "R60", "長寿", "敬老", "老人", "シルバー", "人生100年", "介護予防",
                "フレイル", "アクティブシニア", "いきいき教室", "よかトレ"]
HEALTH_WORDS = ["健康", "介護予防", "フレイル", "認知症", "体操", "ストレッチ", "ウオーキング", "ウォーキング", "ヨガ", "筋力",
                "筋トレ", "エクササイズ", "ピラティス", "太極拳", "健診", "検診", "栄養", "口腔", "オーラル", "転倒", "骨",
                "血圧", "糖尿病", "脳トレ", "睡眠", "フィットネス", "アクア", "水中運動", "水中ウオーキング", "体力", "がん",
                "医師", "山歩き", "スロージョギング", "ボッチャ", "グラウンド・ゴルフ", "ピックルボール", "ノルディック",
                "体を動かそう", "からだ", "体スキャン", "ヘルスメイト", "食生活", "減塩", "歯", "介護", "リハビリ", "ラジオ体操", "エアロビ", "測定", "ゆがみ", "歩き方",
                "ほぐし", "パラディソ", "水泳", "スイミング", "アクアビクス", "気功", "リズム", "ロコモ", "脳", "物忘れ", "もの忘れ"]
CONSULT_WORDS = ["高齢", "介護", "認知症", "健康", "栄養", "糖尿病", "成年後見", "後見", "相続", "遺言", "年金", "医師",
                 "いきいきセンター", "物忘れ", "もの忘れ", "がん", "歯", "シニア"]
KIDS_RE = re.compile(r"小学|中学|幼児|未就学|親子|高校生|児童|乳児|乳幼児|子ども|保護者|妊婦|妊産婦|カ月|か月|新生児|多胎")
ADULT_RE = re.compile(r"以上|大人|一般|どなたでも|誰でも|市内に住む人|区内に住む人|家族|介護")
EXCLUDE_TITLE_RE = re.compile(r"を募集|職員|協力者|ボランティア|委員|出演団体|移転|お知らせ|休館|展示|コレクション|企画展|"
                              r"養成講習|会員養成|入札|補助|助成|給付|手当|申請|募集します")
EVENT_RE = re.compile(r"日時\s|\d{1,2}/\d{1,2}\(|\d{1,2}月\d{1,2}日|毎週|毎月|第\d|<1>")
AGE_RE = re.compile(r"(\d{2})歳以上|(\d{2})～\d{2}歳")


def target_ages(target):
    out = []
    for a, b in AGE_RE.findall(target):
        out.append(int(a or b))
    return out


out = []
for a in arts:
    title = a["title"]
    body = a["body"]
    t = title + "\n" + body
    target = field(body, "対象")
    if EXCLUDE_TITLE_RE.search(title) or "【任用期間】" in t:
        continue
    kids_only = bool(target) and KIDS_RE.search(target) and not ADULT_RE.search(target)
    if kids_only:
        continue
    if not EVENT_RE.search(t) and "相談" not in title:
        continue

    ages = [x for x in target_ages(target) if x >= 40]
    senior = [w for w in SENIOR_WORDS if w in title or w in target] + [f"{x}歳以上" for x in ages]
    health = [w for w in HEALTH_WORDS if w in title]
    consult = "相談" in title and (any(w in t for w in CONSULT_WORDS))
    # 乳幼児向けの相談(栄養相談、育児相談)は除く
    if consult and KIDS_RE.search(t) and not re.search(r"高齢|介護|認知症|成人|大人|生活習慣", t):
        consult = False

    if consult and not senior and not re.search(r"教室|講座|講演|体操|ウオーキング", title):
        judge = "相談"
    elif senior:
        judge = "シニア"
    elif health:
        judge = "健康"
    else:
        continue
    b = dict(a)
    b["target"] = target
    b["judge"] = judge
    b["why"] = senior + health
    out.append(b)

with open(BASE / "work/candidates.jsonl", "w", encoding="utf-8") as f:
    for i, a in enumerate(out):
        a["cid"] = f"c{i:04d}"
        f.write(json.dumps(a, ensure_ascii=False) + "\n")

from collections import Counter
print(len(out), "candidates of", len(arts))
print(Counter(x["judge"] for x in out))
