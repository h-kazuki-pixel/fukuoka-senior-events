"""「いきいきセンターふくおか一覧」(福岡市オープンデータ、XLS、令和6年5月20日現在)から、
高齢者の総合相談窓口を相談データの行にする。2行で1か所の表なので、名前と郵便番号の行から読み始める。"""
import pathlib
import re

import xlrd

BASE = pathlib.Path(__file__).resolve().parent.parent
SRC = BASE / "raw_ext" / "ikiikicenter_20240520.xls"
WARD = {"東": "東区", "博多": "博多区", "中央": "中央区", "南": "南区", "城南": "城南区", "早良": "早良区", "西": "西区"}
Z2H = str.maketrans("０１２３４５６７８９", "0123456789")


def records():
    sh = xlrd.open_workbook(str(SRC)).sheet_by_index(0)
    rows = [[str(c.value).strip() for c in sh.row(i)] for i in range(sh.nrows)]
    out = []
    i = 0
    while i < len(rows) - 1:
        a, b = rows[i], rows[i + 1]
        if a[0] and a[1].startswith("〒"):
            name = a[0].replace("\n", " ").translate(Z2H)
            out.append(dict(name=name, addr=re.sub(r"\s+", " ", b[1].replace("　", " ")).strip().translate(Z2H),
                            tel=a[2].translate(Z2H), schools=[x for x in a[3:] + b[3:] if x]))
            i += 2
        else:
            i += 1
    # 東第1は本所と西戸崎支所で2段になっていて、担当校区が2段にまたがって書かれている。両方に全部の校区を付ける
    t = [r for r in out if r["name"] in ("東第1", "東第1 西戸崎支所")]
    if len(t) == 2:
        allsch = t[0]["schools"] + t[1]["schools"]
        for r in t:
            r["schools"] = allsch
    return out


def rows():
    out = []
    for r in records():
        m = re.match(r"(博多|中央|城南|早良|東|南|西)", r["name"])
        ward = WARD[m.group(1)]
        out.append(dict(
            n="いきいきセンターふくおか(高齢者の総合相談窓口)", kind="相談", th="介護・認知症", fmt="常設",
            sched="月～土曜日 9:00～17:00(祝日・年末年始を除く)", t1="09:00", t2="17:00",
            pl=f"いきいきセンターふくおか({r['name']})", ad=ward + r["addr"], ward=ward,
            tg="高齢者本人やその家族など(担当校区=" + "・".join(r["schools"]) + ")", fee=0, ap="不要",
            org=f"いきいきセンターふくおか({r['name']})", tel="092-" + r["tel"],
            pg="", art="いきいきセンターふくおか一覧(福岡市地域包括支援センター)",
            note="健康や福祉、介護などの相談。開設時間外は専用の電話番号を案内。令和6年5月20日現在の一覧",
        ))
    return out
