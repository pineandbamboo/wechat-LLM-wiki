# AI Capability Interfaces — LLM / Vision / ASR

Status: **Partially implemented for digest LLM.** Digest now uses a provider-neutral OpenAI-compatible model API with DeepSeek as the default profile. The broader `backend/app/ai/` provider skeleton is still design-only.
Last updated: 2026-06-26
Owner of design: architecture refactor (claude/modular-sync-layer-design)

## 0. 目的

梳理整条管线里**哪里需要用到 LLM、视觉(OCR/图像理解)、音频转写(ASR)** 接口，并把这三类能力设计成**与 sink 同构的可插拔 provider**：local-first 默认、远程/付费能力必须显式开启、AI 产物必须与外部来源严格分层。

与 sync 层呼应：这里产出的"摘要 / 标签 / concept"会成为 `WikiDocument` 的字段，再由 sync 层发布到各 sink。

## 1. 设计原则

1. **可选且可插拔**：所有 AI 能力都是 optional provider。未配置时，对应字段留空或走规则占位，管线不报错（与现状 concept 规则占位一致）。
2. **Local-first，远程显式开启**：默认本地/开源（whisper、FunASR、本地 OCR、本地小模型）。Azure Document Intelligence、云端 LLM、LLM vision、付费 ASR 等远程能力必须显式配置才启用（沿用 `docs/ARCHITECTURE.md` Adapter Layer 既定边界）。
3. **AI 产物必须标注来源**：AI 生成的摘要/标签/concept/转写不得与外部原文混在一起冒充"原始来源"（README 原则 6：外部来源、个人笔记、AI 输出三者分层）。所有 AI 字段带 `generated_by` 和 `model` 标记。
4. **幂等与可重算**：AI 产物按 `content_hash + provider + model` 缓存，原文不变不重复花钱/算力。
5. **失败降级**：AI 调用失败不阻塞 ingest——退回规则占位 + warning，本地 source page 仍落盘。

## 2. 三类能力的 provider 接口

放在 `backend/app/ai/`，与 `app/sync/` 平行：

```text
backend/app/ai/
  __init__.py
  base.py          # LLMProvider / VisionProvider / TranscriptionProvider Protocol
  registry.py      # name -> provider 工厂，从 config 构造
  llm/
    null.py        # 规则占位/直接返回空，默认
    openai_compatible.py   # 任意 OpenAI 兼容端点（含本地 ollama/vLLM）
  vision/
    null.py
    local_ocr.py   # tesseract/paddleocr 等本地 OCR
    llm_vision.py  # 走 LLMProvider 的多模态端点（显式开启）
  asr/
    null.py
    faster_whisper.py
    funasr.py
```

接口签名（实现者按此写）：

```python
class LLMProvider(Protocol):
    name: str
    def configured(self) -> bool: ...
    async def complete(self, prompt: str, *, system: str | None = None,
                       schema: dict | None = None) -> LLMResult: ...   # schema -> 结构化输出

class VisionProvider(Protocol):
    name: str
    def configured(self) -> bool: ...
    async def ocr(self, image_path: Path) -> str: ...               # 图 -> 文本
    async def describe(self, image_path: Path) -> str: ...          # 图 -> 描述/caption（可选）

class TranscriptionProvider(Protocol):
    name: str
    def configured(self) -> bool: ...
    async def transcribe(self, media_path: Path, *, lang: str | None = None) -> Transcript: ...
```

`*Result` 统一带 `provider`、`model`、`warnings`，便于写进 provenance。

## 3. 管线各环节的 AI 需求清单

> 图例：● 必需该能力才能完成；○ 可选增强；— 不需要。

| 管线环节 | LLM | 视觉/OCR | ASR | 说明 |
|---------|:---:|:-------:|:---:|------|
| 普通网页 / 微信文章 正文抽取 | — | ○ | — | 抽取本身用规则(trafilatura等)；正文内**图片含文字**时可选 OCR 补全 |
| Bilibili —— **有**字幕 | — | — | — | 直接取字幕，无需 AI |
| Bilibili —— **无**字幕 | ○ | — | ● | **ASR 转写**音频；转写后可选 LLM 清洗/分段 |
| 抖音视频 | ○ | ○ | ● | **ASR 转写**口播；封面/字幕烧录帧可选 OCR；可选关键帧描述 |
| 小红书图文 | ○ | ● | — | 内容主要在图片里，**需 OCR** 提取图中文字；可选 LLM 整理 |
| 文件摄入 —— 文本型 PDF/DOCX | — | — | — | MarkItDown 直接转，无需 AI |
| 文件摄入 —— **扫描/图片型** PDF、图片文件 | — | ● | — | **需 OCR**（本地优先；Azure DI / LLM vision 显式开启） |
| 文件摄入 —— 音频/视频文件 | ○ | — | ● | **ASR 转写** |
| 文章/视频内嵌图片的 alt/caption | — | ○ | — | 可选：vision 生成图片描述，利于检索与无障碍 |
| Normalization —— 标题清洗 | ○ | — | — | 可选：LLM 规整脏标题（解决 weknora_sync 里的 title TODO） |
| LLM Wiki —— **摘要/abstract** | ● | — | — | source page 与飞书 sink 的"摘要"字段来源 |
| LLM Wiki —— **标签 tags / 分类** | ● | — | — | Obsidian 分类目录、飞书 tags、检索过滤 |
| LLM Wiki —— **concept / entity 抽取** (P2.1) | ● | — | — | P2-Digest core 已能产出低置信 candidates；下一步是结构化 candidate lifecycle 和 dry-run planner |
| LLM Wiki —— concept **自动双链** | ○ | — | — | 基于抽取出的 concept 生成 `[[双链]]`（对齐社区 Obsidian 工作流） |
| QUESTIONS 匹配 (P2.2) | ○ | — | — | 关键词可先行；LLM 判定相关性更准 |
| 矛盾/反证检测 (Contradictions) | ○ | — | — | 可选：LLM 跨 source 找冲突，写入 Counter Evidence |
| Reflect 报告 (P2.4) | ● | — | — | 生成综述/报告需 LLM |
| 长文档结构树 / 页范围摘要 | ○ | ○ | — | PageIndex-style artifact；本地解析优先，云 OCR/parser 显式开启，供 digest/query 定位证据 |
| 翻译（非中文来源） | ○ | — | — | 可选 |

### 3.1 三句话总结需求集中点

- **ASR 必需**的就三处：B 站无字幕、抖音、音视频文件。对应既有 `P4.3 Transcriber`（faster-whisper / FunASR）。
- **视觉/OCR 必需**的两处：小红书图文、扫描/图片型 PDF 与图片文件。其余图片 OCR/描述都是可选增强。
- **LLM 必需**的集中在 **Wiki 编译与增强**：摘要、标签、concept/entity candidates、planner、Reflect 报告。对应既有 `P2.1 / P2.2 / P2.4`。其余（标题清洗、双链、矛盾检测、翻译）为可选。

## 4. provenance / 分层（关键合规要求）

AI 产物落地时必须可区分。约定：

- source page frontmatter 增加 `ai_enrichment` 段，记录哪些字段是 AI 生成、用了什么 model：
  ```yaml
  ai_enrichment:
    summary:   {generated_by: llm, model: "qwen2.5-7b", at: "2026-06-26T10:00:00Z"}
    tags:      {generated_by: llm, model: "qwen2.5-7b"}
    concepts:  {generated_by: llm, model: "qwen2.5-7b"}
    transcript:{generated_by: asr, model: "faster-whisper-medium"}
    ocr_text:  {generated_by: vision, model: "paddleocr"}
  ```
- 转写文本、OCR 文本属于"对原始媒体的机器还原"，放在 source 正文的独立小节（如 `## Transcript (ASR)` / `## OCR Text`），并标注非人工核对。
- LLM 摘要/标签/concept 属于"AI 二次加工"，与原文小节分开，便于人类审阅（README 原则：不能用自己的 AI 输出给自己背书）。

## 5. 配置（与 sync 层同风格）

```bash
# 各能力选用的 provider；留空或 null = 关闭（走规则占位/跳过）
AI_LLM_PROVIDER=            # 例: openai_compatible / null
AI_VISION_PROVIDER=        # 例: local_ocr / llm_vision / null
AI_ASR_PROVIDER=           # 例: faster_whisper / funasr / null

# Digest LLM（OpenAI-compatible，含 OpenRouter / 本地 vLLM / Ollama proxy）
DIGEST_PROVIDER=openai-compatible
MODEL_PROVIDER=openrouter
MODEL_BASE_URL=https://openrouter.ai/api/v1
MODEL_API_KEY=
MODEL_NAME=openrouter/free-model

# DeepSeek legacy profile remains supported.
DIGEST_PROVIDER=deepseek
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DIGEST_MODEL=deepseek-v4-pro

# ASR
AI_ASR_MODEL=faster-whisper-medium
AI_ASR_DEVICE=cpu

# Vision / OCR
AI_OCR_ENGINE=paddleocr
```

`registry.py` 按这些变量构造 provider；未配置 → `configured()` False → 该环节降级。

## 6. 实施顺序（对齐既有 PLAN，可独立 PR）

1. **P-AI.1 provider 骨架**：建 `app/ai/`，定义三个 Protocol + registry + 全 `null` 实现。各调用点改成"有 provider 用之，否则占位"。不引入任何模型依赖。**验收：pytest 全绿，行为与现状一致。**
2. **P-AI.2 ASR**（对应 P4.3）：faster-whisper/FunASR，接 B 站无字幕 / 抖音 / 音视频文件。opt-in 测试。
3. **P-AI.3 LLM 增强**（对应 P2.1/P2.2/P2.4）：摘要、标签、concept/entity candidates、candidate planner、QUESTIONS 匹配、Reflect。结构化输出走 `schema`，merge/rename/dedup 只生成 plan。
4. **P-AI.4 视觉/OCR**：本地 OCR 接小红书图文与扫描 PDF；`llm_vision` / Azure DI 作为显式开启的高质量选项。

## 7. 非目标

- 不把 AI 设为默认强依赖；无 GPU / 无 key 环境必须能跑通（全 null）。
- 不让 MarkItDown 直接抓 URL 或自带远程 OCR 作为默认（沿用 Adapter Layer 边界）。
- 本文档只定义接口与落点，不锁定具体模型选型。

## 8. 关联文档

- 同步层：`docs/SYNC_LAYER_REDESIGN.md`（本层产出的 summary/tags/concepts 是其 `WikiDocument` 输入）。
- 既有阶段：`docs/IMPLEMENTATION_PLAN.md` 的 P2（Wiki 增强）与 P4.3（Transcriber）。
