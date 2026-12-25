# 抖音装修视频处理工具

状态：已实现最小可运行闭环（候选清单读取、去重、批次、断点续跑、状态记录、记录骨架、导入校验、国标卡去重、报告），**视频观看、转写、内容判断与国标官方核验未实现**，需要人工或（多模态）模型，结果作为输入回填。尚未用真实视频批量执行。

## 范围与顺序

第一阶段只处理已收藏的装修视频。输入候选清单为 `Hestia_Renovation_Videos.xlsx`（“装修作品”，含作品名称与 URL），作者表 `Hestia_Renovation_Authors.xlsx` 是第二阶段种子，本阶段只读取暂存、不做任何处理。非装修内容不处理；分类、链接与内容逐项核实，不凭标题判断。

两个输入文件是已整理的候选清单，工具**只读**：不覆盖、不改写，摄入时记录 SHA-256，重跑时若文件变化只提示、不覆盖已登记条目。

## 已实现 / 需人工

| 能力 | 状态 | 说明 |
| --- | --- | --- |
| 读取候选清单（单表、常量 XLSX） | 已实现 | 拒绝公式/合并单元格，避免静默漏读 |
| URL 规范化与去重 | 已实现 | 视频按 `/video/<id>` 规范化去重；作者 sec_uid 支持 `= . - _ +` 等字符 |
| 台账与状态记录 | 已实现 | 标题、作者、来源链接、来源行、批次、尝试次数、历史 |
| 小批次选择 | 已实现 | `plan` / `skeleton --limit N`，默认 5 |
| 断点续跑 | 已实现 | 状态持久化在 `ledger.json`，重跑只选 `pending`（或指定状态） |
| 记录骨架 | 已实现 | 所有内容字段默认 null/空，不编造；写入前不覆盖已存在记录 |
| 记录导入与校验 | 已实现 | `apply` 校验分类、观看范围、至少一条原话/画面/做法后才落 `analyzed` |
| 国标卡去重登记 | 已实现 | 按“标准号|名称|版本”去重，跨视频复用；官方核验状态独立维护 |
| 进度报告 | 已实现 | 按状态/分类/阶段统计、观看范围覆盖、待核验国标 |
| 观看/抓取视频 | **未实现，需人工/模型** | 不绕过登录、不改收藏/关注、不安装依赖 |
| 提取原话/画面/做法/条件/注意事项 | **需人工/模型** | 字段在记录骨架中预留，由模型回填后 `apply` 导入 |
| 判断是否装修/分类 | **需人工/模型** | 分类默认为 `unverified`，只有实际观看并填写依据后才改变 |
| 国标官方来源核验 | **需人工/模型** | 工具只登记与去重，现行状态、条文、适用范围需联网核验后回填 |

## 数据模型

全部写入被 `.gitignore` 忽略的 `local/video_work/`：

- `ledger.json`：按规范化视频 URL 去重的候选台账；`status` 状态机见下。
- `records/<video_id>.json`：单条视频分析记录。承载 `obtained`（实际观看范围 `watched_range` 与 `key_timestamps`）、`quotes`（原话）、`frames`（画面）、`practices`（做法/适用条件/注意事项）、`pending_verifications`（待核验问题）、`standards_mentioned`（视频提到的国标及其原话与时间点）、`gaps`（缺失）。
- `standards.json`：国标卡注册表，字段含名称、编号、版本、`mentioned_by`（引用它的视频）、`verification`（官方来源、现行状态、条文、适用范围、冲突、核验日期）。

`practices` 中每条“要点”单独记录 `method`（做法）、`conditions`（适用条件）、`cautions`（注意事项）并关联 `quotes`/`frames`；`stages` 用 `A1—F3` 阶段编码（见 `docs/13-stage-modules.md`）。

## 状态机

```
pending ──skeleton──▶ in_progress ──apply──▶ analyzed / needs_manual / unavailable / skip_non_renovation
   │                                                                           ▲
   └──────────────────────── mark（需理由）────────────────────────────────────┘
   in_progress ──mark --status pending──▶ 重新排程
```

- `unavailable`、`needs_manual`、`skip_non_renovation` 都必须填写原因；`skip_non_renovation` 要求分类为 `non_renovation`，防止“仅凭标题跳过”。
- `analyzed` 要求：分类已核实（`renovation`/`non_renovation` 且有依据）、填写 `watched_range`、至少有一条原话/画面/做法。

## 用法

在仓库根目录运行（仅 Python 3 标准库，无第三方依赖）：

```bash
python3 scripts/renovation_video_pipeline.py \
  --workdir local/video_work \
  ingest --videos ~/Documents/kimi/Workspaces/Hestia/output/Hestia_Renovation_Videos.xlsx \
         --authors ~/Documents/kimi/Workspaces/Hestia/output/Hestia_Renovation_Authors.xlsx

python3 scripts/renovation_video_pipeline.py plan --limit 5            # 预览下一批
python3 scripts/renovation_video_pipeline.py skeleton --limit 5        # 生成记录骨架
# —— 人工/模型回填 records/<video_id>.json ——
python3 scripts/renovation_video_pipeline.py apply --record local/video_work/records/<id>.json
python3 scripts/renovation_video_pipeline.py mark --id <id> --status unavailable --reason "…"
python3 scripts/renovation_video_pipeline.py report                   # 进度摘要
python3 scripts/renovation_video_pipeline.py standard --list-pending  # 待核验国标
python3 scripts/renovation_video_pipeline.py standard --verify <卡片.json>  # 回填官方核验
```

测试：

```bash
python3 -m unittest discover -s tests -v
```

## 测试结果（合成数据，全部虚构）

`tests/test_renovation_video_pipeline.py` 新增 10 项，连同既有 `test_douyin_favorites.py` 共 20 项通过。覆盖：视频/作者 URL 规范化、摄入去重与无效链接告警、重跑幂等且保留状态、公式拒读、批次续跑、骨架不覆盖已填记录、`apply` 校验（未知视频/缺观看范围/未核验分类/骨架未完成均拒绝）、国标卡跨视频去重、`mark` 需理由、报告计数与待核验国标。

端到端合成闭环已验证：摄入（5 行→3 唯一）→ 批次 2 → 骨架 2 → 回填 1 条 `apply` 为 `analyzed` → 另 1 条 `mark` 为 `unavailable` → `plan` 续跑只剩 `in_progress` → 报告正确统计国标待核验 1 条。

真实输入只读验证：`Hestia_Renovation_Videos.xlsx` 394 行（有效 URL 394、规范化后重复 0、无效作者 URL 0），`Hestia_Renovation_Authors.xlsx` 256 行（无效主页 URL 0），sec_uid 规范化正常。未对真实视频做任何分析或批量处理。

## 边界与限制

- 工具不观看、不抓取、不转写视频，不联网判断或核验任何内容；所有需要“实际看”的字段由人工/模型回填，未填保持空，绝不据标题补造。
- 个人收藏、账号明细与提取出的第三方原话只落在 `local/video_work/`，不进入 Git；工具不修改收藏/关注，不创建凭据，不安装依赖，不绕过登录或访问限制。
- 候选清单的“作品归类”仅作为待核实线索（`category_hint`）保留，不当作已验证分类。
- 第二阶段（关注作者全部作品）仅在收藏阶段完成后启动：作者表已作为种子暂存于台账 `authors` 字段，`report` 只显示数量，不提前运行。
