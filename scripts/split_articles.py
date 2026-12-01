"""市政だよりテキスト版を記事単位に分ける。

出力: work/articles.jsonl  1行1記事
  issue   号の日付 (YYYY-MM-DD)
  page    掲載面 (数字)
  section 面の中の見出し (しごと、相談、区版の区名など。分からなければ空)
  block   空行で区切られたかたまりの通し番号
  title   記事名
  body    本文 (改行つき)
"""
import json
import pathlib
import re
import sys

RAW = pathlib.Path(__file__).resolve().parent.parent / "raw"
OUT = pathlib.Path(__file__).resolve().parent.parent / "work"
OUT.mkdir(exist_ok=True)

PAGE_RE = re.compile(r"^福岡市政だより\s+(\d+)月(\d+)日号\s+(?:(\S+?区)版)?(\d+)面")
# 本文の行に現れるラベル。これを含む行は記事の本文と見なす
LABEL_RE = re.compile(r"(　|^)(日時|場所|問い合わせ|対象|定員|料金|申し込み|場所・問い合わせ|内容)\s")
# 区版の見出し
WARD_RE = re.compile(r"^(東|博多|中央|南|城南|早良|西)区版?")
SECTION_WORDS = {"しごと", "相談", "催し", "講座", "スポーツ", "子ども", "健康", "お知らせ", "募集", "施設情報", "暮らし"}


def issue_date(name: str) -> str:
    m = re.match(r"(\d{4})(\d{2})(\d{2})", name)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"


def is_body_line(line: str) -> bool:
    return bool(LABEL_RE.search(line)) or line.startswith("　") or line.startswith("<") or line.startswith("▽")


def split_file(path: pathlib.Path):
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    issue = issue_date(path.name)
    page = 0
    edition = ""
    section = ""
    block = 0
    articles = []
    cur = None

    def flush():
        nonlocal cur
        if cur and (cur["body"].strip() or cur["title"].strip()):
            cur["body"] = cur["body"].rstrip("\n")
            articles.append(cur)
        cur = None

    for raw in text.split("\n"):
        line = raw.rstrip()
        m = PAGE_RE.match(line)
        if m:
            flush()
            page = int(m.group(4))
            edition = m.group(3) or ""
            section = ""
            block += 1
            continue
        if line in ("^", ""):
            flush()
            block += 1
            continue
        if line in SECTION_WORDS or WARD_RE.match(line) and len(line) <= 6:
            flush()
            section = line
            continue
        if is_body_line(line):
            if cur is None:
                cur = {"issue": issue, "page": page, "edition": edition, "section": section, "block": block, "title": "", "body": ""}
            cur["body"] += line + "\n"
        else:
            # 本文でない行は新しい記事の見出し
            flush()
            cur = {"issue": issue, "page": page, "edition": edition, "section": section, "block": block, "title": line, "body": ""}
    flush()
    return articles


def main():
    total = 0
    with open(OUT / "articles.jsonl", "w", encoding="utf-8") as f:
        for path in sorted(RAW.glob("*.txt")):
            arts = split_file(path)
            total += len(arts)
            print(path.name, len(arts), file=sys.stderr)
            for a in arts:
                f.write(json.dumps(a, ensure_ascii=False) + "\n")
    print("total", total, file=sys.stderr)


if __name__ == "__main__":
    main()
