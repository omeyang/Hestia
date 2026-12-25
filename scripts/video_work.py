#!/usr/bin/env python3
"""装修视频处理核心库（仅 Python 3 标准库，无网络请求，不播放、不抓取视频）。

职责边界
=========
本模块只负责候选清单的读取、去重、批次选择、状态记录、记录文件的骨架生成与
导入校验、国标卡片的去重登记和进度报告。它**不**观看视频、**不**转写音视频、
**不**判断内容是否装修、**不**联网核验国标——这些需要人工或（多模态）模型，
结果作为输入回填。任何字段的默认值都是 null / 空 / "未获取"，绝不根据标题
推断内容，也不伪造“已分析”状态。

数据模型
========
- ledger.json：按规范化视频 URL 去重的候选台账（标题、作者、来源链接、状态、
  分类核验、批次、尝试次数、历史）。原始清单文件只读，哈希入库防篡改。
- records/<video_id>.json：单条视频的分析记录骨架/成果，承载实际观看范围、
  关键时间点、原话、画面、做法、适用条件、注意事项、待核验问题与视频提到的国标。
- standards.json：国标卡片注册表，按“标准号|名称”去重，跨视频复用；官方来源
  核验状态与条文在此维护。

个人收藏、账号明细与提取出的第三方原话只写入被 Git 忽略的本地工作目录，
默认 local/video_work/。本库不修改收藏/关注，不请求登录，不安装依赖。
"""
import hashlib
import json
import os
import posixpath
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile, BadZipFile

LEDGER_SCHEMA = "hestia.renovation.video-work.v1"
RECORD_SCHEMA = "hestia.renovation.video-record.v1"
STANDARD_SCHEMA = "hestia.renovation.standard-card.v1"

# 状态机：pending -> in_progress -> 终态；pending 也可直接 mark 到终态。
STATUSES = ("pending", "in_progress", "analyzed", "needs_manual", "unavailable",
            "skip_non_renovation")
TERMINAL = ("analyzed", "needs_manual", "unavailable", "skip_non_renovation")
CLASSIFICATION = ("unverified", "renovation", "non_renovation")

# 装修阶段目录（以 docs/13-stage-modules.md 为准；此处仅做校验与报告用）。
STAGES = {
    "A1": "验房与房屋档案", "A2": "需求与综合设计", "A3": "团队、合同与采购计划",
    "A4": "开工准备与交底",
    "B1": "拆改阶段", "B2": "门窗与封窗阶段", "B3": "水电阶段", "B4": "系统前期安装与专业配合",
    "C1": "瓦工阶段", "C2": "木工阶段", "C3": "油工阶段",
    "D1": "全屋定制安装阶段", "D2": "主材安装阶段", "D3": "设备与末端安装阶段",
    "D4": "打胶收口与修补阶段",
    "E1": "单机与系统调试", "E2": "竣工检查与资料交接", "E3": "开荒保洁",
    "E4": "家具软装进场", "E5": "入住条件复核",
    "F1": "使用与维护", "F2": "问题与返修", "F3": "复盘与再优化",
}

S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


# --------------------------------------------------------------------------
# URL 规范化（只接受抖音正式 HTTPS 路径）
# --------------------------------------------------------------------------
def canonical_video_url(value):
    if not isinstance(value, str):
        return None
    try:
        p = urlsplit(value.strip())
        if p.scheme != "https" or p.netloc not in ("www.douyin.com", "douyin.com"):
            return None
        m = re.fullmatch(r"/video/([0-9]+)/?", p.path)
        if not m:
            return None
        return "https://www.douyin.com/video/" + m.group(1)
    except ValueError:
        return None


def canonical_user_url(value):
    if not isinstance(value, str):
        return None
    try:
        p = urlsplit(value.strip())
        if p.scheme != "https" or p.netloc not in ("www.douyin.com", "douyin.com"):
            return None
        # sec_uid 可含 = . - _ + 等字符，比视频 ID 更宽松。
        m = re.fullmatch(r"/user/([A-Za-z0-9_=.\-+]+)/?", p.path)
        if not m:
            return None
        return "https://www.douyin.com/user/" + m.group(1)
    except ValueError:
        return None


def video_id_from_url(url):
    m = re.search(r"/video/([0-9]+)", url or "")
    return m.group(1) if m else None


# --------------------------------------------------------------------------
# 只读 XLSX（边界与 douyin_favorites_audit.py 一致：单表、常量、无公式/合并）
# --------------------------------------------------------------------------
def read_simple_xlsx(path):
    with ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheets = workbook.findall(f"{S}sheets/{S}sheet")
        if len(sheets) != 1:
            raise ValueError(f"{path}: 仅支持一张工作表，实际 {len(sheets)} 张")
        sheet = sheets[0]
        relations = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        rel = next(r for r in relations if r.get("Id") == sheet.get(f"{R}id"))
        target = rel.get("Target", "")
        target = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
        root = ET.fromstring(archive.read(target))
        if root.find(f"{S}mergeCells") is not None:
            raise ValueError(f"{path}: 含合并单元格，不支持自动读取")
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            shared = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            strings = ["".join(t.text or "" for t in si.iter(f"{S}t")) for si in shared]
        hyperlinks = {}
        relpath = posixpath.dirname(target) + "/_rels/" + posixpath.basename(target) + ".rels"
        if relpath in archive.namelist():
            rels = ET.fromstring(archive.read(relpath))
            link_targets = {r.get("Id"): r.get("Target") for r in rels
                            if r.get("Type", "").endswith("/hyperlink") and r.get("TargetMode") == "External"}
            hyperlinks = {h.get("ref"): link_targets.get(h.get(f"{R}id"))
                          for h in root.findall(f"{S}hyperlinks/{S}hyperlink")}
        rows = []
        for row in root.findall(f"{S}sheetData/{S}row"):
            values = {}
            for cell in row.findall(f"{S}c"):
                if cell.find(f"{S}f") is not None:
                    raise ValueError(f"{path}: {cell.get('r')} 含公式，不读取可能过期的缓存")
                address = cell.get("r", "")
                column = address.rstrip("0123456789")
                value = cell.findtext(f"{S}v")
                if cell.get("t") == "s":
                    value = strings[int(value)] if value is not None else None
                elif cell.get("t") == "inlineStr":
                    value = "".join(t.text or "" for t in cell.iter(f"{S}t"))
                values[column] = hyperlinks.get(address) or value
            if any(v not in (None, "") for v in values.values()):
                rows.append((int(row.get("r")), values))
        if not rows or rows[0][0] != 1:
            raise ValueError(f"{path}: 第 1 行必须是表头")
        headers = {col: item for col, item in rows[0][1].items() if item}
        if len(set(headers.values())) != len(headers):
            raise ValueError(f"{path}: 表头重复")
        data = []
        for number, values in rows[1:]:
            record = {"_excel_row": number}
            for column, header in headers.items():
                record[header] = values.get(column)
            data.append(record)
        return sheet.get("name"), list(headers.values()), data


# --------------------------------------------------------------------------
# 通用 JSON 读写（原子写，避免断点续跑时写坏台账）
# --------------------------------------------------------------------------
def load_json(path):
    with open(path, encoding="utf-8-sig") as handle:
        return json.load(handle)


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(obj, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now_iso(now=None):
    if now is not None:
        return now
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --------------------------------------------------------------------------
# 候选清单摄入：去重、校验、台账初始化；原始文件只读、哈希入库
# --------------------------------------------------------------------------
def ingest(videos_path, authors_path=None, workdir=None, now=None):
    now = now_iso(now)
    videos = Path(videos_path)
    sheet, headers, rows = read_simple_xlsx(videos)
    required = {"序号", "作品名称", "作品 URL"}
    if not required.issubset(headers):
        raise ValueError(f"{videos}: 缺少必要表头，需要 {sorted(required)}，实际 {headers}")
    authors_sheet = None
    author_rows = None
    if authors_path:
        authors = Path(authors_path)
        authors_sheet, aheaders, author_rows = read_simple_xlsx(authors)
        if not {"作者", "作者主页 URL"}.issubset(aheaders):
            raise ValueError(f"{authors}: 缺少必要表头，需要 作者、作者主页 URL")

    videos_in = {"file": videos.name, "sheet": sheet, "sha256": sha256_file(videos), "rows": len(rows)}
    authors_in = None
    if authors_path:
        authors_in = {"file": Path(authors_path).name, "sheet": authors_sheet,
                      "sha256": sha256_file(authors_path), "rows": len(author_rows)}

    ledger = load_ledger(workdir)
    ingest_notes = []

    if ledger is not None:
        prior_videos = ledger.get("inputs", {}).get("videos")
        if prior_videos and prior_videos.get("sha256") != videos_in["sha256"]:
            ingest_notes.append("候选清单文件哈希与上次不同；不覆盖已有条目，差异须另行核查")
    else:
        ledger = {
            "schema": LEDGER_SCHEMA,
            "created_on": now,
            "updated_on": now,
            "inputs": {"videos": videos_in, "authors": authors_in},
            "ingest_notes": [],
            "videos": {},
            "authors": [],
        }

    videos_map = ledger.setdefault("videos", {})
    warnings = []

    for row in rows:
        serial = str(row.get("序号") or "").strip()
        title = (row.get("作品名称") or "").strip()
        url = canonical_video_url(row.get("作品 URL"))
        author = (row.get("作品作者") or "").strip()
        author_url = canonical_user_url(row.get("作者 URL"))
        category_hint = (row.get("作品归类") or "").strip() or None
        source = {"file": videos.name, "sheet": sheet, "excel_row": row["_excel_row"], "serial": serial}
        if not url:
            warnings.append({"source": source, "error": "视频 URL 无效或缺失", "raw": row.get("作品 URL")})
            continue
        if author_url is None and row.get("作者 URL"):
            warnings.append({"source": source, "url": url, "error": "作者 URL 无效", "raw": row.get("作者 URL")})
        vid = video_id_from_url(url)
        entry = videos_map.get(url)
        if entry is None:
            videos_map[url] = {
                "video_id": vid,
                "url": url,
                "title": title or None,
                "author": author or None,
                "author_url": author_url,
                "category_hint": category_hint,
                "source": source,
                "duplicates": [],
                "status": "pending",
                "classification": {"status": "unverified", "value": None, "basis": None, "reviewed_on": None},
                "batch_id": None,
                "attempts": 0,
                "last_error": None,
                "record_path": None,
                "history": [{"on": now, "from": None, "to": "pending", "note": "ingest"}],
            }
        else:
            existing_sources = [entry["source"]] + entry.get("duplicates", [])
            seen = any(s.get("excel_row") == source["excel_row"] and s.get("serial") == source["serial"]
                       for s in existing_sources)
            if not seen:
                entry["duplicates"].append(source)
                if title and title != entry.get("title"):
                    entry["history"].append({"on": now, "from": entry.get("title"), "to": title,
                                             "note": "重复 URL 出现不同标题，保留首值，差异待核"})

    # 作者表作为第二阶段种子暂存，本阶段不做任何处理。
    authors_out = []
    if author_rows:
        for arow in author_rows:
            name = (arow.get("作者") or "").strip()
            aurl = canonical_user_url(arow.get("作者主页 URL"))
            if not name or not aurl:
                warnings.append({"source": {"file": Path(authors_path).name, "excel_row": arow["_excel_row"]},
                                 "error": "作者表条目缺少名称或有效主页 URL"})
                continue
            authors_out.append({"name": name, "url": aurl,
                                "category": (arow.get("作者分类") or "").strip() or None, "phase": 2})
    ledger["authors"] = authors_out
    ledger["inputs"] = {"videos": videos_in, "authors": authors_in}
    ledger["updated_on"] = now
    ledger["ingest_notes"] = ingest_notes

    save_ledger(ledger, workdir)
    return {"ledger_path": str(ledger_path(workdir)),
            "videos_rows": len(rows), "unique_videos": len(videos_map),
            "authors_rows": len(authors_out), "warnings": warnings,
            "ingest_notes": ingest_notes}


# --------------------------------------------------------------------------
# 台账与记录路径
# --------------------------------------------------------------------------
def ledger_path(workdir):
    workdir = Path(workdir) if workdir else Path("local/video_work")
    return workdir / "ledger.json"


def records_dir(workdir):
    workdir = Path(workdir) if workdir else Path("local/video_work")
    return workdir / "records"


def standards_path(workdir):
    workdir = Path(workdir) if workdir else Path("local/video_work")
    return workdir / "standards.json"


def load_ledger(workdir):
    path = ledger_path(workdir)
    if not path.exists():
        return None
    data = load_json(path)
    if data.get("schema") != LEDGER_SCHEMA:
        raise ValueError(f"{path}: 未知台账 schema")
    return data


def save_ledger(ledger, workdir):
    ledger["updated_on"] = now_iso()
    save_json(ledger_path(workdir), ledger)


def load_standards(workdir):
    path = standards_path(workdir)
    if not path.exists():
        return {"schema": STANDARD_SCHEMA, "standards": {}}
    data = load_json(path)
    if data.get("schema") != STANDARD_SCHEMA:
        raise ValueError(f"{path}: 未知标准注册表 schema")
    return data


def save_standards(standards, workdir):
    save_json(standards_path(workdir), standards)


def standard_key(name, number, version):
    return "|".join(part.strip() for part in (number or "", name or "", version or ""))


def sorted_entries(ledger):
    items = list(ledger.get("videos", {}).values())
    return sorted(items, key=lambda e: (int(e["source"].get("serial") or 0), e["url"]))


# --------------------------------------------------------------------------
# 批次选择（小批次、断点续跑：只选待处理/可重试状态）
# --------------------------------------------------------------------------
def next_batch(ledger, limit=5, statuses=("pending",)):
    selected = []
    for entry in sorted_entries(ledger):
        if entry.get("status") in statuses:
            selected.append(entry)
            if len(selected) >= limit:
                break
    return selected


# --------------------------------------------------------------------------
# 骨架记录：为待处理视频生成可回填的记录文件，不推断任何内容
# --------------------------------------------------------------------------
def make_skeleton(entry, now=None):
    return {
        "schema": RECORD_SCHEMA,
        "video_id": entry["video_id"],
        "url": entry["url"],
        "title": entry.get("title"),
        "author": entry.get("author"),
        "author_url": entry.get("author_url"),
        "category_hint": entry.get("category_hint"),
        "source": entry.get("source"),
        "status": "in_progress",
        "classification": {"status": "unverified", "value": None, "basis": None, "reviewed_on": None},
        "obtained": None,
        "extraction": None,
        "stages": [],
        "quotes": [],
        "frames": [],
        "practices": [],
        "pending_verifications": [],
        "standards_mentioned": [],
        "gaps": [],
        "notes": None,
        "updated_on": now or now_iso(),
    }


def create_skeletons(ledger, workdir, limit=5, now=None):
    now = now or now_iso()
    batch = next_batch(ledger, limit=limit, statuses=("pending",))
    created = []
    for entry in batch:
        record = make_skeleton(entry, now=now)
        vid = entry["video_id"]
        rel = f"records/{vid}.json"
        save_json(records_dir(workdir) / f"{vid}.json", record)
        entry["status"] = "in_progress"
        entry["batch_id"] = f"b-{now}"
        entry["attempts"] = entry.get("attempts", 0) + 1
        entry["record_path"] = rel
        entry["history"].append({"on": now, "from": "pending", "to": "in_progress",
                                 "note": f"创建骨架记录，批次 {entry['batch_id']}"})
        created.append({"video_id": vid, "url": entry["url"], "record_path": rel})
    if created:
        save_ledger(ledger, workdir)
    return created


# --------------------------------------------------------------------------
# 记录导入：校验后写回 records/，同步台账状态，登记国标卡
# --------------------------------------------------------------------------
def _clean_record(record):
    # 只保留 schema 定义的字段，避免外部 JSON 夹带未知键污染台账。
    allowed = {"schema", "video_id", "url", "title", "author", "author_url", "category_hint",
               "source", "status", "classification", "obtained", "extraction", "stages",
               "quotes", "frames", "practices", "pending_verifications", "standards_mentioned",
               "gaps", "notes", "updated_on"}
    return {k: v for k, v in record.items() if k in allowed}


def apply_record(ledger, standards, record, workdir, now=None):
    """校验并落库一条已填写的记录；返回 (ok, message, entry_url_or_none)。"""
    now = now or now_iso()
    if not isinstance(record, dict):
        return False, "记录必须是 JSON 对象", None
    if record.get("schema") != RECORD_SCHEMA:
        return False, "记录 schema 不符", None
    vid = record.get("video_id")
    url = record.get("url")
    entry = None
    if url and url in ledger.get("videos", {}):
        entry = ledger["videos"][url]
    elif vid:
        entry = next((e for e in ledger.get("videos", {}).values() if e.get("video_id") == vid), None)
    if entry is None:
        return False, f"视频不在台账中：{vid or url}", None
    status = record.get("status")
    if status not in STATUSES:
        return False, f"非法状态 {status!r}", entry["url"]
    if status == "in_progress":
        return False, "骨架记录未完成，不导入（请填写后再 apply）", entry["url"]

    classification = record.get("classification") or {}
    cls_status = classification.get("status")
    if cls_status not in CLASSIFICATION:
        return False, "classification.status 非法", entry["url"]
    if cls_status != "unverified" and not (classification.get("basis") or "").strip():
        return False, "分类已判定但缺少判定依据 basis", entry["url"]

    obtained = record.get("obtained")
    if status == "analyzed":
        if cls_status not in ("renovation", "non_renovation"):
            return False, "analyzed 必须已核实分类（renovation/non_renovation）", entry["url"]
        if not isinstance(obtained, dict) or obtained.get("watched_range") is None:
            return False, "analyzed 必须填写 obtained.watched_range（实际观看范围）", entry["url"]
        if not (record.get("quotes") or record.get("frames") or record.get("practices")):
            return False, "analyzed 必须至少有一条原话/画面/做法", entry["url"]
    if status == "skip_non_renovation" and cls_status != "non_renovation":
        return False, "skip_non_renovation 需要分类为 non_renovation", entry["url"]
    if status in ("unavailable", "needs_manual") and not (record.get("notes") or "").strip():
        return False, f"{status} 需要说明原因（notes 或 gaps）", entry["url"]

    # 校验阶段编码，未知只告警不拒绝。
    unknown_stages = [s for s in record.get("stages", []) if s not in STAGES]
    record = _clean_record(record)
    record["updated_on"] = now
    record.setdefault("stages", [])
    record.setdefault("quotes", [])
    record.setdefault("frames", [])
    record.setdefault("practices", [])
    record.setdefault("pending_verifications", [])
    record.setdefault("standards_mentioned", [])
    record.setdefault("gaps", [])

    previous = entry.get("status")
    entry["status"] = status
    entry["classification"] = {
        "status": cls_status,
        "value": cls_status,
        "basis": (classification.get("basis") or "").strip() or None,
        "reviewed_on": now if cls_status != "unverified" else None,
    }
    entry["attempts"] = entry.get("attempts", 0) + 1
    entry["last_error"] = None
    entry["record_path"] = f"records/{entry['video_id']}.json"
    entry["history"].append({"on": now, "from": previous, "to": status, "note": "apply 导入分析记录"})

    save_json(records_dir(workdir) / f"{entry['video_id']}.json", record)

    # 国标卡片去重登记：视频只保留“提到什么、原话、时间点”，官方核验在标准卡。
    for mention in record.get("standards_mentioned", []):
        if not isinstance(mention, dict):
            continue
        key = standard_key(mention.get("name"), mention.get("number"), mention.get("version"))
        if not key.strip("|"):
            continue
        card = standards.setdefault("standards", {}).get(key)
        if card is None:
            card = {
                "schema": STANDARD_SCHEMA,
                "key": key,
                "name": (mention.get("name") or "").strip() or None,
                "number": (mention.get("number") or "").strip() or None,
                "version": (mention.get("version") or "").strip() or None,
                "mentioned_by": [],
                "verification": {"status": "pending", "official_sources": [],
                                 "current_status": None, "clauses": [], "scope": None,
                                 "conflicts": [], "notes": None, "verified_on": None},
            }
            standards["standards"][key] = card
        if entry["video_id"] not in card["mentioned_by"]:
            card["mentioned_by"].append(entry["video_id"])

    msg = f"已导入 {entry['video_id']} -> {status}"
    if unknown_stages:
        msg += f"（未知阶段编码 {unknown_stages}，仅告警）"
    return True, msg, entry["url"]


# --------------------------------------------------------------------------
# 快速状态标记（无法访问 / 非装修跳过 / 需人工 / 重新排程）
# --------------------------------------------------------------------------
def mark_status(ledger, workdir, video_id, status, reason, now=None):
    now = now or now_iso()
    entry = next((e for e in ledger.get("videos", {}).values() if e.get("video_id") == video_id), None)
    if entry is None:
        return False, f"视频不在台账中：{video_id}", None
    if status not in STATUSES or status == "analyzed":
        return False, f"mark 不支持状态 {status!r}", None
    reason = (reason or "").strip()
    if status in ("unavailable", "needs_manual", "skip_non_renovation") and not reason:
        return False, f"mark {status} 必须提供原因（不可仅凭标题跳过）", None
    previous = entry.get("status")
    entry["status"] = status
    entry["attempts"] = entry.get("attempts", 0) + 1
    if status == "skip_non_renovation":
        entry["classification"] = {"status": "non_renovation", "value": "non_renovation",
                                   "basis": reason, "reviewed_on": now}
        note = f"mark 跳过（已核实非装修）：{reason}"
    elif status == "pending":
        note = f"mark 重新排程（原 {previous}）：{reason or '无说明'}"
    else:
        entry["last_error"] = reason or None
        note = f"mark {status}：{reason}"
    entry["history"].append({"on": now, "from": previous, "to": status, "note": note})

    if entry.get("record_path"):
        path = records_dir(workdir) / f"{video_id}.json"
        if path.exists():
            record = load_json(path)
            record["status"] = status
            record["updated_on"] = now
            if status == "skip_non_renovation":
                record["classification"] = entry["classification"]
            if reason and not record.get("notes"):
                record["notes"] = reason
            save_json(path, record)
    return True, f"已标记 {video_id} -> {status}", None


# --------------------------------------------------------------------------
# 报告
# --------------------------------------------------------------------------
def report(ledger, standards, workdir):
    entries = sorted_entries(ledger)
    status_counts = {s: 0 for s in STATUSES}
    classification_counts = {"unverified": 0, "renovation": 0, "non_renovation": 0}
    stage_counts = {}
    coverage = {"with_watch_range": 0, "with_timestamps": 0}
    for entry in entries:
        status_counts[entry.get("status", "pending")] += 1
        classification_counts[entry.get("classification", {}).get("status", "unverified")] += 1
        if entry.get("record_path"):
            path = records_dir(workdir) / f"{entry['video_id']}.json"
            if path.exists():
                rec = load_json(path)
                obtained = rec.get("obtained") or {}
                if obtained.get("watched_range") is not None:
                    coverage["with_watch_range"] += 1
                if obtained.get("key_timestamps"):
                    coverage["with_timestamps"] += 1
                for stage in rec.get("stages", []):
                    stage_counts[stage] = stage_counts.get(stage, 0) + 1
    pending_standards = [k for k, c in standards.get("standards", {}).items()
                         if c.get("verification", {}).get("status") == "pending"]
    verified_standards = [k for k, c in standards.get("standards", {}).items()
                          if c.get("verification", {}).get("status") not in ("pending",)]
    return {
        "total": len(entries),
        "by_status": status_counts,
        "by_classification": classification_counts,
        "by_stage": stage_counts,
        "coverage": coverage,
        "standards": {"total": len(standards.get("standards", {})),
                      "pending": len(pending_standards),
                      "verified": len(verified_standards),
                      "pending_keys": pending_standards},
        "authors_seed": {"total": len(ledger.get("authors", [])), "phase": 2,
                         "note": "第二阶段种子，暂未处理"},
        "ingest_notes": ledger.get("ingest_notes", []),
        "inputs": ledger.get("inputs", {}),
    }
