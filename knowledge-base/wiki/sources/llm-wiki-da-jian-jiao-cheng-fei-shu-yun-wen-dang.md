---
type: source
title: LLM Wiki 搭建教程 - 飞书云文档
slug: llm-wiki-da-jian-jiao-cheng-fei-shu-yun-wen-dang
platform: pdf
source_url: file:///Users/yuxiang/Documents/wechat-LLM-wiki/knowledge-base/raw/pdf/20260701-063405-pdf-users-yuxiang-downloads-llm-wiki-da-99fadf4d/archive/LLM%20Wiki%20%E6%90%AD%E5%BB%BA%E6%95%99%E7%A8%8B%20-%20%E9%A3%9E%E4%B9%A6%E4%BA%91%E6%96%87%E6%A1%A3.pdf
canonical_source: file:///Users/yuxiang/Documents/wechat-LLM-wiki/knowledge-base/raw/pdf/20260701-063405-pdf-users-yuxiang-downloads-llm-wiki-da-99fadf4d/archive/LLM%20Wiki%20%E6%90%AD%E5%BB%BA%E6%95%99%E7%A8%8B%20-%20%E9%A3%9E%E4%B9%A6%E4%BA%91%E6%96%87%E6%A1%A3.pdf
author: null
publisher: null
published_at: null
collected_at: '2026-07-01T06:34:06.121784+00:00'
language: zh-CN
media_type: pdf
raw_path: /Users/yuxiang/Documents/wechat-LLM-wiki/knowledge-base/raw/pdf/20260701-063405-pdf-users-yuxiang-downloads-llm-wiki-da-99fadf4d
raw_package_path: /Users/yuxiang/Documents/wechat-LLM-wiki/knowledge-base/raw/pdf/20260701-063405-pdf-users-yuxiang-downloads-llm-wiki-da-99fadf4d
raw_sha256: 2b6c43f5e42ae5e9fc8d947aa562a0c92633dc85226226d530c7405dde85d395
content_sha256: 9763498d9bae6bc7d33ecb058a7c55e229e9f0dcee9ffab9a59d3d5856d13b87
processed: true
parsing_status: partial
weknora_sync_status: skipped
weknora_knowledge_id: null
confidence: low
tags:
- source
- platform/pdf
graph-excluded: false
generated_by: llm
digest_status: warning
digest_model: deepseek-v4-pro
digest_content_sha256: dbb15ad81e83efce622075b0593f27464c1a2ae6fd291a8b287885854d63b92a
digest_generated_at: '2026-07-06T03:29:17.066346+00:00'
digest_warnings:
- 'deepseek returned invalid JSON: Expecting '','' delimiter: line 94 column 102 (char
  4624)'
digest_candidates: []
---
# LLM Wiki 搭建教程 - 飞书云文档

## Summary

MVP 自动摄入来源。后续可由 LLM 生成更高质量摘要。

## Key Points

- 待 LLM 提取。

## Source Metadata

- Platform: `pdf`
- Source URL: file:///Users/yuxiang/Documents/wechat-LLM-wiki/knowledge-base/raw/pdf/20260701-063405-pdf-users-yuxiang-downloads-llm-wiki-da-99fadf4d/archive/LLM%20Wiki%20%E6%90%AD%E5%BB%BA%E6%95%99%E7%A8%8B%20-%20%E9%A3%9E%E4%B9%A6%E4%BA%91%E6%96%87%E6%A1%A3.pdf
- Author: Unknown
- Publisher: Unknown
- Published At: Unknown
- Collected At: 2026-07-01T06:34:06.121784+00:00
- Raw Path: `/Users/yuxiang/Documents/wechat-LLM-wiki/knowledge-base/raw/pdf/20260701-063405-pdf-users-yuxiang-downloads-llm-wiki-da-99fadf4d`

## Extracted Content

评论（5）
LLM Wiki 搭建教程
cleverless 4月7日修改
LLM Wiki 搭建教程
基于 Andrej Karpathy llm-wiki 模式的个人知识库系统。
核心理念：你只负责剪藏，LLM 负责理解和沉淀。
核心思想
与传统 RAG 的根本区别在于，它将知识「编译一次、持续维护」，而非「每次查询时重新推导」。
代码块
1 你（⼈类） LLM（知识库管理员）
2 │ │
3 │ 剪藏原始来源 │
4 ├───────────────────────────────►│
5 │ │ 读取、理解、提取
6 │ │ 编译到 Wiki 层
7 │ │
8 │◄───────────────────────────────┤
9 │ 浏览 Wiki（只读） │（维护所有内容）
核心原则
1. Raw 层不可变 — 原始来源绝对不修改
2. Wiki 层 LLM 完全拥有 — 你只浏览，不编辑
3. 输出必须持久化 — 答案写入 outputs/，不消失在对话中
4. 矛盾必须显式标注 — 来源分歧明确记录
5. 每次操作都记日志 — 所有操作写入 wiki/log.md
核心架构分层
文件目录设计
代码块
1 knowledge-base/
2 ├── raw/ # ⼈类所有，LLM 只读
3 │ ├── articles/ # ⼿动保存的⽂章（Markdown）
4 │ ├── clippings/ # Obsidian Web Clipper 剪藏（主要⼊⼝）

5 │ ├── images/ # 截图和图⽚
6 │ ├── pdfs/ # PDF ⽂件及配套元数据⽂件
7 │ ├── notes/ # 随⼿记录
8 │ └── personal/ # ★ ⾃⼰写的⽂章、分析报告、投资笔记
9 ├── wiki/ # LLM 完全拥有
10 │ ├── index.md # LLM 读取的第⼀个⽂件，⾯向内容的索引
11 │ ├── log.md # 仅追加的操作⽇志（含 graph-excluded: true）
12 │ ├── overview.md # ⾼层综述 + Health Dashboard
13 │ ├── QUESTIONS.md # 开放问题队列
14 │ ├── sources/ # 每个来源的摘要⻚
15 │ ├── concepts/ # 思想、模式、技术（含 aliases 跨语⾔字段）
16 │ ├── entities/ # ⼈物、⼯具、机构、论⽂
17 │ ├── synthesis/ # 跨来源合成分析
18 │ └── templates/ # ⻚⾯模板（LLM 使⽤）
19 ├── outputs/ # 查询答案、图表、幻灯⽚、lint 报告
20 │ ├── lint.md # lint 报告
21 │ └── query.md # 查询答案
22 ├── scripts/
23 │ ├── lint.py # Wiki 健康检查脚本（9 项检查）
24 │ └── qmd-reindex.sh # qmd 索引重建脚本
25 ├── CLAUDE.md # LLM ⾏为契约（核⼼⽂件）
26 └── README.md # 项⽬说明
推荐插件
搭建步骤
安装环境
• Node.js（用于安装各种软件，https://nodejs.org/en）
• 已安装 Claude Code（ npm install -g @anthropic-ai/claude-code ）
已安装 Claude Code（npm install -g @an…
• Python 3.8+（用于 lint 脚本）
黄鹏程4月27日 18:01
• Obsidian（https://obsidian.md/, 用于管理本地化知识库） 建议使用原生安装，npm安装后
续可能会遇到其他插件的兼容性
• qmd 已安装（ npm install -g @tobi/qmd ）
问题
Step 1：Bootstrap（基础搭建）
qmd 已安装（npm install -g @tobi/qmd
应宏伟4月11日 09:09 （编辑过）
代码块
npm uninstall -g @tobilu/qmd
1 mkdir -p ~/knowledge-base
npm install -g @tobilu/qmd
2
3 cd ~/knowledge-base YuanJw,微臭的袜子,+2 人
4
余启鑫4月28日 10:06
5 在终端输⼊：claude code
请问一下qmd需要部署嵌入模
型吗？
将以下提示词完整粘贴给 Claude Code：

Stage 0（反向检验）：在生成任何合成…
代码块 Plain Text 复制
Jason5月28日 22:56
1 请帮我从零搭建⼀个基于 Karpathy LLM Wiki 思路的个⼈知识库系统。
“Stage 0（反向检验）：在生成
2 完整执⾏以下所有步骤，不要遗漏任何细节。
任何合成结论之前，主动在已
3
有 sources 中搜索与候选结论相
4 ## ⼀、创建⽬录结构
矛盾的证据。若找不到反对声
5
音，在 Limitations 节标注：
6 创建以下⽬录： 「⚠ 回音室风险：未找到反驳
7 raw/articles/
来源，结论可能存在确认偏差」
8 raw/clippings/
Stage 1（模式扫描）：仅扫描
9 raw/images/
index.md，识别跨来源的模式、
10 raw/pdfs/
隐性关联、内容空白、可能的矛
11 raw/notes/
盾对。”
12 raw/personal/
为什么这里和后面的不一样呢？
13 wiki/sources/
14 wiki/concepts/
15 wiki/entities/
16 wiki/synthesis/
完成后更新 wiki/overview.md 的 Health …
17 wiki/templates/
18 outputs/ Jason5月28日 22:58
19 scripts/ “完成后：更新
20 wiki/overview.md 的 Health
21 ## ⼆、创建系统⽂件 Dashboard，更新
22 wiki/index.md 的 Recent
23 ### wiki/index.md Synthesis，在 wiki/log.md 追加
24 frontmatter 包含：type: system-index, graph-excluded: true 记录。”
25 正⽂包含：Sources 列表（按⽇期倒序）、Concepts 列表、Entities 列表、Recent Synthesis 列 后面使用解说这里面没有的
26 Recent Synthesis指向，这是为
27 ### wiki/log.md 什么？
28 frontmatter 包含：type: system-log, graph-excluded: true
29 说明：仅追加操作⽇志，格式为「YYYY-MM-DD | 操作类型 | 说明」
30
31 ### wiki/overview.md
32 frontmatter 包含：type: system-overview, graph-excluded: true
33 包含：Knowledge Base Health Dashboard 表格（总来源数、⾼置信度概念数、开放问题数、Stale
34
35 ### wiki/QUESTIONS.md
36 frontmatter 包含：type: system-questions, graph-excluded: true
37 包含：Open Questions 列表（checkbox 格式）、Resolved Questions 列表
38
39 ## 三、创建⻚⾯模板
40
41 ### wiki/templates/source-template.md
42 frontmatter 字段：type, title, date, source_url, domain, author, tags, processed,
43 正⽂结构：## Summary、## Key Points、## Concepts Extracted、## Entities Extracted、
44
45 ### wiki/templates/personal-writing-template.md
46 frontmatter 字段：type: personal-writing, title, date, status(draft/published/dep
47 正⽂结构：## Core Argument、## Key Claims、## Evidence Referenced、## Limitations
48
49 ### wiki/templates/concept-template.md
50 frontmatter 字段：type: concept, title（中⽂主名称）, date, updated, tags, source_c
51 正⽂结构：## Definition（⾸⾏⽤「中⽂名（English Name）」格式）、## Key Points、## My P
52
53 ### wiki/templates/entity-template.md
54 frontmatter 字段：type: entity, title, date, tags, entity_type(person/tool/instit
55 正⽂结构：## Description、## Key Contributions、## Related Concepts、## Sources
56
57 ### wiki/templates/synthesis-template.md
58 frontmatter 字段：type: synthesis, title, date, tags, source_count, confidence
59 正⽂结构：## Thesis、## Evidence、## Counter-evidence（Stage 0 反向检验结果）、## Syn
60
61 ## 四、创建 scripts/lint.py
62
63 lint.py 执⾏以下 9 项检查，完成后将报告写⼊ wiki/outputs/lint-YYYY-MM-DD.md（frontmatt
64
65 1. YAML frontmatter 合法性：所有 wiki/ 下的 .md ⽂件是否有合法 YAML frontmatter（含 ty
66 2. Broken Wikilinks：[[xxx]] 引⽤了不存在的⻚⾯
67 3. Index ⼀致性：wiki/index.md 中标记的⽂件是否都实际存在

68 4. Stub ⻚⾯：正⽂少于 100 字的空壳⻚⾯
69 5. 近重复概念名称：slug 名称 Jaccard 相似度 > 0.7 的 concept ⻚对
70 6. SHA-256 完整性：raw ⽂件哈希与 source ⻚ raw_sha256 字段⽐对（⚠ SOURCE MODIFIED）
71 7. Stale ⻚⾯：超过 domain_volatility 时效阈值（high=90天, medium=180天, low=365天）
72 8. 跨语⾔重复：source URL 相似度检测 + 不同 concept ⻚的 aliases 字段重叠检测
73 9. Wikilink 格式规范：检测⾮英⽂⼩写连字符格式的 wikilink（如中⽂词汇 [[价值投资]]）及别名断
74
75 ## 五、创建 CLAUDE.md（⾏为契约）
76
77 CLAUDE.md 是 LLM 的核⼼⾏为规范，必须包含以下所有章节：
78
79 ### 系统概述
## 八、执行完成后的验证
80 - 三层架构说明（Raw/Wiki/Outputs）
81 - 核⼼原则：你完全拥有 wiki/ ⽬录的读取和写⼊权限，raw/ ⽬录由我（⼈类）拥有，你只能读取，绝不 海中蛟龙5月7日 22:23
82 前面是六、直接干到八，这个影
83 ### INGEST 操作规范 响吗？
84 触发词：ingest、摄⼊、处理这个
cleverless5月10日 11:35
85
86 来源类型判断（优先级由⾼到低）： 不影响的
87 1. frontmatter 含 type: personal-writing → ⾛「个⼈写作」流程
88 2. ⽂件路径包含 raw/personal/ → ⾛「个⼈写作」流程
89 3 f 含 df f ⾛「PDF 参考 流程
Step 2：标定（首次使用前必做）
Karpathy 原文特别强调：在正式批量处理前，先交互式标定 2-3 篇最典型的来源，审查输出质量后再调整
CLAUDE.md。
代码块
1 # 先放⼊ 1 篇测试⽂章
2 cp ~/你的⽂章.md ~/knowledge-base/raw/articles/
3
4 # 告诉 Claude Code
5 你：ingest raw/articles/你的⽂章.md
6 # 仔细审查：摘要质量、概念提取是否准确、wikilinks 格式是否正确
7 # 若不满意，告诉 LLM：请更新 CLAUDE.md，以后处理 [情况] 时要 [规范]
标定后再处理剩余文章，避免大量文章风格不一致。
Step 3：全系统 Audit
搭建完成后，执行一次完整的系统状态核查，确认所有规则已落地：
代码块
1 请对当前知识库做⼀次完整的系统状态核查，逐项验证以下内容，
2 输出核查报告到 wiki/outputs/system-audit-YYYY-MM-DD.md：
3
4 ## ⼀、⽬录结构完整性
5 验证 raw/ 和 wiki/ 下所有⼦⽬录是否存在
6
7 ## ⼆、CLAUDE.md 关键规则覆盖（逐项输出是/否）
8 - [ ] Raw 层不可变原则
9 - [ ] INGEST 来源类型判断（personal-writing vs 外部来源）
10 - [ ] INGEST SHA-256 哈希记录规则
11 - [ ] INGEST 去重检测（含 canonical_source 译⽂检测）
12 - [ ] INGEST 概念名称对⻬检查（aliases 匹配）
13 - [ ] INGEST QUESTIONS.md 匹配检查
14 - [ ] INGEST 缺少 frontmatter 的处理规则
15 - [ ] INGEST URL 直接输⼊的 defuddle 调⽤规则
16 - [ ] INGEST 最后⼀步执⾏ qmd update
17 - [ ] QUERY 使⽤ qmd query 优先（含 fallback）
18 - [ ] QUERY 来源溯源要求（追溯到 sources ⻚）
19 - [ ] QUERY Confidence Notes 输出要求
20 - [ ] QUERY ⾼价值答案持久化规则
21 - [ ] confidence: high 必须⽤⼾确认，禁⽌⾃动晋升
22 - [ ] LINT 运⾏ scripts/lint.py（9 项检查）

23 - [ ] LINT 执⾏ qmd 索引同步验证
24 - [ ] REFLECT Stage 0 反向检验
25 - [ ] REFLECT Stage 1 使⽤ qmd multi-get 批量扫描
26 - [ ] REFLECT Stage 3 Gap Analysis
27 - [ ] MERGE 跨语⾔合并专项流程（redirect ⽂件保留）
28 - [ ] Wikilink 格式铁律（英⽂⼩写连字符）
29 - [ ] Wikilink 禁⽌清单（系统⽂件不得被 wikilink）
30 - [ ] Wiki 语⾔规范（中⽂写作，英⽂ slug，aliases 跨语⾔）
31 - [ ] 系统⽂件隔离规则（graph-excluded: true）
32 - [ ] ⽂档维护规则（CLAUDE.md 更新时同步 USER_GUIDE.md）
33
34 ## 三、模板⽂件完整性（逐项验证必需字段）
35 - [ ] source-template.md 含 language / canonical_source
36 - [ ] personal-writing-template.md 含 type: personal-writing / confidence_at_wri
37 - [ ] concept-template.md 含 aliases / domain_volatility / last_reviewed / Evolu
38 - [ ] entity-template.md 含 aliases
39 - [ ] synthesis-template.md 含 Counter-evidence / Confidence Notes / Limitations
40
41 ## 四、系统⽂件隔离状态
42 - [ ] wiki/log.md 含 graph-excluded: true
43 - [ ] wiki/index.md 含 graph-excluded: true
44 - [ ] wiki/overview.md 含 graph-excluded: true
45 - [ ] wiki/QUESTIONS.md 含 graph-excluded: true
46
47 ## 五、scripts/lint.py 检查项（验证是否包含全部 9 项）
48
49 ## 六、qmd 状态
50 - qmd status 输出（索引⽂件数量）
51 - 执⾏⼀次测试查询，输出 top 3 结果
52
53 输出：✅ 通过 / ❌ 未通过（含缺失内容） / 建议修复优先级
Step 4：配置 Obsidian Web Clipper
1. 安装 Obsidian Web Clipper 浏览器扩展
2. 创建「LLM Wiki - Article」模板：
Note location： raw/clippings
Note name： {{data|date:YYYY-MM-DD}}-{{title}}
Properties：
3. 附件路径设为 raw/images/
4. 快捷键建议： Ctrl+Shift+D
LLM Wiki 使用文档
基于 Andrej Karpathy llm-wiki 模式的个人知识库系统。
核心理念：你只负责剪藏，LLM 负责理解和沉淀。

目录
1. 系统架构
2. 首次安装
3. 日常工作流
4. 操作详解
5. Obsidian 集成
6. 文件约定
7. Frontmatter 规范
8. Confidence 与来源完整性
9. 常见问题
1. 系统架构
三层模型
代码块
1 ┌───────────────────────────────────────────────
2 │ RAW 层（你拥有，LLM 只读） │
3 │ raw/articles/ raw/images/ raw/pdfs/ raw/notes/ │
4 │ raw/clippings/ raw/personal/ │
5 └─────────────────────┬─────────────────────────
6 │ LLM 读取后编译
7 ▼
8 ┌───────────────────────────────────────────────
9 │ WIKI 层（LLM 完全拥有和维护） │
10 │ wiki/sources/ wiki/concepts/ wiki/entities/ │
11 │ wiki/synthesis/ wiki/outputs/ wiki/index.md │
12 │ wiki/log.md wiki/overview.md wiki/QUESTIONS.md │
13 └─────────────────────┬─────────────────────────
14 │ 你浏览 / Obsidian 展⽰
15 ▼
16 ┌───────────────────────────────────────────────
17 │ OUTPUT 层（查询结果，持久化写⼊ wiki/outputs/） │
18 │ Markdown 答案 / Marp 幻灯⽚ / 图表 / 对⽐表格 │
19 └───────────────────────────────────────────────
核心设计原则

2. 首次安装
前提条件
• 已安装 Claude Code（ npm install -g @anthropic-ai/claude-code 或参考官方文档）
• Python 3.8+（用于 lint 脚本）
• 推荐安装 Obsidian（用于浏览 Wiki）
步骤一：初始化项目
代码块
1 # 创建知识库⽬录
2 mkdir -p ~/knowledge-base
3 cd ~/knowledge-base
4
5 # 打开 Claude Code
6 claude
步骤二：执行提示词
将「给 Claude Code 的提示词」中的全部内容复制，粘贴到 Claude Code 对话框中，回车执行。
等待 Claude Code 完成全部初始化任务（约 2-5 分钟）。
步骤三：用 Obsidian 打开
1. 打开 Obsidian → Add vault → Open folder as vault
2. 选择 ~/knowledge-base
3. 推荐安装插件：
◦ Obsidian Web Clipper（剪藏文章）

◦ Dataview（查看 frontmatter 统计）
◦ Marp for Obsidian（预览幻灯片输出）
步骤四：配置 Web Clipper
1. 安装 Obsidian Web Clipper 浏览器扩展
2. 设置默认保存路径为 raw/clippings/
3. 设置附件路径为 raw/images/
4. 快捷键建议： Ctrl+Shift+D
3. 日常工作流
推荐节奏
你的日常（每天 5 分钟）
代码块
1 1. 阅读⽂章 → Web Clipper 保存到 raw/clippings/
2 2. 重要截图 → 保存到 raw/images/
3 3. 随⼿想法 → 直接创建⽂件放⼊ raw/notes/
4 4. ⾃⼰的⽂章/分析 → 放⼊ raw/personal/
LLM 的日常
代码块
1 # 场景 1：处理⼀篇新⽂章（外部来源）
2 你：ingest raw/clippings/some-article.md
3 LLM：（计算哈希 → 创建摘要 → 更新概念⻚ → 写 Evolution Log → 检查 QUESTIONS → 写⼊
4
5 # 场景 2：处理⾃⼰写的⽂章（个⼈写作）
6 你：ingest raw/personal/my-investment-note.md
7 LLM：（识别为 personal-writing → 提取⽴场 → 写⼊ My Position 节 → Evolution Log 记
8
9 # 场景 3：查询知识
10 你：根据我的知识库，解释⼀下注意⼒机制的核⼼思想
11 LLM：（溯源到 source ⻚ → 合成答案 → 写 Confidence Notes → 保存到 wiki/outputs/）
12
13 # 场景 4：记录开放问题
14 你：我想搞清楚⻓期定投和⼀次性投⼊哪个更适合我
15 LLM：（规范化问题 → 追加到 wiki/QUESTIONS.md → 记录到 log）
16
17 # 场景 5：健康检查

18 你：lint
19 LLM：（运⾏ lint.py → 报告 broken links / stubs / 哈希变化 / stale ⻚⾯ → 询问是否修
20
21 # 场景 6：发现规律
22 你：reflect
23 LLM：（反向检验 → 模式扫描 → 深度合成 → Gap Analysis → 更新仪表盘）
4. 操作详解
4.1 INGEST — 摄入
触发词： ingest 、 摄⼊、 处理这个
外部来源流程（raw/articles/、raw/clippings/、raw/pdfs/）：
代码块
1 ingest raw/articles/my-article.md
LLM 会按顺序执行：
1. 计算原始文件的 SHA-256 哈希
2. 与你确认核心要点
3. 创建 wiki/sources/<slug>.md ，frontmatter 中写入 raw_sha256 和 last_verified
4. 提取概念和实体，创建/更新 wiki/concepts/ 和 wiki/entities/ 页面
5. 更新 concept 页的 Evolution Log（强化/修正/分歧）
6. 若来源超过 2 年前，标注 possibly_outdated: true
7. 检查 wiki/QUESTIONS.md ，若有来源能回答的问题则提示你
8. 更新 wiki/index.md
9. 在 wiki/log.md 追加记录
个人写作流程（raw/personal/）：
代码块
1 ingest raw/personal/my-investment-analysis.md
LLM 会：
• 不生成 Summary 节，跳过客观摘要
• 将核心论点提取后写入相关 concept 页的 ## My Position 节（标注「第一手认知」）
• 在 Evolution Log 记录：「YYYY-MM-DD 个人写作 slug 确立了对此概念的明确立场」
• 不参与 confidence 的 source_count 计数（避免用自己的文章给自己背书）
• 若文章引用了外部来源，尝试建立 wikilinks
预期耗时：每篇文章 1-3 分钟。建议前 5 篇逐一处理确认质量后再批量。
4.2 QUERY — 查询
触发词：直接提问即可，或说「根据我的知识库」
示例：
代码块
1 根据我的知识库，什么是最重要的投资原则？
2 帮我对⽐ A 和 B 这两个概念
3 把关于 [主题] 的主要观点整理成幻灯⽚
LLM 的执行步骤：

1. 读取 wiki/index.md，识别最相关的 3-5 个页面
2. 读取这些页面
3. 每个核心结论必须追溯到具体的 wiki/sources/slug 页面（不允许只引用 concept 页）
| 4. 将答案写入  | wiki/outputs/<slug>-YYYY-MM-DD.md |     |     |
| --------- | --------------------------------- | --- | --- |
5. 在输出文件末尾必须包含「⚠ Confidence Notes」节，列出所有 low/medium confidence 的引用
| 6. 更新  wiki/index.md |  的 Recent Synthesis 列表  |     |     |
| -------------------- | ----------------------- | --- | --- |
| 7. 在  wiki/log.md    |  追加记录                   |     |     |
输出格式（根据问题类型）：
•
普通问题 → Markdown 正文
• 比较类问题 → Markdown 表格
| • 演示类问题 → Marp 幻灯片（frontmatter 加  |     | marp: true | ）   |
| --------------------------------- | --- | ---------- | --- |
•
趋势类问题 → Python matplotlib 代码块
• 清单类问题 → 结构化 bullet list
4.3 LINT — 健康检查
检查、 健康检查
| 触发词： lint | 、   |     |     |
| --------- | --- | --- | --- |
代码块
1 你：lint
lint.py 检查项：
Staleness 时效阈值：
• domain_volatility: high → 90 天
• domain_volatility: medium → 180 天
•
domain_volatility: low → 365 天
输出： wiki/outputs/lint-YYYY-MM-DD.md  报告文件，同时终端打印摘要。
建议频率：每两周一次。
4.4 REFLECT — 二阶合成
| 触发词： reflect | 、 综合分析、 | 发现规律  |     |
| ------------ | ------- | ----- | --- |

四阶段执行：
Stage 0（反向检验）：在生成任何合成结论之前，主动在已有 sources 中搜索与候选结论相矛盾的证据。
若找不到反对声音，在 Limitations 节标注：「⚠ 回音室风险：未找到反驳来源，结论可能存在确认偏差」
Stage 1（模式扫描）：仅扫描 index.md，识别跨来源的模式、隐性关联、内容空白、可能的矛盾对。
Stage 2（深度合成）：对有证据支撑的候选项，写入 wiki/synthesis/<topic>-synthesis.md 。
Stage 3（Gap Analysis）：
• 找出 source_count = 1 且创建超过 30 天的页面（孤立概念）
• 找出多个 sources 提及但尚无独立页面的概念/实体（隐性盲区）
• 找出知识库覆盖明显稀薄的主题领域
• 输出到 wiki/outputs/gap-report-YYYY-MM-DD.md
完成后：更新 wiki/overview.md 的 Health Dashboard，更新 wiki/index.md 的 Recent
Synthesis，在 wiki/log.md 追加记录。
建议频率：每月一次，或每积累 10 篇新来源后一次。
4.5 ADD-QUESTION — 记录问题
触发词： 我想搞清楚、 add question 、 记录⼀个问题
示例：
代码块
1 你：我想搞清楚价值投资和成⻓投资的核⼼区别是什么
2 LLM：（规范化问题 → 追加到 wiki/QUESTIONS.md → 记录到 log）
执行步骤：
1. 将问题规范化（提取核心疑问）
2. 追加到 wiki/QUESTIONS.md 的 Open Questions：
代码块
1 - [ ] 价值投资和成⻓投资的核⼼区别是什么（opened YYYY-MM-DD）
1. 在 wiki/log.md 追加记录
当 ingest 时，LLM 会检查新来源是否能回答开放问题，若是则提示你。
4.6 MERGE — 去重合并
触发词： merge 、 去重
典型场景：
• wiki/concepts/attention.md 和 wiki/concepts/attention-mechanism.md 内容重叠
• Lint 报告发现大量指向同一主题的不同名称页面
执行前 LLM 会先与你确认合并方案，不会自动合并。合并后更新所有指向被合并页面的 wikilinks。
5. Obsidian 集成
推荐插件

Dataview 查询示例
在 Obsidian 中创建一个 Dashboard 页面：
概念置信度排行：
代码块
1 ```dataview
2 TABLE date, source_count, confidence, domain_volatility
3 FROM "wiki/concepts"
4 SORT source_count DESC
5 LIMIT 20
6 ```
待处理来源列表：
代码块
1 ```dataview
2 LIST
3 FROM "wiki/sources"
4 WHERE processed = false
5 SORT date DESC
6 ```
Stale 概念检查（domain_volatility = high）：
代码块
1 ```dataview
2 TABLE date, last_reviewed, source_count, confidence
3 FROM "wiki/concepts"
4 WHERE domain_volatility = "high"
5 SORT last_reviewed ASC
6 ```
Personal Writings 列表：
代码块
1 ```dataview
2 TABLE date, status, confidence_at_writing
3 FROM "wiki/sources"
4 WHERE type = "personal-writing"
5 SORT date DESC
6 ```
开放问题数：
代码块
1 ```dataview
2 TABLE date
3 FROM "wiki/QUESTIONS.md"
4 WHERE file.type = "questions"

5 FLATTEN file.lists AS list
6 WHERE list.checked = false
7 ```
Wikilinks 图谱
打开 Obsidian 的 Graph View（ Ctrl+G ），你可以看到：
• 大节点 = 被多个来源引用的核心概念
• 来源页面围绕概念聚合
• 合成页面（synthesis）连接多个概念
• Stale 页面可用不同颜色区分（需 Dataview 插件）
6. 文件约定
完整目录结构
代码块
1 knowledge-base/
2 ├── raw/ # 你的原始来源（只增不改）
3 │ ├── articles/ # ⻓⽂章（Markdown）
4 │ ├── clippings/ # Web Clipper 剪藏
5 │ ├── images/ # 截图、图表
6 │ ├── pdfs/ # PDF ⽂件
7 │ ├── notes/ # 随⼿记录
8 │ └── personal/ # ★ ⾃⼰写的完整⽂章、分析报告、投资笔记
9 ├── wiki/ # LLM 维护
10 │ ├── index.md # ★ LLM 读取的第⼀个⽂件
11 │ ├── log.md # 操作⽇志（只追加）
12 │ ├── overview.md # ⾼层综述 + ★ Knowledge Base Health Dashboard
13 │ ├── QUESTIONS.md # ★ 开放问题队列
14 │ ├── sources/ # 每个来源的摘要⻚（外部来源 + 个⼈写作）
15 │ ├── concepts/ # 概念/思想/模式（含 Evolution Log）
16 │ ├── entities/ # ⼈物/⼯具/机构/论⽂
17 │ ├── synthesis/ # 跨来源合成分析
18 │ ├── outputs/ # 查询答案、幻灯⽚、图表、lint 报告
19 │ └── templates/ # ⻚⾯模板（LLM 使⽤）
20 ├── scripts/
21 │ └── lint.py # ★ 健康检查脚本（含 SHA-256 和 Stale 检查）
22 ├── BOOTSTRAP_PROMPT.md # 初始化提⽰词
23 ├── UPGRADE_PROMPT.md # ★ 系统升级提⽰词
24 ├── CLAUDE.md # ★ LLM ⾏为契约（核⼼⽂件）
25 └── README.md # 项⽬说明
7. Frontmatter 规范
所有页面必须包含
代码块
1 ---
2 type: <page-type>
3 title: "⻚⾯标题"
4 date: YYYY-MM-DD
5 tags: [wiki, wiki/<type>]
6 ---
Source 页（外部来源）额外字段
代码块
1 ---

2 type: source-summary
3 title: "{{title}}"
4 date: YYYY-MM-DD
5 source_url: "{{url}}"
6 domain: "{{domain}}"
7 author: "{{author}}"
8 tags: [wiki, wiki/source]
9 processed: true
10 raw_file: "raw/articles/filename.md" # 相对路径
11 raw_sha256: "<64-char-hex>" # SHA-256 哈希
12 last_verified: YYYY-MM-DD # 最近⼀次验证哈希的⽇期
13 possibly_outdated: false # 来源是否超过 2 年
14 ---
Source 页（个人写作）额外字段
代码块
1 ---
2 type: personal-writing
3 title: "{{title}}"
4 date: YYYY-MM-DD # 写作⽇期（⾮摄⼊⽇期）
5 status: draft # draft / published / deprecated
6 topic_tags: []
7 confidence_at_writing: medium # 写作时对内容的把握程度
8 superseded_by: "" # 若有更新的⽂章，填⼊新⽂章路径
9 raw_file: "raw/personal/filename.md"
10 raw_sha256: "<hash>"
11 last_verified: YYYY-MM-DD
12 tags: [wiki, wiki/source]
13 processed: true
14 ---
Concept 页额外字段
代码块
1 ---
2 type: concept
3 title: "{{title}}"
4 date: YYYY-MM-DD
5 updated: YYYY-MM-DD
6 tags: [wiki, wiki/concept]
7 source_count: 0 # 引⽤此概念的外部来源数量
8 confidence: low # low / medium / high
9 domain_volatility: medium # low / medium / high
10 last_reviewed: YYYY-MM-DD # 最近⼀次更新此概念的⽇期
11 ---
Confidence 更新规则
注意：个人写作（raw/personal/）不参与 source_count 计数。
Evolution Log 格式
代码块

1 ## Evolution Log
2
3 <!-- 每次更新此概念⻚时追加⼀条 -->- 2026-04-06（2 sources）：强化：来⾃ [[wiki/sources
4 - 2026-04-10（3 sources）：修正：新增 [[wiki/sources/new-source]] 显⽰原定义忽略了 X
8. Confidence 与来源完整性
为什么 confidence: high 不能自动晋升？
系统升级前，5 个来源就能让一个概念自动变成「高置信度」。但这会产生错误复利：错误的概念一旦被标
记为 high，后续 query 就会大量引用它，形成自我强化。
升级后的机制：
• 达到 5 个来源 → 进入「候选 high」状态
• LLM 必须向你展示该 concept 页的完整 Definition 和 Sources 列表
• 你明确回复「确认」后，confidence 才变为 high
• high 是你的主动背书，不是计数器的输出
如何判断是否确认 high？
LLM 会问：「概念 X 现在有 5+ 个来源且无矛盾，是否确认 confidence 为 high？」你需要回顾：
• 这些来源的权威性如何？
• 定义是否经过你的审查和认可？
• 你自己是否认同这个定义？
只有在你真正理解和认可时才能确认。
SHA-256 完整性守护
每次 ingest 时，LLM 计算原始文件的 SHA-256 哈希并写入 source 页 frontmatter。Lint 时会重新计算并比
对。如果 raw 文件在你不知情的情况下被修改（哪怕是一个字符），lint 就会报告 ⚠ SOURCE MODIFIED，
提示你重新摄入。
9. 常见问题
Q：我编辑了 raw 文件，LLM 会知道吗？
不会主动知道。但下次运行 lint 时，lint.py 会检测到 SHA-256 哈希变化，报告 ⚠ SOURCE MODIFIED，
并建议你重新摄入。重新摄入后会更新所有受影响的 concept/entity 页面，并在 Evolution Log 记录变更。
Q：如何处理自己写的旧文章？
将文章放入 raw/personal/ 目录，然后用 ingest raw/personal/你的⽂章.md 处理。LLM 会识别
为 personal-writing 来源：
• 提取核心论点写入相关 concept 页的 ## My Position 节
• 在 Evolution Log 记录立场确立
• 不参与 confidence 计数（避免用自己的文章给自己背书）
Q：confidence: high 是怎么产生的？
不能自动产生。当一个 concept 达到 5+ 个外部来源且无重大矛盾时，LLM 会暂停并请求你确认。你明确回
复「确认」或「ok」后，confidence 才更新为 high。这是你对知识库内容的主动背书，而非系统自动判断。
Q：如何查看知识库健康状态？
查看 wiki/overview.md 的 Knowledge Base Health Dashboard，每次执行 REFLECT 后自动更新。包
含：总来源数、高置信度概念数、开放问题数、Stale 页面数、孤立概念数、知识密集/空白领域等指标。
Q：如何避免错误复利？
1. Confidence 门控：high 必须你确认，不能自动晋升

2. 溯源到 source：每个核心结论必须追溯到具体 source 页，不允许只引用 concept
3. 回音室风险检查：REFLECT Stage 0 会主动搜索反驳证据
4. 矛盾显式标注：Evolution Log 记录认知变化，Contradictions 节记录分歧
5. Staleness 衰减：长期未更新的概念会被标记，避免过时内容自我强化
Q：来源超过 2 年会怎样？
LLM 会在 source 页的 frontmatter 标注 possibly_outdated: true ，并在摘要末尾添加提示。这不是
说你不能用它，而是提醒你在基于该来源做决策时要额外谨慎。
Q：LLM 会不会用旧来源的答案回答新问题？
不会。每次 QUERY 时 LLM 会先读取 index.md 识别相关页面，然后综合多个来源的证据合成答案。系统设
计鼓励不断用新来源更新已有概念页（同时更新 last_reviewed 和 Evolution Log），而不是让旧内容持续占
据主导。
Q：CLAUDE.md 需要我自己维护吗？
CLAUDE.md 会随你的使用自然演化。当你发现 LLM 的某类输出不符合期望时，告诉它「请更新
CLAUDE.md，以后处理 [情况] 时要 [规范]」，让 LLM 自己更新行为契约。
附录：与 RAG 的根本区别
全文评论
曹红亮4月12日 22:05
非常感谢分享！已用这个文章实现Ob知识库架构。有一个问题请教：raw/personal下会慢慢积累大量的笔记，
这些笔记属于不同的主题或者项目。是否在raw目录下还能按照主题创建子目录来分门别类存放笔记呢？
cleverless4月13日 00:45
@曹红亮 可以的，raw下面所有的目录都可以按自己的需求替换，然后你可以告诉claude code 你做了哪些修
改，让它更新即可

用户3461564月13日 21:05
C:\Users\hjyell\Desktop>npm install -g @tobi/qmd
npm error code E404
npm error 404 Not Found - GET https://registry.npmjs.org/@tobi%2fqmd - Not found
npm error 404
npm error 404 The requested resource '@tobi/qmd@*' could not be found or you do not have permission to
access it.
npm error 404
npm error 404 Note that you can also install from a
npm error 404 tarball, folder, http url, or git url.
npm error A complete log of this run can be found in: C:\Users\hjyell\AppData\Local\npm-cache\_logs\2026-04-
13T12_55_51_396Z-debug-0.log
用户3461564月13日 21:06
没有找到@tobi/qmd,只找到一个@tobilu/qmd,安装这个可以吗？
YuanJw4月14日 17:24 （编辑过）
@用户346156 windows下安装qmd，我这因为没有wsl旧没装成功，我看到另一篇文章里说可以换用
ripgrep，不过处理能力可能不如qmd。我已经安装了，让claude code帮我把上面的提示根据功能，改成了rg。
今天测试没有问题，只是说rg处理能力不及qmd，估计对于200多篇的md文件应该没有问题。
微臭的袜子4月14日 10:14
@用户346156 我也遇到了这个问题，原仓库在这https://github.com/tobi/qmd，里面给的安装命令就是npm
install -g @tobilu/qmd。
jxk4月14日 16:21
@用户346156 npm install -g @tobilu/qmd
错就错4月21日 10:10
Qmd query一直卡在gathering information 是什么原因呀？Windows环境不兼容导致的么？还是网络原因？我挂
梯子了呀？有大佬能帮我解答一下么？
用户217600
用户3021814月22日 15:18
配置 Obsidian Web Clipper出现报错：Unknown variable "data". Did you mean "date"? 应该怎么解决呀？
白文博4月30日 19:14
@曹红亮 我个人理解是完全可以的, 这样不仅自己看的时候会方便, llm在处理的时候也能有调理, 不过文章少的
话倒是没必要
飞书用户9077PH5月11日 15:55
@cleverless 博主请问 有实现Ob知识库架构的教学视频吗？可以在哪里观看（期待ing）
曹红亮5月12日 15:40
karpathy最近发文说HTML是比markdown更好的承载高密度信息且易于阅读的格式。这个观点是不是可以实践
到LLM wiki中（Output中）？
Jason5月12日 23:45
1.Obsidian Web Clipper 浏览器扩展
2.创建「LLM Wiki - Article」模板：
Note location：raw/clippings
Note name：{{data|date:YYYY-MM-DD}}-{{title}}❌
Note name：{{date|date:YYYY-MM-DD}}-{{title}}✅
其中时间名字是“date|date ”同下表格的设置
用户3041645月26日 23:36
raw下面可以自定义目录吗

sir5月29日 15:54
为什么我每次摄入文件后提问都回答的很准确，第二天相同的问题，直接提问，就跟智障一样索引不到任何相关
信息，再次摄入后，就又可以了


## Transcript

无。

## Images / Assets

无。

## Concepts Extracted

- 待 LLM 提取。

## Entities Extracted

- 待 LLM 提取。

## Evidence

- 待 LLM 提取。

## Limitations

- MarkItDown/pdfminer emitted repeated FontBBox warnings during extraction; text was extracted, but layout fidelity should be manually spot-checked.
- MVP 解析结果可能不完整，需人工抽样审查。

## Related Questions

- 暂无。

## Processing Notes

- Generated by MVP WikiCompiler.
