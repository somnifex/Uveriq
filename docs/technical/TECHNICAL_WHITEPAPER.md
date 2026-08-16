# Uveriq — 技术白皮书

*版本 1.0 · 2026-08-16 · 反映 `main` 分支上当前的代码状态。*

本文档描述该平台做什么、如何构建、目前进展如何。它是根据实际实现而非设计文档编写的。凡标注为“已实现”的能力，都经由项目测试覆盖的运行时路径可触达。尚未实现的能力都会明确标注为部分、实验性或延后。

## 1. 执行概览

Uveriq 摄入异构文档，并返回带有可溯源证据引用和原始源文件的搜索结果。它围绕严格的关注点分离构建：

- **原始源（Raw Source）** —— 用户上传的原始文件，不可变保留。
- **规范知识（Canonical Knowledge）** —— 文档版本的一种格式中立解析，形成带溯源的有序节点。
- **派生投影（Derived Projections）** —— 块投影、词法索引和向量索引，以及证据链接图，全部可从规范知识重建。

检索界面是一个稳定契约：一次查询产生文档级结果、证据级引用和源文件描述符。搜索有三种路由——FAST、AUTO 和 DEEP。FAST 是确定性混合检索路径。AUTO 和 DEEP 把规划交给外部 Pi 智能体，但该智能体通过有界工具工作，其自由文本永远不会进入公共响应。最终响应总是由确定性组装器根据经校验的证据组装而成。

该平台是一个 monorepo：Python 摄入/检索内核（`src/uveriq`）、Node 控制平面（`apps/control-plane`）和 Next.js 浏览器工作台（`apps/web`）。开发基础设施刻意设计为可丢弃，通过 WSL Docker Compose 和容器 `tmpfs` 运行。

实现成熟度从稳定（文档摄入、BM25 检索、证据引用、带选择契约的 Pi AUTO/DEEP）到实验性（向量和重排检索、真实 LLM 图抽取、身份/RBAC、持久可观测性）再到延后（异步交付 Worker、社区/全局 GraphRAG）不等。第 19 节给出完整当前状态。

## 2. 产品工作流

用户在一个由访问密钥和租户管辖的工作台内工作。

1. **创建知识库。** 知识库是一个租户范围内的集合与检索边界，由 slug 和名称标识。
2. **上传文档。** 用户把文件上传进知识库。接受的格式为 TXT、Markdown、PDF、DOCX、PPTX 和 HTML。原始文件不可变保留。
3. **交付。** 每次上传成为一个新文档版本，随后被规范化、分块、索引并发布。
4. **搜索。** 用户以某种路由查询知识库：FAST、AUTO 或 DEEP。响应包含结果、引用和源描述符。
5. **检查证据。** 每条引用解析到规范证据，并在可用时给出精确位置（页、行、节或包围盒）。用户可以下载原始源文件。
6. **查看能力与设置。** UI 只宣传当前所选知识库实际可用的搜索路由和索引能力。

## 3. 架构

平台在稳定的搜索契约背后分解为若干逻辑组件。

```
Web UI  ->  控制平面/API  ->  摄入运行时 + 检索运行时
                     |                    |
                     v                    v
              规范存储          投影存储 + 对象存储 + Knowledge VFS
```

- **Web UI**（`apps/web`）：知识库管理、上传、搜索、结果检查、引用导航、源预览和能力/设置视图。它是 Next.js 客户端，通过 `api/platform/[...path]` 代理调用，把工作台密钥转成授权头。
- **控制平面**（`apps/control-plane`）：暴露稳定 API 的 Fastify 服务。它负责身份认证和角色门控、限流、审计事件，以及把搜索路由到确定性 FAST 路径或 Pi AUTO/DEEP 路径。
- **摄入运行时**（`src/uveriq`）：源保留、解析、规范化、画像、投影和索引。
- **检索运行时**：查询处理、快速检索、有界慢速检索、融合、重排、证据校验和引用组装。
- **规范存储**：权威文档、版本、源文件、规范文档、节点、证据区间和溯源。
- **投影存储**：OpenSearch BM25 和向量索引，外加 Apache AGE 图。
- **对象存储**：不可变源文件（SeaweedFS，S3 兼容）。
- **Knowledge VFS**：对已授权规范知识的只读逻辑视图，以有界工具暴露给 Pi 智能体。

塑造代码的关键不变量：

- `Document != DocumentVersion != CanonicalDocument != DocumentNode != ChunkProjection != Chunk != Evidence != Citation != SourceFile`。每个都有不同职责。
- 派生记录包含其算法/模型/配置版本，使投影可复现、可重建。
- 事实性声明必须解析到规范证据，且该证据必须解析到原始源版本。
- 提供方调用被隔离在 `EmbeddingProvider`、`RerankProvider`、`LLMProvider` 和 `VisionProvider` 适配器之后（见 `src/uveriq/providers/contracts.py`）。

## 4. 知识模型

知识模型遵循管道 **原始源 → 规范知识 → 派生投影**。这些层级从不混淆。

### 原始源

- `SourceFile` —— 原始上传对象：文件名、媒体类型、字节大小、校验和（SHA-256）和对象存储定位符。它是权威原始文件，在对象存储中不可变保留。
- `Document` —— 文档的稳定逻辑身份。
- `DocumentVersion` —— 文档的一个不可变版本，由源校验和创建。新字节序列创建新版本；重复的相同输入会被去重。

### 规范知识

- `CanonicalDocument` —— 文档版本的一种有版本的、格式中立的解析。
- `DocumentNode` —— 带文本/内容和源位置的有序结构单元。
- `Evidence` —— 一个规范区间（处于某字符范围内的一个或多个文档节点），足以支撑事实性声明。

规范知识是权威的。分块和图抽取作用于规范数据，从不要求重新解析源。

### 派生投影

- `IngestionProfile` —— 选择解析选项、分块策略和大小/重叠预算的有版本策略。
- `ChunkProjection` —— 对一个规范文档的一次可复现分块运行。
- `Chunk` —— 链接到规范节点和区间范围的检索单元。
- `EmbeddingRecord` —— 某个投影单元的模型/版本专属向量。
- `Entity` / `Relationship` —— 带证据溯源的抽取图节点与边。
- `IndexGeneration` —— 某后端投影版本及其发布状态。

层级区分由代码库强制。删除或取代某个索引从不删除权威源或规范数据。图置信度从不取代证据溯源。

## 5. 文档摄入

文档交付是一个分阶段管道。每个阶段记录输入身份、处理器和模型版本、状态、尝试次数、耗时和安全错误详情。

```
upload
-> 保留源文件（不可变）
-> 创建文档版本
-> 检测并解析
-> 规范化
-> 选择摄入画像
-> 构建块投影
-> 索引词法 / 向量 / 图
-> 校验并发布
```

`DeliveryCoordinator`（`src/uveriq/delivery.py`）同步编排这一切。它保留源、确保任务、认领任务，然后运行规范化、画像、投影、词法索引、可选向量索引、发布，最后是可选的图索引。

### 源保留

`SourceRetentionService` 把每个被接受的文件作为不可变对象写入 S3 兼容对象存储。`S3ObjectStore.put_immutable` 在写入和读出时都校验 SHA-256 校验和。

### 解析与规范化

`CanonicalizationService` 按媒体类型把文件路由到解析器。已实现的解析器：

- `PlainTextParser`（媒体类型 `text/plain`）—— 确定性本地文本解析。
- `MarkdownParser`（text/markdown）—— 确定性本地 Markdown 解析。
- `DoclingParser`（application/pdf、DOCX、PPTX、text/html）—— 使用 Docling；PDF 单元格携带包围盒溯源。强制 50 MB 文件大小上限。

解析产生由有序 `DocumentNode` 对象组成的 `CanonicalDocument`。在可用时保留溯源——页、张、节路径、偏移、包围盒和解析器版本。

### 重试与幂等

任务系统（`src/uveriq/ingestion/jobs.py`）跟踪状态（`queued/running/retryable/failed/succeeded`）、处理器名称和版本、尝试次数、最大尝试数和租约。交付使用由任务 id 派生的调用方稳定构建键，因此词法和向量构建尝试共享同一身份。重试某阶段从不复制版本、块、嵌入、图断言或任务。

### 发布

发布是事务性的。`PostgresDeliveryRepository.complete` 原子地写入发布清单并推进修订指针。失败的向量构建让此前的发布保持有效——交付从不静默替换最后一个健康的可搜索版本。`IndexGeneration` 记录构建键和状态，失败被归类为 `invalid_source`（永久）或 `temporary_failure`（可重试，上限三次）。

## 6. 自适应分块

分块由画像驱动。有版本的 `IngestionProfile` 选择分块策略和大小/重叠预算。`ProfileService` 创建并持久化画像；`DefaultProfileRouter` 每次摄入选择画像（默认为 `default-structure` 画像，使用结构感知策略，320 token 上限）。

已实现的分块器（`src/uveriq/chunking.py`）：

- `FixedTokenChunker` —— 带重叠的固定大小 token 窗口。
- `StructureAwareChunker` —— 尊重文档结构；交付中的默认值。
- `ParentChildChunker` —— 叶子块加一个父上下文块（用于父子投影策略）。

`ChunkingStrategy` 枚举还列出 `table-aware`、`semantic`、`faq-aware`、`clause-aware` 和 `code-aware` 策略，但**只有上面三种已实现**。其余只是代表未来工作的枚举值；目前没有任何运行时路径会产生它们。

块是派生检索单元，不是事实。每个块指向规范节点范围，并保留足够的定位数据以重建证据。更换分块器会创建新的投影版本，且不改变规范内容。`ChunkPreviewService` 暴露投影块供 UI 预览。

## 7. 检索架构

检索遵循模型 **Finder → Location → Reader → Evidence**。Finder 发现候选位置；Reader 恢复规范内容；证据代表经过校验的源区间。没有哪个 finder 分数本身是证据。

### 词法检索（BM25）

`BM25SearchService` 在 `uveriq-chunks-v1` 索引上把命中分组到文档级。查询被限制在那些已为调用方文档版本处于发布、就绪"代"（generation）的文档。`OpenSearchBM25Backend` 强制严格映射，并对内容和标题（标题权重 ×2）做多字段匹配，带租户、知识库、代和块类型（leaf + child）的词项过滤器。

### 向量与混合检索

向量检索仅在配置了嵌入提供方时可用。`VectorIndexService` 以嵌入身份的摘要命名索引（`opensearch-vector:{digest}`），因此模型/版本变更会产生不同的索引。`OpenSearchVectorBackend` 使用 `knn_vector` + HNSW + 余弦相似度。嵌入维度从不从提供方输出推断；`EMBEDDING_DIMENSIONS` 必须配置为与模型匹配。

混合融合使用**倒数排名融合（reciprocal rank fusion）**（`reciprocal_rank_fusion(rankings, rank_constant=60)`）。确定性 RRF 归一化并融合候选列表，然后在配置了重排提供方时对融合前缀做可选的有界重排（重排预算 20）。

### 结果组装

组装是确定性的（`EvidenceResponseAssembler`）。它应用租户、知识库、文档和元数据过滤器；从启用中的 finder 检索候选；归一化、融合并去重；在配置时只对有界顶部集合重排；读取规范区间并校验溯源；分组到文档级结果；并发出证据级引用和去重后的源文件描述符。响应遵循稳定契约：`query`、`results`、`citations`、`source_files` 和 `meta`。

### 失败行为

当另一路由仍有效时，失败的可选后端会带警告降级——例如当向量/重排依赖在查询时失败时，FAST 混合搜索会降级为已发布的 BM25。提供方错误被分类为可重试/永久，且从不泄露凭据。缺少可解析证据的结果可能只作为非事实诊断保留，绝不作引用。源访问在读取时重新检查授权。

## 8. Pi 智能体检索

Pi 智能体是 AUTO 和 DEEP 路由的规划层。它是主要智能体运行时；确定性存储、ACL、去重、分数归一化和引用校验都留在智能体之外。

### 路由与预算

`PiRetrievalRuntime`（构建于 `@earendil-works/pi-agent-core` 和 `@earendil-works/pi-ai`）运行无会话的 `agentLoop`，配每种路由的策略：

| 路由   | maxTurns | maxToolCalls | 超时        | maxToolResultBytes | 累计预算   |
| ---- | -------- | ------------ | --------- | ------------------ | ------ |
| FAST | 3        | 2            | 5,000 ms  | 64 KB              | 128 KB |
| AUTO | 5        | 6            | 10,000 ms | 128 KB             | 256 KB |
| DEEP | 8        | 12           | 20,000 ms | 256 KB             | 512 KB |

预算耗尽时返回最佳已校验的部分结果并附显式警告（`agent_turn_budget`、`agent_tool_budget`、`agent_timeout`、`agent_route_unavailable`、`pi_selection_unavailable`）。

### 工具

智能体被赋予有界工具。其工具轨迹（`tool`、`status`、`duration_ms`、`result_count`）是安全元数据；思维链从不暴露。

- `hybrid_search` —— 在已授权知识库中查找排好序的文档和块候选。
- `evidence_read` —— 把选中的块 id 解析为规范证据和源元数据。
- `deep_search` —— 有界深层检索（仅 AUTO/DEEP）。
- `graph_search` —— 解析到证据的有界一跳或两跳关系候选（仅 AUTO/DEEP）。
- Knowledge VFS 工具 —— `kb_list`、`kb_find`、`kb_grep`、`kb_read`、`kb_inspect`（仅 AUTO/DEEP）。

### 选择契约

Pi 的自由文本从不进入公共响应（ADR-0012）。智能体通过 `evidence_read` 选择块 id；确定性 `EvidenceResponseAssembler` 根据该选择构建公共 `SearchResponse`。若 Pi 未产生选择，API 返回带警告的降级 FAST 响应。

## 9. Knowledge VFS

Knowledge VFS 是对已授权规范知识的只读逻辑视图（`KnowledgeVfs`，`apps/control-plane/src/knowledge-vfs.ts`）。它暴露形如 `/documents/{documentId}/canonical/{canonicalId}/nodes/{ordinal}` 的逻辑路径。

工具：

- `kb_list` —— 列出有界逻辑目录。
- `kb_find` —— 按标题或源文件名查找规范文档。
- `kb_grep` —— 搜索规范节点文本，返回带短摘录的逻辑路径。
- `kb_read` —— 读取规范节点的一处有界字符范围。
- `kb_inspect` —— 在不读取正文的情况下检查逻辑路径的安全元数据。

这些工具暴露逻辑授权路径、有界输出和安全元数据。它们从不提供无限制的 shell 或宿主文件系统访问。VFS 通过规范存储把节点路径解析为块身份。

## 10. 图检索

平台构建证据链接知识图。实体和关系是**候选线索**，不是事实；一条陈述只有在解析到支撑证据后才可能作为事实结果出现。

### 存储与搜索

`ApacheAgeGraphBackend` 在 Apache AGE（PostgreSQL 扩展）中存储实体和 `RELATED` 关系。`GraphSearchService` 执行一跳或两跳遍历（`max_hops in {1, 2}`）并查找种子实体。

### 证据链接

实体和关系通过 `entity_evidence` 和 `relationship_evidence` 表链接到支撑它们的规范证据。`GraphPostgresRepository` 强制身份唯一性并把每条断言在写入时链接到其证据。

### 抽取

真实 LLM 图抽取已接入文档交付（ADR-0016，`src/uveriq/delivery_graph.py`）。在词法/向量发布之后：

1. `PostgresGraphEvidenceLoader` 为文档版本加载规范证据，必要时物化它。
2. `LLMGraphExtractor` 用严格抽取提示调用 `LLMProvider`。
3. `parse_extraction` 校验 JSON 草稿——证据 UUID 必须存在、实体键必须唯一、关系必须引用真实实体。
4. `GraphIndexService` 把实体、关系、提及和别名索引到 Apache AGE。

**抽取失败对词法/向量发布是非致命的**：图是一个可重建的派生索引。`DeliveryGraphIndexer` 返回带错误码的结果，使失败保持可观测。

### 搜索

`graph_search` 在 AUTO/DEEP 路由上暴露给 Pi 智能体（[智能体架构](AGENT_ARCHITECTURE.md)）。它返回解析到证据的有界候选线索。`graph_search` 工具和图检索能力只在配置了 LLM 提供方且图索引健康时才被宣传。

### 状态

已实现：证据链接存储、一跳/两跳搜索、真实 LLM 抽取接入交付。

延后（ADR-0007）：社区检测、生成图摘要和全局 GraphRAG。

### 相关

- [智能体架构](AGENT_ARCHITECTURE.md) —— `graph_search` 工具。
- [数据模型](DATA_MODEL.md) —— `Entity`、`Relationship` 和证据溯源。

## 11. 证据与引用

证据是支撑事实性声明的规范区间。引用把公共响应连接到一条或多条经过校验的证据区间。

- `MaterializedEvidence` 和 `EvidenceResponseAssembler` 确定性地把证据组装进响应（`evidence_per_document=2`）。
- 证据物化是批量化的：对 N 个块做一次上下文查询和一次区间查询，保持规范区间完整性和重试幂等。
- `CitationLocator` 携带**定位质量**：`page`、`line`、`section` 或 `unavailable`，并在可用时带页、包围盒和行起止。定位质量从规范溯源经证据流入引用契约和 UI（ADR-0013）。
- 版本校验是关闭即失败（fail-closed）：证据只对正在组装的文档版本被引用（否则抛 `EvidenceIntegrityError`）。

引用路径 `查询 → 结果 → 证据 → 引用 → 源文件` 被测试完整覆盖。

## 12. 模型

所有模型/提供方调用都位于四个适配器接口之后：`EmbeddingProvider`、`RerankProvider`、`LLMProvider` 和 `VisionProvider`（`src/uveriq/providers/contracts.py`）。HTTP 适配器（`src/uveriq/providers/http.py`）调用匹配 OpenAI 风格契约的端点：`/embeddings`、`/rerank` 和 `/chat/completions`。

- 嵌入调用是批量且维度严格的：客户端在写入后端之前，会拒绝维度与配置的 `EMBEDDING_DIMENSIONS` 不匹配的结果。
- LLM 调用被图抽取器和 Pi AUTO/DEEP 规划使用。
- `VisionProvider` 接口存在，但未经交付路径使用。

`model_registry` 模式记录提供方/模型/修订/维度/许可证/来源和审批状态，不含密钥。用已批准的模型填充它并取得模型权重许可证的法律签核仍是运营工作。

## 13. 基础设施

- **PostgreSQL** 带 Apache AGE 扩展（`apache/age:release_PG18_1.7.0`）——规范存储和图后端。Python 通过 Alembic 拥有模式迁移（当前 13 个迁移文件，从基线到 `model_registry`）。
- **OpenSearch**（3.7.0）—— BM25 和向量投影。
- **SeaweedFS** 对象存储 —— 不可变源文件（S3 兼容）。
- **控制平面**（Node/Fastify，端口 3001）和**内部交付 API**（Python/FastAPI，端口 18080）——控制平面通过已认证的内部端点调用内部交付运行时。
- **Web**（Next.js，端口 3000）——代理到控制平面的浏览器工作台。

所有开发服务都通过 `uveriq-dev` 边界（`infra/docker-compose.dev.yml`）中的 WSL Docker Compose 运行，可丢弃容器 `tmpfs` 且无命名卷。服务只绑定到 localhost。Python 使用 `.venv` 处的仓库本地 `uv` 环境；Node 依赖是仓库本地的。单一 `scripts/infra.ps1` 入口使 Docker 命令保持限定在 `uveriq-dev`。

## 14. 可靠性

可靠性通过幂等、重试上限、租约和事务发布来强制。

- 源保留是重试安全的；并发文档版本分配被正确处理。
- 交付任务携带尝试计数和租约；词法和向量构建使用同一调用方稳定构建键。
- 发布是原子的，并留下带回滚支持的只追加历史；文档版本只有在必需投影成功后才可搜索。
- 查询被限制在就已发布、当前"代"的文档。
- 每当可选索引失败时，FAST 搜索安全降级到 BM25。
- 超时和字节预算限定每次智能体运行。

当前交付协调器在请求内同步运行。**交付的异步 Worker 化被明确延后**（ADR-0008）。

## 15. 安全与隔离

### 身份认证与授权

- 可替换的 `ApiAuthenticator` 边界解析主题、租户和角色。唯一实现的认证器是 `StaticBearerAuthenticator`，它把 bearer token（SHA-256 摘要，恒定时间）与配置的工作台 token 比较，并产生限定到配置租户的 `admin` 主体。它是开发回退，不是生产身份系统。
- `canPerform` 对每个 KB/文档/源/工具动作按角色门控：`admin` 和 `member` 通过所有动作；`viewer` 通过只读动作。
- 在返回候选或文件之前强制租户和知识库授权。
- 同一 `ApiAuthenticator` 边界背后计划接入真实 OIDC/SSO 提供方；静态 bearer 仍是唯一实现的路径。

### 隔离

- 租户和知识库过滤在查询时应用；跨租户访问由评估数据集测试。
- 提供方错误和日志从不泄露凭据。`SecretValue` 在序列化时打码。
- Knowledge VFS 是只读的，从不暴露无限制文件系统访问。

### 限流与审计

- 一个按主体的内存 token 桶限流器应用于变更和搜索路由。
- 一小组安全审计事件（认证、KB 创建、文档上传、源下载）通过 `AuditSink` 记录。默认 sink 记日志；为测试存在内存 sink。**两者都不是持久的**——多节点生产需要持久审计后端。

## 16. 可观测性

- 结构化打码日志器（`logging.ts`）打码已知密钥键/值模式（`SECRET_KEY_PATTERN` / `SECRET_VALUE_PATTERN`），并用 `request_id` 和 `agent_run_id` 关联日志。
- 请求和智能体运行 id 被穿入日志、内部调用和响应 `meta`。
- 智能体工具轨迹只暴露安全元数据（工具、状态、耗时、结果计数）——默认从不暴露思维链或文档正文。
- 目前**没有持久遥测或 OTel 导出**；可观测性是每进程、内存态的。

## 17. 评估

存在可重复、确定性的评估质量门（`apps/control-plane/src/evaluation.ts`），针对一组黄金数据集用例运行：

- 精确关键词匹配，
- 自然语言改写，
- 无答案用例（`expected_no_results`），
- 跨租户隔离用例（`forbidden_titles`）。

跟踪的指标：`document_recall`、`citation_coverage`、`citation_correctness`、`required_terms_found`、延迟 p50/p95 和 `tool_budget_compliance`。机器可读结果写入 `.runtime/test/evaluation-report.json`，只含指标——无文档正文或凭据。

实时模型门是显式选择加入的（`scripts/test-live-providers.ps1`），且从不属于默认验证。**经典基准指标（Recall@K、MRR、nDCG）尚未确立**，也没有模块化评估框架；评估目前在黄金集上衡量文档召回和引用质量。

## 18. 供应链

- 仓库以 Apache-2.0 许可（`LICENSE`、`NOTICE`）。
- SBOM 生成把 SPDX-2.3 文档写入 `.runtime/sbom/sbom.json`。
- 许可证门对 AGPL/SSPL/BSL/Elastic 许可依赖失败，并把 LGPL/CC-BY 包浮出供人工审查（当前浮出 `psycopg`、`sharp`、`caniuse-lite`）。
- `model_registry` 记录模型许可/审批而不含密钥。

## 19. 当前实现状态

此分类来自实现及其测试覆盖，而非设计文档。

### 稳定 / 已实现

- 带不可变源保留（校验和校验）的文档上传。
- 纯文本和 Markdown 规范化；PDF、DOCX、PPTX、HTML 的 Docling 解析（50 MB 上限，包围盒溯源）。
- 画像驱动的固定 token、结构感知和父子分块。
- 对已发布"代"的 BM25 词法检索。
- 确定性混合 RRF 融合（秩常数 60），可选有界重排。
- 证据物化（批量）和带定位质量的证据级引用。
- 带重查授权的源文件下载。
- Pi AUTO/DEEP 配按路由预算和选择契约；FAST 无智能体路径。
- Knowledge VFS（`kb_list`/`kb_find`/`kb_grep`/`kb_read`/`kb_inspect`）。
- 证据链接 Apache AGE 图存储、一跳/两跳搜索，以及真实 LLM 图抽取的交付接入（对发布非致命）。
- 画像路由边界。
- RBAC 边界（静态 bearer 开发回退）、限流、安全审计事件、带关联 id 的结构化打码日志。
- 能力感知 UI。
- 确定性黄金数据集评估。
- SBOM + 许可证门 + 模型注册表模式。

### 部分 / 实验性

- **向量和重排检索** —— 已实现但取决于配置的嵌入和重排提供方；维度从不推断；只通过单测和可选集成检查被覆盖。
- **真实 LLM 图抽取** —— 已接入交付，但只用确定性假 LLM 离线验证。实时模型行为在可选实时提供方检查运行前未经验证。
- **身份 / RBAC** —— 角色门存在，但唯一认证器是静态 bearer 设计回退；状态是内存、每进程的。
- **限流、审计、遥测** —— 功能可用但内存、每进程；无持久或共享后端。
- **摄入** —— 仅同步交付；无异步 Worker。

### 计划 / 延后

- 异步交付 Worker（ADR-0008）。
- 社区检测、图摘要、全局 GraphRAG（ADR-0007）。
- 表格感知、语义、FAQ、条款和代码感知分块器（仅枚举）。
- 真实 OIDC/SSO 身份提供方。
- 持久审计 + OTel 导出。
- 模型注册表填充 + 法律签核。
- 带 Recall@K / MRR / nDCG 基准的模块化评估框架。

## 20. 未来架构

- 把交付移到异步 Worker 池之后，使大文件和慢提供方不阻塞请求路径。
- 在现有证据链接图之上添加社区和摘要图视图，然后当检索质量证明其合理时添加全局 GraphRAG。
- 用真实 OIDC/SSO 身份提供方替换静态 bearer，并为多节点操作添加持久、可共享的限流和审计/轨迹后端。
- 填充模型注册表并取得模型权重许可证的法律签核。
- 把分块扩展到延后策略，并正式建立模块化评估框架。