# WeChat to LLM Wiki Ingestor

把微信里的公众号文章、Bilibili 视频/专栏、小红书图文、抖音视频、普通网页链接，转成一个可离线备份、可追溯、可演化、可选发布到 WeKnora 等下游的 LLM Wiki。

本项目不是一个单纯的“爬虫”或“RAG Demo”。它的核心目标是搭建一条稳定的信息摄入管线：

```text
微信入口 / API 提交
  -> 收件箱队列
  -> 输入分流：链接 / 文件 / 文本
  -> 链接平台识别或文件类型识别
  -> 原始归档 RawPackage
  -> 正文/图文/视频/字幕/转写抽取
  -> 标准 Markdown
  -> LLM Wiki 编译：sources / concepts / entities / synthesis / QUESTIONS / log
  -> Sync / Publish Layer：可选发布到 WeKnora、飞书、Obsidian 等下游
```

## 设计原则

1. Raw 层不可变。任何外部来源一旦入库，原始文件只追加不修改。
2. Wiki 层由 LLM 维护。人类主要浏览和审阅，不直接在 Wiki 层做大量手改。
3. Outputs 必须持久化。查询、摘要、报告、幻灯片、图表必须保存到 `knowledge-base/outputs/`。
4. 矛盾必须显式标注。不同来源冲突时，记录到 `Counter Evidence`、`Contradictions`、`Confidence Notes`。
5. 每次操作必须写日志。所有 ingest、query、reflect、lint、sync 操作写入 `knowledge-base/wiki/log.md`。
6. 外部来源、个人笔记、AI 输出三者必须分层，避免“用自己的观点给自己背书”。
7. WeKnora 等下游是可选发布目标，不是唯一知识资产。本地 Markdown Wiki 是长期资产。

## 建设阶段的版本管理策略

当前仓库以工程建设为主。`knowledge-base/` 仍是默认本地运行目录，Raw、Wiki 和 Outputs 会照常写盘，但运行产物不纳入 Git。仓库只版本化代码、测试、架构/开发文档、schema 与 `knowledge-base/wiki/templates/`；开发研究和对抗审查报告放在 `docs/reports/`。

自动化测试使用临时知识库，不读取真实 `knowledge-base/`。新环境可执行 `python scripts/init_knowledge_base.py --root ./knowledge-base` 重建本地骨架。进入内容运营阶段后，再评审独立私有知识库仓库或其它版本管理方式。

## MVP 范围

第一阶段只要求跑通：

```text
POST /api/v1/items {url}
  -> 识别平台
  -> 生成 raw 包
  -> 生成 source Markdown
  -> 写入 knowledge-base/wiki/sources/
  -> 本地 Wiki 完成；可选发布到配置的 sync sink
```

MVP 优先级：

1. 普通网页 + 微信公众号文章链接。
2. Bilibili 链接：优先字幕，缺字幕再转写。
3. 小红书/抖音：先保留 URL、截图、原始 JSON、媒体占位，后续再增强解析。
4. 文件摄入：先支持 PDF/Office 等本地文件保存到 RawPackage，再用 MarkItDown 转 Markdown。
5. LLM Wiki 编译器：source 页必须稳定；concept/entity 自动提取可以先用规则占位，后续接 LLM。
6. SQLite 持久化任务状态，支持失败重试。

## 快速启动

需要 Python 3.10+（3.11+ 使用原生 `enum.StrEnum`，3.10 走 `app/compat.py` 的等价 backport）。

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

启动后打开 `http://127.0.0.1:8000/` 即是内置 Web 控制台（无需构建步骤）：提交链接/文本摄入、查看条目状态与错误、失败重试、浏览 wiki 的 sources/concepts/entities/synthesis 与 index/overview/QUESTIONS/log、「图谱」页查看文章-概念-实体关系网络（点击节点直达页面）、审阅 digest 候选并执行 plan / safe-create（合并、重命名、置信提升仍保持 plan-only，需人工确认）。

## 用 Obsidian 打开

`knowledge-base/wiki/` 本身就是一个 Obsidian 兼容 vault：在 Obsidian 中 Open folder as vault 指向该目录即可。digest 会把概念/实体候选写成 `[[slug|名称]]` 链接（未创建的候选显示为灰色 unresolved 节点，safe-create 落地后自动变实），概念页通过 `Source Evidence` 回链文章，graph view 直接可用。

建议设置：

- Graph view 过滤器填 `-path:log.md -path:index.md -path:overview.md -path:QUESTIONS.md`，隐藏系统页。
- Graph view 打开 “Existing files only” 的反向选项（显示 unresolved），能看到待 safe-create 的候选。
- 如以整个 `knowledge-base/` 为 vault，把 `raw/` 加入 Settings → Files & Links → Excluded files，避免原始归档干扰图谱。

存量旧 source 页（P-Graph.1 之前 digest 的）可一次性升级为 wikilink 格式：

```bash
python scripts/wiki_relink.py            # 全部
python scripts/wiki_relink.py <slug>     # 指定页面
```

微信公众号文章在普通抓取返回验证页时会按 `WECHAT_FETCH_STRATEGIES` 顺序 fallback。默认顺序是 `httpx,playwright_ephemeral,playwright_persistent,chrome_cdp`。macOS 会优先使用系统 Google Chrome；其他环境可在 `.env` 设置 `WECHAT_BROWSER_EXECUTABLE_PATH`，或执行 `python -m playwright install chromium` 安装浏览器运行时。

可选兜底方式：

- `WECHAT_BROWSER_PROFILE_DIR=./data/browser-profiles/wechat`：复用持久浏览器 profile。
- `WECHAT_CDP_URL=http://127.0.0.1:9222`：连接已打开的 Chrome 读取当前页面或复用用户浏览器状态。
- `payload_path`：API 提交本地保存的微信文章 HTML 文件路径，系统会直接解析该 HTML。

保存 HTML 也可以直接转 Markdown：

```bash
python scripts/parse_wechat_html.py article.html \
  --source-url "https://mp.weixin.qq.com/s/example" \
  -o article.md
```

本地 PDF 可以直接走完整 RawPackage/Wiki pipeline：

```bash
python scripts/ingest_file.py ./example.pdf --tag pdf --note "本地 PDF 测试"
```

该路径需要安装 `markitdown[pdf]`，`backend/requirements.txt` 已包含该依赖。脚本默认写入 `knowledge-base/` 和 `backend/data/app.db`；临时测试时可用 `--root` 和 `--database` 指向 `/tmp`。

本地 Markdown / 文本也可以进入同一 RawPackage/Wiki pipeline：

```bash
python scripts/ingest_file.py ./note.md --tag note --note "用户备注"
```

source page 落盘后会尝试运行 digest。digest 走 OpenAI-compatible 模型接口；默认 profile 是 DeepSeek，也可以切到 OpenRouter、OpenAI-compatible gateway、本地 vLLM/Ollama 代理等。未配置 key 时 digest 会标记为 `skipped`，source page 仍正常落盘和同步。

长文档（书籍、报告）自动走深挖模式：读取 raw 包完整全文，按章节切块并发提取（约"块数+1"次模型调用，失败自动重试一次），跨块去重合并候选并过滤单章路人式实体，最后综合出「书→章→概念」层级大纲——写入 source 页「Structure Outline」段和 `digest_outline` frontmatter，网页图谱据此渲染章节中间节点形成树形结构。阈值与规模可调：

```bash
DIGEST_CHUNK_THRESHOLD_CHARS=12000   # 超过则分块深挖
DIGEST_CHUNK_CHARS=6000              # 每块目标大小
DIGEST_MAX_CHUNKS=24                 # 分块上限（控制成本）
DIGEST_CONCURRENCY=3                 # 并发模型调用数
DIGEST_TIMEOUT_SECONDS=120           # 单次调用超时
DIGEST_MAX_OUTPUT_TOKENS=6000        # 单次输出上限
DIGEST_MAX_CANDIDATES_PER_KIND=50    # 每类候选上限
DIGEST_ENTITY_MIN_CHUNKS=2           # 实体至少出现的块数（3 块以上文档生效）
```

Sync / Publish 层默认不启用任何外部 sink，MVP 会记录 `sync_status: skipped` 并继续完成本地 Raw/Wiki 流程。需要发布到 WeKnora 时显式启用：

```bash
SYNC_SINKS=weknora
WEKNORA_BASE_URL=...
WEKNORA_API_KEY=...
WEKNORA_KNOWLEDGE_BASE_ID=...
```

每次发布状态会写入 `knowledge-base/wiki/.sync/<source-slug>.json`；source page 只保留聚合 `sync_status` / `sync_targets`，旧 `weknora_sync_status` 字段暂时保留兼容。

推荐把 key 放到本机 secret 文件，后续 GUI 可以写同一个位置。通用配置优先使用 `MODEL_API_KEY_FILE`：

```bash
mkdir -p ~/.config/wechat-LLM-wiki/secrets
printf '%s\n' '你的模型 API Key' > ~/.config/wechat-LLM-wiki/secrets/model.api_key
chmod 600 ~/.config/wechat-LLM-wiki/secrets/model.api_key
```

DeepSeek legacy 路径仍兼容：

```bash
mkdir -p ~/.config/wechat-LLM-wiki/secrets
printf '%s\n' '你的 DeepSeek API Key' > ~/.config/wechat-LLM-wiki/secrets/deepseek.api_key
chmod 600 ~/.config/wechat-LLM-wiki/secrets/deepseek.api_key
```

通用 OpenAI-compatible 配置示例：

```bash
DIGEST_PROVIDER=openai-compatible
MODEL_PROVIDER=openrouter
MODEL_API_KEY=...
MODEL_BASE_URL=https://openrouter.ai/api/v1
MODEL_NAME=openrouter/free-model
```

DeepSeek legacy 环境变量也继续可用：

```bash
DIGEST_PROVIDER=deepseek
DEEPSEEK_API_KEY=...
DEEPSEEK_BASE_URL=https://api.deepseek.com
DIGEST_MODEL=deepseek-v4-pro
```

如果想显式指定 key 文件路径：

```bash
MODEL_API_KEY_FILE=/absolute/path/model.api_key
DEEPSEEK_API_KEY_FILE=/absolute/path/to/deepseek.api_key
```

外部模型 live integration test 默认跳过，只会发送合成内容；需要本机显式开启：

```bash
RUN_MODEL_LIVE_TEST=1 pytest tests/integration/test_model_live_digest.py
```

也可以对已有 source page 手动重跑 digest：

```bash
python scripts/wiki_digest.py test.md --force
```

digest 生成结构化候选后，可以先输出 concept/entity 维护计划：

```bash
python scripts/wiki_candidates.py plan test.md
```

只创建安全的新低置信草稿页时，显式使用 safe-create 命令；merge、rename、dedup 和 confidence promotion 仍只会留在计划中，等待人工确认：

```bash
python scripts/wiki_candidates.py apply-safe-creates test.md
```

Wiki-first 查询会先读本地 Wiki，再回到 source evidence，并把答案持久化到 outputs：

```bash
python scripts/wiki_query.py "这个知识库里有哪些待审阅的 digest candidates?"
```

也可以把已有 source page 和 `wiki/QUESTIONS.md` 中的开放问题做离线关键词匹配：

```bash
python scripts/wiki_questions.py check test.md --write
```

API 也支持本地文件：

```bash
curl -X POST http://localhost:8000/ingest \
  -H 'Content-Type: application/json' \
  -d '{"payload_path":"/absolute/path/example.pdf", "note":"本地 PDF 测试", "tags":["pdf"]}'
```

提交一个链接：

```bash
curl -X POST http://localhost:8000/ingest \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://mp.weixin.qq.com/s/example", "note":"测试文章", "tags":["wechat"]}'
```

查询 item 状态：

```bash
curl http://localhost:8000/items/<item_id>
```

初始化本地知识库：

```bash
python scripts/init_knowledge_base.py --root ./knowledge-base
python scripts/wiki_lint.py --root ./knowledge-base
```

## Codex 使用方式

先打开 `prompts/CODEX_MASTER_PROMPT.md`，把里面的内容完整复制给 Codex。然后让 Codex 按 `docs/IMPLEMENTATION_PLAN.md` 的顺序实现。

最建议的第一条 Codex 指令：

```text
请先阅读 README.md、AGENTS.md、docs/ARCHITECTURE.md、docs/IMPLEMENTATION_PLAN.md，然后实现 P0 任务：SQLite 持久化、ingest 状态机、RawPackage 写入、source page 编译、WeKnora manual sync 的最小闭环。不要先做 UI，也不要先做复杂爬虫。
```

## 目录说明

```text
backend/                         FastAPI 后端
backend/app/adapters/            平台解析器
backend/app/wiki/                LLM Wiki 编译器、schema、lint
backend/app/sync/                可选 Sync / Publish sinks
backend/app/ingest/              ingest 状态机、任务调度、RawPackage 生成
knowledge-base/                  本地 LLM Wiki 运行目录（产物默认不纳入 Git）
prompts/                         给 Codex / LLM 的开发提示词
scripts/                         初始化、lint、reflect、批处理脚本
infra/                           docker-compose 等部署文件
docs/                            详细设计文档与工程报告
```

## 重要文档阅读顺序

1. `AGENTS.md`
2. `docs/PRD.md`
3. `docs/ARCHITECTURE.md`
4. `docs/LLM_WIKI_SPEC.md`
5. `docs/INGEST_WORKFLOW.md`
6. `docs/WIKI_SCHEMA.md`
7. `docs/IMPLEMENTATION_PLAN.md`
8. `docs/PROGRESS.md`
9. `docs/SYNC_LAYER_REDESIGN.md`（同步层模块化设计，重构中）
10. `docs/AI_CAPABILITY_INTERFACES.md`（LLM/视觉/ASR 接口设计，重构中）
11. `prompts/CODEX_MASTER_PROMPT.md`
