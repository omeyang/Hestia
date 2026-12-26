#!/usr/bin/env python3
"""
把 video_search 按作者名检索到的一批作品，追加到 local/video_work/authors_works.jsonl。
- 读取 local/video_work/_pending_batch.json（数组），追加后清空该文件。
- 按 aweme_id 去重（已存在的跳过，计数报告）。
- 私有数据，只进 local/（git 忽略）。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKDIR = os.path.join(ROOT, "local", "video_work")
JSONL = os.path.join(WORKDIR, "authors_works.jsonl")
PENDING = os.path.join(WORKDIR, "_pending_batch.json")


def load_existing_ids():
    ids = set()
    if os.path.exists(JSONL):
        with open(JSONL) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    o = json.loads(line)
                    if o.get("aweme_id"):
                        ids.add(o["aweme_id"])
                except Exception:
                    pass
    return ids


def main():
    if not os.path.exists(PENDING):
        print("无待写入批次文件")
        return
    batch = json.load(open(PENDING))
    if not isinstance(batch, list):
        print("批次文件应为数组")
        return
    ids = load_existing_ids()
    added = 0
    skipped = 0
    with open(JSONL, "a") as f:
        for item in batch:
            aid = str(item.get("aweme_id", "")).strip()
            if not aid:
                skipped += 1
                continue
            if aid in ids:
                skipped += 1
                continue
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
            ids.add(aid)
            added += 1
    os.remove(PENDING)
    total = len(ids)
    print(f"本批新增 {added} 条，跳过(重复/无id) {skipped} 条，累计 {total} 条")


if __name__ == "__main__":
    main()
