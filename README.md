# 福岡市の健康づくり・高齢者向けの催しと相談

福岡市政だより(テキスト版)と福岡市のオープンデータから、健康づくりと高齢者に関係する催しと相談の窓口を取り出し、1件ずつ構造化したデータです。日時・会場・対象年齢・料金・申し込み方法・問い合わせ先を、そのまま使える形にしています。

> 個人が作ったデータで、福岡市の公式データではありません。参加する前に、問い合わせ先か市政だよりで内容を確かめてください。

- サイト: https://h-kazuki-pixel.github.io/fukuoka-senior-events/
- ライセンス: データは [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.ja)、プログラムは MIT

## 中身

| | 件数 |
| --- | --- |
| 催し(講座・教室・講演・体験会など) | 953 |
| 相談(健康相談・法律相談・栄養相談、常設の窓口など) | 341 |
| 会場の施設(緯度経度つき) | 182 |

対象は、市政だより 令和8年4月1日号〜12月1日号の17号分と、いきいきセンターふくおか一覧(令和6年5月20日現在)です。

1件ごとに、次の2つの軸を別々に持っています。

- **参加できる年齢**: 最低年齢と上限年齢(「60歳以上」「50〜64歳」など)
- **シニア関連**: 高齢者に関係する内容か(はい / いいえ)と、そう判定した根拠

## ファイル

| ファイル | 内容 |
| --- | --- |
| `out/events.csv`、`out/consultations.csv` | 催しと相談。本データの列 |
| `out/std/events_std.csv`、`out/std/consultations_std.csv` | デジタル庁「自治体標準オープンデータセット(イベント一覧)」の32項目の順に並べ、本データの列を後ろに足したもの |
| `out/lod/data.ttl`、`out/lod/data.jsonld` | RDF。共通語彙基盤(ic:)と schema.org で書いたもの |
| `out/lod/vocab.ttl` | 本データだけのプロパティと、テーマの分類(SKOS) |
| `out/lod/queries.rq` | SPARQL の例 |
| `SCHEMA.md` | 項目の定義、1行の単位、収録の基準、シニア関連の判定規則 |
| `MAPPING.md` | 標準の32項目との対応、記入率、会場と施設の照合のしかた |
| `docs/` | GitHub Pages のサイト。ダウンロード用のファイルも `docs/download/` に置いています |
| `agent/` | このデータを使った電話案内(音声アシスタント)のプロンプトと、そこに入れる一覧 |
| `card/` | おさそいカード。家族などが条件を入れると、合う催しを3件選んで本人に手渡す紙1枚にするページ。`scripts/card_build.py` で作り、サイトの `card/` に置きます |

## LODとして

- 催し・相談は1件ずつURIを持ちます。例: `https://h-kazuki-pixel.github.io/fukuoka-senior-events/id/fukuoka-ikiikicenter-20240520-001`
- URIをブラウザで開くと、その内容が表で見えます。ページには同じ内容の JSON-LD も入っています。
- リンク先
  - 区: e-Stat 統計LODの標準地域コード(例: 南区 `http://data.e-stat.go.jp/lod/sac/C40134-19720401`)
  - 会場: 施設のURI `facility/<施設ID>`。施設は名前・住所・緯度経度と、出典(BODIKの施設データか公式ページ)を持ちます
  - テーマ: `theme/<テーマ>`(SKOSの概念、10分類)
  - 出典: 市政だよりの各号のファイル(BODIK)

## 作り方

1. 市政だよりのテキスト版を記事に分け、健康・高齢者に関係しそうなかたまりを拾います(`scripts/split_articles.py`、`packets.py`、`candidates.py`)。
2. 拾ったかたまりを人が読んで、1件ずつ `data/i<号の日付>.py` に書き出します。収録するかどうかの基準は `SCHEMA.md` にあります。
3. 各区の栄養相談の表は、15日号の区版から機械的に読み取ります(`scripts/eiyou.py`)。いきいきセンターは市の一覧(XLS)から作ります(`scripts/ikiiki.py`)。
4. `scripts/build.py` が、日付と曜日の食い違い、電話番号・時刻の形、区の名前を検査して、CSVを作ります。あわせて会場を市の施設データと照合します(`scripts/facilities.py`)。
5. `scripts/lod.py` が標準CSVとRDFを、`scripts/site.py` がサイトを作ります。

もう一度作るときは、次のとおりです。

```
pip install -r requirements.txt
export PYTHONHASHSEED=0                     # 出力の並びを毎回そろえる
D=$(TZ=Asia/Tokyo date +%F)                 # 基準日(この日以降に参加できる催しを使う)
python3 scripts/build.py
python3 scripts/lod.py
python3 scripts/card_build.py "$D"          # おさそいカード
python3 scripts/agent_list.py "$D"          # 電話で案内する一覧
python3 scripts/agent_prompt.py "$D"        # 電話のプロンプト agent/prompt.md
python3 scripts/site.py
```

同じ入力と同じ基準日なら、毎回まったく同じファイルができます。

### 毎日の自動更新

`.github/workflows/daily-rebuild.yml` が毎日 日本時間 4:37 に上の手順をその日の日付で実行し、変わったファイルがあればコミットしてサイトを更新します。終わった催しや申込締切を過ぎた催しは、カードと電話から自動で消えます。

続けて `scripts/elevenlabs_update.py` が、おさそい電話(ElevenLabs のエージェント)のプロンプトを `agent/prompt.md` と同じ内容に入れ替えます。リポジトリの Secrets に `ELEVENLABS_API_KEY` がないときは、この手順だけ飛ばします。

新しい号を足すときは、BODIK から市政だよりのテキスト版を `raw/` に置き、手順1から行います。

## 出典

- 福岡市「福岡市 市政だより(令和8年度)」市政だよりテキスト版 https://data.bodik.jp/dataset/401307_08shiseidayori
- 福岡市「福岡市 いきいきセンターふくおか(全市・各区一覧)」 https://data.bodik.jp/dataset/401307_ikiikicenter
- 福岡市「公民館」「市民センター」「市役所・区役所・保健福祉センター」「図書館」「公共施設一覧(福岡都市圏共通フォーマット)」「市の施設(共通フォーマット)」(BODIK)
- オープンデータにない施設の住所は、市・県の公式ページで確かめました(`data/venues_extra.csv` にページのURL)。
- 一部の施設の緯度経度は、国土地理院の住所検索APIで住所から求めました(`data/geocode_gsi_raw.json`)。施設と照合できない民間の会場などは、町丁目の代表点を同じAPIで求めました(`data/geocode_chome_raw.json`、建物の位置ではありません)。

元データはいずれも CC BY 4.0 です。このデータは元データを加工して作成しました。`raw/`、`raw_ext/`、`raw_fac/` には、元データをそのまま置いています。
