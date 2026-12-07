"""out/events.csv と out/consultations.csv から、次を作る。

- out/std/events_std.csv, out/std/consultations_std.csv
    自治体標準オープンデータセット「イベント一覧」の32項目の順に並べ、そのあとに本データ独自の列を足したCSV。
- out/lod/data.ttl, out/lod/data.jsonld
    RDF。語彙は、標準の定義書が対応づけている共通語彙基盤(ic:)を主にし、schema.org を並べて付ける。
    区は e-Stat 統計LODの標準地域コードのURIに、テーマは SKOS の概念にリンクする。
- out/lod/vocab.ttl
    本データ独自のプロパティとテーマの定義。

URIの基点(BASE)は公開先が決まるまでの仮のもの。
"""
import csv
import datetime
import json
import pathlib
import re
import sys
from urllib.parse import quote

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import facilities  # noqa: E402

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCAT, DCTERMS, RDF, RDFS, SKOS, XSD

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
BASE = "https://h-kazuki-pixel.github.io/fukuoka-senior-events/"

IC = Namespace("http://imi.go.jp/ns/core/rdf#")
SCHEMA = Namespace("https://schema.org/")
EX = Namespace(BASE + "vocab#")
ID = Namespace(BASE + "id/")
THEME = Namespace(BASE + "theme/")
FAC = Namespace(BASE + "facility/")

CITY_CODE = "401307"  # 全国地方公共団体コード(福岡市)
SAC = {  # e-Stat 統計LOD 標準地域コード(現行のバージョン)
    "東区": "C40131-19720401", "博多区": "C40132-19720401", "中央区": "C40133-19720401",
    "南区": "C40134-19720401", "西区": "C40135-19820510", "城南区": "C40136-19820510",
    "早良区": "C40137-19820510",
}
SAC_CITY = "C40130-19980101"
SAC_BASE = "http://data.e-stat.go.jp/lod/sac/"

# 出典号 → BODIK のリソースURL(市政だよりテキスト版)
ISSUE_URL = {
    "令和8年4月1日号": "907ccbf9-7f38-4c22-ae7b-0977a6b42208/download/20260401siseidayorisyusei_web.txt",
    "令和8年4月15日号": "8d5774fa-21d6-4b08-a813-9b546ee2894a/download/20260415siseidayorisyusei_web.txt",
    "令和8年5月1日号": "581ff5f5-8c51-4db6-8e4d-03a2fbe98e6d/download/20260501siseidayorisyusei_web.txt",
    "令和8年5月15日号": "9b4f808e-adac-4f3f-8d98-56fa3c6d69a5/download/20260515siseidayorisyusei_web.txt",
    "令和8年6月1日号": "61552daa-0ba5-4814-92f3-2f676d2247a0/download/20260601siseidayorisyusei_web.txt",
    "令和8年6月15日号": "6de7cbad-3cd7-4fe4-bb43-b1e5448cd993/download/20260615siseidayorisyusei_web.txt",
    "令和8年7月1日号": "526eb847-c801-4320-806d-1d71c2cffe58/download/20260701siseidayorisyusei_web.txt",
    "令和8年7月15日号": "f56cf9a9-06b9-4839-9745-f55e39c3d1d7/download/20260715siseidayorisyusei_web.txt",
    "令和8年8月1日号": "67305687-86b4-4c0c-b2ed-796aef1c1d69/download/20260801siseidayori_web.txt",
    "令和8年8月15日号": "77cd52a4-062a-40b0-96aa-42a635533de3/download/20260815siseidayori_web.txt",
    "令和8年9月1日号": "f77c0f9d-12ee-4408-95e9-17101b1ae004/download/20260901siseidayori_web.txt",
    "令和8年9月15日号": "b0a3cf43-43bd-494b-9e39-2cd30ff83952/download/20260915siseidayori_web.txt",
    "令和8年10月1日号": "e64b5eb3-47cd-4b46-ae8f-def9cf60774d/download/20261001siseidayori_web.txt",
    "令和8年10月15日号": "74d61791-6b5c-46e4-8900-55266c90c82f/download/20261015siseidayori_web.txt",
    "令和8年11月1日号": "b794955c-558e-4695-a17b-8f99da379572/download/20261101siseidayori_web.txt",
    "令和8年11月15日号": "f965290d-3e9d-4a17-b046-86559c695beb/download/20261115siseidayori_web.txt",
    "令和8年12月1日号": "0359dfc3-f967-4035-a9b3-5fce1f206003/download/20261201siseidayori_web.txt",
}
SHISEI_PKG = "https://data.bodik.jp/dataset/42fb0ff8-5fe9-438f-a122-1bca3630db79/resource/"
SHISEI_DATASET = "https://data.bodik.jp/dataset/401307_08shiseidayori"
IKIIKI_DATASET = "https://data.bodik.jp/dataset/401307_ikiikicenter"
IKIIKI_URL = ("https://data.bodik.jp/dataset/a685c846-3ad9-4429-8317-e71fe406c83d/resource/"
              "f3491fc0-3b15-424a-adee-d5c3f9c618b3/download/20240520.xls")

THEMES = ["健康・運動", "健康講座", "健康相談", "介護・認知症", "交流・趣味", "デジタル", "しごと・お金", "学び・教養",
          "暮らし・法律", "暮らし・安全"]

STD_COLS = ["都道府県コード又は市区町村コード", "NO", "都道府県名", "市区町村名", "イベント名", "イベント名_カナ",
            "イベント名_英語", "開始日", "終了日", "開始時間", "終了時間", "開始日時特記事項", "説明", "料金(基本)",
            "料金(詳細)", "連絡先名称", "連絡先電話番号", "連絡先内線番号", "主催者", "場所名称", "住所", "方書", "緯度",
            "経度", "アクセス方法", "駐車場情報", "定員", "参加申込終了日", "参加申込終了時間", "参加申込方法", "URL", "備考"]
EXT_COLS = ["ID", "種別", "テーマ", "シニア関連", "シニア関連の根拠", "区", "開催形式", "回数", "対象(要約)", "最低年齢",
            "上限年齢", "定員の決め方", "申込要否", "申込開始日", "施設ID", "施設名称(照合先)", "位置の出典", "出典号", "掲載面",
            "記事名", "出典URL"]


def read(name):
    return list(csv.DictReader(open(OUT / name, encoding="utf-8-sig")))


def source_url(r):
    if r["出典号"] in ISSUE_URL:
        return SHISEI_PKG + ISSUE_URL[r["出典号"]]
    if r["出典号"].startswith("いきいきセンターふくおか一覧"):
        return IKIIKI_URL
    return ""


def full_address(r):
    if r.get("施設住所"):
        return r["施設住所"]
    ad = r["所在地表記"]
    if not ad:
        return ""
    if r["区"] and not ad.startswith(r["区"]):
        ad = r["区"] + ad
    return "福岡県福岡市" + ad


def std_row(r, no):
    sched = r["日程(要約)"]
    if r["開催形式"] not in ("単発", ""):
        sched = (sched + "(" + r["開催形式"] + ")") if sched else r["開催形式"]
    desc = "対象: " + (r["対象(要約)"] or "記載なし")
    if r["定員"]:
        desc += f"。定員{r['定員']}人({r['定員の決め方'] or '決め方の記載なし'})"
    apply = "申し込み不要" if r["申込要否"] == "不要" else (r["申込方法"] or "")
    if r["申込開始日"]:
        apply += f"(申込開始日 {r['申込開始日']})"
    d = {
        "都道府県コード又は市区町村コード": CITY_CODE, "NO": f"{no:010d}", "都道府県名": "福岡県", "市区町村名": "福岡市",
        "イベント名": r["イベント名"], "イベント名_カナ": "", "イベント名_英語": "",
        "開始日": r["開始日"], "終了日": r["終了日"], "開始時間": r["開始時間"], "終了時間": r["終了時間"],
        "開始日時特記事項": sched, "説明": desc, "料金(基本)": r["料金(円)"], "料金(詳細)": r["料金備考"],
        "連絡先名称": r["連絡先名称"], "連絡先電話番号": r["連絡先電話番号"], "連絡先内線番号": "", "主催者": "",
        "場所名称": r["場所名称"], "住所": full_address(r), "方書": "", "緯度": r["緯度"], "経度": r["経度"],
        "アクセス方法": "", "駐車場情報": "", "定員": r["定員"], "参加申込終了日": r["申込締切日"], "参加申込終了時間": "",
        "参加申込方法": apply, "URL": "", "備考": r["備考"],
    }
    for c in EXT_COLS:
        d[c] = source_url(r) if c == "出典URL" else r.get(c, "")
    return d


def write_std(rows, name):
    (OUT / "std").mkdir(exist_ok=True)
    with open(OUT / "std" / name, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=STD_COLS + EXT_COLS)
        w.writeheader()
        for i, r in enumerate(rows, 1):
            w.writerow(std_row(r, i))


# ---------- RDF ----------

def lit(g, s, p, v, dt=None):
    if v not in ("", None):
        g.add((s, p, Literal(v, datatype=dt) if dt else Literal(v)))


_BN = [0]


def bnode(g, s, p, cls=None):
    # 何度作り直しても同じ出力になるよう、空白ノードの名前は作った順の番号にする
    _BN[0] += 1
    b = BNode(f"b{_BN[0]}")
    g.add((s, p, b))
    if cls is not None:
        g.add((b, RDF.type, cls))
    return b


def xtime(t):
    return t + ":00" if t else ""


def schedule(g, s, kind, start, end, t1, t2, note):
    b = bnode(g, s, IC["期間"], IC["イベントスケジュール型"])
    lit(g, b, IC["種別"], kind)
    for prop, d in ((IC["開始日"], start), (IC["終了日"], end)):
        if d:
            db = bnode(g, b, prop, IC["日付型"])
            lit(g, db, IC["標準型日付"], d, XSD.date)
    lit(g, b, IC["開始時間"], xtime(t1), XSD.time)
    lit(g, b, IC["終了時間"], xtime(t2), XSD.time)
    lit(g, b, IC["説明"], note)


def add_row(g, r):
    s = ID[r["ID"]]
    is_standing = r["開催形式"] == "常設"
    g.add((s, RDF.type, IC["イベント型"] if not is_standing else IC["サービス型"]))
    g.add((s, RDF.type, SCHEMA.Event if not is_standing else SCHEMA.GovernmentService))
    lit(g, s, DCTERMS.identifier, r["ID"])
    lit(g, s, EX["種別"], r["種別"])
    # 名称
    nb = bnode(g, s, IC["名称"], IC["名称型"])
    lit(g, nb, IC["表記"], r["イベント名"])
    lit(g, s, SCHEMA.name, r["イベント名"])
    lit(g, s, RDFS.label, r["イベント名"])
    # 期間・日時
    if not is_standing:
        note = r["日程(要約)"]
        if r["開催形式"] not in ("単発", ""):
            note = (note + "(" + r["開催形式"] + ")") if note else r["開催形式"]
        schedule(g, s, "開催", r["開始日"], r["終了日"], r["開始時間"], r["終了時間"], note)
        if r["開始日"]:
            lit(g, s, SCHEMA.startDate, f"{r['開始日']}T{xtime(r['開始時間'])}+09:00" if r["開始時間"] else r["開始日"],
                XSD.dateTime if r["開始時間"] else XSD.date)
        if r["終了日"]:
            lit(g, s, SCHEMA.endDate, f"{r['終了日']}T{xtime(r['終了時間'])}+09:00" if r["終了時間"] else r["終了日"],
                XSD.dateTime if r["終了時間"] else XSD.date)
    else:
        lit(g, s, SCHEMA.hoursAvailable, r["日程(要約)"])
    lit(g, s, EX["開催形式"], r["開催形式"])
    lit(g, s, EX["回数"], r["回数"], XSD.integer)
    if r["申込締切日"] or r["申込開始日"]:
        schedule(g, s, "参加申込", r["申込開始日"], r["申込締切日"], "", "", "")
    # 場所
    pb = bnode(g, s, IC["開催場所"] if not is_standing else EX["提供場所"], IC["場所型"])
    lit(g, pb, IC["表記"], r["場所名称"])
    sp = bnode(g, s, SCHEMA.location if not is_standing else SCHEMA.availableChannel, SCHEMA.Place)
    lit(g, sp, SCHEMA.name, r["場所名称"])
    if r["所在地表記"] or r["区"]:
        ab = bnode(g, pb, IC["住所"], IC["住所型"])
        lit(g, ab, IC["表記"], full_address(r))
        lit(g, ab, IC["都道府県"], "福岡県")
        lit(g, ab, IC["市区町村"], "福岡市")
        lit(g, ab, IC["区"], r["区"])
        sa = bnode(g, sp, SCHEMA.address, SCHEMA.PostalAddress)
        lit(g, sa, SCHEMA.addressRegion, "福岡県")
        lit(g, sa, SCHEMA.addressLocality, "福岡市" + r["区"])
        lit(g, sa, SCHEMA.streetAddress, re.sub(r"^" + re.escape(r["区"]), "", r["所在地表記"]) if r["区"] else r["所在地表記"])
    if r["区"] in SAC:
        g.add((s, DCTERMS.spatial, URIRef(SAC_BASE + SAC[r["区"]])))
    else:
        g.add((s, DCTERMS.spatial, URIRef(SAC_BASE + SAC_CITY)))
    if r["緯度"] and r["経度"]:
        gb = bnode(g, pb, IC["地理座標"], IC["座標型"])
        lit(g, gb, IC["緯度"], r["緯度"])
        lit(g, gb, IC["経度"], r["経度"])
        geo = bnode(g, sp, SCHEMA.geo, SCHEMA.GeoCoordinates)
        lit(g, geo, SCHEMA.latitude, r["緯度"], XSD.decimal)
        lit(g, geo, SCHEMA.longitude, r["経度"], XSD.decimal)
    if r["施設ID"]:
        g.add((pb, EX["施設"], FAC[r["施設ID"]]))
        g.add((sp, SCHEMA.containedInPlace, FAC[r["施設ID"]]))
    elif r["位置の出典"]:
        # 施設と照合できなかった会場: 町丁目の代表点、またはオンラインなど位置がない理由
        lit(g, pb, EX["位置の出典"], r["位置の出典"])
    # 料金
    if r["料金(円)"] != "" or r["料金備考"]:
        fb = bnode(g, s, IC["料金"], IC["費用型"])
        if r["料金(円)"] != "":
            mb = bnode(g, fb, IC["金額"], IC["金額型"])
            lit(g, mb, IC["数値"], r["料金(円)"], XSD.decimal)
            lit(g, mb, IC["通貨"], "円")
        lit(g, fb, IC["説明"], r["料金備考"])
        ob = bnode(g, s, SCHEMA.offers, SCHEMA.Offer)
        lit(g, ob, SCHEMA.price, r["料金(円)"], XSD.decimal)
        if r["料金(円)"] != "":
            lit(g, ob, SCHEMA.priceCurrency, "JPY")
        lit(g, ob, SCHEMA.description, r["料金備考"])
        if r["料金(円)"] == "0":
            lit(g, s, SCHEMA.isAccessibleForFree, True, XSD.boolean)
    # 連絡先
    if r["連絡先名称"] or r["連絡先電話番号"]:
        cb = bnode(g, s, IC["連絡先"], IC["連絡先型"])
        lit(g, cb, IC["表記"], r["連絡先名称"])
        lit(g, cb, IC["電話番号"], r["連絡先電話番号"])
        sb = bnode(g, s, SCHEMA.organizer if not is_standing else SCHEMA.provider, SCHEMA.Organization)
        lit(g, sb, SCHEMA.name, r["連絡先名称"])
        lit(g, sb, SCHEMA.telephone, r["連絡先電話番号"])
    # 定員・申込
    lit(g, s, IC["人数"], r["定員"], XSD.decimal)
    lit(g, s, SCHEMA.maximumAttendeeCapacity, r["定員"], XSD.integer)
    lit(g, s, EX["定員の決め方"], r["定員の決め方"])
    lit(g, s, EX["申込要否"], r["申込要否"])
    lit(g, s, IC["参加方法"], r["申込方法"])
    # 対象・年齢
    lit(g, s, EX["対象"], r["対象(要約)"])
    lit(g, s, EX["最低年齢"], r["最低年齢"], XSD.integer)
    lit(g, s, EX["上限年齢"], r["上限年齢"], XSD.integer)
    if r["最低年齢"] or r["上限年齢"]:
        lit(g, s, SCHEMA.typicalAgeRange, f"{r['最低年齢']}-{r['上限年齢']}")
    # テーマ・シニア関連
    if r["テーマ"]:
        g.add((s, EX["テーマ"], THEME[r["テーマ"]]))
        g.add((s, DCTERMS.subject, THEME[r["テーマ"]]))
    lit(g, s, EX["シニア関連"], r["シニア関連"] == "はい", XSD.boolean)
    lit(g, s, EX["シニア関連の根拠"], r["シニア関連の根拠"])
    # 備考
    if r["備考"]:
        db = bnode(g, s, IC["記述"], IC["記述型"])
        lit(g, db, IC["種別"], "備考")
        lit(g, db, IC["説明"], r["備考"])
        lit(g, s, SCHEMA.description, r["備考"])
    # 出典
    src = source_url(r)
    if src:
        g.add((s, DCTERMS.source, URIRef(src)))
        rb = bnode(g, s, IC["参照"], IC["参照型"])
        g.add((rb, IC["参照先"], URIRef(src)))
    cite = "福岡市政だより " + r["出典号"] if r["出典号"].startswith("令和") else r["出典号"]
    if r["掲載面"]:
        cite += " " + r["掲載面"]
    if r["記事名"]:
        cite += "「" + r["記事名"] + "」"
    lit(g, s, DCTERMS.bibliographicCitation, cite)
    g.add((s, DCTERMS.isPartOf, URIRef(BASE + "dataset")))


def add_facilities(g, used):
    """照合に使った施設を、1施設1つのURIとして書く。"""
    m = facilities.Matcher()
    by_id = {f["id"]: f for f in m.fac}
    for fid, r in used.items():
        f = by_id.get(fid)
        s = FAC[fid]
        g.add((s, RDF.type, IC["施設型"]))
        g.add((s, RDF.type, SCHEMA.Place))
        lit(g, s, DCTERMS.identifier, fid)
        name = f["name"] if f else r["施設名称(照合先)"]
        addr = f["addr"] if f else r["施設住所"]
        nb = bnode(g, s, IC["名称"], IC["名称型"])
        lit(g, nb, IC["表記"], name)
        lit(g, s, SCHEMA.name, name)
        lit(g, s, RDFS.label, name)
        for alt in (f["names"] if f else []):
            lit(g, s, SCHEMA.alternateName, alt)
        if addr:
            ab = bnode(g, s, IC["住所"], IC["住所型"])
            lit(g, ab, IC["表記"], addr)
            lit(g, ab, IC["都道府県"], "福岡県")
            lit(g, ab, IC["市区町村"], "福岡市")
            w = facilities.ward_of(addr)
            lit(g, ab, IC["区"], w)
            sa = bnode(g, s, SCHEMA.address, SCHEMA.PostalAddress)
            lit(g, sa, SCHEMA.addressRegion, "福岡県")
            lit(g, sa, SCHEMA.addressLocality, "福岡市" + w)
            lit(g, sa, SCHEMA.streetAddress, re.sub(r"^福岡県福岡市(東区|博多区|中央区|南区|城南区|早良区|西区)?", "", addr))
            if w in SAC:
                g.add((s, DCTERMS.spatial, URIRef(SAC_BASE + SAC[w])))
        lat, lon = r["緯度"], r["経度"]
        if lat and lon:
            gb = bnode(g, s, IC["地理座標"], IC["座標型"])
            lit(g, gb, IC["緯度"], lat)
            lit(g, gb, IC["経度"], lon)
            geo = bnode(g, s, SCHEMA.geo, SCHEMA.GeoCoordinates)
            lit(g, geo, SCHEMA.latitude, lat, XSD.decimal)
            lit(g, geo, SCHEMA.longitude, lon, XSD.decimal)
        lit(g, s, EX["位置の出典"], r["位置の出典"])
        # 施設の出典: オープンデータのリソース、または住所を確かめた公式ページ
        if f and f["src"] != "extra":
            g.add((s, DCTERMS.source, URIRef(facilities.SOURCES[f["src"]][1])))
        elif f and f.get("ref"):
            g.add((s, DCTERMS.source, URIRef(quote(f["ref"], safe=":/"))))
        elif fid.startswith("fukuoka-ikiikicenter-"):
            g.add((s, DCTERMS.source, URIRef(IKIIKI_URL)))
        g.add((s, DCTERMS.isPartOf, URIRef(BASE + "dataset")))


def dataset_meta(g, n_ev, n_co):
    d = URIRef(BASE + "dataset")
    g.add((d, RDF.type, DCAT.Dataset))
    lit(g, d, DCTERMS.title, "福岡市の健康づくり・高齢者向けの催しと相談(市政だよりから作成)")
    lit(g, d, DCTERMS.description,
        "福岡市政だよりテキスト版(令和8年4月1日号～12月1日号)と、いきいきセンターふくおか一覧から、"
        f"健康づくりと高齢者に関係する催し{n_ev}件・相談{n_co}件を取り出し、1件ずつ構造化したデータ。"
        "個人が作成したもので、福岡市の公式データではない。")
    g.add((d, DCTERMS.license, URIRef("https://creativecommons.org/licenses/by/4.0/")))
    g.add((d, DCTERMS.source, URIRef(SHISEI_DATASET)))
    g.add((d, DCTERMS.source, URIRef(IKIIKI_DATASET)))
    for key in ("kouminkan", "shimincenter", "shikuyakusho", "toshokan", "sports", "culture", "shisetsu"):
        g.add((d, DCTERMS.source, URIRef(facilities.SOURCES[key][1])))
    g.add((d, DCTERMS.spatial, URIRef(SAC_BASE + SAC_CITY)))
    # 更新日は、作り直した日ではなく、取り込んだ市政だよりの最新号の日付にする(毎日の作り直しで値が変わらないように)
    lit(g, d, DCTERMS.modified, latest_issue(), XSD.date)
    lit(g, d, DCTERMS.rights,
        "元データの出典: 福岡市「福岡市 市政だより(令和8年度)」「福岡市 いきいきセンターふくおか(全市・各区一覧)」"
        "(福岡市オープンデータ、CC BY 4.0)。このデータは元データを加工して作成した。"
        "会場の住所・緯度経度は、福岡市オープンデータの施設一覧(公民館、市民センター、市役所・区役所・保健福祉センター、"
        "図書館、公共施設一覧(スポーツ施設・文化施設)、市の施設)を使い、そこにない施設は市などの公式ページの住所から"
        "国土地理院の住所検索APIで位置を求めた。施設が見つからない民間の会場などは、記事に書かれた町丁目の代表点を国土地理院の住所検索APIで求め、"
        "位置の出典にその旨を書いた。オンラインの催しなどは位置を付けず、位置の出典に理由を書いた。")


def vocab():
    g = Graph()
    g.bind("ex", EX)
    g.bind("skos", SKOS)
    g.bind("rdfs", RDFS)
    props = {
        "種別": "催しか相談かの区別(催し / 相談)", "開催形式": "単発 / 連続講座 / 複数回 / 期間中毎日 / 定期 / 常設",
        "回数": "全何回か(原文に書かれているときだけ)", "定員の決め方": "先着 / 抽選 / 選考",
        "申込要否": "要 / 不要", "対象": "対象者の条件(原文の要約)", "最低年齢": "参加できる年齢の下限",
        "上限年齢": "参加できる年齢の上限", "テーマ": "人が付けた分類(SKOSの概念)",
        "シニア関連": "高齢者に関係する内容か(判定規則は SCHEMA.md)", "シニア関連の根拠": "判定に使った規則と手がかり",
        "提供場所": "常設の相談窓口(ic:サービス型)が相談を受ける場所。値は ic:場所型",
        "施設": "会場(ic:場所型)が入っている施設。値は facility/ の施設(ic:施設型)",
        "位置の出典": "緯度経度をどこから取ったか(オープンデータの名前、国土地理院 住所検索APIの住所または町丁目の代表点)。位置がないときはその理由",
    }
    for k, v in props.items():
        g.add((EX[k], RDF.type, RDF.Property))
        g.add((EX[k], RDFS.label, Literal(k, lang="ja")))
        g.add((EX[k], RDFS.comment, Literal(v, lang="ja")))
    scheme = URIRef(BASE + "theme/")
    g.add((scheme, RDF.type, SKOS.ConceptScheme))
    g.add((scheme, SKOS.prefLabel, Literal("催しと相談のテーマ", lang="ja")))
    for t in THEMES:
        g.add((THEME[t], RDF.type, SKOS.Concept))
        g.add((THEME[t], SKOS.prefLabel, Literal(t, lang="ja")))
        g.add((THEME[t], SKOS.inScheme, scheme))
    return g


def latest_issue():
    days = sorted(m.group(1) for f in (ROOT / "raw").glob("*siseidayori_web.txt")
                  if (m := re.match(r"(\d{8})siseidayori", f.name)))
    d = days[-1]
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def build_graph():
    """催し・相談・施設のRDFを作る。site.py からも呼ぶ(空白ノードの名前をそろえるため)。"""
    _BN[0] = 0
    ev = read("events.csv")
    co = read("consultations.csv")
    g = Graph()
    for p, ns in (("ic", IC), ("schema", SCHEMA), ("ex", EX), ("dcterms", DCTERMS), ("dcat", DCAT), ("xsd", XSD),
                  ("rdfs", RDFS), ("theme", THEME), ("id", ID), ("facility", FAC)):
        g.bind(p, ns)
    used = {}
    for r in ev + co:
        add_row(g, r)
        if r["施設ID"]:
            used.setdefault(r["施設ID"], r)
    add_facilities(g, used)
    dataset_meta(g, len(ev), len(co))
    return g, ev, co


def main():
    g, ev, co = build_graph()
    write_std(ev, "events_std.csv")
    write_std(co, "consultations_std.csv")
    (OUT / "lod").mkdir(exist_ok=True)
    g.serialize(OUT / "lod" / "data.ttl", format="turtle")
    ctx = {"ic": str(IC), "schema": str(SCHEMA), "ex": str(EX), "dcterms": str(DCTERMS), "dcat": str(DCAT),
           "xsd": str(XSD), "rdfs": str(RDFS), "theme": str(THEME), "id": str(ID),
           "facility": str(FAC)}
    g.serialize(OUT / "lod" / "data.jsonld", format="json-ld", context=ctx, indent=1, ensure_ascii=False)
    v = vocab()
    v.serialize(OUT / "lod" / "vocab.ttl", format="turtle")
    print(f"標準CSV: 催し{len(ev)} 相談{len(co)} / RDF: {len(g)}トリプル / 語彙: {len(v)}トリプル")


if __name__ == "__main__":
    main()
