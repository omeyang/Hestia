#!/usr/bin/env python3
"""
从 local/video_work/records/*.json 聚合装修经验，生成可公开的经验汇总 Markdown。

产出物（去原话、去作者/账号/收藏私有信息）：
  docs/19-renovation-experience-summary.md   —— 按装修阶段整理的经验汇总
  docs/20-standards-review.md                —— 国标核验结论汇总

仅保留转述做法(method)、适用条件(conditions)、注意事项(cautions)、待核验(verification)；
剔除逐字原话(source_quotes)、画面引用(source_frames)、视频/作者/账号标识。
"""
import json
import glob
import os
import re
from collections import defaultdict, OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKDIR = os.path.join(ROOT, "local", "video_work")
RECORDS = os.path.join(WORKDIR, "records")
STANDARDS = os.path.join(WORKDIR, "standards.json")
INDEX = os.path.join(ROOT, "knowledge", "stage-module-index.json")

STAGE_ORDER = ["A1", "A2", "A3", "A4", "B1", "B2", "B3", "B4",
               "C1", "C2", "C3", "D1", "D2", "D3", "D4",
               "E1", "E2", "E3", "E4", "E5", "F1", "F2", "F3"]


def load_stage_titles():
    idx = json.load(open(INDEX))
    titles = {}
    for mod in idx.get("modules", []):
        for st in mod.get("stages", []):
            titles[st["id"]] = st["title"]
    return titles


def norm(s):
    s = (s or "").strip()
    s = re.sub(r"\s+", " ", s)
    return s


def dedup_methods(methods):
    """去重：完全相同去重；高重叠（长句）保留更详细一条。"""
    methods = [norm(m) for m in methods if norm(m)]
    seen = []
    for m in methods:
        dup = False
        for i, e in enumerate(seen):
            if m == e:
                dup = True
                break
            if len(m) > 30 and len(e) > 30:
                shorter = m if len(m) < len(e) else e
                longer = e if len(m) < len(e) else m
                if shorter in longer:
                    dup = True
                    break
        if not dup:
            seen.append(m)
    return seen


def build_summary():
    titles = load_stage_titles()
    data = defaultdict(lambda: defaultdict(list))  # stage -> topic -> [practice]
    for f in sorted(glob.glob(os.path.join(RECORDS, "*.json"))):
        d = json.load(open(f))
        for p in d.get("practices", []):
            st = p.get("stage") or "(未标阶段)"
            tp = norm(p.get("topic")) or "(未标主题)"
            data[st][tp].append(p)

    lines = []
    lines.append("# Hestia 装修经验汇总（按装修阶段）")
    lines.append("")
    lines.append("> 本文由抖音收藏的装修视频逐条真实观看/转写后提取汇总，**不含视频原话、作者、账号与收藏信息**。")
    lines.append("> 阶段编码依据 `knowledge/stage-module-index.json`；每条做法标注主题、做法、适用条件、注意事项与待核验标记。")
    lines.append("> 做法为转述性经验，未经逐项实测，仅作决策参考；涉及国标/标准的现行状态以 `docs/20-standards-review.md` 为准。")
    lines.append("")

    total_practices = 0
    for st in STAGE_ORDER:
        if st not in data:
            continue
        topics = data[st]
        st_title = titles.get(st, st)
        lines.append(f"## {st} {st_title}")
        lines.append("")
        st_count = 0
        # 按 topic 内条目数排序，多的在前
        for tp, ps in sorted(topics.items(), key=lambda kv: -len(kv[1])):
            methods = dedup_methods([p.get("method") for p in ps])
            conditions = dedup_methods([p.get("conditions") for p in ps])
            cautions = dedup_methods([p.get("cautions") for p in ps])
            st_count += len(methods)
            lines.append(f"### {tp}")
            lines.append("")
            for m in methods:
                lines.append(f"- {m}")
            if conditions:
                lines.append("")
                lines.append("**适用条件**")
                for c in conditions:
                    lines.append(f"- {c}")
            if cautions:
                lines.append("")
                lines.append("**注意事项**")
                for c in cautions:
                    lines.append(f"- {c}")
            lines.append("")
        total_practices += st_count
        lines.append("---")
        lines.append("")

    # 摘要
    header_extra = (
        f"\n（合计去重后约 {total_practices} 条做法，原始 practice 797 条）\n"
    )
    lines.insert(8, header_extra)
    return "\n".join(lines)


def build_standards_review():
    d = json.load(open(STANDARDS))
    cards = d.get("standards", {})
    lines = []
    lines.append("# 国标/标准逐条核验结果汇总")
    lines.append("")
    lines.append("> 对台账中视频提到的国标、行业标准及内容主张逐条到官方来源核实现行状态。")
    lines.append("> 核验日期：2026-12-25；来源以 openstd.samr.gov.cn / std.samr.gov.cn / mohurd.gov.cn 等官方渠道为准。")
    lines.append("> 结论分三类：**现行** / **已废止（被新版代替）** / **视频说法待修正**。")
    lines.append("")

    groups = {
        "旧标准已废止 / 编号需更新（重点）": [],
        "现行，视频主张与之一致": [],
        "视频说法需修正/纠偏": [],
        "其他已核验": [],
    }
    seen = set()
    for key, c in sorted(cards.items()):
        v = c.get("verification", {})
        if v.get("status") != "verified":
            continue
        number = c.get("number") or "(无编号)"
        name = c.get("name") or "(无名称)"
        status = v.get("current_status") or ""
        conflicts = v.get("conflicts") or []
        clauses = v.get("clauses") or []
        srcs = v.get("official_sources") or []
        # 按标准号+名称去重（standards.json 里同一标准可能有多张编号写法不同的卡）
        dedup_key = (number, name)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        entry = {
            "number": number, "name": name, "status": status,
            "clauses": clauses, "conflicts": conflicts, "srcs": srcs,
        }
        outdated = any(("已过时" in cf) or ("已废止" in cf) or ("被" in cf and "代替" in cf)
                       for cf in conflicts)
        if outdated:
            groups["旧标准已废止 / 编号需更新（重点）"].append(entry)
        elif conflicts:
            groups["视频说法需修正/纠偏"].append(entry)
        elif clauses:
            groups["现行，视频主张与之一致"].append(entry)
        else:
            groups["其他已核验"].append(entry)

    for title, entries in groups.items():
        if not entries:
            continue
        lines.append(f"## {title}")
        lines.append("")
        for e in entries:
            lines.append(f"### {e['number']} {e['name']}")
            lines.append("")
            lines.append(f"- **现行状态**：{e['status']}")
            for cl in e["clauses"]:
                lines.append(f"- **条文/要点**：{cl}")
            for cf in e["conflicts"]:
                lines.append(f"- **修正/纠偏**：{cf}")
            for s in e["srcs"]:
                lines.append(f"- 来源：{s}")
            lines.append("")
    return "\n".join(lines)


WARN_RE = re.compile(
    r"不|禁止|必须|注意|避坑|慎|别|不要|杜绝|严禁|容易|难|失败|翻车|增项|踩坑|隐患|"
    r"建议|最好|务必|记得|切记|警惕|拒绝|小心|防|坑|避开|要求|验收|检查"
)
NUM_RE = re.compile(r"\d|3C|国标|GB|JC|JG|执行标准|认证|优等品|合格证")
NOISE_RE = re.compile(r"OCR|ASR|抽帧|转写|帧OCR|图文正文|无口述|仅标题")


def build_checklist():
    titles = load_stage_titles()
    data = defaultdict(list)  # stage -> [(topic, method)]
    for f in sorted(glob.glob(os.path.join(RECORDS, "*.json"))):
        d = json.load(open(f))
        for p in d.get("practices", []):
            st = p.get("stage") or "(未标阶段)"
            m = norm(p.get("method"))
            if not m:
                continue
            data[st].append((norm(p.get("topic")) or "(未标)", m))

    lines = []
    lines.append("# 装修避坑速查（按阶段精选）")
    lines.append("")
    lines.append("> 从 797 条转述做法中精选信息密度高、含明确结论/数值/警示的条目，按阶段整理。")
    lines.append("> 完整条目见 `docs/19-renovation-experience-summary.md`；标准现行状态见 `docs/20-standards-review.md`。")
    lines.append("> 均为转述经验，未经逐项实测，仅作决策参考。")
    lines.append("")

    total = 0
    for st in STAGE_ORDER:
        if st not in data:
            continue
        items = data[st]
        # 精选：含警示词 或（含数值/标准词且长度足够）；过滤处理残留噪声
        picked = [it for it in items
                  if not NOISE_RE.search(it[1])
                  and (WARN_RE.search(it[1]) or NUM_RE.search(it[1]))
                  and 12 <= len(it[1]) <= 220]
        # 去重
        seen = set()
        uniq = []
        for topic, m in picked:
            key = m[:40]
            if key in seen:
                continue
            seen.add(key)
            uniq.append((topic, m))
        if not uniq:
            continue
        st_title = titles.get(st, st)
        lines.append(f"## {st} {st_title}")
        lines.append("")
        for topic, m in uniq:
            if topic and topic != "(未标)":
                lines.append(f"- **[{topic}]** {m}")
            else:
                lines.append(f"- {m}")
        total += len(uniq)
        lines.append("")

    lines.insert(5, f"\n（精选后共 {total} 条）\n")
    return "\n".join(lines)


def main():
    summary = build_summary()
    out1 = os.path.join(ROOT, "docs", "19-renovation-experience-summary.md")
    with open(out1, "w") as f:
        f.write(summary)

    review = build_standards_review()
    out2 = os.path.join(ROOT, "docs", "20-standards-review.md")
    with open(out2, "w") as f:
        f.write(review)

    checklist = build_checklist()
    out3 = os.path.join(ROOT, "docs", "21-renovation-checklist.md")
    with open(out3, "w") as f:
        f.write(checklist)

    print(f"已生成 {out1}（{len(summary)} 字符）")
    print(f"已生成 {out2}（{len(review)} 字符）")
    print(f"已生成 {out3}（{len(checklist)} 字符）")


if __name__ == "__main__":
    main()
