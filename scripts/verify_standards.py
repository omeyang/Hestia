#!/usr/bin/env python3
"""
把已核验的国标结论写入 local/video_work/standards.json 的 verification 字段。

核验来源以 openstd.samr.gov.cn / std.samr.gov.cn / mohurd.gov.cn 等官方渠道为准。
结论分三类：现行 / 已废止(被新版代替) / 视频说法待修正。
"""
import json
import os
import sys

WORKDIR = "local/video_work"
STANDARDS = os.path.join(WORKDIR, "standards.json")
TODAY = "2026-12-25"

# 每条：match 列表（命中 number 或 name 的子串）；correct_number/name 用于纠正误记编号
VERIFICATIONS = [
    {
        "match": ["55030", "27710", "防水通用规范"],
        "correct_number": "GB 55030-2022",
        "correct_name": "建筑与市政工程防水通用规范",
        "current_status": "现行（2023-04-01 实施，强制性工程建设规范全文强条）",
        "clauses": [
            "5.6.1 管根、地漏与基层交接部位应进行防水密封处理（视频主张正确）",
            "4.6.5 淋浴区墙面防水层翻起高度不应小于2000mm；盥洗池盆等用水处不应小于1200mm；墙面其他部位泛水不应小于250mm",
        ],
        "scope": "建筑与市政工程防水（含室内建筑）",
        "conflicts": ["台账原记录编号 GB 27710-2020 有误，正确为 GB 55030-2022"],
        "notes": "视频口述‘淋浴2米/洗手盆1.2米/其他25厘米’与该强条一致；旧 JGJ/T 308 为花洒墙面1.8m，新强条提高至2m。",
        "official_sources": [
            "https://www.cnwb.net/list/newscontent/38571.html",
            "https://www.fwxgx.com/articles/233118",
        ],
    },
    {
        "match": ["23440", "无机防水堵漏材料"],
        "correct_number": "GB/T 23440-2025",
        "correct_name": "无机防水堵漏材料",
        "current_status": "已废止 GB 23440-2009，被 GB/T 23440-2025 代替（2025-08-01 发布，2026-02-01 实施）",
        "clauses": [],
        "scope": "建设工程堵漏、防水、抗渗用无机防水堵漏材料",
        "conflicts": ["视频称‘堵漏王执行标准GB23440-2009’已过时"],
        "notes": "",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=926990E53D527577436784551077664F",
        ],
    },
    {
        "match": ["23445", "聚合物水泥防水涂料"],
        "correct_number": "GB/T 23445-2025",
        "correct_name": "聚合物水泥防水涂料",
        "current_status": "已废止 GB 23445-2009，被 GB/T 23445-2025 代替（2025-12-02 发布，2026-07-01 实施）",
        "clauses": [],
        "scope": "聚合物水泥防水涂料（JS 防水涂料）",
        "conflicts": ["视频称‘JS水泥防水涂料执行标准GB23445-2009’已过时"],
        "notes": "",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=35E679B0AF20DFB7AB97993ED4F0E989",
        ],
    },
    {
        "match": ["984", "聚合物水泥防水砂浆"],
        "correct_number": "JC/T 984-2011",
        "correct_name": "聚合物水泥防水砂浆",
        "current_status": "现行（2012-07-01 实施，代替 JC/T 984-2005，行业标准）",
        "clauses": [],
        "scope": "建筑工程用聚合物水泥防水砂浆（刚性防水）",
        "conflicts": ["视频名称写作‘聚合物水泥砂浆’/编号写‘JC 984’，规范全称‘聚合物水泥防水砂浆’JC/T 984-2011"],
        "notes": "",
        "official_sources": [
            "https://std.samr.gov.cn/hb/search/stdHBDetailed?id=8B1827F1D81EBB19E05397BE0A0AB44A",
        ],
    },
    {
        "match": ["2090", "聚合物水泥防水浆料"],
        "correct_number": "JC/T 2090-2011",
        "correct_name": "聚合物水泥防水浆料",
        "current_status": "现行（行业标准，2011 年发布，2012 年实施）",
        "clauses": [],
        "scope": "聚合物水泥防水浆料（刚性防水）",
        "conflicts": [],
        "notes": "",
        "official_sources": [],
    },
    {
        "match": ["丙纶", "丙纶布禁令"],
        "correct_number": None,
        "correct_name": "聚乙烯丙纶复合防水卷材",
        "current_status": "未被全国明令禁止；属合规材料，有 JGJ/T 308《住宅室内防水工程技术规程》、T/CECS 199-2020 技术规程支撑",
        "clauses": [],
        "scope": "聚乙烯丙纶卷材复合防水工程",
        "conflicts": ["视频主张‘丙纶布已经是国家明令禁止使用的防水材料’不准确：住建部禁止/限制目录主要针对施工工艺，丙纶卷材仍属可用材料（各地/高端项目另有从严要求）"],
        "notes": "",
        "official_sources": [
            "https://www.mohurd.gov.cn/file/old/2013/20130514/JGJ%20298-2013%20%E4%BD%8F%E5%AE%85%E5%AE%A4%E5%86%85%E9%98%B2%E6%B0%B4%E5%B7%A5%E7%A8%8B%E6%8A%80%E6%9C%AF%E8%A7%84%E8%8C%83.pdf",
        ],
    },
    {
        "match": ["39600", "人造板及其制品甲醛释放量分级"],
        "correct_number": "GB/T 39600-2021",
        "correct_name": "人造板及其制品甲醛释放量分级",
        "current_status": "现行（2021-10-01 实施，推荐性）",
        "clauses": ["ENF级≤0.025 mg/m³；E0级≤0.050 mg/m³；E1级≤0.124 mg/m³（视频主张正确）"],
        "scope": "室内用各类人造板及其制品甲醛释放量分级",
        "conflicts": [],
        "notes": "",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/std_list?p.p2=GB%2FT%2039600",
        ],
    },
    {
        "match": ["18580", "人造板", "甲醛释放限量"],
        "correct_number": "GB 18580-2025",
        "correct_name": "室内装饰装修材料 人造板及其制品中甲醛释放限量",
        "current_status": "已废止 GB 18580-2017，被 GB 18580-2025 代替（2025-05-30 发布，2026-06-01 实施，强制性）",
        "clauses": ["人造板制品甲醛释放限量须达 E0（≤0.050 mg/m³，首次升为强制性）；人造板（板材）须达 E1（≤0.124 mg/m³）"],
        "scope": "室内装饰装修用人造板及其制品",
        "conflicts": ["视频称‘ENF依据GB18580’指向 2017 版已废止；ENF 分级在 GB/T 39600-2021，强制底限在 GB 18580-2025"],
        "notes": "这是 2025 年重大修订：E0 级成为人造板制品出厂/销售的强制性要求。",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=BB55AC7172734FF926715718629F77A0",
        ],
    },
    {
        "match": ["18582", "建筑用墙面涂料中有害物质限量"],
        "correct_number": "GB 18582-2020",
        "correct_name": "建筑用墙面涂料中有害物质限量",
        "current_status": "现行（2020-12-01 实施，强制性）",
        "clauses": ["VOC 含量 ≤80 g/L（水性内墙）、甲醛含量 ≤50 mg/kg 等"],
        "scope": "建筑用墙面涂料（内/外墙，木质除外）",
        "conflicts": [],
        "notes": "注意另有 GB 30981.1-2025《涂料中有害物质限量 第1部分：建筑涂料》2026-06-01 实施，后续需跟踪是否整合替代。",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/gb/newGbInfo?hcno=5B1B0772FFEDFF08DD2B525F95B99528",
        ],
    },
    {
        "match": ["18583", "胶粘剂中有害物质限量"],
        "correct_number": "GB 18583-2008",
        "correct_name": "室内装饰装修材料 胶粘剂中有害物质限量",
        "current_status": "现行（2009-09-01 实施，强制性）；复审结论‘修订’，正整合为《胶粘剂中有害物质限量》",
        "clauses": [],
        "scope": "室内装饰装修用胶粘剂",
        "conflicts": ["视频称‘墙固执行标准GB18583-2008’存疑：墙固（界面剂）应执行 JG/T 907-2018《混凝土界面处理剂》，GB 18583 针对胶粘剂"],
        "notes": "",
        "official_sources": [
            "https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D760AFD3A7E05397BE0A0AB82A",
        ],
    },
    {
        "match": ["8478", "铝合金门窗"],
        "correct_number": "GB/T 8478-2020",
        "correct_name": "铝合金门窗",
        "current_status": "现行（2021-02-01 实施，代替 GB/T 8478-2008）",
        "clauses": ["外窗主要受力杆件主型材基材壁厚公称尺寸不应小于 1.8mm；内窗不应小于 1.4mm；外门≥2.2mm、内门≥2.0mm（视频主张正确）"],
        "scope": "铝合金门窗（不适用于防爆门窗）",
        "conflicts": [],
        "notes": "",
        "official_sources": [
            "https://gf.cabr-fire.com/m/article-33568.htm",
        ],
    },
    {
        "match": ["50242", "建筑给水排水及采暖工程施工质量验收规范"],
        "correct_number": "GB 50242-2002",
        "correct_name": "建筑给水排水及采暖工程施工质量验收规范",
        "current_status": "现行（2002-04-01 实施）",
        "clauses": ["4.2.1 室内给水管道水压试验：试验压力为工作压力 1.5 倍，且不得小于 0.6MPa；塑料管稳压 1h 压降≤0.05MPa，再 1.15 倍稳压 2h 压降≤0.03MPa（视频主张基本正确）"],
        "scope": "建筑给水排水及采暖工程",
        "conflicts": ["视频‘0.6-0.8MPa’中 0.8MPa 非规范下限，规范下限为 0.6MPa"],
        "notes": "",
        "official_sources": [
            "http://m.jianbiaoku.com/webarbs/book/106/1676740.shtml",
        ],
    },
    {
        "match": ["50015", "建筑给水排水设计标准"],
        "correct_number": "GB 50015-2019",
        "correct_name": "建筑给水排水设计标准",
        "current_status": "现行（2020-03-01 实施）",
        "clauses": ["4.3.11 水封装置的水封深度不得小于 50mm（强条）；严禁采用活动机械活瓣替代水封，严禁采用钟式结构地漏（视频主张正确）"],
        "scope": "建筑给水排水设计",
        "conflicts": [],
        "notes": "",
        "official_sources": [
            "https://gf.cabr-fire.com/m/article-31366.htm",
        ],
    },
    {
        "match": ["50118", "民用建筑隔声设计"],
        "correct_number": "GB 50118-2010",
        "correct_name": "民用建筑隔声设计规范",
        "current_status": "现行（2011-06-01 实施）",
        "clauses": ["分户墙、分户楼板空气声隔声 Rw+C >45dB；高要求住宅 >50dB（视频主张正确）"],
        "scope": "民用建筑隔声设计",
        "conflicts": ["规范名称是‘民用建筑隔声设计规范’，视频/台账写作‘…标准’不严谨"],
        "notes": "",
        "official_sources": [
            "https://gf.cabr-fire.com/m/article-49235.htm",
        ],
    },
    {
        "match": ["547", "陶瓷砖胶粘剂"],
        "correct_number": "JC/T 547-2026",
        "correct_name": "陶瓷砖胶粘剂",
        "current_status": "已废止 JC/T 547-2017，被 JC/T 547-2026 代替（2026-06-01 发布，2026-12-01 实施）",
        "clauses": [],
        "scope": "建筑内外墙面和地面粘贴陶瓷砖用胶粘剂",
        "conflicts": ["视频称‘瓷砖胶执行标准JC/T547-2017’已过时，现行 JC/T 547-2026"],
        "notes": "",
        "official_sources": [
            "https://www.cbma.com.cn/cn/report/2611/0005-1.html",
        ],
    },
    {
        "match": ["25181", "预拌砂浆"],
        "correct_number": "GB/T 25181-2019",
        "correct_name": "预拌砂浆",
        "current_status": "现行（2020-07-01 实施）",
        "clauses": [],
        "scope": "预拌砂浆（砌筑/抹灰/地面/防水等，非瓷砖胶专用）",
        "conflicts": ["视频称‘瓷砖胶执行标准GB/T25181(更细腻水泥)’有误：预拌砂浆是抹灰/砌筑砂浆标准，瓷砖胶粘剂应执行 JC/T 547"],
        "notes": "",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=EA6E9AE2EC1AA3BFE4E3616DFEDC1210",
        ],
    },
    {
        "match": ["4100", "陶瓷砖"],
        "correct_number": "GB/T 4100-2015",
        "correct_name": "陶瓷砖",
        "current_status": "现行（2015-12-01 实施，代替 GB/T 4100-2006）",
        "clauses": ["瓷质砖吸水率 E≤0.5%（附录G 干压陶瓷砖 BⅠa 类）；GB/T 4100 中无‘柔光’定义（视频主张正确）"],
        "scope": "干压或挤压成型的陶瓷砖（不含配件砖）",
        "conflicts": [],
        "notes": "",
        "official_sources": [
            "http://file.zhuyew.cn/FileUpload/pdf/2021/7/d1fc6274-78d7-473a-8134-85e328f0ac75.pdf",
        ],
    },
    {
        "match": ["6566", "建筑材料放射性核素限量"],
        "correct_number": "GB 6566-2010",
        "correct_name": "建筑材料放射性核素限量",
        "current_status": "现行（2011-07-01 实施，强制性）",
        "clauses": ["A 类装饰装修材料产销与使用范围不受限制（视频主张正确）"],
        "scope": "无机非金属类建筑材料放射性核素限量",
        "conflicts": [],
        "notes": "2022 年复审结论‘修订’，后续需跟踪换版。",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=51615A2BD8C0045539EA3DAE71612339",
        ],
    },
    {
        "match": ["9756", "合成树脂乳液内墙涂料"],
        "correct_number": "GB/T 9756-2018",
        "correct_name": "合成树脂乳液内墙涂料",
        "current_status": "现行（2019-02-01 实施）",
        "clauses": ["优等品/一等品/合格品三档（视频提及‘优等品’）"],
        "scope": "合成树脂乳液内墙涂料",
        "conflicts": [],
        "notes": "",
        "official_sources": [],
    },
    {
        "match": ["34676", "儿童漆", "儿童房装饰用内墙涂料"],
        "correct_number": "GB/T 34676-2017",
        "correct_name": "儿童房装饰用内墙涂料",
        "current_status": "现行（推荐性）",
        "clauses": [],
        "scope": "儿童房内墙涂料",
        "conflicts": ["视频称‘儿童漆国标 GB/T 34676…比普通乳胶漆 GB 18582 更严格’：GB/T 34676 是推荐性产品质量标准，GB 18582 是强制性有害物质限量，二者性质不同，并非同一维度比较"],
        "notes": "",
        "official_sources": [],
    },
    {
        "match": ["907", "混凝土界面处理剂", "混凝土界面剂"],
        "correct_number": "JG/T 907-2018",
        "correct_name": "混凝土界面处理剂",
        "current_status": "现行（行业标准，代替 JG/T 907-2013）",
        "clauses": [],
        "scope": "混凝土界面处理剂（墙固/界面剂）",
        "conflicts": [],
        "notes": "",
        "official_sources": [],
    },
    {
        "match": ["298", "建筑室内用腻子"],
        "correct_number": "JG/T 298-2010",
        "correct_name": "建筑室内用腻子",
        "current_status": "现行（行业标准）",
        "clauses": ["N 型（耐水型）腻子"],
        "scope": "建筑室内用腻子",
        "conflicts": [],
        "notes": "",
        "official_sources": [],
    },
    {
        "match": ["50210", "建筑装饰装修工程质量验收"],
        "correct_number": "GB 50210-2018",
        "correct_name": "建筑装饰装修工程质量验收标准",
        "current_status": "现行（2018-09-01 实施）",
        "clauses": ["6.4.2 塑料门窗固定点应距窗角、中横框、中竖框 150mm～200mm，固定点间距不应大于 600mm（视频主张正确）"],
        "scope": "建筑装饰装修工程（门窗/抹灰/饰面/吊顶/涂饰等）",
        "conflicts": ["2018 版名称已由‘规范’改为‘标准’（GB 50210-2001 旧称‘规范’）"],
        "notes": "150-200mm 指塑料门窗固定片/膨胀螺栓距边角距离；≤600mm 指固定点间距。",
        "official_sources": [
            "https://gf.cabr-fire.com/article-45506.htm",
        ],
    },
    {
        "match": ["16776", "建筑用硅酮结构密封胶", "24266", "中空玻璃用硅酮结构密封胶"],
        "correct_number": "GB 16776-2025",
        "correct_name": "建筑用硅酮结构密封胶",
        "current_status": "现行（2026-02-01 实施），合并代替 GB 16776-2005 与 GB 24266-2009",
        "clauses": [],
        "scope": "建筑用硅酮结构密封胶（含中空玻璃用）",
        "conflicts": ["视频称‘结构胶执行 GB 16776、中空玻璃结构胶执行 GB 24266’：GB 24266-2009 已被 GB 16776-2025 合并替代，2026-02-01 起不再单独现行"],
        "notes": "",
        "official_sources": [
            "https://std.samr.gov.cn/gb/search/gbDetailed?id=3B49408EC37C0811E06397BE0A0A2D54",
        ],
    },
    {
        "match": ["14683", "硅酮和改性硅酮建筑密封胶"],
        "correct_number": "GB/T 14683-2017",
        "correct_name": "硅酮和改性硅酮建筑密封胶",
        "current_status": "现行（2018-05-01 实施，代替 GB/T 14683-2003）",
        "clauses": [],
        "scope": "建筑用硅酮/改性硅酮密封胶（耐候密封胶）",
        "conflicts": [],
        "notes": "",
        "official_sources": [],
    },
    {
        "match": ["23615", "隔热条", "PA66", "隔热材料"],
        "correct_number": "GB/T 23615.1-2017",
        "correct_name": "铝合金建筑型材用隔热材料 第1部分：聚酰胺型材",
        "current_status": "现行（2018-05-01 实施，复审结论‘继续有效’）",
        "clauses": ["聚酰胺隔热条（PA66GF25）最小局部壁厚 t1≥1.75mm、t2≥0.72mm"],
        "scope": "铝合金建筑型材用聚酰胺（PA66GF25）隔热材料",
        "conflicts": [],
        "notes": "",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/gb/newGbInfo?hcno=336DB806F7F851EE5C8D94B29AB1AC12",
        ],
    },
    {
        "match": ["19666", "阻燃和耐火电线"],
        "correct_number": "GB/T 19666-2019",
        "correct_name": "阻燃和耐火电线电缆或光缆通则",
        "current_status": "现行（2020-07-01 实施，代替 GB/T 19666-2005）",
        "clauses": [],
        "scope": "阻燃和耐火电线电缆/光缆",
        "conflicts": [],
        "notes": "家居装修常用 ZC/WDZ 等阻燃型号即依据此通则 + 具体产品标准。",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/gb/newGbInfo?hcno=94C99AEBBAA3DA1AC549915623DC3264",
        ],
    },
    {
        "match": ["55020", "建筑给水排水与节水通用规范"],
        "correct_number": "GB 55020-2021",
        "correct_name": "建筑给水排水与节水通用规范",
        "current_status": "现行（2022-04-01 实施，强制性工程建设规范全文强条）",
        "clauses": [],
        "scope": "建筑给水排水与节水工程",
        "conflicts": [],
        "notes": "",
        "official_sources": [
            "https://www.beijing.gov.cn/zhengce/zhengcefagui/qtwj/202204/t20220407_2668695.html",
        ],
    },
    {
        "match": ["60006", "瓷砖薄贴法"],
        "correct_number": "JC/T 60006-2020",
        "correct_name": "瓷砖薄贴法施工技术规程",
        "current_status": "现行（2021-01-01 实施，行业标准）",
        "clauses": ["薄贴法＝粘结层厚度不大于 8mm 的施工工法"],
        "scope": "瓷砖薄贴法施工",
        "conflicts": [],
        "notes": "",
        "official_sources": [
            "https://std.samr.gov.cn/hb/search/stdHBDetailed?id=BBF896329542C90EE05397BE0A0AE785",
        ],
    },
    {
        "match": ["11944", "中空玻璃"],
        "correct_number": "GB/T 11944-2025",
        "correct_name": "中空玻璃",
        "current_status": "已废止 GB/T 11944-2012，被 GB/T 11944-2025 代替（2025-12-02 发布，2026-07-01 实施）",
        "clauses": ["中空玻璃露点应 ≤-40℃；充气中空玻璃初始气体含量≥85%(V/V)"],
        "scope": "建筑及冷藏、装饰、交通用中空玻璃",
        "conflicts": ["视频称‘中空玻璃执行 GB/T 11944-2012’即将过时，2026-07-01 起现行 GB/T 11944-2025"],
        "notes": "",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/std_list?p.p1=0&p.p2=%E4%B8%AD%E7%A9%BA%E7%8E%BB%E7%92%83",
        ],
    },
    {
        "match": ["5023.3", "聚氯乙烯绝缘电缆", "地线截面积", "保护接地导体", "保护线"],
        "correct_number": "GB/T 5023.3-2008",
        "correct_name": "额定电压450/750V及以下聚氯乙烯绝缘电缆 第3部分：固定布线用无护套电缆",
        "current_status": "现行（2009-05-01 实施，复审结论‘修订’）",
        "clauses": ["BV 线（60227 IEC 01(BV)）执行本部分；地线(PE)截面积按 GB 51348-2019 表7.4.5 / GB 50054-2011 表3.2.15：相线 S≤16 → PE=S；16<S≤35 → PE=16；S>35 → PE=S/2"],
        "scope": "固定布线用无护套聚氯乙烯绝缘电缆（BV 线）",
        "conflicts": ["视频笼统说‘地线截面积国标’，实际地线(保护接地导体 PE)截面积由 GB 51348-2019 / GB 50054-2011 规定，非 GB/T 5023.3 本身"],
        "notes": "",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=F2AF755C9D7E952FD0F4FBFC67B5B7F6",
        ],
    },
    {
        "match": ["SUS304", "不锈钢材质"],
        "correct_number": "GB/T 20878-2024",
        "correct_name": "不锈钢和耐热钢 牌号及化学成分（S30408/06Cr19Ni10）",
        "current_status": "SUS304 为日本 JIS 牌号，对应国标 06Cr19Ni10（新牌号 S30408），成分要求见 GB/T 20878",
        "clauses": [],
        "scope": "不锈钢牌号与成分（地漏/水槽等 304 材质）",
        "conflicts": ["SUS304 不是国标编号而是日本 JIS 牌号；国标对应 06Cr19Ni10（GB/T 20878）"],
        "notes": "地漏/水槽用‘304 不锈钢’说法可接受，但严格说应标国标牌号 06Cr19Ni10。",
        "official_sources": [],
    },
    {
        "match": ["JIS A1460", "日本工业标准"],
        "correct_number": "JIS A1460（日本）/ 对应 GB 18580-2025",
        "correct_name": "日本 JIS A1460 建筑用板甲醛释放测定（干燥器法）",
        "current_status": "日本标准；国内对应 GB 18580-2025 强制性限量 + GB/T 17657 试验方法",
        "clauses": ["日本 F★★★★ 对应甲醛释放量 ≤0.3mg/L（干燥器法）"],
        "scope": "人造板甲醛释放（日本 JIS）",
        "conflicts": ["视频引用 JIS A1460 属日本标准，国内产品合规依据应是 GB 18580-2025（强制性限量）+ GB/T 39600-2021（分级）"],
        "notes": "",
        "official_sources": [],
    },
    {
        "match": ["半瓷执行标准", "21086", "吸水率国标", "瓷砖吸水率"],
        "correct_number": "GB/T 4100-2015",
        "correct_name": "陶瓷砖（半瓷砖/炻瓷砖吸水率见附录G）",
        "current_status": "半瓷砖（炻瓷质）执行 GB/T 4100-2015 附录G：炻瓷砖吸水率 0.5%<E≤3%，细炻砖 3%<E≤6%",
        "clauses": [],
        "scope": "陶瓷砖",
        "conflicts": ["视频/ASR 称‘半瓷执行标准 GB/T 21086-2007’有误：GB/T 21086 是《建筑幕墙》，半瓷砖应执行 GB/T 4100-2015"],
        "notes": "",
        "official_sources": [],
    },
    {
        "match": ["瓷砖执行标准/CCC", "瓷砖CCC", "瓷砖3C认证", "瓷砖执行标准"],
        "correct_number": "GB/T 4100-2015 + GB 6566-2010",
        "correct_name": "陶瓷砖执行标准与 3C(CCC)认证",
        "current_status": "瓷质砖（吸水率 E≤0.5%，附录G BⅠa 类）纳入 CCC 强制认证，放射性须达 GB 6566-2010 A 类",
        "clauses": [],
        "scope": "瓷质砖 CCC 认证与放射性 A 类",
        "conflicts": [],
        "notes": "内容已并入 GB/T 4100-2015（吸水率/附录G）与 GB 6566-2010（放射性 A 类）核验结论。",
        "official_sources": [],
    },
    {
        "match": ["8484", "门窗保温性能"],
        "correct_number": "GB/T 8484-2020",
        "correct_name": "建筑外门窗保温性能检测方法",
        "current_status": "现行 GB/T 8484-2020（2021-03-01 实施，代替 GB/T 8484-2008）",
        "clauses": ["保温型门窗：传热系数 K < 2.5 W/(m²·K)（GB/T 8478-2020 定义）"],
        "scope": "建筑外门窗保温性能检测",
        "conflicts": ["视频/台账仅写‘GB/T 8484’未标年份，现行应为 2020 版（2008 版已废止）"],
        "notes": "",
        "official_sources": [
            "https://js.zibo.gov.cn/art/2021/3/22/art_18264_2672867.html",
        ],
    },
    {
        "match": ["936", "聚氨酯泡沫填缝剂", "发泡胶"],
        "correct_number": "JC/T 936-2026",
        "correct_name": "单组分聚氨酯泡沫填缝剂",
        "current_status": "已废止 JC/T 936-2004，被 JC/T 936-2026 代替（2026-06-01 发布，2026-12-01 实施）",
        "clauses": [],
        "scope": "建筑填缝用气雾罐装单组分聚氨酯泡沫填缝剂",
        "conflicts": ["视频称‘发泡胶执行 JC/T 936-2004’已过时，2026-12-01 起现行 JC/T 936-2026"],
        "notes": "",
        "official_sources": [
            "https://std.samr.gov.cn/hb/search/stdHBDetailed?id=8B1827F18F17BB19E05397BE0A0AB44A",
        ],
    },
    {
        "match": ["木龙骨防火", "石膏板相关", "燃烧性能分级"],
        "correct_number": "GB 8624-2012（现行）/ GB 8624-2025（即将实施）",
        "correct_name": "建筑材料及制品燃烧性能分级 + 建筑内部装修设计防火规范 GB 50222-2017",
        "current_status": "现行 GB 8624-2012；新版 GB 8624-2025 已于 2025-12-31 发布、2027-01-01 实施",
        "clauses": ["燃烧性能等级：A 不燃 / B1 难燃 / B2 可燃 / B3 易燃；GB 50222-2017 3.0.4 安装在金属龙骨上达到 B1 级的纸面石膏板、矿棉吸声板可作为 A 级装修材料"],
        "scope": "建筑材料及制品燃烧性能分级与内部装修防火",
        "conflicts": [],
        "notes": "",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/std_list?p.p1=0&p.p2=GB8624",
        ],
    },
    {
        "match": ["住宅装饰装修工程施工规范", "施工规范/防水"],
        "correct_number": "GB 50327-2001",
        "correct_name": "住宅装饰装修工程施工规范",
        "current_status": "现行（2002-05-01 实施；新版 GB 50327 已列入修订计划）",
        "clauses": [],
        "scope": "住宅装饰装修工程施工（含防水/水电/吊顶等）",
        "conflicts": [],
        "notes": "",
        "official_sources": [],
    },
    {
        "match": ["门窗固定间距国标"],
        "correct_number": "GB 50210-2018",
        "correct_name": "建筑装饰装修工程质量验收标准（门窗固定间距）",
        "current_status": "见 GB 50210-2018 6.4.2：固定点距窗角/中横框/中竖框 150～200mm，间距≤600mm",
        "clauses": [],
        "scope": "门窗安装固定点间距",
        "conflicts": [],
        "notes": "内容已并入 GB 50210-2018 核验结论。",
        "official_sources": [
            "https://gf.cabr-fire.com/article-45506.htm",
        ],
    },
    {
        "match": ["聚合物水泥砂浆"],
        "correct_number": "JC/T 984-2011",
        "correct_name": "聚合物水泥防水砂浆",
        "current_status": "现行（2012-07-01 实施）",
        "clauses": [],
        "scope": "聚合物水泥防水砂浆（刚性防水）",
        "conflicts": [],
        "notes": "名称规范为‘聚合物水泥防水砂浆’，见 JC/T 984-2011。",
        "official_sources": [],
    },
    {
        "match": ["13891", "光泽度"],
        "correct_number": "GB/T 13891-2008",
        "correct_name": "建筑饰面材料镜向光泽度测定方法",
        "current_status": "现行（2009-04-01 实施，复审结论‘继续有效’）",
        "clauses": ["各种建筑饰面材料测镜向光泽度均采用 60° 几何条件；>70 光泽单位用 20°、<10 用 85°"],
        "scope": "瓷砖、大理石、花岗石、水磨石、塑料地板等饰面材料光泽度",
        "conflicts": [],
        "notes": "柔光砖/亮光砖的‘光泽度’数值即按此标准测定，常以 60° 光泽度单位(gu)表述。",
        "official_sources": [
            "https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=FCF56096CF7653C8AD82692B3DC2F57E",
        ],
    },
    {
        "match": ["22083", "22883", "建筑密封胶分级和要求"],
        "correct_number": "GB/T 22083-2008",
        "correct_name": "建筑密封胶分级和要求",
        "current_status": "现行（2009-04-01 实施，复审结论‘继续有效’）",
        "clauses": ["按位移能力分级：20 / 25 / 35 / 50 级；按拉伸模量分高模量(HM)/低模量(LM)"],
        "scope": "建筑用密封胶（非结构密封胶）分级与要求",
        "conflicts": ["台账原记录编号 GB/T 22883-2008 有误，正确为 GB/T 22083-2008"],
        "notes": "",
        "official_sources": [
            "https://std.samr.gov.cn/gb/search/gbDetailed?id=rlI1TGZyXVo%3D&mode=p",
        ],
    },
    {
        "match": ["水泥砂浆添加剂", "砂浆王", "砂浆宝", "砌筑砂浆增塑剂"],
        "correct_number": "JG/T 164-2004",
        "correct_name": "砌筑砂浆增塑剂",
        "current_status": "现行（行业标准，2004 年发布实施）；GB 50203-2011 4.0.7 要求增塑剂等外加剂须检验试配合格后方可使用",
        "clauses": [],
        "scope": "砌筑砂浆增塑剂（砂浆王/砂浆宝类引气塑化剂）",
        "conflicts": ["‘砂浆王/砂浆宝’（引气型增塑剂）过度引气会显著降低砂浆强度，多地工程限制/禁用，但无全国性禁止文件；视频说法需结合具体产品与地方规定核验"],
        "notes": "",
        "official_sources": [
            "http://m.jianbiaoku.com/webarbs/book/463/2055667.shtml",
        ],
    },
    {
        "match": ["41059", "陶瓷砖胶粘剂技术要求"],
        "correct_number": "GB/T 41059",
        "correct_name": "陶瓷砖胶粘剂技术要求",
        "current_status": "现行（与 JC/T 547 配套的国标）",
        "clauses": [],
        "scope": "陶瓷砖胶粘剂",
        "conflicts": [],
        "notes": "",
        "official_sources": [],
    },
]


def main():
    d = json.load(open(STANDARDS))
    cards = d.get("standards", {})
    hit = 0
    for key, card in cards.items():
        number = (card.get("number") or "") or ""
        name = (card.get("name") or "") or ""
        text = number + " " + name
        for v in VERIFICATIONS:
            if any(m in text for m in v["match"]):
                ver = card.setdefault("verification", {})
                ver["status"] = "verified"
                ver["current_status"] = v["current_status"]
                ver["clauses"] = v["clauses"]
                ver["scope"] = v["scope"]
                ver["conflicts"] = v["conflicts"]
                ver["notes"] = v["notes"]
                ver["official_sources"] = v["official_sources"]
                ver["verified_on"] = TODAY
                if v["correct_number"] and v["correct_number"] != number:
                    card["number"] = v["correct_number"]
                if v["correct_name"]:
                    card["name"] = v["correct_name"]
                hit += 1
                break
    json.dump(d, open(STANDARDS, "w"), ensure_ascii=False, indent=2)
    print(f"已核验/更新 {hit} 张标准卡（共 {len(cards)} 张）")


if __name__ == "__main__":
    main()
