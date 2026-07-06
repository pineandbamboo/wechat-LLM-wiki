---
type: source
title: 拆解开源知识库OpenKB：Karpathy的wiki 理念，如何被PageIndex做成无向量知识库
slug: chai-jie-kai-yuan-zhi-shi-ku-openkb-karpathyde-wiki-li-nian-ru-he-bei-pageindexz
platform: wechat_article
source_url: https://mp.weixin.qq.com/s/1OdB_Q5-hGSrekq3QhEIeg
canonical_source: https://mp.weixin.qq.com/s/1OdB_Q5-hGSrekq3QhEIeg?nwr_flag=1#wechat_redirect
author: null
publisher: 小码AI笔记
published_at: '2026-06-29'
collected_at: '2026-07-03T00:22:15.886712+00:00'
language: zh-CN
media_type: article
raw_path: /Users/yuxiang/Documents/wechat-LLM-wiki/knowledge-base/raw/wechat_article/20260703-002212-wechat_article-https-mp-weixin-qq-com-s-1odb-q5-hgs-60cc45ea
raw_package_path: /Users/yuxiang/Documents/wechat-LLM-wiki/knowledge-base/raw/wechat_article/20260703-002212-wechat_article-https-mp-weixin-qq-com-s-1odb-q5-hgs-60cc45ea
raw_sha256: deeb80ab317b225e250f27801a61ce30dc6f8ee999b808d200878b4fa5f2b0ef
content_sha256: 93921f5a0432a2a81611217f9852dd6e28e5d8dd549c9f2317f175360b37187e
source_type: wechat_article
processed: true
parsing_status: partial
weknora_sync_status: skipped
weknora_knowledge_id: null
confidence: low
tags:
- source
- platform/wechat_article
- openkb
- karpathy
- wiki
- knowledge-base
- pageindex
- vector-free
- rag-alternative
graph-excluded: false
generated_by: llm
digest_status: success
digest_model: deepseek-v4-pro
digest_content_sha256: 097595515e84579330efb7b23078e19a7b5ff90d0536d9ab07cfa2fc6ff084f9
digest_generated_at: '2026-07-06T03:27:35.034007+00:00'
digest_warnings: []
ai_enrichment:
  digest:
    generated_by: llm
    provider: digest
    model: deepseek-v4-pro
    at: '2026-07-06T03:27:35.034007+00:00'
    candidate_count: 6
digest_candidates:
- id: chai-jie-kai-yuan-zhi-shi-ku-openkb-karpathyde-wiki-li-nian-ru-he-bei-pageindexz:C1
  kind: concept
  name: Wiki-type knowledge organization
  description: A knowledge organization approach where content is compiled into structured
    wiki pages (summary, concept, entity) for efficient retrieval, leveraging LLMs
    for maintenance.
  evidence:
  - E6
  - E7
  confidence: low
  matched_slug: null
  proposed_action: create_concept
  review_status: candidate
  generated_by: llm
  model: deepseek-v4-pro
  content_sha256: 097595515e84579330efb7b23078e19a7b5ff90d0536d9ab07cfa2fc6ff084f9
  external_fact_support: true
- id: chai-jie-kai-yuan-zhi-shi-ku-openkb-karpathyde-wiki-li-nian-ru-he-bei-pageindexz:C2
  kind: concept
  name: Two-stage retrieval with wiki fallback
  description: A retrieval method that first queries pre-compiled wiki pages and only
    falls back to original documents if the wiki content is insufficient.
  evidence:
  - E6
  confidence: low
  matched_slug: null
  proposed_action: create_concept
  review_status: candidate
  generated_by: llm
  model: deepseek-v4-pro
  content_sha256: 097595515e84579330efb7b23078e19a7b5ff90d0536d9ab07cfa2fc6ff084f9
  external_fact_support: true
- id: chai-jie-kai-yuan-zhi-shi-ku-openkb-karpathyde-wiki-li-nian-ru-he-bei-pageindexz:E1
  kind: entity
  name: OpenKB
  description: An open-source knowledge base project by VectifyAI that implements
    Karpathy's wiki idea using PageIndex, providing a non-vector knowledge base.
  evidence:
  - E2
  - E6
  confidence: low
  matched_slug: null
  proposed_action: create_entity
  review_status: candidate
  generated_by: llm
  model: deepseek-v4-pro
  content_sha256: 097595515e84579330efb7b23078e19a7b5ff90d0536d9ab07cfa2fc6ff084f9
  external_fact_support: true
- id: chai-jie-kai-yuan-zhi-shi-ku-openkb-karpathyde-wiki-li-nian-ru-he-bei-pageindexz:E2
  kind: entity
  name: PageIndex
  description: An open-source project by VectifyAI used for parsing PDF documents,
    creating chapter trees, and performing page-range retrieval.
  evidence:
  - E6
  confidence: low
  matched_slug: null
  proposed_action: create_entity
  review_status: candidate
  generated_by: llm
  model: deepseek-v4-pro
  content_sha256: 097595515e84579330efb7b23078e19a7b5ff90d0536d9ab07cfa2fc6ff084f9
  external_fact_support: true
- id: chai-jie-kai-yuan-zhi-shi-ku-openkb-karpathyde-wiki-li-nian-ru-he-bei-pageindexz:E3
  kind: entity
  name: VectifyAI
  description: The AI company that open-sourced OpenKB and PageIndex.
  evidence:
  - E6
  confidence: low
  matched_slug: null
  proposed_action: create_entity
  review_status: candidate
  generated_by: llm
  model: deepseek-v4-pro
  content_sha256: 097595515e84579330efb7b23078e19a7b5ff90d0536d9ab07cfa2fc6ff084f9
  external_fact_support: true
- id: chai-jie-kai-yuan-zhi-shi-ku-openkb-karpathyde-wiki-li-nian-ru-he-bei-pageindexz:E4
  kind: entity
  name: Karpathy
  description: Andrej Karpathy, known for his wiki idea where LLMs maintain wiki pages.
  evidence:
  - E7
  confidence: low
  matched_slug: null
  proposed_action: create_entity
  review_status: candidate
  generated_by: llm
  model: deepseek-v4-pro
  content_sha256: 097595515e84579330efb7b23078e19a7b5ff90d0536d9ab07cfa2fc6ff084f9
  external_fact_support: true
---
# 拆解开源知识库OpenKB：Karpathy的wiki 理念，如何被PageIndex做成无向量知识库

## Summary

OpenKB implements Karpathy's wiki-like knowledge organization by integrating PageIndex to parse PDFs, build chapter trees, and compile content into summary, concept, and entity wiki pages. It uses a two-stage retrieval: first from these wiki pages, then falling back to original documents, representing a non-vector alternative to traditional RAG.

## Key Points

- OpenKB integrates PageIndex to parse PDFs, create chapter trees, and compile content into wiki pages (summary, concept, entity). (evidence: E6)
- The approach follows Karpathy's idea that LLMs are well-suited for maintaining wikis, as they don't find it boring and can update cross-references and multiple files. (evidence: E7, E8)
- In AI Q&A recall, OpenKB first reads the wiki layer and falls back to original materials if necessary. (evidence: E6)
- OpenKB represents a different path from traditional RAG (vector-based retrieval). (evidence: E5)

## Source Metadata

- Platform: `wechat_article`
- Source URL: https://mp.weixin.qq.com/s/1OdB_Q5-hGSrekq3QhEIeg
- Author: Unknown
- Publisher: 小码AI笔记
- Published At: 2026-06-29
- Collected At: 2026-07-03T00:22:15.886712+00:00
- Raw Path: `/Users/yuxiang/Documents/wechat-LLM-wiki/knowledge-base/raw/wechat_article/20260703-002212-wechat_article-https-mp-weixin-qq-com-s-1odb-q5-hgs-60cc45ea`

## Extracted Content

---
source_type: wechat_official_account
title: 拆解开源知识库OpenKB：Karpathy的wiki 理念，如何被PageIndex做成无向量知识库
account_name: 小码AI笔记
author: null
publish_time: 2026年6月29日 20:42
source_url: https://mp.weixin.qq.com/s/1OdB_Q5-hGSrekq3QhEIeg
fetched_at: '2026-07-03T00:22:15.886712+00:00'
content_hash: 93921f5a0432a2a81611217f9852dd6e28e5d8dd549c9f2317f175360b37187e
extraction_status: success
warnings:
- 图片保留微信公众号原始 URL，可能存在防盗链、过期或权限风险。
---

# 拆解开源知识库OpenKB：Karpathy的wiki 理念，如何被PageIndex做成无向量知识库

![](https://mmbiz.qpic.cn/sz_mmbiz_png/BibWcHmNCicv7G3gn8RTG9xyMichym8CDwAdDouIdoOMmxuxHQ2iablg9GVtt0XcaMHT590xLcmD8bF4tqYVGJvIhQMKoSYBicujcz1s4SvSTGWQ/640?wx_fmt=png&from=appmsg#imgIndex=0)

一句话判断

OpenKB把Karpathy的Wiki型知识组织思路落成了一条可运行的开源链路，和传统RAG走的是完全不同的路。

最近VectifyAI开源了一个知识库项目OpenKB，核心逻辑和Karpathy之前提到的Wiki型知识组织思路很接近。它集成了同样是VectifyAI的开源项目PageIndex，用它解析PDF长文档、做章节树和页范围检索，再把内容编译成摘要页（summary）、概念页（concept）、实体页（entity）等Wiki页面。在AI问答召回的时候先读这层Wiki，内容不足的时候再回到原始资料。

Karpathy在他的LLM Wiki那篇笔记里写过一句很关键的话：LLM不会觉得维护Wiki很无聊，也不会忘记更新交叉引用，一次还能改掉十几个文件。人类最不擅长的那些文档维护杂务，正好是LLM最擅长的部分。

OpenKB项目做的，就是把Karpathy的这个思路落成了一条可运行的Wiki知识库。

## 它和传统RAG知识库有什么不同

传统RAG的主线通常是：

1、文档先切成小块

2、再做向量嵌入（embedding）

3、问答时候，召回一批相似片段

4、把这些片段塞给模型生成答案

![](https://mmbiz.qpic.cn/sz_mmbiz_png/BibWcHmNCicv47yTU5qXwVVscdFoj43AkFwicU7rtSbnBUIlqzCp9uuPaaicTkaWJ4YLWt3hbbv3PZiaA6kUMibcr47uia2epduNs0hkwicBBfRzx9g/640?wx_fmt=png&from=appmsg#imgIndex=1)

OpenKB不是这种逻辑。它是另一种处理管道：

1、先把文档导进来

2、长文档先建树，短文档先转成Markdown文本

3、把内容编成摘要页、概念页、实体页这些Wiki页面

4、查询时先读Wiki，不够再回原文补细节

![](https://mmbiz.qpic.cn/sz_mmbiz_png/BibWcHmNCicv4w1wyIRTXWjiabzMWCTVvlkTWXQge9gqiaT0oe4BQO4Rg1gchAI2lkNhrUjWVos1ApZBicXuhEM29PbuCBF0emJWhtGNklyYyQEc/640?wx_fmt=png&from=appmsg#imgIndex=2)

所以它不是把知识留到提问时召回再临时拼接入上下文，而是在开始的导入阶段先整理一遍。

这里有一个缺点：导入时候需要强依赖LLM进行树的构建，所以质量和LLM能力强依赖。

## OpenKB和PageIndex分别做什么

PageIndex处理的是长PDF：

1、先找目录、章节和页范围

2、把整份文档组织成一棵树

3、查询时先看树，再决定去哪些页取证据

OpenKB上层知识库：

1、接收文件、目录和链接

2、把输入转成Markdown文本或者树结构（依赖PageIndex/LLM）

3、生成摘要页、概念页、实体页、索引页和日志（依赖LLM）

4、再把这些页面交给查询、聊天、技能生成、演示文稿这些能力去使用

OpenKB是基于PageIndex的上层应用。

## 快速安装使用

如果只是想先跑起来，其实就这几步：

bash

pip install openkb

mkdir my-kb && cd my-kb

openkb init

openkb add paper.pdf

openkb query "What are the main findings?"

openkb chat

开始前需要先配置模型。openkb init会把配置写入.openkb/config.yaml，模型名按LiteLLM格式填，同目录需要有.env，最少配置一个LLM_API_KEY=...。如果要接VectifyAI云端的复杂PDF处理能力，再额外加PAGEINDEX_API_KEY=...。

常用命令：

• openkb init：初始化知识库目录

• openkb add：导入文件、目录或URL

• openkb query：一次性提问

• openkb chat：多轮聊天

• openkb list / openkb status：查看知识库状态

• openkb watch：监听raw/目录，自动编译新文件

真正的文档写入入口其实是openkb add。系统会判断摄入文档的输入类型、文档长短、转换链路，以及后面该更新哪些Wiki页面。

## 关于PageIndex

PageIndex用来解析长PDF文档、构建目录树，它自身就是一套索引、检索引擎，不适合作为SDK使用，使用方式：

bash

git clone https://github.com/VectifyAI/PageIndex.git

cd PageIndex

pip3 install --upgrade -r requirements.txt

OPENAI_API_KEY=your_openai_key_here

python3 run_pageindex.py --pdf_path /path/to/your/document.pdf

PageIndex的输出产物是JSON树结构文件。树里带标题层级、页范围、节点摘要和文档摘要。后面的智能体问答等任务中可以直接读这棵目录树，也可以把结果接回OpenKB。

### Node.js / TypeScript的SDK实现

我参考官方仓库的核心业务逻辑实现了Node.js / TypeScript版本的SDK，可以接入TS技术栈的项目中。实现思路和官方的python版本一致，但接口和工程组织完全不同，这个版本是纯SDK抽象实现，不是CLI应用，适合作为npm包集成使用：

bash

npm i @fastrag/pageindex

主入口是pageIndex()和mdToTree()，另外拆了两个子路径：

• @fastrag/pageindex/vector：树结果向量增强、分块、索引、搜索

• @fastrag/pageindex/retrieval：文档注册、树搜索、混合检索、自托管retrieval层

TypeScript版把LLM、文档解析等运行时完全抽象，你可以接入任意模型和文档解析器，比如MinerU等，暴露的接口为LlmProvider、DocumentParser、VectorStore、Embedder等运行时。我另外把向量增强和混合检索显式拆成了独立层，适合多文档和服务端工程接入。

## OpenKB在文档导入以后的处理路径

OpenKB本地支持的输入文档：PDF、Markdown、Word文档、PowerPoint、Excel表格、HTML页面、TXT文本、CSV，也支持网页链接。

分叉主要在这里：

1、Markdown文本基本直接进后续流程

2、短PDF用pymupdf抽文本块和图片块，再拼成Markdown文本（对复杂PDF无能为力）

3、docx、pptx、xlsx、html这类文件主要交给MarkItDown转成Markdown文本，再把嵌入图片拆出来另存

4、链接如果是网页，就用trafilatura抽正文；如果远端返回的是PDF，就先下载到本地，再按PDF处理

5、PDF长度超过阈值就单独分流到PageIndex处理，默认是20页

注意，这里没有一条类似传统RAG的"先分块再进库"的总流水线。短文档先统一成Markdown文本，长文档先统一成树结构。

导入后，原始输入进入raw/或source/目录，短文档整理成Markdown文本，长文档落成逐页JSON文件和树摘要，后面的编译流程再决定要更新哪些摘要页、概念页、实体页、索引页和日志。

## PageIndex怎么处理长PDF

1、先按页抽文本

2、看前几页里有没有目录

3、有目录就把目录转成层级结构，再对齐真实物理页码；没有目录，就从正文里生成一套层级结构

4、每个节点会记录标题、节点ID、起止页范围、摘要这些信息

5、查询时先读树，再去对应页范围取内容

这套结构不是为了喂向量库，而是为了让模型先读目录树，再决定往哪一段页范围继续下钻。

这里不是完全不切分，而是按章节边界递归下钻。某个章节节点如果覆盖页数和词元量都太大，代码会继续往下拆。它的主索引单元不是固定分块，而是树节点和页范围。

## 本地开源版的边界在PDF解析层

问题也在这。PageIndex本地开源链路更接近PyPDF2这一类基础文本抽取。原生文本PDF问题不大，阅读顺序比较规整的文档也还可以。到了扫描件、多栏论文、复杂表格、公式密集、跨栏版面这些场景，基础抽取精度就不算稳了。

更强的光学字符识别（OCR）、复杂PDF处理和更快的结构生成，走的是PageIndex Cloud这条能力线，不在当前本地开源链路里。

对应到实际使用上，这套方案更适合两种输入：一类是本身就干净的原生文档，另一类是前面已经做过专业解析的文档。遇到扫描件、图表密集PDF、公式和表格很多的材料，前面最好接MinerU这类专业解析器，或者直接用官方云能力。前面的抽取一旦歪掉，后面的树和Wiki基本也很难稳。

## OpenKB怎么把文档编译成Wiki

文档进来以后，OpenKB干的不是"存起来等检索"，而是继续编Wiki。大概分两步。

![](https://mmbiz.qpic.cn/sz_mmbiz_png/BibWcHmNCicv64Q7rLk4FibNEvZcejic8Eic6c0QGZf6c0liapB7QHnGDEGapDqubrMlaYjt7dCRUQy6Y7icMmQPmWNkDxqMMiaibUMhRxibVnUkDiaIQA/640?wx_fmt=png&from=appmsg#imgIndex=3)

1、先给单篇文档落source和摘要页。长文档路径里，至少会生成wiki/sources/<doc>.json和wiki/summaries/<doc>.md。前者保存逐页内容，后者保存树结构和文档摘要

2、再把新内容并进现有Wiki。编译流程会生成摘要页，读取现有概念页和实体页，决定哪些页面要新建、哪些页面要更新，再回写交叉链接、索引页和日志

所以新文档进来以后，不一定只是多一个摘要页，它还可能把已有概念页、实体页和索引页一起改掉。

如果把这一步拆开看，就是先拿新文档生成一份局部摘要，再和现有知识页做比对，然后决定哪些主题和对象值得沉淀，最后把页面之间的链接补回去。这一步更像在改Wiki，不像传统RAG那样只是多了一批可召回片段。

## 摘要页、概念页、实体页各自干什么

1、摘要页（summary）负责单文档压缩。短文档路径里，模型直接看全文生成摘要。长文档路径里，模型先看PageIndex产出的结构化摘要，再往下继续处理

2、概念页（concept）负责跨文档主题。抽象主题、机制、方法、模式这类内容，会被沉淀成概念页，而不是每次都只留在单篇文档里

3、实体页（entity）负责具体命名对象。人、组织、地点、产品、作品、事件这类对象，不是看见一次就开页，只有对当前文档足够核心、或者后面大概率会重复出现的对象，才值得单独沉淀

## 查询时先读哪一层

查询时一般按这个顺序走：

1、先读index.md

2、再读相关摘要页、概念页和实体页

3、这些还不够，再回原始文档取证据

4、如果原始文档是长PDF，就按页范围调用get_page_content，不是把整篇PDF一把拉进上下文

原文在这里更像证据层，不是第一跳。

如果问题问的是抽象主题，系统往往会先停在概念页这一层；如果问题问的是具体对象，实体页往往会更早介入。只有页面层解释不了的细节，才需要回源文档取证。

## 适用场景和边界

1、本地开源版更适合个人知识库、研究资料库、小规模团队知识库，不太像能直接拿去做大型企业RAG的成品

2、它的短板主要在文档解析，尤其是复杂PDF：扫描件、图表、公式、表格、多栏版面，都不是它最稳的输入

3、如果场景里是数万、百万级文档，光有单文档树还不够，还得再补一层语料库级检索和治理系统

前两条来自当前OpenKB开源仓库本身。第三条要单独说明一下：这不是说这条路线天然做不大，而是当前开源版还没把那一层放出来。PageIndex团队在2026年5月3日发布的《PageIndex File System》里，给出的企业级扩展路径，是在单文档树之上再加一层语料库树（corpus tree）/文件系统树（file-system tree），再用虚拟节点、按查询动态组织层级，以及动态展平（dynamic flattening）去处理百万级文档检索。但这套能力目前属于企业版/云端路线，不在现在这个OpenKB开源仓库里。

## 结论

所以更适合把OpenKB看成一个很有意思的开源样板。它把一条不同于传统RAG的路线先跑通了：长PDF先做树索引，知识再编成Wiki，查询先读Wiki，再回原文取证。

如果目标是个人知识库、论文和报告的长期积累，这条路是成立的。如果目标是一套开箱即用的大型企业知识库，当前开源版还差复杂文档解析、语料库级检索、权限和治理这几层。

## GitHub地址

OpenKB：https://github.com/VectifyAI/OpenKB

PageIndex：https://github.com/VectifyAI/PageIndex


## Transcript

无。

## Images / Assets

- https://mmbiz.qpic.cn/sz_mmbiz_png/BibWcHmNCicv7G3gn8RTG9xyMichym8CDwAdDouIdoOMmxuxHQ2iablg9GVtt0XcaMHT590xLcmD8bF4tqYVGJvIhQMKoSYBicujcz1s4SvSTGWQ/640?wx_fmt=png&from=appmsg#imgIndex=0
- https://mmbiz.qpic.cn/sz_mmbiz_png/BibWcHmNCicv47yTU5qXwVVscdFoj43AkFwicU7rtSbnBUIlqzCp9uuPaaicTkaWJ4YLWt3hbbv3PZiaA6kUMibcr47uia2epduNs0hkwicBBfRzx9g/640?wx_fmt=png&from=appmsg#imgIndex=1
- https://mmbiz.qpic.cn/sz_mmbiz_png/BibWcHmNCicv4w1wyIRTXWjiabzMWCTVvlkTWXQge9gqiaT0oe4BQO4Rg1gchAI2lkNhrUjWVos1ApZBicXuhEM29PbuCBF0emJWhtGNklyYyQEc/640?wx_fmt=png&from=appmsg#imgIndex=2
- https://mmbiz.qpic.cn/sz_mmbiz_png/BibWcHmNCicv64Q7rLk4FibNEvZcejic8Eic6c0QGZf6c0liapB7QHnGDEGapDqubrMlaYjt7dCRUQy6Y7icMmQPmWNkDxqMMiaibUMhRxibVnUkDiaIQA/640?wx_fmt=png&from=appmsg#imgIndex=3

## Concepts Extracted

- [[wiki-type-knowledge-organization|Wiki-type knowledge organization]] (candidate, confidence: low) - A knowledge organization approach where content is compiled into structured wiki pages (summary, concept, entity) for efficient retrieval, leveraging LLMs for maintenance. (evidence: E6, E7)
- [[two-stage-retrieval-with-wiki-fallback|Two-stage retrieval with wiki fallback]] (candidate, confidence: low) - A retrieval method that first queries pre-compiled wiki pages and only falls back to original documents if the wiki content is insufficient. (evidence: E6)

## Entities Extracted

- [[openkb|OpenKB]] (candidate, confidence: low) - An open-source knowledge base project by VectifyAI that implements Karpathy's wiki idea using PageIndex, providing a non-vector knowledge base. (evidence: E2, E6)
- [[pageindex|PageIndex]] (candidate, confidence: low) - An open-source project by VectifyAI used for parsing PDF documents, creating chapter trees, and performing page-range retrieval. (evidence: E6)
- [[vectifyai|VectifyAI]] (candidate, confidence: low) - The AI company that open-sourced OpenKB and PageIndex. (evidence: E6)
- [[karpathy|Karpathy]] (candidate, confidence: low) - Andrej Karpathy, known for his wiki idea where LLMs maintain wiki pages. (evidence: E7)

## Evidence

- E1 [Extracted Content] --- source_type: wechat_official_account title: 拆解开源知识库OpenKB：Karpathy的wiki 理念，如何被PageIndex做成无向量知识库 account_name: 小码AI笔记 author: null publish_time: 2026年6月29日 20:42 source_url: https://mp.weixin.qq.com/s/1OdB_Q5-hGSrekq3QhEIeg fetched_at: '2026-07-03T00:22:15.886712+00:00' content_hash: 93921f5a0432a2a81611217f9852dd6e28e5d8dd549c9f2317f175360b37187e extraction_status: success warnings: - 图片保留微信公众号原始 URL，可能存在防盗链、过期或权限风险。 ---
- E2 [Extracted Content] # 拆解开源知识库OpenKB：Karpathy的wiki 理念，如何被PageIndex做成无向量知识库
- E3 [Extracted Content] ![](https://mmbiz.qpic.cn/sz_mmbiz_png/BibWcHmNCicv7G3gn8RTG9xyMichym8CDwAdDouIdoOMmxuxHQ2iablg9GVtt0XcaMHT590xLcmD8bF4tqYVGJvIhQMKoSYBicujcz1s4SvSTGWQ/640?wx_fmt=png&from=appmsg#imgIndex=0)
- E4 [Extracted Content] 一句话判断
- E5 [Extracted Content] OpenKB把Karpathy的Wiki型知识组织思路落成了一条可运行的开源链路，和传统RAG走的是完全不同的路。
- E6 [Extracted Content] 最近VectifyAI开源了一个知识库项目OpenKB，核心逻辑和Karpathy之前提到的Wiki型知识组织思路很接近。它集成了同样是VectifyAI的开源项目PageIndex，用它解析PDF长文档、做章节树和页范围检索，再把内容编译成摘要页（summary）、概念页（concept）、实体页（entity）等Wiki页面。在AI问答召回的时候先读这层Wiki，内容不足的时候再回到原始资料。
- E7 [Extracted Content] Karpathy在他的LLM Wiki那篇笔记里写过一句很关键的话：LLM不会觉得维护Wiki很无聊，也不会忘记更新交叉引用，一次还能改掉十几个文件。人类最不擅长的那些文档维护杂务，正好是LLM最擅长的部分。
- E8 [Extracted Content] OpenKB项目做的，就是把Karpathy的这个思路落成了一条可运行的Wiki知识库。

## Limitations

- The article is a brief summary and lacks technical implementation details.
- The source is a WeChat official account article, which may have promotional bias.
- No performance benchmarks or comparisons are provided.

## Related Questions

- How does OpenKB differ from traditional RAG?
- What is PageIndex and how does it assist OpenKB?
- How does the two-stage retrieval work in OpenKB?
- What are the advantages of a wiki-based knowledge base?

## Confidence Notes

- The information is based on a secondary source (WeChat article) and not from official documentation or peer-reviewed research.
- Claims about the system's effectiveness are unverified.
- Karpathy's original concept is referenced indirectly; the article itself does not provide the original text.

## Processing Notes

- Generated by MVP WikiCompiler.
