#!/usr/bin/env python3
"""阶段二：从 authors_works.jsonl 汇总已采集装修作者作品，生成 Markdown 经验索引。

只做「标题/描述/标签」层面的真实统计与聚类，不声称逐条音画转写分析。
隐私策略：原始台账（URL/抖音号/点赞）留在 local/，本脚本只输出可公开的汇总（作者名、主题、阶段、国标引用）。
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKS = ROOT / "local" / "video_work" / "authors_works.jsonl"
PROGRESS = ROOT / "local" / "video_work" / "authors_progress.json"
OUT = ROOT / "docs" / "22-author-works-summary.md"

# 装修阶段/主题分类关键词（按优先级匹配，一条作品只归入第一个命中主题）
STAGES = [
    ("水电与暖通", ["水电", "水管", "水路", "电路", "布线", "开关插座", "插座", "配电箱", "弱电", "地暖", "燃热", "燃气", "热水器", "净水", "防水", "漏水", "渗水", "打压", "分水器", "熔接", "二次排水"]),
    ("瓦工与瓷砖", ["瓷砖", "贴砖", "铺砖", "美缝", "瓦工", "空鼓", "砖"]),
    ("木工与吊顶", ["吊顶", "龙骨", "石膏板", "木工", "弧形", "封板"]),
    ("墙面与油工", ["刷墙", "腻子", "乳胶漆", "油工", "墙面", "刮腻子", "油漆", "壁布", "墙布"]),
    ("全屋定制与柜体", ["全屋定制", "橱柜", "衣柜", "餐边柜", "柜子", "板材", "收纳柜", "浴室柜", "定制"]),
    ("门窗与隔断", ["门窗", "封窗", "断桥铝", "系统窗", "入户门", "房门", "隔断", "窗"]),
    ("灯光照明", ["灯光", "无主灯", "射灯", "筒灯", "灯带", "光束角", "色温", "磁吸轨道", "灯具", "吸顶灯"]),
    ("软装陈设", ["软装", "窗帘", "装饰画", "挂画", "地毯", "绿植", "沙发", "床品", "茶几", "落地灯", "抱枕", "摆件", "配色", "风格", "原木风", "极简", "奶油风", "法式", "中古"]),
    ("家用电器", ["冰箱", "洗衣机", "洗碗机", "油烟机", "净烟机", "扫地机", "洗地机", "空气净化器", "净化器", "电视", "烘干机", "干衣机", "蒸烤", "微蒸烤", "茶吧机", "管线机", "垃圾处理器"]),
    ("设计与布局", ["设计", "布局", "动线", "户型", "格局", "空间利用", "收纳"]),
    ("避坑与验收", ["避坑", "踩坑", "智商税", "雷", "翻车", "验收", "误区", "坑"]),
    ("材料与工艺", ["板材", "胶", "漆", "水泥", "沙", "石材", "岩板", "不锈钢", "五金", "铰链", "拉手"]),
]

GB_RE = re.compile(r"GB/?T?\s?\d{4,5}(?:[.\-—]\d{4})?(?:[-—]\d{4})?")


def load_works():
    works = []
    with open(WORKS, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                works.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return works


def load_progress():
    try:
        return json.load(open(PROGRESS, encoding="utf-8"))
    except Exception:
        return {"done": [], "authors_detail": {}}


def classify(title, desc, tags):
    text = " ".join([title, desc, " ".join(tags)])
    for stage, kws in STAGES:
        for kw in kws:
            if kw in text:
                return stage
    return "其他/未归类"


def main():
    works = load_works()
    prog = load_progress()
    detail = prog.get("authors_detail", {})

    by_author = defaultdict(list)
    for w in works:
        by_author[w["author"]].append(w)

    stage_counter = Counter()
    gb_counter = Counter()
    tag_counter = Counter()
    author_info = {}

    for author, items in sorted(by_author.items()):
        st = detail.get(author, {})
        author_info[author] = {
            "count": len(items),
            "status": st.get("status", "?"),
            "note": st.get("note", ""),
            "stages": Counter(),
        }
        for it in items:
            title = it.get("title") or ""
            desc = it.get("desc") or ""
            tags = it.get("tags") or []
            stage = classify(title, desc, tags)
            author_info[author]["stages"][stage] += 1
            stage_counter[stage] += 1
            for t in tags:
                tag_counter[t] += 1
            # 提取国标号
            for m in GB_RE.finditer(title + " " + desc):
                gb = re.sub(r"\s+", " ", m.group(0)).strip()
                gb_counter[gb] += 1

    # 生成 Markdown
    lines = []
    lines.append("# 阶段二 · 已关注装修作者作品汇总（标题/描述/标签层）\n")
    lines.append("> 生成时间：由 `scripts/summarize_author_works.py` 自动生成。\n")
    lines.append("> 数据来源：`local/video_work/authors_works.jsonl`（抖音客户端作者主页作品列表 AX 抓取）。\n")
    lines.append("> 范围说明：本汇总基于**作品标题、描述、标签**的统计与聚类，**不代表逐条视频的音画转写分析**；采集范围、作者状态见各自标注。\n")

    lines.append(f"\n## 概览\n")
    lines.append(f"- 已采集作者数：{len(by_author)}")
    lines.append(f"- 作品条目总数：{len(works)}")
    lines.append(f"- 视频：{sum(1 for w in works if w.get('kind')=='video')}，图文笔记：{sum(1 for w in works if w.get('kind')=='note')}，未识别：{sum(1 for w in works if w.get('kind') not in ('video','note'))}\n")

    # 主题分布
    lines.append("\n## 按装修阶段/主题分布\n")
    lines.append("| 主题 | 作品数 |")
    lines.append("|---|---|")
    for stage, cnt in stage_counter.most_common():
        lines.append(f"| {stage} | {cnt} |")

    # 作者索引（只保留可公开的领域信息，不含抖音号/粉丝/IP/联系方式等账号细节）
    lines.append("\n## 作者索引（按采集状态）\n")
    lines.append("| 作者 | 作品数 | 状态 | 主题侧重 |")
    lines.append("|---|---|---|---|")
    for author, info in sorted(author_info.items(), key=lambda x: -x[1]["count"]):
        top_stages = ", ".join(f"{s}({c})" for s, c in info["stages"].most_common(2))
        lines.append(f"| {author} | {info['count']} | {info['status']} | {top_stages} |")

    # 国标引用
    lines.append("\n## 作品中出现的国标/规范号（待官方核验）\n")
    lines.append("> 以下为作品标题/描述中出现的标准号，**现行状态与条文需用官方来源核验**，勿直接采信。\n")
    lines.append("| 标准号 | 出现次数 |")
    lines.append("|---|---|")
    if gb_counter:
        for gb, cnt in gb_counter.most_common():
            lines.append(f"| {gb} | {cnt} |")
    else:
        lines.append("| （暂未在标题/描述中识别到 GB 标准号） | 0 |")

    # 高频标签
    lines.append("\n## 高频标签 Top 60\n")
    lines.append("| 标签 | 次数 |")
    lines.append("|---|---|")
    for tag, cnt in tag_counter.most_common(60):
        lines.append(f"| {tag} | {cnt} |")

    # 代表作品抽样（每作者最多 5 条，抽取标题较具体的）
    lines.append("\n## 各作者代表作品抽样（标题层）\n")
    for author, items in sorted(by_author.items(), key=lambda x: -len(x[1])):
        lines.append(f"\n### {author}（{len(items)} 条）")
        # 选标题长度适中、含关键词的做代表
        picked = sorted(items, key=lambda w: len(w.get("title", "")))[:5]
        for it in picked:
            t = (it.get("title") or "").strip()[:60]
            if t:
                lines.append(f"- {t}")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"written: {OUT}")
    print(f"authors={len(by_author)} works={len(works)} stages={len(stage_counter)} gb={len(gb_counter)} tags={len(tag_counter)}")


if __name__ == "__main__":
    main()
