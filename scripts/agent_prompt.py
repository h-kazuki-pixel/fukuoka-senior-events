"""音声エージェント(おさそい電話)のプロンプト agent/prompt.md を組み立てる。

  python3 scripts/agent_prompt.py 2026-12-07

agent/prompt_head.md(話し方と進め方)のあとに、scripts/agent_list.py が作った
催し・相談・いきいきセンターの一覧を、出典と日付の説明つきで並べる。
先に agent_list.py を同じ日付で実行しておくこと。
"""
import datetime
import pathlib
import re
import sys

BASE = pathlib.Path(__file__).resolve().parent.parent
AGENT = BASE / "agent"
TODAY = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()


def wareki(d):
    """'20260401' → '令和8年4月1日'"""
    return f"令和{int(d[:4]) - 2018}年{int(d[4:6])}月{int(d[6:])}日"


def issue_range():
    days = sorted(m.group(1) for f in (BASE / "raw").glob("*siseidayori*.txt")
                  if (m := re.match(r"(\d{8})siseidayori", f.name)))
    first, last = wareki(days[0]), wareki(days[-1])
    # 2号目からは「令和」を省く(元のプロンプトの書き方に合わせる)
    return f"{first}号から{last.split('年', 1)[1]}号" if first[:4] == last[:4] else f"{first}号から{last}号"


def year_rule():
    """一覧に出てくる月が何年のものかを書く。例: 12月は2026年、1月から3月は2027年"""
    months = [m for m in (AGENT / "months.txt").read_text(encoding="utf-8").split() if m]
    by_year = {}
    for ym in months:
        by_year.setdefault(int(ym[:4]), []).append(int(ym[5:7]))
    parts = []
    for y, ms in sorted(by_year.items()):
        ms = sorted(set(ms))
        span = f"{ms[0]}月" if len(ms) == 1 else f"{ms[0]}月から{ms[-1]}月"
        parts.append(f"{span}は{y}年")
    return "、".join(parts)


def ikiiki_date():
    f = sorted((BASE / "raw_ext").glob("ikiikicenter_*.xls"))[-1]
    return wareki(re.search(r"(\d{8})", f.name).group(1))


def jtoday():
    d = datetime.date.fromisoformat(TODAY)
    return f"{d.year}年{d.month}月{d.day}日"


def main():
    head = (AGENT / "prompt_head.md").read_text(encoding="utf-8")
    # prompt_head.md に古い「催しの一覧」の見出しと説明が残っていても、ここで作り直すので切り落とす
    head = head.split("\n# 催しの一覧", 1)[0].rstrip("\n")
    ev = (AGENT / "events.txt").read_text(encoding="utf-8").strip("\n")
    co = (AGENT / "consultations.txt").read_text(encoding="utf-8").strip("\n")
    ik = (AGENT / "ikiiki.txt").read_text(encoding="utf-8").strip("\n")
    rule = year_rule()
    rule_text = f"年は、{rule}。" if rule else ""
    parts = [
        head,
        "",
        "# 催しの一覧",
        f"出典は、福岡市政だより {issue_range()}(福岡市オープンデータ、CC BY 4.0)を加工したもの。"
        f"{jtoday()}以降に参加できる、高齢の方に関係する催しだけをのせた。福岡市の催しのすべてではない。"
        f"{rule_text}各行は「区、日時、名前、場所、対象、料金、申し込み、問い合わせ、分類」の順。",
        "",
        ev or "(いま案内できる催しはない)",
        "",
        "# 相談の一覧",
        "催しとは分けて案内する。出典と年の決まりは「催しの一覧」と同じ。栄養相談は、区の保健福祉センターの予定表から取り出したもの。",
        "",
        co or "(いま案内できる相談はない)",
        "",
        "# いきいきセンターふくおかの一覧",
        f"出典は、福岡市「いきいきセンターふくおか一覧(福岡市地域包括支援センター)」{ikiiki_date()}現在(福岡市オープンデータ、CC BY 4.0)。"
        "どのセンターも、月曜日から土曜日の午前9時から午後5時まで(祝日と年末年始を除く)。相談は無料で、予約はいらない。"
        "高齢者本人や家族などが、健康や福祉、介護の相談をできる。",
        "",
        ik,
    ]
    text = "\n".join(parts)
    (AGENT / "prompt.md").write_text(text, encoding="utf-8")
    print(f"agent/prompt.md {len(text)}文字")


if __name__ == "__main__":
    main()
