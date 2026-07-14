# Digest 层第一性原理重构方案（v3：compile / link / integrate）

Status: proposal（2026-07-13，基于 LLM_Wiki 万字详解 v2 + 全量代码阅读 + knowledge-base 实测）

## 0. 一句话结论

digest 不好用的根源不是提取质量，而是**系统只会生产一次性容器，从不向容器里积累**。
重构方向：把现在的单段 digest 拆成编译器的三段——**compile（单源理解，保留现有代码）→ link（对齐已有知识，新增，废除字符串假链接器）→ integrate（确定性增量 + diff 审阅，重写 candidates 应用层）**。廉价模型不换，用运行时 Skill 层 + 选择题化任务喂厚上下文来提能力。

## 1. 第一性原理推导

从系统的唯一目标出发，逐层推出设计，不从现有实现出发。

**公理 1：知识资产的价值来自复利，不来自数量。**
V(wiki) ≈ Σ(页面厚度 × 连接密度 × 可信度)。让 V 增长的动作只有两种：让已有页变厚（update）、让页面之间产生有意义的边（link / contradict）。**建新页本身不增值**——新页只是未来增值的容器。
实测反证：8 篇 source → 66 页，全部 `source_count: 1`、`confidence: low`、synthesis 为 0。系统只做了"建容器"这一个不增值的动作，所以用起来"不好"。

**公理 2：digest 层 = 编译器前端 + 链接器。**
管线上游（抓取/解析/归一）和下游（落盘/同步）都是确定性的，digest 是 LLM 理解唯一的入口。编译器视角下它必须完成两件本质不同的事：
- 前端：source → 中间表示（摘要、要点、大纲、概念提及）。**无需 wiki 状态**，可并行、可缓存（content-addressed，现有 sha 机制已支持）。
- 链接器：中间表示 × wiki 现状 → 增量操作（复用哪个符号、新建哪个符号、更新哪些引用）。**必须以 wiki 状态为输入**。
现状：前端基本合格（v2 深挖已迭代过）；链接器是 `_find_exact_match`/`_find_near_duplicate` 的字符串 token 重叠——一个不懂语义的假链接器，`austrian-economics` 与「奥地利经济学派」必然对不上。这是重复页的直接根因。

**公理 3：廉价模型的能力边界决定任务形态。**
廉价模型弱在开放式生成（起名、长文综合），强在带上下文的封闭式小任务（选择、判断、局部改写）。因此：
- 对齐任务从"开放命名"改成"**选择题**"：给出已有概念清单，模型只能选 `EXISTING <slug>` / `NEW` / `DISCARD`。
- 合并任务从"重写页面"改成"**局部 diff**"：给旧 Definition + 3~5 条新 evidence，只产出新 Definition 和矛盾标注。
- 每个任务小输入小输出、强 schema 校验、失败有确定性回退。这是"廉价模型通过 skill 提高能力"的工程含义：**模型不变，任务变小，上下文变厚**。

**公理 4：状态注入，而非模型记忆。**
LLM 每次调用都是空白的。wiki 现状（命名空间）、行为规则（Skill）必须作为输入显式注入。现有 prompt 只给 title + evidence anchors，模型在真空里起名——重复是必然结果，不是模型太差。

**公理 5：人的注意力是最稀缺资源，审阅必须花在语义上。**
66 页全部卡在 candidate/low 证明"每个 stub 出生都要人批"的审阅经济学已破产。重新分配：**元数据增量（加回链、计数、日期）确定性自动做；正文语义变更走 diff 审阅**。人批的每一个动作都应该改变知识的含义，而不是给机械操作盖章。

**保留的不变式**（项目已有决策，不重新讨论）：Raw 不可变；merge/rename/delete/promote 保持 plan-only；无 API key 时管线不断（退化为现状）；本地纯文本是长期资产；不接受也不强推 "No Vector DB" 教条。

## 2. 目标架构：三段式

```text
source page 落盘
  │
  ├─ Stage A · compile（现有 digest，保留）
  │    single / chunked 深挖不变
  │    产出：summary / key_points / outline / tags / mentions
  │    语义修正：concept_candidates 更名为"提及 (mention)"，
  │    不再隐含"该建页"——建不建页是 link/integrate 的决定
  │
  ├─ Stage B · link（新增：语义链接器，1 次模型调用）
  │    输入：mentions + namespace shortlist（确定性预筛）+ Skill 规则
  │    模型任务（选择题）：每个 mention →
  │      EXISTING <slug>   命中已有页（含跨语言/近义）
  │      NEW <正名/kind>   确属新概念，且过粒度门
  │      DISCARD           论断/情节/一次性例子，不建页
  │    校验：EXISTING 的 slug 必须在给定清单内；NEW 走归一化
  │    回退：link 调用失败 → 降级为现有字符串匹配（行为=现状）
  │
  └─ Stage C · integrate（重写 candidates 应用层）
       确定性自动（无 LLM、无需人批）：
         · update_*：目标页追加 supporting_sources、source_count += 1、
           Source Evidence 加回链行、刷新 updated、index 摘要行
         · create：NEW 且过粒度门 → safe-create 低置信 stub（保留现语义）
         · index.md 每条目补一句话摘要 + 日期（doc 5.3 的设计）
         · log 追加
       LLM 产 diff、人批后落盘：
         · merge-draft：update 命中且新 evidence 含新信息时，
           小调用产出新 Definition + contradictions 字段 → diff 入审阅队列
       plan-only（不变）：
         · merge / rename / dedup / confidence promotion
         · 新增自动提案：source_count ≥ 2 → 提议 low→medium，一键批
```

与 doc 理念的映射：编译=A；级联更新=B+C 的 update 路径；矛盾标注=merge-draft 的 contradictions 字段；index/log 基础设施=C 确定性维护；Schema 共同演化=第 3 节 Skill 层；知识复利=「update 优先于 create」这一根本取向。

## 3. Skill 层：廉价模型的能力放大器

新增运行时规则文件 `knowledge-base/wiki/schema/DIGEST_SKILL.md`，digest 构建 system prompt 时读取拼接。分工：

- **代码持有契约**：JSON schema、锚点引用规则、校验逻辑（validator 必须与 schema 同步，所以留在代码里）。
- **Skill 持有行为**：粒度判据、命名规范、语言策略、领域偏好、few-shot 正反例。用户可直接编辑，改一次全库生效。

初版 Skill 必须包含的规则（直接针对实测问题）：

1. 粒度门（治 52 页里一半是论断）："只有在其他来源中还会再次出现的名字才是概念。单一文章的论点、比喻、情节人物一律 DISCARD。"反例写进 few-shot：「宪法灵活性与权力扩张」「储蓄的经济缓冲作用」→ DISCARD（论断，归入 key_points）；「储蓄」「通货膨胀」→ 概念。生产版判据（distorx，4000 概念/6 个月运维）："new page when it is a distinct entity/concept you would link to from elsewhere; edit in place when it is an attribute/update of an existing one"——按其经验，schema 枚举清楚 page types 后模型判对率约 90%。因此 Skill 里必须显式枚举本库的页面类型（source / concept / entity / synthesis）各自的准入标准。
2. 命名规范（治中英重复）：中文正名优先，英文名进 aliases；对齐时命中已有页必须复用其 slug，禁止起同义新名。
3. 矛盾优先："新 evidence 与旧 Definition 冲突时，如实写入 contradictions，不做表面调和。"（doc §4.2 / README 原则 4）
4. 反例库（Error Book 机制，见 §4.5）：Skill 末尾维护一段「已知错误模式」few-shot 反例，来源于真实 digest 失败与人工纠正记录，随使用持续追加。

版本与追溯：skill 文件内容 hash 写入 `digest_skill_version` frontmatter；行为变化可归因、可回滚。用户发现自己反复纠正同一类错误 → 改 Skill 而不是改代码——这正是 doc §3.4 Schema 层"共同演化"的落点。

可选分级模型：`DIGEST_MODEL_LINK` / `DIGEST_MODEL_MERGE` 允许对 link/merge 两个关键小任务换稍强模型，默认与主模型一致。配置沿用现有 OpenAI-compatible provider，零新依赖。

## 4. 关键机制细节

### 4.1 namespace shortlist（确定性预筛，控 token）

全库 concepts/entities 的 `slug + title + aliases + 一句话定义` 构成命名空间。当前规模（<100 页）全量注入即可（约 3~5 KB）。规模增长后预筛：mention 与 namespace 的 token/alias/拼音重叠 top-N + 高频页兜底。预筛只需高召回，精排交给模型选择题。跨语言召回不足时，后续可选本地 embedding 做预筛（仅预筛，不做检索层，不违反项目对向量的立场）。

规模升级路径（社区收敛的一致结论：flat index 有效上限约几百页）：超过该规模后，用 **SQLite FTS5**（项目已依赖 SQLite，零新增组件）建 wiki 页全文索引，可选叠加本地 embedding 做 hybrid + RRF 融合，以 CLI/内部接口同时服务 linker 预筛和 wiki_query 检索。index.md 保留为人读的 routing file（一行一页：链接 + 一句话摘要 + 日期），不再要求模型全量扫描——"never let the agent read page bodies just to find what's relevant"（alfadur7）。

### 4.2 link 调用契约

```json
输入: {mentions: [{name, kind, description, evidence}], namespace: [{slug, title, aliases, def}]}
输出: {alignments: [{mention, decision: "existing|new|discard", slug?, canonical_name?, reason}]}
```

校验规则：`existing` 的 slug ∉ namespace → 该条降级为 `new`；`new` 的归一化 slug 与已有页 near-dup → 转 `needs_user_merge`（现有机制）。`reason` 字段强制输出（轻量 CoT，提升选择质量），落盘时丢弃。

### 4.3 merge-draft 调用契约

```json
输入: {concept: {title, definition}, new_evidence: [{source_title, anchor, text}], skill_rules}
输出: {definition: "融合后的新定义", contradictions: ["A 来源称 X，B 来源称 Y"], see_also: [slug]}
```

产出以 diff 形式进审阅队列（Web 控制台已有候选审阅页，扩一个 tab）；`contradictions` 非空时写入页面 `## Contradictions` 段。每 source 的 merge-draft 上限 `DIGEST_MAX_MERGE_DRAFTS=5`，防成本失控。evidence 引用校验沿用现有 validator 思路。

### 4.4 成本模型

现状：chunks + 1 次调用。新增：+1 次 link（小），+K 次 merge-draft（K ≤ 5，小）。单篇文章典型总量 2~8 次小调用；一本书 25 + 1 + K 次。无 key：B/C 的 LLM 部分跳过，行为退化为"现状 + 确定性 update"，管线不断。

### 4.5 Error Book：失败经验的持久化（来自 LLM-Wiki 论文）

腾讯微信团队的 LLM-Wiki 论文（arXiv:2605.25480，在 HotpotQA/MuSiQue/2Wiki 上超 HippoRAG 2 / LightRAG / GraphRAG 2.0~8.1 F1）在编译范式之外引入了 Error Book——把结构性/语义性错误持久记录并用于自我纠正。本项目的轻量对应：

- digest/link/merge 的每次校验失败、降级回退、以及人工在审阅队列里的否决与改写，追加写入 `knowledge-base/wiki/schema/ERRORS.md`（结构化条目：日期、阶段、错误模式、纠正结果）。
- lint 或人工定期把高频错误模式归纳成 Skill 的 few-shot 反例（§3 规则 4），形成「错误 → 反例 → 行为修正」的闭环。这把"用户反复纠正同类错误"从口头经验变成系统资产。

### 4.6 矛盾即研究任务（Conflict-as-Research 轻量版）

对 v2 社区方案「按新旧自动裁决矛盾」的批评是一致的：recency-weighted 自动 supersession 会消灭最有价值的研究信号。本项目采取：merge-draft 产出的 contradictions 除写入概念页外，**自动追加为 `wiki/QUESTIONS.md` 的 open question**（"A 来源称 X、B 来源称 Y，边界条件是什么？"）。复用已有 P2.2 QUESTIONS 机制，零新增基础设施；矛盾裁决永远留给人，系统只负责把矛盾变成可跟进的问题而不是噪声。

### 4.7 Domain 层：少数主题域的分治（2026-07-13 增补，响应实际使用需求）

使用者的真实形态是 3~5 个互不相关的生活/工作主题（如金融投资、婚恋、技术），而非单一领域。当前系统完全没有主题维度：wiki 只按页面类型分目录，tags 只有 platform 标签。这带来两个实际问题——不同主题的概念混在同一个图谱和索引里；linker 若按全库命名空间对齐，金融的证据可能污染婚恋的结论（Firsgith 对 v2 的批评"cross-entity inference pollution"，以及 ahumanft 的结论：机制堆在无差别的单一数据堆上会失效，"segment the system and the mechanisms work exactly as intended"）。

设计（受控词表 + 目录分治 + 命名空间隔离）：

- **Domain 定义在 Skill 里**：`DIGEST_SKILL.md` 新增 Domains 段，枚举 3~5 个域（名称、判域描述、该域的粒度/语言偏好）。域是受控词表，新增域是人的显式决定，LLM 不得自创。
- **目录**：`wiki/concepts/<domain>/<slug>.md`、`wiki/entities/<domain>/<slug>.md`、`wiki/synthesis/<domain>/`。sources 保持平铺（一篇来源属于一个域，记录在 frontmatter `domain:` 即可）。Obsidian 图谱直接用 `path:concepts/finance` 过滤即可分主题看图；raw 层不动。
- **slug 全库唯一**：跨域出现同名概念（如金融与婚恋都会有「沉没成本」）时**各域各建页**——同一个词在不同语境的内涵与证据本就不同——后建者 slug 加域别后缀（`chen-mo-cheng-ben-hun-lian`，title 不变），两页互加跨域 See Also。保持全库唯一使现有 `[[slug|名称]]` 裸链和 relink 工具不破。
- **归域路由**：① 提交时带 domain 标签（web 控制台加一个下拉，API 走现有 tags 字段）→ 直接路由；② 未标注 → link 调用附带 Domains 定义做封闭集分类（又是选择题，廉价模型友好）；低置信 → 归 `inbox` 域等一键归域，不猜。
- **命名空间隔离**：linker 的 shortlist 默认只含同域页面；他域页面仅在 exact/alias 命中时以「跨域段」列出，decision 只能是 `CROSS_DOMAIN_SEE_ALSO`（生成互链）而非 evidence 合并。**证据不跨域支撑，链接可以跨域存在**——这是 evidence scoping 的落地。
- **视图分治**：index.md 按 domain 分大节（域内再按页面类型）；QUESTIONS.md 按 domain 分节；lint 的 duplicate/orphan 检查在域内执行，跨域重名不算重复。

对规模上限的直接意义：flat index 的几百页上限是"单命名空间"的上限。分域后 linker 注入和 query 导航都只面对单域词表，等效把上限乘以域数——3~5 个域、每域数百页，以个人摄入节奏够用数年；FTS5（§4.1）仍是保险而非前提。

## 5. 实施路径（每阶段独立可验收）

**P-D3.0 止血：让页面开始生长（纯确定性，无模型，约 1 天）**
- integrate 的 update_* 安全子集（追加 supporting_sources / source_count / 回链 / updated / index 摘要行）。
- `scripts/wiki_repair.py`：扫描存量 source 页 frontmatter 里 `matched_slug` 非空的 digest_candidates，重放 update，回灌现有 66 页。
- confidence promotion 自动提案（plan-only）。
- 验收：知识库出现 `source_count > 1` 的页面；重放 8 个 source 无 Raw 变更、lint 通过。

**P-D3.1 链接器（核心重构）**
- 新增 `backend/app/digest/linker.py`：shortlist 预筛 + link 调用 + 校验回退；复用 `StructuredDigestCandidate.proposed_action` 枚举，不动 schema。
- Domain 机制（§4.7）在本阶段一并落地：目录迁移 `concepts/<domain>/`、frontmatter `domain:`、提交路由 + 封闭集分类、linker 域内命名空间；`candidates.py` 的 `_load_pages`/`_target_path` 改为域感知 glob。存量 66 页由 repair 脚本做一次性归域（LLM 封闭集分类 + 人工过目清单）。
- 验收指标（用现有 8 sources 重放对比 v2）：近重复新建对数（目标 → 0）、update/create 比（目标从 0 显著上升）、归域准确率（人工抽查）。

**P-D3.2 Skill 层 + 粒度门**
- `DIGEST_SKILL.md` 运行时装载、hash 入 frontmatter、lint 校验 skill 文件结构。
- 验收：单篇文章新建页数收敛到个位数；论断类名字不再成页（对照《小岛经济学》重放）。

**P-D3.3 merge-draft + diff 审阅 + 矛盾标注**
- 验收：两篇谈储蓄的来源合入同一页的端到端演示；至少一个真实 contradictions 案例落盘。

**P-D3.4 存量清理**
- 对现有 52 concepts 自对齐跑一次 link，产出合并计划（`ao-di-li-jing-ji-xue-pai`+`austrian-economics`、`kai-en-si-zhu-yi`+`keynesian-economics`、储蓄三页……），人工批执行。merge 仍 plan-only。

**P-D3.5 lint 定时化与检查清单对齐（生产经验：drift 是最大失败模式）**
- distorx 生产结论："lint is NOT optional; we run it on a timer"——最大失败模式是 drift（ingest 时漏更交叉引用导致页面静默过时）。lint 从手动脚本升级为每 N 次 ingest 自动触发。
- 检查清单对齐社区已验证的 6 项（theluk 的 lint agent 规范）：schema 完整性（frontmatter 必填字段，可自动修）、staleness（最老页面 vs 新来源）、coverage gaps（高频提及但无页的概念）、overview/index drift、orphan 检测、duplicate 检测。权限模型与本方案一致：确定性元数据可自动修，语义问题只报告。

**评估基线（贯穿各阶段）**
以现有 8 sources 为 golden set，重放统计四个数：每 source 新建页数、update 次数、近重复对数、人审动作数。"digest 好不好用"从体感变成可测量的回归指标，进 pytest（模型调用 mock + 少量 live opt-in，沿用现有 live test 开关模式）。

## 6. 风险与未验证假设

1. **廉价模型对选择题的遵循率未实测。**——已实测（2026-07-14，deepseek-v4-pro，66 页词表 × 20 探针 × 3 轮，报告见 `docs/reports/linker-compliance-probe-2026-07-14.md`）：成功轮判断力 20/20 全对（跨语言 5/5、同义 4/4、论断 DISCARD 3/3、slug 圈内率 100%），但 3 轮中 2 轮 JSON 解析失败（空响应 / 格式破损）。结论：风险从"判断力未知"收敛为"输出格式不稳"，命中三档判据的**校验重试档**——link 调用标配 schema 校验 + 失败重试（复用 provider 现有 retry 模式），重试耗尽降级字符串匹配（行为=现状）。判断力无需强预筛。
2. **shortlist 跨语言召回不足。**缓解：alias 表随 update 持续变厚（每次对齐成功即沉淀 alias）；拼音规则；必要时本地 embedding 预筛。
3. **merge-draft 幻觉污染正文。**缓解：diff 人审是硬门；evidence 必须引用给定锚点；contradictions 宁多勿并。
4. **Skill 文件被改坏导致全库行为漂移。**缓解：hash 版本追溯 + skill lint + git。
5. **审阅队列再次积压。**缓解：这版把"必须人批"的面收窄到正文 diff 和 merge，量级是每 source 0~5 条而非 v2 的每 source 数十个 stub；若仍积压，说明粒度门失效，回到 Skill 调参而不是加自动化。

## 7. 不做什么（边界）

- 不换模型档次作为前提（分级模型是可选项不是依赖）。
- 不引入向量数据库作为检索层；embedding 至多用于链接器预筛。
- 不做全库自动重写、不做 synthesis 自动生成（synthesis 等 update 路径跑顺、矛盾数据积累后再设计，`wiki_reflect.py` 占位符届时升级）。
- 不改 Raw 层、不改 adapters、不改 sync。
- 不采纳 v2 社区方案的：数值化置信分（0.85 式 float——"false precision"，真实信号是来源链）、遗忘曲线/retention decay（对知识库是错误隐喻，旧 ADR/旧错误恰恰最有价值；用显式 supersession 替代）、事件钩子全自动写入（廉价模型场景下"corrupts it silently"）、多智能体 mesh sync（单用户本地管线，超出范围）。

## 8. 外部最佳实践交叉验证（2026-07-13）

对 Karpathy 原始 gist 全文、gist 评论区生产运维经验、rohitg00「LLM Wiki v2」及其批评者、Astro-Han/karpathy-llm-wiki SKILL.md 全文、腾讯微信团队 LLM-Wiki 论文（arXiv:2605.25480）做了逐点比对。

### 8.1 得到外部证据支持的方案主张

| 本方案主张 | 外部印证 |
| --- | --- |
| 编译范式本身 | Karpathy 原文；LLM-Wiki 论文实证：编译式检索在 3 个多跳 QA 基准上超 HippoRAG 2 / LightRAG / GraphRAG 2.0~8.1 F1 |
| update 优先于 create、主动收敛页面数 | Synthadoc："100 ingested documents might synthesize down to a dozen wiki pages… small by design, not by discipline"；Astro-Han SKILL.md 的 merge-if-same-thesis 规则 |
| 确定性/LLM 分工（模型只做判断） | 多位实现者独立收敛到同一分工："deterministic scripts for intake/validation, model only for judgment"（alfadur7 等） |
| Skill/Schema 层是核心资产 | Karpathy、v2（"the schema is the real product"）、distorx（"The schema file is everything"）、ghost（"schema does roughly 90% of the work; filter in ingestion, not in retention"）四方一致 |
| 人审收窄而非取消（写入门） | ghost 生产经验：小模型会"invent dependencies that aren't in context"，"human-in-the-loop as a write gate is quality control when the writer is a stochastic process; manual before automated" |
| 枚举置信度 + source_count 驱动，不用数值分 | ghost 对 v2 的批评："numeric confidence scores are false precision"；Firsgith 提出 epistemic states 优先于分数——与本项目 low/medium/high + external_fact_support 方向一致 |
| 矛盾如实标注、不自动裁决 | Firsgith「Conflict-as-Research」对 v2 auto-supersession 的批评；已吸收为 §4.6 |
| index.md 摘要行 + 规模上限意识 | Karpathy（~百级来源有效）、rohitg00（200-500 页失效）、distorx（几百页后 SQLite FTS5 + RRF，不搭 RAG 基础设施）三方数字互相印证；已吸收为 §4.1 升级路径 |
| lint 分确定性/启发式两级 | Astro-Han SKILL.md 同款二分；theluk 给出可直接复用的 6 项检查清单 |

### 8.2 由交叉验证新吸收的改进（已并入正文）

1. **页面类型枚举 + 90% 判据**（§3 规则 1）——distorx 的 new-vs-edit 生产判据。
2. **Error Book**（§4.5 + §3 规则 4）——LLM-Wiki 论文机制的轻量落地：失败与纠正持久化为 Skill 反例。
3. **矛盾 → QUESTIONS.md 自动转化**（§4.6）——Conflict-as-Research 轻量版，复用 P2.2。
4. **SQLite FTS5 规模升级路径**（§4.1）——社区一致的 flat index 上限应对，零新依赖。
5. **lint 定时化 + 6 项清单**（P-D3.5）——drift 被生产运维者点名为最大失败模式。

### 8.3 与社区分歧点及本方案立场

机制堆砌派（v2：confidence decay、遗忘曲线、事件钩子全自动、多智能体同步）与生产保守派（ghost、gnusupport：supersession 而非 decay、链条而非分数、门控写入、先手动后自动）存在真实分歧。本方案站保守派——理由不是保守本身，而是本项目的写入者恰好是廉价模型（分歧双方都承认小模型不可靠），且项目已有 plan-only 安全原则。v2 的 hybrid search、typed graph 等机制在规模到达前不引入（其作者自己也把它们列为"add at scale"层）。

另一有价值的反对观点（maurizio-persi）：query 归档页"无 raw 来源不建页"以防自我背书。本项目已通过三层分离原则（README 原则 6）+ outputs 目录处理，query 归档若未来进 wiki 层，沿用 Astro-Han 规则：永远新建页、标注 [Archived]、不 merge 进概念正文、cascade 不触碰。
