"""読み取り用のテキストを号ごとに作る。

記事単位のキーワード判定では、見出しと本文が別の記事に割れたときに取りこぼしが出た。
そこで「かたまり」(空行区切り)単位で広めのキーワードと日付の有無を見て、当たったかたまりを丸ごと渡す。
読む側が、収録するかどうかを最終判断する。
出力: work/packets/<号>.txt
"""
import json
import pathlib
import re
import sys
from collections import defaultdict

BASE = pathlib.Path(__file__).resolve().parent.parent
OUTDIR = BASE / "work/packets"
OUTDIR.mkdir(parents=True, exist_ok=True)

KEY = re.compile(r"シニア|高齢|ユマニチュード|認知|口腔|歯科|[4-9]\d歳以上|おおむね[5-9]\d歳|健康|体操|ヨガ|認知症|介護|フレイル|保健|ストレッチ|"
                 r"ウオーキング|エクササイズ|ピラティス|エアロビ|太極拳|栄養|運動|筋|100プラザ|オトナビ|R60|脳トレ|相続|後見|医師")
EVENT = re.compile(r"日時|\d{1,2}/\d{1,2}\(|月\d{1,2}日\(|毎週|第\d")

arts = [json.loads(l) for l in open(BASE / "work/articles.jsonl", encoding="utf-8")]
blocks = defaultdict(list)
for a in arts:
    blocks[(a["issue"], a["block"])].append(a)

issues = sys.argv[1:] or sorted({a["issue"] for a in arts})
for issue in issues:
    parts = []
    for (iss, b), arr in sorted(blocks.items()):
        if iss != issue:
            continue
        text = "\n".join((a["title"] + "\n" + a["body"]).strip("\n") for a in arr)
        if not (KEY.search(text) and EVENT.search(text)):
            continue
        if "【任用期間】" in text and not re.search(r"シニア|高齢", text):
            continue
        ed = arr[0].get("edition", "")
        hdr = f"=== b{b} / {ed + '版' if ed else ''}{arr[0]['page']}面"
        parts.append(hdr + "\n" + text)
    (OUTDIR / f"{issue}.txt").write_text("\n\n".join(parts), encoding="utf-8")
    print(issue, len(parts), "blocks", sum(len(p) for p in parts), "chars")
