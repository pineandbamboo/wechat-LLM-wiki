# Obsidian 适配与关系图计划（P-Graph）

Status: implemented（2026-07-05 全部四阶段完成）
Created: 2026-07-05
Branch: claude/quality-hardening

## 目标

1. `knowledge-base/wiki/` 可直接作为 Obsidian vault 打开，graph view 立即呈现「文章（source）↔ 概念（concept）↔ 实体（entity）」的双向链接网络。
2. 内置 Web 控制台新增「图谱」页，不装 Obsidian 也能看关系图，点击节点直达页面。
3. 与既有设计对齐：不与 `SYNC_LAYER_REDESIGN.md` 的 obsidian_vault sink（P-Sync.4，把 wiki 发布到用户已有 vault）重复；本计划做的是「wiki 本体的链接结构 + 展示」，是 sink 的前置条件。

## 现状差距（2026-07-05 audit）

| 链接方向 | 现状 | 结论 |
|---|---|---|
| concept/entity → source | safe-create 页 `Source Evidence` 已写 `[[source-slug]]` | 已有，仅缺标题别名 |
| source → concept/entity | digest 的 `Concepts/Entities Extracted` 段只写纯文本名 | **缺失，图上无边的主因** |
| index → 各页 | `[[slug\|title]]` | 已有 |
| 系统页排除 | frontmatter `graph-excluded: true`，Obsidian 不识别该字段 | 需文档化推荐过滤器 |

其他兼容性事实：中文标题 slug 化后必须用 `[[slug|标题]]` 别名式链接，否则 Obsidian 图上节点显示为拼音 slug；`platform/web` 是合法的 Obsidian 嵌套 tag；`wiki_lint.py` 已有 broken-wikilink 检查可直接复用作验收 gate。

## P-Graph.1 双向 wikilinks（后端写入层）

- `digest/service.py` 的 `_format_candidates`：候选渲染为 `[[slug|名称]]`。`matched_slug` 存在时链到现有页；不存在时用 `make_slug(name)` 生成预期 slug（Obsidian 中先显示为灰色 ghost 节点，safe-create 落地后自动变实——这正是候选状态的可视化）。
- `candidates.py` 的 `_candidate_page`：`Source Evidence` 升级为 `[[source-slug|来源标题]]`；frontmatter `aliases` 写入候选原名。
- 新增 `scripts/wiki_relink.py`：对存量 source 页幂等重写 `Concepts/Entities Extracted` 两段（仅 Wiki 层，Raw 不动），并写 `wiki/log.md`。
- 验收：pytest 覆盖 matched/unmatched/personal-writing 三种渲染；`wiki_lint` 通过；样例 KB 在 Obsidian 中可见 source↔concept 双向边。

## P-Graph.2 `GET /api/v1/wiki/graph`

- 全量扫描 `sources/concepts/entities/synthesis` 四目录（MVP 规模数百页，全扫即可；预留 mtime 缓存点）。
- 节点：`{id: kind/slug, kind, slug, title, confidence, review_status, digest_status}`。
- 边的三个来源，按优先级去重：正文 `[[...]]` 解析（复用 lint 的正则）、frontmatter `supporting_sources`、`digest_candidates[].matched_slug`。
- 未解析目标输出 `ghost: true` 节点（与 Obsidian 行为一致）。
- 系统页（`graph-excluded: true`）默认排除，`?include_system=1` 可含。
- 验收：pytest（节点/边/ghost/system 排除）；与 Obsidian 图对同一样例 KB 的边集合一致（人工抽查）。

## P-Graph.3 Web 控制台「图谱」tab

- 零依赖 canvas 力导向布局（手写 ~150 行：斥力 + 弹簧 + 阻尼 + requestAnimationFrame，节点数百级足够流畅）。
- 节点按 kind 着色（source/concept/entity/synthesis/ghost 五色，沿用现有 CSS 变量），大小按度数；hover 显示标题，点击跳到 Wiki tab 对应页；支持拖拽、滚轮缩放、按 kind 过滤、搜索高亮。
- 验收：冒烟脚本——ingest 两篇文本 + 人工构造 matched 候选 + safe-create 后，图上出现 source–concept 边；空 KB 显示引导文案。

## P-Graph.4 Obsidian 使用文档（收尾）

- README 新增「用 Obsidian 打开」：直接 Open folder as vault 指向 `knowledge-base/wiki`（或整个 `knowledge-base`，raw 目录建议在 Obsidian 设置 Excluded files）；推荐 graph 过滤器 `-path:log.md -path:QUESTIONS.md -path:index.md -path:overview.md`；建议开启 unresolved links 显示以看到候选 ghost 节点。
- 不在仓库提交 `.obsidian/`（用户本地配置，避免污染 diff）。

## 边界与风险

- Raw 层不可变原则不受影响：所有链接注入只发生在 digest / safe-create / relink 写 Wiki 层时。
- 存量页面通过 `wiki_relink.py` 或 `wiki_digest.py --force` 升级，二选一均幂等；不自动批量执行，由用户触发。
- slug 冲突与近重复不在链接层处理（planner 已有 near-duplicate → `needs_user_merge` 机制）。
- 顺序依赖：P-Graph.2/3 不依赖 P-Graph.1 也能跑（已有 concept→source 单向边），但先做 .1 图才完整；建议按 1→2→3→4 实施，估算各为一个独立 commit + 测试。
