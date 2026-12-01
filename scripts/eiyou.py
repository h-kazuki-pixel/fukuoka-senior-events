"""各区の保健福祉センターの「栄養相談」を、15日号の区版の表から機械的に取り出す。

表の形は区ごとに違うので、次のように読む。
- 「実施日 11月　実施日 12月」の見出しがあれば、列の月はそれに従う。
- 見出しがない区(東区)は、原文の曜日が合う月を、号の月から順に探して決める。
- 同じ日に時間帯が分かれている行(城南区など)は、1日1行にまとめる。
- 号をまたいで同じ日の相談が載っていれば、後の号を採用する。
"""
import datetime
import pathlib
import re

BASE = pathlib.Path(__file__).resolve().parent.parent
RAW = BASE / "raw"
PAGE = re.compile(r"^福岡市政だより\s+(\d+)月(\d+)日号\s+(?:(\S+?区)版)?(\d+)面")
WD = "月火水木金土日"

WARD = {
    "東区": dict(pl="東区役所別館", ad="箱崎二丁目", org="東区健康課健康づくり係", tel="092-645-1078"),
    "博多区": dict(pl="博多区役所6階", ad="博多駅前二丁目", org="博多区健康課健康づくり係", tel="092-419-1091"),
    "中央区": dict(pl="あいれふ", ad="舞鶴二丁目", org="中央区健康課健康づくり係", tel="092-761-7340"),
    "南区": dict(pl="南区保健福祉センター", ad="塩原三丁目", org="南区健康課健康づくり係", tel="092-559-5116"),
    "城南区": dict(pl="城南区役所別館", ad="鳥飼五丁目", org="城南区健康課健康づくり係", tel="092-831-4261"),
    "早良区": dict(pl="早良区役所第2別館(旧早良保健所)", ad="百道一丁目", org="早良区健康課健康づくり係",
                 tel="092-851-6012"),
    "西区": dict(pl="西区役所別館", ad="内浜一丁目", org="西区健康課健康づくり係", tel="092-895-7073"),
}

COL = re.compile(r"^(-|―|[\d、()月火水木金土日<>]+)$")


def raw_file(issue):
    hits = sorted(RAW.glob(issue.replace("-", "") + "*.txt"))
    return hits[0] if hits else None


def month_seq(year, month, n):
    out = []
    for i in range(n):
        m = month + i
        out.append((year + (m - 1) // 12, (m - 1) % 12 + 1))
    return out


def parse_days(tok):
    tok = re.sub(r"<\d>", "", tok)
    return [(int(d), w or None) for d, w in re.findall(r"(\d+)(?:\(([月火水木金土日])\))?", tok)]


def _rows(issue):
    f = raw_file(issue)
    if not f:
        return []
    iy, im, _ = map(int, issue.split("-"))
    ward = None
    header = None
    found = {}
    for line in f.read_text(encoding="utf-8-sig").splitlines():
        m = PAGE.match(line)
        if m:
            ward = m.group(3)
            header = None
            continue
        if not ward:
            continue
        if "実施日" in line and re.search(r"実施日\s*\d+月", line):
            header = [int(x) for x in re.findall(r"実施日\s*(\d+)月", line)]
        if "栄養相談" not in line or not re.search(r"\d+:\d+", line) or "離乳食相談" in line:
            continue
        toks = line.split("　")
        i = next(k for k, t in enumerate(toks) if "栄養相談" in t)
        cols = []
        for t in toks[i + 1:]:
            if t in ("要",):
                continue
            if COL.match(t):
                cols.append(t)
            else:
                break
        rest = "　".join(toks[i + 1 + len(cols):])
        times = re.findall(r"(\d{1,2}):(\d{2})", rest)
        hm = sorted(f"{int(h):02d}:{mi}" for h, mi in times)
        ends = [f"{int(h):02d}:{mi}" for h, mi in re.findall(r"～\s*(\d{1,2}):(\d{2})", rest)]
        slot = re.sub(r"\s+", " ", re.search(r"((?:実施時間|受付時間)?[^　]*\d+:\d+[^　]*)", rest).group(1))
        if header and len(header) >= len(cols):
            months = []
            for mo in header[:len(cols)]:
                months.append((iy + (1 if mo < im else 0), mo))
            cands = None
        else:
            months = None
            cands = month_seq(iy, im, len(cols) + 2)
        start_idx = 0
        for k, tok in enumerate(cols):
            days = parse_days(tok)
            if not days:
                continue
            if months:
                y, mo = months[k]
            else:
                # 曜日が合う月を、前の列より後ろから探す
                pick = None
                for j in range(start_idx, len(cands)):
                    y, mo = cands[j]
                    try:
                        ok = all(w is None or WD[datetime.date(y, mo, d).weekday()] == w for d, w in days)
                    except ValueError:
                        ok = False
                    if ok:
                        pick = j
                        break
                if pick is None:
                    continue
                y, mo = cands[pick]
                start_idx = pick + 1
            for d, w in days:
                try:
                    dt = datetime.date(y, mo, d)
                except ValueError:
                    continue
                key = (ward, dt.isoformat())
                e = found.setdefault(key, dict(wd=w or WD[dt.weekday()], hm=set(), ends=set(), slots=[],
                                               desc=rest))
                e["hm"].update(hm)
                e["ends"].update(ends)
                if slot not in e["slots"]:
                    e["slots"].append(slot)
    out = []
    for (ward, d), e in sorted(found.items()):
        w = WARD[ward]
        hm = sorted(e["hm"])
        ends = sorted(e["ends"])
        desc = re.search(r"(管理栄養士[^　]*|生活習慣病[^　]*|栄養士[^　]*)", e["desc"])
        out.append(dict(
            n="栄養相談(管理栄養士などによる個別相談)", kind="相談", th="健康相談", ds=[d], wd=e["wd"],
            t1=hm[0] if hm else "", t2=ends[-1] if ends else "", pl=w["pl"], ad=w["ad"], ward=ward,
            tg="記載なし", fee=0, ap="要", apm="電話で予約", org=w["org"], tel=w["tel"],
            pg=f"{ward}版15面", art="健康だより(区の保健福祉センターの教室・相談)",
            sched=" / ".join(e["slots"]),
            note=(desc.group(1) if desc else "") + "。表から機械的に取り出した。場所は表の注記から補った",
        ))
    return out


if __name__ == "__main__":
    import sys
    for r in rows(sys.argv[1]):
        print(r["ward"], r["ds"][0], r["wd"], r["t1"], r["t2"], r["sched"][:50])


def rows(issue):
    """同じ日の相談が後の号の表にも載っていれば、後の号のほうだけを残す。"""
    later = set()
    for f in sorted(RAW.glob("*.txt")):
        iss = f"{f.name[:4]}-{f.name[4:6]}-{f.name[6:8]}"
        if iss > issue and iss.endswith("-15"):
            later.update((r["ward"], r["ds"][0]) for r in _rows(iss))
    return [r for r in _rows(issue) if (r["ward"], r["ds"][0]) not in later]
