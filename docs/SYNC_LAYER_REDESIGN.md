# Sync Layer Redesign — Pluggable Multi-Sink Publishing

Status: **P-Sync.1 MVP partially implemented.** 默认本地-only，WeKnora 作为可选 sink。
Last updated: 2026-07-03
Owner of design: architecture refactor (claude/modular-sync-layer-design)

## 0. 这份文档解决什么问题

早期同步层只支持 WeKnora，而且是**硬编码耦合**进 ingest 主流程的。本文档把"同步"从"调用 WeKnora"升级为"把一篇编译好的 source page 发布到任意多个下游目标（sink）"，使得：

- WeKnora 只是众多 sink 之一，而不是唯一目标。
- 可以同时发布到多个目标（例如 WeKnora + 飞书多维表格 + Obsidian vault）。
- 新增任何检索引擎或归档目标 = 在 `sinks/` 下加一个文件 + 配置开一项，**不改 processor、不改状态机**。
- 每个 sink 幂等可重试，单个 sink 失败不影响其它 sink，也不回滚本地 Wiki。

本设计严格遵守 README 设计原则：Raw 层不可变、Wiki 层是长期资产、外部引擎 ID 不污染本地 Wiki、所有操作写日志、矛盾/失败显式标注。

## 1. 现状（重构前）

### 1.1 调用链

> Historical state before P-Sync.1 MVP.

```text
processor.IngestProcessor
  self.sync = WeKnoraSyncService()                 # 构造即写死
  ...
  result = await self.sync.sync_source_page(path)  # 末尾单次调用
  self.compiler.update_weknora_status(...)         # 写回 frontmatter
  item = repo.update(weknora_sync_status=..., weknora_knowledge_id=...)
```

### 1.2 耦合点清单（重构要逐一拆掉）

| # | 位置 | 现状 | 问题 |
|---|------|------|------|
| 1 | `app/ingest/processor.py` | `import WeKnoraSyncService`，构造写死，末尾单次 await | 无法多 sink、无法配置 |
| 2 | `app/wiki/weknora_sync.py` | service 直接持有 `WeKnoraClient` | 抽象层级不对，sync 应在独立模块 |
| 3 | `app/clients/weknora.py` | `WeKnoraSyncResult(status, knowledge_id, error)` | result 结构是 WeKnora 专属 |
| 4 | `models/item.py` (items 表) | `weknora_sync_status`、`weknora_knowledge_id` 两列 | 引擎专属字段进了通用表 |
| 5 | source page frontmatter | `weknora_*` 写进正文 frontmatter | 外部引擎内部 ID 污染本地资产 |
| 6 | `wiki/compiler.py` | `update_weknora_status()` | compiler 不应知道具体引擎 |
| 7 | `core/config.py` | `WEKNORA_*` 三个环境变量 | 配置无法表达"多个 sink + 各自参数" |

## 2. 目标架构

### 2.1 分层

```text
LLM Wiki Compiler
        │  产出 WikiDocument（见 3.1）
        ▼
┌───────────────────────────────────────────────┐
│              Sync / Publish Layer              │
│                                                │
│  SyncDispatcher                                │
│    ├─ 读 enabled sinks（来自 config）           │
│    ├─ 对每个 sink 调 upsert(doc)（幂等）         │
│    ├─ 聚合各 sink 结果                          │
│    └─ 写 sync-state（.sync/<slug>.json）+ log   │
│                                                │
│  KnowledgeSink (Protocol)                      │
│    weknora │ feishu_bitable │ feishu_doc │     │
│    obsidian_vault │ dify │ ragflow │ qdrant …  │
└───────────────────────────────────────────────┘
```

processor 只认识 `SyncDispatcher`，完全不知道有哪些 sink。

### 2.2 目录结构（新增）

```text
backend/app/sync/
  __init__.py
  base.py          # KnowledgeSink Protocol, SyncResult, SyncOutcome, WikiDocument
  dispatcher.py    # SyncDispatcher：编排、聚合、写 sync-state
  registry.py      # name -> sink 工厂；从 config 构造 enabled sinks
  state.py         # sync-state 读写（.sync/<slug>.json）
  sinks/
    __init__.py
    weknora.py     # 把现有 weknora_sync + clients/weknora 迁移整合到此
    feishu_bitable.py
    feishu_doc.py        # 可选，第二期
    obsidian_vault.py    # 可选，第二期
    # dify.py / ragflow.py / qdrant.py … 后续按需
```

迁移说明：P-Sync.1 MVP 已新增 `app/sync/sinks/weknora.py` 作为可选 sink；旧 `app/wiki/weknora_sync.py` 与 `app/clients/weknora.py` 暂时保留兼容，后续迁移可继续收敛。

## 3. 接口契约（实现者按此写）

### 3.1 WikiDocument（dispatcher 的输入）

由 compiler 在生成 source page 后构造，作为所有 sink 的统一输入。**只含本地资产信息，不含任何外部引擎 ID。**

```python
# 需要 from dataclasses import dataclass, field
@dataclass(frozen=True)
class WikiDocument:
    slug: str                 # 稳定标识，等于 source 文件名 stem
    title: str                # 从 frontmatter title 取，不再扫 "# " 行
    source_path: Path         # knowledge-base/wiki/sources/<slug>.md
    markdown: str             # 正文（不含 sync-state）
    frontmatter: dict         # platform, source_url, published_at, tags, content_hash...
    content_hash: str         # 幂等键来源
    platform: str
    source_url: str | None
    # --- AI 能力层产出的增强字段（见 AI_CAPABILITY_INTERFACES.md）；
    #     AI 层未实现或未配置时为空，sink 必须容忍空值 ---
    summary: str | None = None        # 飞书"摘要"字段、source 摘要的来源
    tags: list[str] = field(default_factory=list)      # 飞书 tags / Obsidian 分类
    concepts: list[str] = field(default_factory=list)  # concept 双链来源
```

> 注：`summary` / `tags` / `concepts` 由 AI 能力层填充。在 P-Sync 先于 P-AI 落地的情况下它们恒为空，sink 的字段映射必须把空值当合法输入（飞书"摘要"留空、tags 写空数组），不得报错。

### 3.2 SyncResult / SyncOutcome（sink 与 dispatcher 的输出）

```python
@dataclass
class SyncResult:
    sink: str                 # "weknora" / "feishu_bitable" ...
    status: str               # success | skipped | failed | unchanged
    external_id: str | None = None   # 该 sink 内的记录 ID（写 sync-state，不写 frontmatter）
    error: str | None = None
    retryable: bool = False

@dataclass
class SyncOutcome:
    results: list[SyncResult]
    @property
    def overall(self) -> str:
        # 全 skipped -> skipped；任一 failed -> partial/failed；其余 -> success
```

状态语义：
- `success`：本次成功写入/更新。
- `unchanged`：content_hash 未变，幂等跳过（不算失败）。
- `skipped`：该 sink 未配置。
- `failed`：写入失败；`retryable` 决定是否进重试队列。

### 3.3 KnowledgeSink（每个引擎实现）

```python
class KnowledgeSink(Protocol):
    name: str
    def configured(self) -> bool: ...
    async def upsert(self, doc: WikiDocument, prev: SyncResult | None) -> SyncResult: ...
    async def delete(self, slug: str, prev: SyncResult | None) -> SyncResult: ...  # 二期
```

要点：
- **upsert 而非 create**：用 `prev.external_id` + `doc.content_hash` 做幂等。若 hash 未变返回 `unchanged`；若变了则更新；若无 prev 则创建。彻底解决"重复同步产生重复记录"。
- sink 内部自己持有 HTTP client、鉴权、字段映射，对 dispatcher 不可见。
- sink 不读写 items 表、不写 frontmatter、不写 log——这些归 dispatcher。

### 3.4 SyncDispatcher

```python
class SyncDispatcher:
    def __init__(self, sinks: list[KnowledgeSink], state_store: SyncStateStore): ...
    async def publish(self, doc: WikiDocument) -> SyncOutcome:
        prev = self.state_store.load(doc.slug)          # 上次各 sink 结果
        results = []
        for sink in self.sinks:
            if not sink.configured():
                results.append(SyncResult(sink.name, "skipped")); continue
            r = await sink.upsert(doc, prev.get(sink.name))
            results.append(r)
        outcome = SyncOutcome(results)
        self.state_store.save(doc.slug, results)        # 写 .sync/<slug>.json
        return outcome
```

- 单 sink 抛异常 → 捕获为 `SyncResult(failed, retryable=...)`，继续下一个 sink。
- 全程不阻塞本地 Wiki：dispatcher 在 source page 落盘之后才跑，失败不回滚本地。

## 4. 状态与持久化改造

### 4.1 sync-state 文件（替代 frontmatter 里的 weknora_*）

新增 `knowledge-base/wiki/.sync/<slug>.json`，**外部引擎 ID 只存这里**：

```json
{
  "slug": "ben-ti-tu-pu-yu-zhi-shi-tu-pu-gai-nian-bian-xi",
  "content_hash": "280d36d9...",
  "updated_at": "2026-06-26T10:00:00Z",
  "sinks": {
    "weknora":        {"status": "success", "external_id": "kb_123", "synced_at": "..."},
    "feishu_bitable": {"status": "success", "external_id": "recXXXX", "synced_at": "..."}
  }
}
```

source page frontmatter 改为只保留一个**与引擎无关**的聚合字段，便于人工浏览：

```yaml
sync_status: success        # success | partial | failed | skipped | unchanged
sync_targets: [weknora, feishu_bitable]
```

不再写 `weknora_knowledge_id`。理由：本地 Wiki 是长期资产，外部引擎内部 ID 是易变的同步元数据，二者必须分层（README 原则 6）。

### 4.2 items 表改造

迁移方案（实现者择一，推荐 B）：
- 方案 A（最小改动）：保留 `weknora_sync_status` 列，新增 `sync_status` 文本列存聚合状态。
- 方案 B（推荐）：把 `weknora_sync_status` / `weknora_knowledge_id` 两列替换为 `sync_status`（聚合）+ `sync_detail`（JSON，等于 4.1 的 sinks）。旧列保留一版做兼容读，下个 phase 删除。

> 注意：这是 schema 变更，需要轻量 migration 脚本（SQLite）。在 IMPLEMENTATION_PLAN 的 P-Sync.1 里完成。

### 4.3 processor 改造

```python
# 之前
result = await self.sync.sync_source_page(source_path)
self.compiler.update_weknora_status(...)
item = repo.update(weknora_sync_status=result.status, weknora_knowledge_id=...)

# 之后
doc = self.compiler.build_wiki_document(item, parsed, source_path, raw_hash)
outcome = await self.dispatcher.publish(doc)
self.compiler.update_sync_status(source_path, outcome.overall, outcome.sink_names)
item = repo.update(sync_status=outcome.overall, sync_detail=outcome.as_dict(),
                   status=ItemStatus.synced.value if outcome.overall in {"success","skipped","unchanged","partial"} else ItemStatus.failed.value)
self.compiler.append_log("sync", item.id, item.status, outcome.summary())
```

`final_status` 规则：只要 source page 已落盘且本地 Wiki 成功，ingest 不应因为某个 sink 失败而整体 failed——`partial` 仍算 ingest 成功，失败 sink 进重试队列（见 6）。

## 5. 配置设计

替换扁平的 `WEKNORA_*`，改为"按 sink 命名空间"的配置。`.env` 示例：

```bash
# 启用哪些 sink（逗号分隔，顺序即发布顺序）
SYNC_SINKS=weknora,feishu_bitable

# --- weknora ---
WEKNORA_BASE_URL=
WEKNORA_API_KEY=
WEKNORA_KNOWLEDGE_BASE_ID=

# --- feishu (bitable) ---
FEISHU_APP_ID=
FEISHU_APP_SECRET=
FEISHU_BITABLE_APP_TOKEN=        # 多维表格 app_token
FEISHU_BITABLE_TABLE_ID=         # 目标数据表 table_id

# --- obsidian vault（二期，可选）---
OBSIDIAN_VAULT_DIR=
```

`registry.py` 读取 `SYNC_SINKS`，对每个名字查工厂、用对应配置构造 sink。未配置的 sink 即使在列表里，`configured()` 返回 False → dispatcher 标 `skipped`。

## 6. 重试与幂等（顺带补齐现有缺口）

现状：状态机有 `failed`、`AdapterError.retryable`，但 PROGRESS 标注"retry queue 未做"。本次设计把 sink 级重试一并定义（实现可放 P-Sync.3）：

- 每个 `SyncResult` 带 `retryable`。dispatcher 把 `failed && retryable` 的 sink 记入 sync-state（`status: failed`）。
- 新增 `scripts/resync.py --slug <slug>` 或 `--all-failed`：读 sync-state，对 `failed` 的 sink 重新 `upsert`。
- 幂等保证：`upsert(doc, prev)` 用 `external_id` 更新已存在记录，用 `content_hash == prev.content_hash` 判定 `unchanged`，绝不重复创建。

## 7. 飞书 sink 设计要点（feishu_bitable）

- 鉴权：`app_id` + `app_secret` 换 `tenant_access_token`（带缓存与过期刷新）。
- 写入：多维表格 `bitable/v1/apps/{app_token}/tables/{table_id}/records`，create / update。
- 幂等：以 `slug` 或 `content_hash` 作为表内唯一键字段；upsert 先按该字段 search，命中则 update（带 record_id），否则 create。`record_id` 存进 sync-state 的 `external_id`。
- 字段映射（建议表头）：`标题 / 来源平台 / 原始URL / 发布时间 / 标签 / 摘要 / source路径 / content_hash / 同步时间`。
- 全文检索需求：多维表格适合"索引/台账"。若要正文可读，二期加 `feishu_doc` sink 写飞书云文档/知识库（社区 Feishu Sync 插件即此路线）。
- 失败分类：token 失效、表不存在、字段不匹配、限流(429) → `retryable` 相应设值。

## 8. 实施顺序（建议拆成独立 PR）

1. **P-Sync.1 接口与迁移**：MVP 已建 `app/sync/`，定义 base/dispatcher/registry/state，并把 WeKnora 降级为 `SYNC_SINKS=weknora` 才启用的可选 sink；processor 已接 dispatcher；items/source page 已新增通用 `sync_status` / `sync_targets`，legacy `weknora_*` 暂保留兼容。剩余：旧字段完全迁移、SQLite 旧库 migration 测试、更多 sink。
2. **P-Sync.2 飞书 sink**：实现 `feishu_bitable`，含 token 缓存、upsert 幂等、字段映射；新增 opt-in 集成测试（默认 skip，靠环境变量触发，参考现有 WeChat live test 模式）。
3. **P-Sync.3 重试与 resync**：`scripts/resync.py` + sink 级失败重投。
4. **P-Sync.4（可选）** obsidian_vault sink：frontmatter tags、按 platform/concept 分类目录、concept `[[双链]]`（对齐社区 Hermes/Obsidian 工作流）。

## 9. 非目标（明确不做）

- 不做双向同步（飞书改了不回写本地）。本地 Wiki 是单一事实源；双向同步是后续独立议题。
- 不在本层做 embedding / 向量化；向量库 sink（qdrant 等）若加，由 sink 内部决定是否自己算 embedding。
- 不改 adapter / archive / 状态机主干（除 sync 相关字段）。

## 10. 给接手 agent 的检查清单

- [x] 读 `README.md` 设计原则、`docs/ARCHITECTURE.md` 的 "Sync / Publish Layer" 一节、本文件。
- [x] 先做 P-Sync.1 MVP，默认不触碰外部 WeKnora，保证本地 Raw/Wiki 流程可独立完成。
- [x] 确认新 dispatcher 的外部引擎 ID 只出现在 `.sync/<slug>.json`，frontmatter 使用 `sync_status` / `sync_targets`；legacy `weknora_*` 字段暂保留兼容。
- [ ] 新增 sink 时：只新增 `sinks/<name>.py` + config + registry 注册 + opt-in 测试，**不得**改 processor/状态机。
- [ ] 所有 sink 失败必须可重试且幂等，单 sink 失败不拖垮整条 ingest，本地 Wiki 永不回滚。

## 11. 测试与验收清单（每阶段）

沿用项目既有测试风格：单测用 fixture，不访问真实外部服务；真实服务调用做成默认 skip、靠环境变量触发的 opt-in 集成测试（参考现有 `WECHAT_LIVE_URL`）。

**P-Sync.1（接口与迁移）必须满足：**
- 现有 `pytest` 全绿，且 WeKnora 单 sink 行为与重构前逐字节等价（同样的 source page → 同样的请求 payload）。
- 新增 `tests/test_sync_dispatcher.py`：
  - 未配置任何 sink → 全部 `skipped`，item 终态 `synced`。
  - 一个 fake sink 成功、一个 fake sink 抛异常 → outcome `partial`，item 仍 `synced`，失败 sink 在 sync-state 记 `failed + retryable`。
  - 同一 `content_hash` 二次 publish → 已存在记录返回 `unchanged`，不产生重复 external_id。
- 新增 `tests/test_sync_state.py`：`.sync/<slug>.json` 读写、external_id 不出现在 source frontmatter（断言 frontmatter 只有 `sync_status` / `sync_targets`）。
- migration：在临时 SQLite 上跑迁移脚本，断言旧 `weknora_*` 行可读、新 `sync_status` 列可写。

**P-Sync.2（飞书 sink）：**
- 单测用 mock HTTP，覆盖 create / update(命中 record_id) / unchanged / token 失效(retryable) / 429(retryable) / 字段不匹配(not retryable)。
- opt-in 集成测试 `FEISHU_LIVE=1`，对真实多维表格做一次 upsert 再重复一次，断言第二次为 `unchanged` 且表内只有一行。

**P-Sync.3（resync）：** 构造一个 `failed` 的 sync-state，跑 `scripts/resync.py --all-failed`，断言只重投失败 sink 且成功后状态翻为 `success`。

## 11. 关联文档

- AI 能力接口（LLM / 视觉 / 音频转写）：见 `docs/AI_CAPABILITY_INTERFACES.md`。其中"摘要/标签/concept 抽取"会成为 sink 输入 `WikiDocument` 的字段来源。
