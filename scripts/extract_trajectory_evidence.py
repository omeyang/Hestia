#!/usr/bin/env python3
"""从运行轨迹中提取 extract_video 的真实结果，落盘为证据文件（避免手抄 ASR 出错）。

轨迹文件是本会话的系统运行记录 system/trajectory.jsonl；其中 extract_video 的返回
以 role=tool、content 为 `<video url=...>...</video>` 的原始串保存。本脚本只读轨迹，
解析每段视频的 url、时长(durition)与 ASR 转写，写入
local/video_work/evidence/<video_id>.json（不覆盖已存在的证据文件）。

用法：python3 scripts/extract_trajectory_evidence.py [轨迹文件] [--workdir local/video_work]
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def parse_video(xml):
    url = re.search(r'<video url="([^"]+)"', xml)
    url = url.group(1) if url else None
    m = re.search(r'<meta durition="([0-9.]+)"', xml)
    durition = float(m.group(1)) if m else None
    asr = re.search(r"<feature><asr>(.*?)</asr></feature>", xml, re.S)
    asr_text = asr.group(1) if asr else None
    return url, durition, asr_text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trajectory", nargs="?")
    parser.add_argument("--workdir", default="local/video_work")
    args = parser.parse_args()

    if args.trajectory:
        traj = Path(args.trajectory)
    else:
        here = Path(__file__).resolve()
        traj = here.parents[3] / "system" / "trajectory.jsonl"
    if not traj.exists():
        sys.exit(f"轨迹文件不存在：{traj}")

    evidence_dir = Path(args.workdir) / "evidence"
    written = 0
    skipped = 0
    with open(traj, encoding="utf-8") as handle:
        for line in handle:
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("role") != "tool":
                continue
            content = obj.get("content")
            if not isinstance(content, str) or not content.lstrip().startswith("<video "):
                continue
            url, durition, asr_text = parse_video(content)
            if not url:
                continue
            if not asr_text:
                # 无 ASR（仅抽帧/或内容被拦截）不在此落盘，交由调用方按帧证据处理
                skipped += 1
                continue
            vid = re.search(r"/video/([0-9]+)", url).group(1)
            out = evidence_dir / f"{vid}.json"
            if out.exists():
                skipped += 1
                continue
            evidence = {
                "schema": "hestia.renovation.video-evidence.v1",
                "video_id": vid,
                "url": url,
                "title": None,
                "author": None,
                "retrieved_on": None,
                "tool": {"name": "extract_video", "params": {"need_asr": True},
                         "note": "从运行轨迹提取的 extract_video 返回；ASR 含方言/同音噪声，保持原始转写。"},
                "meta": {"duration_sec": durition, "width": None, "height": None, "mime_type": "douyin"},
                "coverage": {"asr": "完整人声转写" if asr_text else "未返回 ASR", "frames": [],
                             "gaps": ["画面未抽帧（本批仅获取 ASR）"]},
                "asr": asr_text,
                "frames": [],
            }
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
            written += 1
    print(f"写入证据 {written} 条，跳过已存在 {skipped} 条；目录 {evidence_dir}")


if __name__ == "__main__":
    main()
