#!/usr/bin/env python3
"""批量导入已提取的视频证据与结论（内部工具，非独立入口）。

用法：
  python3 scripts/video_apply_batch.py --workdir local/video_work --batch batch.json

batch.json 为数组，每项：
  video_id        必填
  classification  renovation | non_renovation | unavailable
  basis           分类/状态依据（必填）
  asr             ASR 转写全文（可选）
  duration_sec     视频时长秒（可选）
  frame_summary    抽帧摘要列表（可选）
  stages, quotes, practices, pending_verifications, gaps, notes  结构化提取

本工具只做落库：写 evidence + record，同步台账状态与国标卡。判断与提取由上游完成。
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import video_work as vw  # noqa: E402


def build_record(entry, ledger_entry, now):
    vid = entry["video_id"]
    cls = entry["classification"]
    basis = entry.get("basis") or ""
    status = {"renovation": "analyzed", "non_renovation": "skip_non_renovation",
              "unavailable": "unavailable", "needs_manual": "needs_manual"}[cls]

    duration = entry.get("duration_sec")
    end = None
    if duration is not None:
        m, s = divmod(int(round(duration)), 60)
        end = f"{m}:{s:02d}"

    method = "extract_video（ASR 转写"
    if entry.get("frame_summary"):
        method += f" + {len(entry['frame_summary'])} 帧采样"
    method += "，fps=1）"
    media_kind = ["asr"] + (["frames"] if entry.get("frame_summary") else [])

    obtained = {
        "method": method,
        "media_kind": media_kind,
        "watched_range": {"start": "0:00", "end": end, "seconds_end": duration,
                          "notes": f"extract_video 返回时长 {duration}s" if duration else None},
        "key_timestamps": entry.get("key_timestamps", []),
        "missing": entry.get("missing", []) or (
            ["画面未抽帧（本批仅获取 ASR）"] if not entry.get("frame_summary") else []),
    }
    record = {
        "schema": vw.RECORD_SCHEMA,
        "video_id": vid,
        "url": ledger_entry["url"],
        "title": ledger_entry.get("title"),
        "author": ledger_entry.get("author"),
        "author_url": ledger_entry.get("author_url"),
        "category_hint": ledger_entry.get("category_hint"),
        "source": ledger_entry.get("source"),
        "status": status,
        "classification": {"status": cls if cls in ("renovation", "non_renovation") else "unverified",
                           "value": cls if cls in ("renovation", "non_renovation") else None,
                           "basis": basis, "reviewed_on": now},
        "obtained": obtained,
        "extraction": {"tool_or_model": "extract_video(ASR)+模型整理", "prompt_version": "extract_video@2026-12",
                       "processed_on": now},
        "stages": entry.get("stages", []),
        "quotes": entry.get("quotes", []),
        "frames": entry.get("frames", []),
        "practices": entry.get("practices", []),
        "pending_verifications": entry.get("pending_verifications", []),
        "standards_mentioned": entry.get("standards_mentioned", []),
        "gaps": entry.get("gaps", []),
        "notes": entry.get("notes"),
    }
    return record, status


def build_evidence(entry, ledger_entry, now):
    return {
        "schema": "hestia.renovation.video-evidence.v1",
        "video_id": entry["video_id"],
        "url": ledger_entry["url"],
        "title": ledger_entry.get("title"),
        "author": ledger_entry.get("author"),
        "retrieved_on": now[:10],
        "tool": {"name": "extract_video",
                 "params": {"need_asr": True, "need_frame": bool(entry.get("frame_summary")), "fps": 1,
                            "max_frame_num": len(entry.get("frame_summary", [])) or None},
                 "note": "抖音视频内容获取工具；ASR 含方言/同音噪声，保持原始转写。"},
        "meta": {"duration_sec": entry.get("duration_sec"), "width": None, "height": None, "mime_type": "douyin"},
        "coverage": {"asr": entry.get("asr") and "完整人声转写" or "未返回 ASR",
                     "frames": entry.get("frame_summary") or [],
                     "gaps": entry.get("gaps", [])},
        "asr": entry.get("asr"),
        "frames": entry.get("frame_summary", []),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", default="local/video_work")
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()

    ledger = vw.load_ledger(args.workdir)
    if ledger is None:
        sys.exit("尚无台账，请先 ingest")
    standards = vw.load_standards(args.workdir)
    entries = json.loads(Path(args.batch).read_text(encoding="utf-8"))
    now = vw.now_iso()

    done = []
    for entry in entries:
        vid = entry["video_id"]
        url = next((u for u, e in ledger["videos"].items() if e.get("video_id") == vid), None)
        if url is None:
            print("✗", vid, "不在台账中")
            continue
        ledge = ledger["videos"][url]
        record, status = build_record(entry, ledge, now)
        ok, msg, _ = vw.apply_record(ledger, standards, record, args.workdir)
        if ok:
            vw.save_json(vw.records_dir(args.workdir) / f"{vid}.json", record)
            if entry.get("asr") or entry.get("frame_summary"):
                # 只有提供了 ASR/抽帧时才写证据，避免覆盖 extract_trajectory_evidence 已落盘的证据
                vw.save_json(vw.records_dir(args.workdir).parent / "evidence" / f"{vid}.json",
                             build_evidence(entry, ledge, now))
            done.append((vid, status, ledge.get("title")))
            print("✓", vid, "->", status, "|", (ledge.get("title") or "")[:40])
        else:
            print("✗", vid, msg)
    vw.save_ledger(ledger, args.workdir)
    vw.save_standards(standards, args.workdir)
    print(f"完成 {len(done)} 条；台账 updated_on={ledger['updated_on']}")


if __name__ == "__main__":
    main()
