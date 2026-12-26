#!/usr/bin/env python3
"""把单个作者主页的 AX 转储解析并落盘到 authors_works.jsonl。

用法：
  python3 scripts/record_author_from_ax.py --ax <dump.txt> \
      --author "达哥享说" --url "https://www.douyin.com/user/MS4wLjABAAAA..." \
      --out local/video_work/authors_works.jsonl

逻辑：
  - 复用 parse_ax_works 的解析逻辑提取作品（title/desc/tags/kind/url_prefix）
  - 仅保留 author 字段等于 --author 的作品，过滤页面底部"热门推荐"杂项
  - 按 (url_prefix, title) 去重后追加到 --out（jsonl）
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse_ax_works import parse_dump


def load_existing(out: Path):
    keys = set()
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                keys.add((r.get("url_prefix", ""), r.get("title", "")))
            except json.JSONDecodeError:
                continue
    return keys


def main(argv):
    ax, author, url, out = None, None, None, None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--ax":
            ax = Path(argv[i + 1]); i += 2
        elif a == "--author":
            author = argv[i + 1]; i += 2
        elif a == "--url":
            url = argv[i + 1]; i += 2
        elif a == "--out":
            out = Path(argv[i + 1]); i += 2
        else:
            i += 1
    if not (ax and author and url and out):
        print(__doc__)
        return 1

    works = [r for r in parse_dump(ax) if r["author"] == author]
    existing = load_existing(out)
    added = 0
    with out.open("a", encoding="utf-8") as fh:
        for w in works:
            key = (w.get("url_prefix", ""), w.get("title", ""))
            if key in existing:
                continue
            existing.add(key)
            rec = {
                "author": author,
                "author_url": url,
                "kind": w["kind"],
                "url": w.get("url", ""),
                "url_prefix": w.get("url_prefix", ""),
                "title": w["title"],
                "desc": w["desc"],
                "tags": w["tags"],
                "source": "douyin_client_ax",
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            added += 1
    print(f"author={author} total={len(works)} added={added} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
