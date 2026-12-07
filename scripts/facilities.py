"""会場名と、福岡市のオープンデータ(施設)との照合。

優先順位(上ほど優先。古い情報が混ざっている一覧ほど下):
  1. 公民館 / 市民センター / 市役所・区役所・保健福祉センター / 図書館 (施設ごとの一覧)
  2. 公共施設一覧(福岡都市圏共通フォーマット) スポーツ施設・文化施設
  3. 市の施設(3市共通フォーマット)  ※いきいきセンターは住所が古いので使わない
  4. data/venues_extra.csv (オープンデータにない会場。住所は市などの公式ページ、緯度経度は国土地理院の住所検索)
"""
import csv, io, json, os, re, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw_fac")
BODIK = "https://data.bodik.jp/dataset/"

SOURCES = {
    "kouminkan": ("福岡市 公民館", BODIK + "2c6e18ad-0714-4146-afae-d73e1407aa03/resource/2276848d-74b4-45fb-8df5-0f308b1c0601/download/opendata_54.csv"),
    "shimincenter": ("福岡市 市民センター", BODIK + "c97fb221-29a9-41f5-b04d-b8b04c1618d7/resource/56904af8-d26c-44cd-883a-aa2c9ee66098/download/datasetresource_file_241225132544_197_opendata_53-3.csv"),
    "shikuyakusho": ("福岡市 市役所・区役所・保健福祉センター", BODIK + "a26df425-80a8-4c48-b7fa-f9bfee10e44a/resource/cf9c55fe-9bcb-4cf0-9efd-2138b8980203/download/opendata_1.csv"),
    "toshokan": ("福岡市 図書館", BODIK + "97e58665-7833-4805-bea3-8492fa0397cb/resource/8008efc1-811f-4c1d-8507-495860160d57/download/opendata_47.csv"),
    "sports": ("福岡市 公共施設一覧(スポーツ施設広域利用対象)", BODIK + "cb811da4-4b64-4fe2-b368-37ed6f526267/resource/b2fdb691-2083-4570-8453-cafdd62032a9/download/401307_public_facility_sports.csv"),
    "culture": ("福岡市 公共施設一覧(文化施設)", BODIK + "cb811da4-4b64-4fe2-b368-37ed6f526267/resource/c7ce2ae7-0774-47ce-8a61-db607f5ffda0/download/401307_public_facility_culture.csv"),
    "shisetsu": ("福岡市 市の施設(共通フォーマット)", BODIK + "59a4cef8-c5ee-4c7a-9704-0d59d34601d5/resource/96a9882f-4749-4515-90d7-f5c7c3eeb8ba/download/401307compatibleformatfacility.csv"),
    "extra": ("本データで補った会場(住所は公式ページ、緯度経度は国土地理院 住所検索)", ""),
}
GSI_LABEL = "国土地理院 住所検索API(住所から求めた位置)"
_GEO = None


def geocode(addr):
    """住所(福岡県福岡市…)から (緯度, 経度, 一致した住所) を返す。data/geocode_gsi_raw.json を引くだけで、通信はしない。"""
    global _GEO
    if _GEO is None:
        _GEO = json.load(open(os.path.join(ROOT, "data", "geocode_gsi_raw.json"), encoding="utf-8"))
    q = z2h(addr).replace("福岡県", "", 1).split(" ")[0]
    hit = _GEO.get(q)
    if not hit:
        return None
    title, lat, lon = hit[0]
    return f"{lat:.6f}", f"{lon:.6f}", title


CHOME_LABEL = "国土地理院 住所検索API(町丁目の代表点。会場の建物の位置ではない)"
ONLINE_LABEL = "オンラインのため位置なし"
UNKNOWN_LABEL = "会場が記事に書かれていないため位置なし"
_CHOME = None
_CHOME_MAP = None


def chome_address(venue, ward, shozai):
    """施設データにない会場の町丁目住所(福岡市…)。会場名の対応表 data/venue_chome.csv を先に見て、なければ記事の所在地表記を使う。"""
    global _CHOME_MAP
    if _CHOME_MAP is None:
        p = os.path.join(ROOT, "data", "venue_chome.csv")
        _CHOME_MAP = {z2h(r["会場名"]): r for r in csv.DictReader(open(p, encoding="utf-8"))} if os.path.exists(p) else {}
    hit = _CHOME_MAP.get(z2h(venue))
    if hit:
        return z2h(hit["町丁目"]), hit["出典"]
    a = z2h(shozai)
    if not a:
        return "", ""
    if not re.match(r"(東区|博多区|中央区|南区|城南区|早良区|西区)", a):
        if not ward:
            return "", ""
        a = ward + a
    return "福岡市" + a, "記事の所在地表記"


def geocode_chome(addr):
    """町丁目住所から (緯度, 経度, 一致した住所)。data/geocode_chome_raw.json を引くだけ。"""
    global _CHOME
    if _CHOME is None:
        p = os.path.join(ROOT, "data", "geocode_chome_raw.json")
        _CHOME = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    hit = _CHOME.get(addr)
    if not hit:
        return None
    title, lat, lon = hit[0]
    return f"{lat:.6f}", f"{lon:.6f}", title


def is_online(venue):
    return any(k in (venue or "") for k in ("オンライン", "自宅等", "Zoom"))


WARDS = ["東区", "博多区", "中央区", "南区", "城南区", "早良区", "西区"]


def z2h(s):
    return unicodedata.normalize("NFKC", s or "").strip()


def ward_of(addr):
    m = re.search(r"(東区|博多区|中央区|南区|城南区|早良区|西区)", addr or "")
    return m.group(1) if m else ""


def _read(name, enc):
    with open(os.path.join(RAW, name), "rb") as f:
        return list(csv.DictReader(io.StringIO(f.read().decode(enc))))


def load():
    """施設の一覧(優先順)。各要素: id, name, names(別名), addr, lat, lon, src, ward"""
    out = []

    def add(src, n, name, addr, lat, lon, names=()):
        addr = z2h(addr)
        if addr and not addr.startswith("福岡県"):
            addr = "福岡県" + addr
        addr = addr.replace("福岡県福岡県中央区", "福岡県福岡市中央区")
        out.append({"id": f"{src}-{n:03d}", "name": z2h(name), "names": [z2h(x) for x in names if x],
                    "addr": addr, "lat": lat or "", "lon": lon or "", "src": src, "ward": ward_of(addr),
                    "pos_src": SOURCES[src][0] if lat else ""})

    for src, fn in [("kouminkan", "kouminkan_opendata_54.csv"), ("shimincenter", "shimincenter_opendata_53-3.csv"),
                    ("shikuyakusho", "shikuyakusho_opendata_1.csv"), ("toshokan", "toshokan_opendata_47.csv")]:
        for i, r in enumerate(_read(fn, "cp932"), 1):
            add(src, i, r["名称"], r["住所"], r["緯度"], r["経度"])
    for src, fn in [("sports", "toshiken_sports_401307_public_facility_sports.csv"),
                    ("culture", "toshiken_culture_401307_public_facility_culture.csv")]:
        for r in _read(fn, "utf-8-sig"):
            if not r["緯度"]:
                continue
            add(src, int(r["NO"]), r["名称"], (r["住所"] + " " + r["方書"]).strip(), r["緯度"], r["経度"],
                names=[r["名称_通称"]])
    for i, r in enumerate(_read("shinoshisetsu_401307compatibleformatfacility.csv", "cp932"), 1):
        if "いきいき" in r["名称"]:
            continue
        add("shisetsu", i, r["名称"], r["住所表記"], r["緯度"], r["経度"])
    p = os.path.join(ROOT, "data", "venues_extra.csv")
    if os.path.exists(p):
        for i, r in enumerate(csv.DictReader(open(p, encoding="utf-8")), 1):
            g = geocode("福岡県" + r["住所"]) or ("", "", "")
            add("extra", i, r["名称"], r["住所"], g[0], g[1], names=r["別名"].split("|"))
            out[-1]["ref"] = r["住所の出典"]
            out[-1]["pos_src"] = GSI_LABEL if g[0] else ""
    return out


# 会場名 → 施設名 (表記ゆれ・建物内の部屋・通称)。値が None のものは「照合しない」(建物が別など)。
ALIAS = {
    "市総合体育館": "福岡市総合体育館",
    "市民体育館": "福岡市民体育館",
    "あいれふ": "健康づくりサポートセンター",
    "市認知症フレンドリーセンター": "健康づくりサポートセンター",
    "認知症フレンドリーセンター": "健康づくりサポートセンター",
    "ウエルネスレストラン": "健康づくりサポートセンター",
    "ふくふくプラザ": "福岡市市民福祉プラザ",
    "ふくふくホール": "福岡市市民福祉プラザ",
    "市民福祉プラザ": "福岡市市民福祉プラザ",
    "介護実習普及センター": "福岡市市民福祉プラザ",
    "市介護実習普及センター": "福岡市市民福祉プラザ",
    "アミカス": "福岡市男女共同参画推進センター・アミカス",
    "なみきスクエア": "東市民センター",
    "科学館": "福岡市科学館",
    "福岡市民ホール": None,
    "総合図書館": "総合図書館",
    "市役所": "福岡市役所(本庁舎)",
    "さいとぴあ体育館": "西部地域交流センター",
    "さいとぴあ前": "西部地域交流センター",
    "市民福祉プラザ他": "福岡市市民福祉プラザ",
    "油山市民の森エリア": "油山市民の森",
    "ABURAYAMA FUKUOKA": "油山市民の森",
    "ABURAYAMA": "油山市民の森",
    "福浜公園": None,
    # 区役所の別館は、保健福祉センターの建物(市「保健所へのお問い合わせ」ページの住所で確認)
    "東区役所別館": "東区保健福祉センター",
    "城南区役所別館": "城南区保健福祉センター",
    "早良区役所第2別館": "早良区保健福祉センター",
    "西区役所別館": "西区保健福祉センター",
    "城南区市民相談室": "城南区役所",
    "今津運動公園多目的グラウンド": "今津運動公園",
    "東平尾公園博多の森陸上競技場": "東平尾公園",
    "博多区役所": "博多区役所",
}
# 照合前に会場名から外す部分
STRIP = [r"\(.*?\)", r"\s.*$", r"[0-9]+階.*$", r"地下[0-9]+階.*$", r"(講堂|会議室|研修室|集団指導室|指導室|ホール|武道室|"
         r"栄養室|第[0-9・]+会議室|文化ホール|多目的ホール).*$"]


def norm(s):
    s = z2h(s).replace("ヶ", "ケ")
    return s


def candidates(venue):
    """会場名から試す名前の候補(順に)。"""
    v = norm(venue)
    paren = re.findall(r"\((.*?)\)", v)
    base = v
    for p in STRIP:
        base = re.sub(p, "", base).strip()
    c = [v, base]
    for p in paren:  # 「介護実習普及センター(ふくふくプラザ3階)」→ ふくふくプラザ
        q = re.sub(r"[0-9]+階.*$|内$", "", p).strip()
        c.append(q)
    for x in list(c):
        if x.startswith("市") and not x.startswith("市民"):
            c.append("福岡" + x)
        c.append("福岡市" + x)
        c.append("福岡市立" + x)
    seen, out = set(), []
    for x in c:
        if x and x not in seen:
            seen.add(x); out.append(x)
    return out


class Matcher:
    def __init__(self):
        self.fac = load()
        self.by_name = {}
        for f in self.fac:  # 先に入れたもの(優先度が高いもの)を残す
            for n in [f["name"]] + f["names"]:
                self.by_name.setdefault(norm(n), f)

    def match(self, venue, ward=""):
        """(施設, 方法) を返す。見つからなければ (None, 理由)。"""
        if not venue:
            return None, "会場名なし"
        tried = candidates(venue)
        for c in tried:
            if c in ALIAS:
                tgt = ALIAS[c]
                if tgt is None:
                    return None, "照合しない会場(別棟など)"
                f = self.by_name.get(norm(tgt))
                if f:
                    return self._check(f, ward, "別名")
        for c in tried:
            f = self.by_name.get(c)
            if f:
                return self._check(f, ward, "名称一致")
        return None, "該当なし"

    def _check(self, f, ward, how):
        if ward and f["ward"] and ward != f["ward"]:
            return None, f"区が合わない({f['name']}は{f['ward']})"
        return f, how


if __name__ == "__main__":
    m = Matcher()
    print(len(m.fac), "facilities")
