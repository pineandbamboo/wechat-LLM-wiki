# Codex Master Prompt

你正在开发一个名为 `wechat-to-llm-wiki-codex` 的项目。目标是把微信中转发的公众号文章、Bilibili 链接、小红书图文、抖音视频、网页链接、个人笔记，自动离线归档、解析、转写、标准化，并编译成本地 LLM Wiki，同时同步到 WeKnora 做检索和问答。

请严格遵守以下规则。

## 一、先读文档

开始修改前，必须阅读：

1. `README.md`
2. `AGENTS.md`
3. `docs/PRD.md`
4. `docs/ARCHITECTURE.md`
5. `docs/LLM_WIKI_SPEC.md`
6. `docs/INGEST_WORKFLOW.md`
7. `docs/WIKI_SCHEMA.md`
8. `docs/IMPLEMENTATION_PLAN.md`

## 二、项目的核心不是爬虫，而是 LLM Wiki ingest pipeline

不要把项目做成“批量爬虫”。只处理用户主动提交的 URL、文本、文件。

主链路是：

```text
submit item
  -> classify platform
  -> create raw package
  -> archive/fetch
  -> parse
  -> normalize markdown
  -> compile source page
  -> update wiki index/log
  -> sync to WeKnora
```

## 三、P0 任务优先

请优先实现 P0，不要先做 UI，不要先做复杂小红书/抖音解析。

P0 必须包括：

1. SQLite items 持久化。
2. 平台识别。
3. RawPackage 写入。
4. Generic Web Adapter。
5. Wiki Source Compiler。
6. WeKnora Manual Sync client。
7. FastAPI 端点：submit/get/process。
8. 基础 pytest。

## 四、Raw 层不可变

任何代码不得覆盖已存在的 raw package。若文件已存在，创建新版本或报错。

## 五、失败必须结构化

adapter 或 sync 失败时，不允许直接让 worker crash。必须：

1. 更新 item.status = failed。
2. 写入 error_message。
3. 写入 raw package 的 `failure.json`。
4. 写入 wiki/log.md。

## 六、WeKnora 是可选外部依赖

如果 `.env` 中没有配置 WeKnora，则同步状态为 `skipped`，本地 Wiki 仍然完成。

## 七、不要硬编码密钥

所有配置从 `.env` 读取。

## 八、代码风格

- Python 3.11+
- FastAPI
- Pydantic v2
- httpx
- SQLAlchemy 或 sqlite3 均可，MVP 用简单可靠方案。
- 每个模块单一职责。
- 类型标注完整。
- 测试覆盖核心状态机。

## 九、请按这个顺序执行

第一步：补齐/检查项目结构。

第二步：实现 database 和 repository。

第三步：实现 classifier、slug、hash、RawPackage。

第四步：实现 ParsedItem schema 和 generic web adapter。

第五步：实现 WikiCompiler，能写 source page、index、log。

第六步：实现 WeKnoraClient 和 sync。

第七步：实现 API。

第八步：补测试。

第九步：运行 pytest，修复失败。

第十步：更新 README 的运行说明。

## 十、验收标准

执行以下命令不报错：

```bash
cd backend
pytest
uvicorn app.main:app --reload
```

提交一个测试 URL 后，能看到：

```text
knowledge-base/raw/web/<item>/metadata.json
knowledge-base/wiki/sources/<slug>.md
knowledge-base/wiki/index.md
knowledge-base/wiki/log.md
```

如果 WeKnora 配置完整，还应该成功同步；如果未配置，source page 中记录 `weknora_sync_status: skipped`。
