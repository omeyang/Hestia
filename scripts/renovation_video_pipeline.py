#!/usr/bin/env python3
"""装修视频处理命令行入口（仅 Python 3 标准库）。

用法（在仓库根目录）：
  python3 scripts/renovation_video_pipeline.py [--workdir local/video_work] <命令> ...

命令：
  ingest --videos 视频XLSX [--authors 作者XLSX]
      读取候选清单，按规范化视频 URL 去重，建立/刷新台账；原始文件只读。
  plan [--limit N] [--status S]
      预览下一批待处理视频（默认 pending，N=5）。
  skeleton [--limit N]
      为下一批 pending 视频生成可回填的记录骨架，状态转 in_progress。
  apply --record 记录JSON  |  --all
      校验并导入已填写的记录，同步台账状态并登记国标卡。
  mark --id 视频ID --status S --reason 文本
      快速标记：unavailable / needs_manual / skip_non_renovation / pending。
  report [--json]
      输出进度摘要：按状态/分类/阶段统计、观看范围覆盖、待核验国标。
  standard --list-pending | --verify 卡片JSON
      列出待核验国标，或导入一份国标核验卡片（官方来源、现行状态、条文）。

所有写入均落在 --workdir（默认 local/video_work/，已被 .gitignore 忽略）。
本工具不观看视频、不转写、不联网、不判断内容，也不修改收藏/关注。
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import video_work as vw  # noqa: E402


def cmd_ingest(args):
    result = vw.ingest(args.videos, args.authors, args.workdir)
    print(f"台账：{result['ledger_path']}")
    print(f"候选 {result['videos_rows']} 行 -> 唯一视频 {result['unique_videos']}；"
          f"作者种子 {result['authors_rows']}（第二阶段暂存）")
    for w in result["warnings"]:
        print("警告:", w)
    for n in result["ingest_notes"]:
        print("注意:", n)


def cmd_plan(args):
    ledger = vw.load_ledger(args.workdir)
    if ledger is None:
        sys.exit("尚无台账，请先 ingest")
    batch = vw.next_batch(ledger, limit=args.limit, statuses=tuple(args.status))
    print(f"下一批（状态 {args.status}，至多 {args.limit} 条）: {len(batch)}")
    for e in batch:
        print(f"  {e['video_id']}  [{e.get('status')}]  {e.get('title')}  "
              f"作者={e.get('author')}  归类候选={e.get('category_hint')}")


def cmd_skeleton(args):
    ledger = vw.load_ledger(args.workdir)
    if ledger is None:
        sys.exit("尚无台账，请先 ingest")
    created = vw.create_skeletons(ledger, args.workdir, limit=args.limit)
    print(f"已生成骨架 {len(created)} 条")
    for c in created:
        print(f"  {c['video_id']}  ->  {c['record_path']}")
    print("请用人工/模型回填记录，再用 apply 导入；骨架不代表已分析。")


def _apply_one(ledger, standards, workdir, record_path):
    record = vw.load_json(record_path)
    ok, msg, _ = vw.apply_record(ledger, standards, record, workdir)
    return ok, msg


def cmd_apply(args):
    ledger = vw.load_ledger(args.workdir)
    if ledger is None:
        sys.exit("尚无台账，请先 ingest")
    standards = vw.load_standards(args.workdir)
    results = []
    if args.all:
        recdir = vw.records_dir(args.workdir)
        for path in sorted(recdir.glob("*.json")):
            try:
                ok, msg = _apply_one(ledger, standards, args.workdir, path)
            except (OSError, ValueError) as exc:
                ok, msg = False, f"{path.name}: {exc}"
            results.append((path.name, ok, msg))
    else:
        try:
            ok, msg = _apply_one(ledger, standards, args.workdir, args.record)
        except (OSError, ValueError) as exc:
            ok, msg = False, str(exc)
        results.append((args.record, ok, msg))

    for name, ok, msg in results:
        print(("✓" if ok else "✗"), name, "->", msg)
    vw.save_ledger(ledger, args.workdir)
    vw.save_standards(standards, args.workdir)
    if not all(ok for _, ok, _ in results):
        sys.exit(1)


def cmd_mark(args):
    ledger = vw.load_ledger(args.workdir)
    if ledger is None:
        sys.exit("尚无台账，请先 ingest")
    ok, msg, _ = vw.mark_status(ledger, args.workdir, args.id, args.status, args.reason)
    print(("✓" if ok else "✗"), msg)
    if ok:
        vw.save_ledger(ledger, args.workdir)
    else:
        sys.exit(1)


def cmd_report(args):
    ledger = vw.load_ledger(args.workdir)
    if ledger is None:
        sys.exit("尚无台账，请先 ingest")
    standards = vw.load_standards(args.workdir)
    rep = vw.report(ledger, standards, args.workdir)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return
    print(f"候选视频 {rep['total']} 条")
    print("状态:", rep["by_status"])
    print("分类核验:", rep["by_classification"])
    print("观看范围覆盖:", rep["coverage"])
    if rep["by_stage"]:
        print("按阶段:", {k: v for k, v in sorted(rep['by_stage'].items())})
    print("国标卡:", rep["standards"]["total"], "条，其中待核验", rep["standards"]["pending"], "条")
    if rep["standards"]["pending_keys"]:
        for k in rep["standards"]["pending_keys"]:
            print("  待核验:", k)
    print("作者种子:", rep["authors_seed"]["total"], "（第二阶段暂存，未处理）")


def cmd_standard(args):
    standards = vw.load_standards(args.workdir)
    if args.list_pending:
        pending = [k for k, c in standards.get("standards", {}).items()
                   if c.get("verification", {}).get("status") == "pending"]
        print(f"待核验国标 {len(pending)} 条")
        for k in pending:
            print("  ", k)
        return
    if args.verify:
        card = vw.load_json(args.verify)
        key = card.get("key") or vw.standard_key(card.get("name"), card.get("number"), card.get("version"))
        if not key.strip("|"):
            sys.exit("卡片缺少可用的 name/number/version")
        existing = standards.setdefault("standards", {}).get(key)
        if existing is not None and existing.get("mentioned_by"):
            card["mentioned_by"] = existing["mentioned_by"]
        card["key"] = key
        card["schema"] = vw.STANDARD_SCHEMA
        standards["standards"][key] = card
        vw.save_standards(standards, args.workdir)
        print("已登记/更新国标卡:", key)
        return
    parser.error("standard 需要 --list-pending 或 --verify")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workdir", default="local/video_work",
                        help="本地工作目录（默认 local/video_work，被 .gitignore 忽略）")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest", help="读取候选清单，去重建立台账")
    p.add_argument("--videos", required=True)
    p.add_argument("--authors")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("plan", help="预览下一批")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--status", action="append", default=["pending"])
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("skeleton", help="为下一批生成记录骨架")
    p.add_argument("--limit", type=int, default=5)
    p.set_defaults(func=cmd_skeleton)

    p = sub.add_parser("apply", help="导入已填写的记录")
    p.add_argument("--record")
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_apply)

    p = sub.add_parser("mark", help="快速标记状态")
    p.add_argument("--id", required=True)
    p.add_argument("--status", required=True)
    p.add_argument("--reason")
    p.set_defaults(func=cmd_mark)

    p = sub.add_parser("report", help="进度摘要")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("standard", help="国标卡管理")
    p.add_argument("--list-pending", action="store_true")
    p.add_argument("--verify")
    p.set_defaults(func=cmd_standard)

    args = parser.parse_args()
    if args.command == "apply" and not args.record and not args.all:
        parser.error("apply 需要 --record 或 --all")
    args.func(args)


if __name__ == "__main__":
    main()
