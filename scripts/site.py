"""GitHub Pages 用のサイトを docs/ に作る。

URI(https://h-kazuki-pixel.github.io/fukuoka-senior-events/...)をブラウザで開くと、
そのリソースの内容が表で見えるようにする。各ページには同じ内容の JSON-LD も埋め込む。

  id/<ID>            催し・相談        → docs/id/<ID>.html
  facility/<施設ID>  施設              → docs/facility/<施設ID>.html
  theme/<テーマ>     テーマ(SKOS概念)  → docs/theme/<テーマ>.html
  vocab#<名前>       独自のプロパティ  → docs/vocab.html
  dataset            データセット      → docs/dataset.html
ダウンロード用のファイルは docs/download/ に置く。
GitHub Pages は拡張子のないURLに .html を補って返すので、URIのままで開ける。
"""
import html
import json
import pathlib
import shutil
from collections import defaultdict

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDF, RDFS, SKOS

import lod

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
DOCS = ROOT / "docs"
BASE = lod.BASE
PREFIX = {
    str(lod.IC): "ic", str(lod.SCHEMA): "schema", str(lod.EX): "ex", "http://purl.org/dc/terms/": "dcterms",
    "http://www.w3.org/ns/dcat#": "dcat", "http://www.w3.org/2000/01/rdf-schema#": "rdfs",
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf", "http://www.w3.org/2004/02/skos/core#": "skos",
    "http://www.w3.org/2001/XMLSchema#": "xsd",
}
CTX = {v: k for k, v in PREFIX.items()}
CTX.update({"theme": str(lod.THEME), "id": str(lod.ID), "facility": str(lod.FAC)})

CSS = """
body{font-family:"BIZ UDPGothic","Hiragino Kaku Gothic ProN","Yu Gothic",Meiryo,sans-serif;max-width:60rem;margin:2rem auto;
padding:0 1rem;color:#17231f;line-height:1.7;background:#fbfcfb}
a{color:#0e6a5b}h1{font-size:1.5rem;margin-bottom:.2rem}.uri{color:#56645e;font-size:.85rem;word-break:break-all}
table{border-collapse:collapse;width:100%;margin:.6rem 0}td,th{border:1px solid #c9d2cc;padding:.3rem .5rem;vertical-align:top;text-align:left}
th{background:#eef2ef;font-weight:normal;width:14rem;font-size:.9rem}table table{margin:0}table table th{width:9rem}
.note{background:#eef2ef;padding:.6rem .9rem;border-radius:.3rem;font-size:.9rem}nav{font-size:.9rem;margin-bottom:1rem}
ul.list{columns:2;font-size:.92rem}footer{margin-top:2.5rem;font-size:.82rem;color:#56645e;border-top:1px solid #c9d2cc;padding-top:.8rem}
"""


def qname(u):
    u = str(u)
    for ns, p in sorted(PREFIX.items(), key=lambda x: -len(x[0])):
        if u.startswith(ns):
            return f"{p}:{u[len(ns):]}"
    return u


def local_path(u):
    """BASE 以下のURIを docs/ 内のファイルの相対パス(.html付き)にする。外のURIなら None。"""
    u = str(u)
    if not u.startswith(BASE):
        return None
    rest = u[len(BASE):]
    if rest.startswith("vocab#"):
        return "vocab.html#" + rest[len("vocab#"):]
    if rest in ("", "dataset"):
        return (rest or "index") + ".html"
    if rest.endswith("/"):
        return rest + "index.html"
    return rest + ".html"


def link(u, depth, label=None):
    p = local_path(u)
    text = html.escape(label or qname(u))
    if p:
        return f'<a href="{"../" * depth}{html.escape(p)}">{text}</a>'
    return f'<a href="{html.escape(str(u))}">{text}</a>'


def cbd(g, s, out=None):
    out = out if out is not None else Graph()
    for p, o in g.predicate_objects(s):
        out.add((s, p, o))
        if isinstance(o, BNode):
            cbd(g, o, out)
    return out


def table(g, s, depth, labels):
    rows = []
    preds = sorted(set(g.predicates(s)), key=lambda p: (p != RDF.type, qname(p)))
    for p in preds:
        vals = []
        for o in sorted(g.objects(s, p), key=str):
            if isinstance(o, BNode):
                vals.append(table(g, o, depth, labels))
            elif isinstance(o, URIRef):
                vals.append(link(o, depth, labels.get(o) and f"{labels[o]}"))
            else:
                vals.append(html.escape(str(o)))
        rows.append(f"<tr><th>{link(p, depth)}</th><td>{'<br>'.join(vals)}</td></tr>")
    return "<table>" + "".join(rows) + "</table>"


def page(title, uri, body, depth, jsonld=None):
    ld = ""
    if jsonld is not None:
        ld = f'<script type="application/ld+json">{jsonld}</script>'
    up = "../" * depth
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} | 福岡市の健康づくり・高齢者向けの催しと相談</title><style>{CSS}</style>{ld}</head><body>
<nav><a href="{up}index.html">データセットのトップ</a> ・ <a href="{up}vocab.html">独自の語彙</a> ・ <a href="{up}theme/index.html">テーマ</a></nav>
<h1>{html.escape(title)}</h1><div class="uri">{html.escape(str(uri))}</div>
{body}
<footer>個人が福岡市のオープンデータ(CC BY 4.0)を加工して作ったデータです。福岡市の公式データではありません。
このデータのライセンスは CC BY 4.0 です。出典は<a href="{up}dataset.html">データセットの説明</a>にあります。</footer>
</body></html>"""


def to_jsonld(sub):
    return sub.serialize(format="json-ld", context=CTX, ensure_ascii=False).replace("</", "<\\/")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main():
    # data.ttl を読み直すと空白ノードの名前が毎回変わり、全ページに差分が出る。lod.py と同じ手順で作り直して名前をそろえる
    import lod
    g = lod.build_graph()[0]
    v = Graph().parse(OUT / "lod" / "vocab.ttl")
    full = g + v
    labels = {}
    for s, o in list(full.subject_objects(RDFS.label)) + list(full.subject_objects(SKOS.prefLabel)):
        labels[s] = str(o)
    if DOCS.exists():
        shutil.rmtree(DOCS)
    DOCS.mkdir()
    (DOCS / ".nojekyll").write_text("")

    # 逆向きのリンク: 施設 → そこで開かれる催し・相談、テーマ → 催し・相談
    at_fac = defaultdict(list)
    for place, fac in g.subject_objects(lod.EX["施設"]):
        for ev in g.subjects(None, place):
            at_fac[fac].append(ev)
    by_theme = defaultdict(list)
    for ev, th in g.subject_objects(lod.EX["テーマ"]):
        by_theme[th].append(ev)

    def ev_key(e):
        d = g.value(e, lod.SCHEMA.startDate)
        return (str(d) if d else "9999", labels.get(e, ""))

    def ev_list(evs, depth):
        items = []
        for e in sorted(set(evs), key=ev_key):
            d = g.value(e, lod.SCHEMA.startDate)
            day = str(d)[:10] + " " if d else ""
            items.append(f"<li>{html.escape(day)}{link(e, depth, labels.get(e, qname(e)))}</li>")
        return f'<ul class="list">{"".join(items)}</ul>'

    n = 0
    for s in set(g.subjects()):
        if not isinstance(s, URIRef):
            continue
        p = local_path(s)
        if not p or p in ("index.html", "dataset.html"):
            continue
        depth = p.count("/")
        sub = cbd(g, s)
        body = table(g, s, depth, labels)
        if s in at_fac:
            body += f"<h2>ここで開かれる催し・相談({len(set(at_fac[s]))}件)</h2>" + ev_list(at_fac[s], depth)
        write(DOCS / p, page(labels.get(s, qname(s)), s, body, depth, to_jsonld(sub)))
        n += 1

    # テーマ
    scheme = URIRef(BASE + "theme/")
    items = []
    for t in sorted(v.subjects(RDF.type, SKOS.Concept), key=lambda x: labels.get(x, "")):
        body = table(v, t, 1, labels)
        body += f"<h2>このテーマの催し・相談({len(by_theme[t])}件)</h2>" + ev_list(by_theme[t], 1)
        write(DOCS / local_path(t), page(labels[t], t, body, 1, to_jsonld(cbd(v, t))))
        items.append(f"<li>{link(t, 1, labels[t])}({len(by_theme[t])}件)</li>")
    write(DOCS / "theme" / "index.html",
          page("催しと相談のテーマ", scheme, table(v, scheme, 1, labels) + f"<ul>{''.join(items)}</ul>", 1,
               to_jsonld(cbd(v, scheme))))

    # 語彙
    rows = []
    for prop in sorted(v.subjects(RDF.type, RDF.Property), key=str):
        name = str(prop).split("#", 1)[1]
        rows.append(f'<tr id="{html.escape(name)}"><th>ex:{html.escape(name)}</th>'
                    f'<td>{html.escape(str(v.value(prop, RDFS.comment) or ""))}</td></tr>')
    body = ('<p>このデータだけで使うプロパティです。共通語彙基盤(ic:)と schema.org にないものだけを定義しています。'
            'Turtle は <a href="download/vocab.ttl">vocab.ttl</a>。</p><table>' + "".join(rows) + "</table>")
    vg = Graph()
    for prop in v.subjects(RDF.type, RDF.Property):
        cbd(v, prop, vg)
    write(DOCS / "vocab.html", page("独自の語彙(ex:)", BASE + "vocab#", body, 0, to_jsonld(vg)))

    # データセット
    d = URIRef(BASE + "dataset")
    write(DOCS / "dataset.html", page("データセットの説明", d, table(g, d, 0, labels), 0, to_jsonld(cbd(g, d))))

    # ダウンロード
    dl = DOCS / "download"
    dl.mkdir()
    for src in [OUT / "events.csv", OUT / "consultations.csv", OUT / "std" / "events_std.csv",
                OUT / "std" / "consultations_std.csv", OUT / "lod" / "data.ttl", OUT / "lod" / "data.jsonld",
                OUT / "lod" / "vocab.ttl", OUT / "lod" / "queries.rq"]:
        shutil.copy(src, dl / src.name)

    # おさそいカード(scripts/card_build.py で作ったもの)
    card = ROOT / "card" / "index.html"
    if card.exists():
        (DOCS / "card").mkdir()
        shutil.copy(card, DOCS / "card" / "index.html")
    # データ活用の作品「おさそい」の紹介ページ(おさそい電話を試せる)
    tryp = ROOT / "pages" / "try.html"
    if tryp.exists():
        (DOCS / "try").mkdir()
        shutil.copy(tryp, DOCS / "try" / "index.html")

    # トップ
    n_ev = len(set(g.subjects(RDF.type, lod.IC["イベント型"])))
    n_sv = len(set(g.subjects(RDF.type, lod.IC["サービス型"])))
    n_fac = len(set(g.subjects(RDF.type, lod.IC["施設型"])))
    files = [("events.csv", "催し(本データの列)"), ("consultations.csv", "相談(本データの列)"),
             ("events_std.csv", "催し(自治体標準オープンデータセット「イベント一覧」の32項目+独自の列)"),
             ("consultations_std.csv", "相談(同上)"), ("data.ttl", "RDF(Turtle)"), ("data.jsonld", "RDF(JSON-LD)"),
             ("vocab.ttl", "独自の語彙とテーマ(Turtle)"), ("queries.rq", "SPARQLの例")]
    lis = "".join(f'<li><a href="download/{f}">{f}</a> … {html.escape(t)}</li>' for f, t in files)
    body = f"""
<p>福岡市政だより(テキスト版)と市のオープンデータから、健康づくりと高齢者に関係する催しと相談の窓口を取り出し、
1件ずつ構造化したデータです。日時・会場・対象年齢・料金・申し込み方法・問い合わせ先を、そのまま使える形にしています。</p>
<div class="note">個人が作ったデータで、福岡市の公式データではありません。参加する前に、問い合わせ先か市政だよりで内容を確かめてください。</div>
<h2>中身</h2>
<ul><li>日付のある催し・相談 {n_ev}件</li><li>常設の相談窓口 {n_sv}件(いきいきセンターふくおか など)</li>
<li>会場の施設 {n_fac}か所(緯度経度つき)</li></ul>
<p>催しと相談は1件ずつURIを持ちます(例: <a href="id/fukuoka-ikiikicenter-20240520-001.html">いきいきセンターふくおか 東第1</a>)。
会場は施設のURIに、区は e-Stat 統計LODの標準地域コードに、テーマは<a href="theme/index.html">テーマの一覧</a>にリンクしています。</p>
<h2>ダウンロード</h2><ul>{lis}</ul>
<h2>使い方の例</h2>
<ul><li><a href="try/index.html">おさそい — 家族が誘い、本人は電話で聞く</a> … このデータを使った作品の紹介ページ。おさそい電話(音声の案内)をその場で試せます。</li>
<li><a href="card/index.html">おさそいカード</a> … 家族などが条件を入れると、合う催しを3件選んで、本人に手渡す紙1枚にします。校区を選ぶと相談先のいきいきセンターも載せます。</li></ul>
<h2>説明</h2>
<ul><li><a href="dataset.html">データセットの説明(出典・ライセンス)</a></li>
<li><a href="vocab.html">独自の語彙</a></li>
<li>項目の定義・収録の基準・標準との対応は、リポジトリの SCHEMA.md と MAPPING.md にあります。</li></ul>
<h2>ライセンス</h2>
<p>このデータは <a href="https://creativecommons.org/licenses/by/4.0/deed.ja">CC BY 4.0</a> で公開しています。
元データ: 福岡市「福岡市 市政だより(令和8年度)」「福岡市 いきいきセンターふくおか」ほか福岡市の施設データ(BODIK、CC BY 4.0)。
施設の一部の位置は国土地理院の住所検索APIで求めました。</p>"""
    write(DOCS / "index.html", page("福岡市の健康づくり・高齢者向けの催しと相談", BASE, body, 0, to_jsonld(cbd(g, d))))
    print(f"リソースのページ {n} / テーマ {len(items)} / docs/ に出力")


if __name__ == "__main__":
    main()
