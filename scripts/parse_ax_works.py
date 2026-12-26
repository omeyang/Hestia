#!/usr/bin/env python3
"""解析抖音客户端 AX 树转储，提取作者作品列表（标题/描述/截断URL）。

AX 树由 omni_device_use 通过 fs.writeFileSync 落盘为文本文件。
作品列表为虚拟滚动：每次 dump 只含可见区间，需多次滚动+dump 后合并去重。

用法：
  python3 scripts/parse_ax_works.py <dump.txt> [...] --out authors_works.jsonl
"""
import json
import re
import sys
from pathlib import Path

# link 行示例（两种顺序）：
# 174 link Value: douyin.com/video/770322490151…, Description: 达哥享说：标题 #tags 描述 ... Tag: 置顶 419 标题 #tags
# 249 link Description: 达哥享说：标题 #tags 描述, Value: douyin.com/video/771986597667…
LINK_RE = re.compile(r"^\s*\d+\s+link\s+(.*)$")
VALUE_RE = re.compile(r"Value:\s*(douyin\.com/(video|note)/(\d+))")
DESC_RE = re.compile(r"Description:\s*(.*?)(?:,\s*Value:|$)")
# 去掉尾部 "Tag: xxx" 与重复的 "点赞数 标题 #tags" 段
TAG_TAIL_RE = re.compile(r"\s*Tag:\s*[^ ]*\s*\d+\s*.*$")


def parse_link(line: str) -> dict | None:
    m = LINK_RE.match(line)
    if not m:
        return None
    body = m.group(1)
    vm = VALUE_RE.search(body)
    url = ""
    kind = "unknown"
    prefix = ""
    if vm:
        url = vm.group(1)
        kind = vm.group(2)
        prefix = vm.group(3)
    dm = DESC_RE.search(body)
    content = dm.group(1).strip() if dm else ""
    # 没有 Description 的 link（如 douyin.com/user/self）不视为作品
    if not content:
        return None
    # 去掉尾部的 Tag/点赞数/重复标题
    content = TAG_TAIL_RE.sub("", content).strip().rstrip(",")
    # 去掉可能残留的 "Tag: 置顶"
    content = re.sub(r"\s*Tag:\s*[^ ]*", "", content).strip()

    # 作者：第一个中文冒号/英文冒号前的部分
    author = ""
    title_desc = content
    m2 = re.match(r"^([^：:]{1,20})[：:](.*)$", content)
    if m2:
        author = m2.group(1).strip()
        title_desc = m2.group(2).strip()

    # 标题 = 第一个 # 前的部分；tags = 所有 #xxx；描述 = 剩余文字
    title = title_desc
    tags = []
    desc = ""
    hash_idx = title_desc.find("#")
    if hash_idx >= 0:
        title = title_desc[:hash_idx].strip()
        rest = title_desc[hash_idx:]
        tags = re.findall(r"#[^\s#]+", rest)
        desc = re.sub(r"#[^\s#]+", "", rest).strip()

    return {
        "kind": kind,
        "url_prefix": prefix,
        "url": url,
        "author": author,
        "title": title,
        "desc": desc,
        "tags": tags,
    }


def parse_dump(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        r = parse_link(line)
        if r:
            out.append(r)
    return out


def main(argv):
    files = []
    out_path = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--out":
            out_path = Path(argv[i + 1])
            i += 2
        else:
            files.append(Path(a))
            i += 1
    if not files or out_path is None:
        print(__doc__)
        return 1

    seen = {}
    merged = []
    for f in files:
        for r in parse_dump(f):
            key = r["url_prefix"] or r["title"]
            if key in seen:
                continue
            seen[key] = True
            merged.append(r)

    with out_path.open("a", encoding="utf-8") as fh:
        for r in merged:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"merged {len(merged)} works into {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
