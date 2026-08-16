# Pi Agentic Hybrid RAG Platform Implementation Audit Report

审计日期：2026-08-15  
审计范围：当前仓库的代码、数据库迁移、API、前端、测试、Docker 开发环境与本地依赖清单  
审计方法：静态代码追踪、架构与 ADR 对照、单元/构建/集成测试、补充端到端数据一致性验证  

> 本报告评估的是当前提交目录中的真实可运行能力，不把路线图、已完成任务标记、接口占位、测试替身或孤立模块等同于产品能力。

## 1. Executive Summary

### 1.1 最终结论

**总体判定：PARTIALLY**

当前仓库已经建立了可信的 RAG 基础骨架，并有一条可运行的 FAST 主链路：

```text
上传原文件
→ 保存 SourceFile
→ 解析为 CanonicalDocument / DocumentNode
→ structure-aware 分块
→ OpenSearch BM25
→ Canonical Evidence
→ Citation
→ 受租户约束的原文件下载
```

该链路通过了项目单元测试、构建、Docker 集成测试及端到端测试。核心领域对象、原文件留存、规范化知识、派生索引、证据与引用之间的分层总体正确。

但是，平台尚不能被认定为“全量实现的 Pi Agentic Hybrid RAG Platform”：

- 当前交付链路只建立 BM25 索引，没有生成真实向量，也没有接入真实 rerank。
- AUTO/DEEP 会运行 Pi，但最终仍返回预先取得的 FAST 结果；Pi 的新发现没有决定公开响应。
- Knowledge VFS 和 Apache AGE 图检索已形成独立模块并通过专项集成测试，但没有接入生产 Pi 组装或公开搜索链路。
- 图实体/关系由测试直接提供断言，没有真实抽取、消歧、合并或社区 GraphRAG 流程。
- 上传后使用硬编码的 structure-aware profile，尚无自适应路由、配置管理和重建入口。
- 已通过补充端到端测试复现一个 P0 数据一致性缺陷：旧文档版本仍可被搜索，同一文档级结果可能混入两个版本的 citation/source，却只声明其中一个 `document_version_id`。
- 能力接口默认把 vector、rerank、graph、VFS 都报告为启用，与实际主链路不符。
- 生产级身份、权限、审计日志、指标、持久化检索轨迹、性能治理和真实模型验收仍不足。

### 1.2 工程完成度估计

**约 52%**，这是基于已交付能力、主链路接通程度、验证强度和生产就绪度的工程估计，不是代码行数比例。

| 能力域 | 结论 | 简述 |
|---|---|---|
| Core Search | PARTIALLY_IMPLEMENTED | FAST 闭环可用，但存在旧版本与跨版本证据混用 P0 |
| Ingestion | PARTIALLY_IMPLEMENTED | 原文件、规范化、分块、BM25 可用；同步、硬编码、非渐进式 |
| Hybrid Retrieval | PARTIALLY_IMPLEMENTED | 向量/RRF/rerank 模块存在且用替身验证，未接真实产品链路 |
| Pi Agentic Retrieval | PARTIALLY_IMPLEMENTED | 真实 Pi 循环和预算存在，但目前是结果旁路，不拥有最终检索结果 |
| Knowledge VFS | PARTIALLY_IMPLEMENTED | 安全只读工具可独立运行，生产 Pi 未注入 |
| GraphRAG | PARTIALLY_IMPLEMENTED | evidence-linked graph 基础模块存在；抽取、产品接入、社区检索缺失 |
| Evidence / Citation | PARTIALLY_IMPLEMENTED | canonical provenance 较强；跨版本一致性和原文件定位不足 |
| Source File Access | IMPLEMENTED_AND_VERIFIED | 原文件保留、校验、租户约束下载已验证 |
| UI | PARTIALLY_IMPLEMENTED | 基础上传/搜索/下载可用；studio、graph、models、evaluation 等缺失 |
| Production Readiness | NOT_IMPLEMENTED | 身份/RBAC、可观测性、容量治理、真实模型验收未达到生产要求 |

### 1.3 最重要的事实

1. 仓库不是空壳，也不是仅有设计文档；FAST RAG 主链路确实运行。
2. “模块已经写好”与“产品主链路已接入”之间存在明显落差。
3. 当前最优先事项不是重写架构，而是修复版本发布边界，然后把现有 vector、VFS、graph 模块按统一 Evidence 契约接回主链路。
4. 在修复 P0 之前，不应把当前搜索结果用于需要严格版本可追溯性的生产场景。

## 2. Audit Scope and Verification

### 2.1 已审计内容

- `apps/control-plane`：公开 API、认证、Pi 运行时、搜索组装。
- `apps/web`：Next.js 用户界面与 API 代理。
- `src/pi_rag`：ingestion、canonicalization、chunking、BM25、vector、graph、VFS、evidence、delivery。
- `packages/contracts`：公开与内部契约。
- `migrations/versions`：数据库实体、约束、索引和投影表。
- `infra/docker-compose.dev.yml`：PostgreSQL/AGE、OpenSearch、SeaweedFS 运行环境。
- `tests` 及应用内 integration check：单元、集成、E2E 行为。
- Node/Python 直接依赖许可证元数据。

### 2.2 已执行验证

| 验证 | 结果 |
|---|---|
| `scripts/verify-project.ps1` | PASS：Python 74/74、lint、typecheck、Node 40/40、control-plane build、Next build |
| `scripts/verify-phase0.ps1 -Integration` | PASS：基础设施、迁移、source retention、canonicalization、Docling、jobs、三种 chunker、BM25、fake vector/hybrid、evidence/citation |
| Knowledge VFS integration check | PASS |
| Apache AGE graph integration check | PASS，输入为测试直接构造的实体/关系断言 |
| authenticated knowledge-base API check | PASS |
| evaluation/document delivery E2E | PASS，只有 1 个关键词型评估用例 |
| 补充版本一致性 E2E | FAIL（业务正确性）：复现旧版本可检索及跨版本 citation/source 混用 |

补充 E2E 使用同一 `document_id` 的两个版本进行自然语言、旧关键词和共享词检索，观察到：

```text
old_version_searchable = true
result.document_version_id = v1
source_version_ids = [v1, v2]
```

这不是测试夹具误报；根因可由 OpenSearch 过滤、document-level 聚合键和 evidence 校验逻辑共同解释，详见 P0-1。

### 2.3 未验证事项

- 没有调用真实 LLM、Embedding 或 Rerank 服务。
- 没有浏览器级 UI 自动化测试。
- 没有负载、并发、故障恢复、升级/回滚和长期运行测试。
- 没有生产身份提供方、细粒度 ACL 或多角色安全测试。
- 没有对部署时实际模型权重的许可证进行验证。

## 3. Current Architecture

### 3.1 当前真实运行架构

```text
Browser
  |
  v
Next.js Web (single-page UI + same-origin proxy)
  |
  v
Fastify Control Plane
  |-- static Bearer token -> tenant scope
  |-- KB / document / job / source APIs
  |-- FAST search -------------------------------+
  |-- AUTO / DEEP -> Pi loop                     |
  |                  |                            |
  |                  +-> BM25 candidates          |
  |                  +-> evidence read            |
  |                  +-> "deep" BM25 candidates  |
  |                  +-> trace only               |
  v                                               |
Python Delivery API                               |
  |                                               |
  +-> SeaweedFS S3: raw SourceFile                |
  +-> PostgreSQL: documents/canonical/evidence    |
  +-> hard-coded structure-aware projection       |
  +-> OpenSearch: BM25 index ----------------------+
  |
  +-> public response: document results + citations + source files

Existing but not connected to the product mainline:
  - Vector + RRF + bounded rerank
  - Knowledge VFS tools and Pi adapter
  - PostgreSQL + Apache AGE graph index/search
  - Evaluation harness
```

### 3.2 写入链路

1. Fastify 接收 multipart，并在内存中读取完整文件。
2. Python delivery 保存原始文件到对象存储，并在 PostgreSQL 创建 `Document`、`DocumentVersion`、`SourceFile`。
3. parser 生成 `CanonicalDocument` 和 `DocumentNode`。
4. delivery 创建名为 `default-structure`、`max_tokens=320` 的 profile。
5. structure-aware chunker 创建 projection/chunks/spans。
6. chunks 写入全局 OpenSearch BM25 索引。
7. canonical spans 物化为 Evidence。
8. 文档状态变为 ready。

证据：`src/pi_rag/delivery.py:166` 至 `src/pi_rag/delivery.py:186`；硬编码 profile 位于 `src/pi_rag/delivery.py:174`。

### 3.3 查询链路

- FAST：BM25 candidates → Reader/Evidence assembler → document-level results/citations/source files。
- AUTO/DEEP：先执行与 FAST 相同的搜索，再运行 Pi；公开响应继续使用之前的 FAST 结果，只替换 `meta.route`、warnings 和 trace。
- Pi 默认工具只有 BM25 candidates、evidence read，以及增加 limit 的 BM25 “deep search”。

证据：`apps/control-plane/src/app.ts:366` 至 `apps/control-plane/src/app.ts:432`；`apps/control-plane/src/agent-search.ts:43` 至 `apps/control-plane/src/agent-search.ts:72`。

### 3.4 数据与存储边界

当前数据模型总体遵循：

```text
Raw Source → Canonical Knowledge → Rebuildable Derived Indexes
```

- SourceFile：SeaweedFS S3 + PostgreSQL 元数据。
- Canonical Knowledge：PostgreSQL。
- BM25/vector：OpenSearch，设计上可重建。
- Graph：PostgreSQL assertion/evidence + Apache AGE projection，设计上可重建。
- UI/公开 API 不直接暴露 OpenSearch/AGE 原始响应。

该部分与 `AGENTS.md`、`docs/architecture/SYSTEM.md`、ADR-0004 至 ADR-0008 的主要方向一致。

## 4. Requirement-to-Implementation Matrix

状态定义：

- `IMPLEMENTED_AND_VERIFIED`：在产品或明确的独立能力边界内实现，且本次审计运行验证通过。
- `IMPLEMENTED_NOT_VERIFIED`：实现存在，但没有足够运行验证。
- `PARTIALLY_IMPLEMENTED`：只有部分功能、仅孤立模块，或依赖测试替身。
- `NOT_IMPLEMENTED`：未发现有效实现。
- `ARCHITECTURAL_MISMATCH`：实现行为与声明架构或稳定契约冲突。

### 4.1 Domain and Persistence

| Requirement | Status | Evidence / Finding |
|---|---|---|
| Document 与 DocumentVersion 分离 | IMPLEMENTED_AND_VERIFIED | `migrations/versions/0002_*`；source retention integration PASS |
| Raw SourceFile 保留与校验 | IMPLEMENTED_AND_VERIFIED | 对象存储 checksum、租户/KB 路径与下载验证通过 |
| CanonicalDocument / DocumentNode | IMPLEMENTED_AND_VERIFIED | `0002`、canonicalization/Docling integration PASS |
| ChunkProjection / Chunk / spans | IMPLEMENTED_AND_VERIFIED | `0003`、三种 chunker integration PASS |
| Evidence 与 Chunk 分离 | IMPLEMENTED_AND_VERIFIED | `0003`、`src/pi_rag/evidence_postgres.py` |
| Citation 独立持久化实体 | NOT_IMPLEMENTED | Citation 仅为响应对象；无 citation table |
| Entity / Relationship + evidence linkage | IMPLEMENTED_AND_VERIFIED | `0009`、AGE integration PASS |
| Active/published DocumentVersion | NOT_IMPLEMENTED | 无明确 active version/publish pointer；ready 历史版本均可被查到 |
| IndexGeneration | PARTIALLY_IMPLEMENTED | 表存在，BM25 generation 存在；查询未按 generation 过滤 |
| Aggregate IndexManifest | NOT_IMPLEMENTED | 无 native/lexical/vector/graph readiness 聚合清单 |
| SearchTrace 持久化 | NOT_IMPLEMENTED | trace 仅随响应返回 |
| Model registry/capabilities/license metadata | NOT_IMPLEMENTED | 只有环境变量名称与 provider Protocol |

### 4.2 Ingestion and Canonicalization

| Requirement | Status | Evidence / Finding |
|---|---|---|
| 上传幂等与版本化 | IMPLEMENTED_AND_VERIFIED | external key + checksum；source retention PASS |
| 重分块无需重解析 | IMPLEMENTED_AND_VERIFIED | canonical 与 projection 分离 |
| TXT / Markdown parsing | IMPLEMENTED_AND_VERIFIED | 行/段落/标题/code provenance 测试通过 |
| PDF / DOCX / PPTX / HTML via Docling | IMPLEMENTED_AND_VERIFIED | Docling format integration PASS |
| PDF 高质量结构/table/figure/formula | PARTIALLY_IMPLEMENTED | PDF 路径主要发出 text cells；复杂结构保真未验证 |
| 解析与分块独立阶段 | PARTIALLY_IMPLEMENTED | 数据模型分离；主 delivery 同步串行执行 |
| 可重试 job/lease/attempt/error state | IMPLEMENTED_AND_VERIFIED | ingestion job integration PASS |
| 独立 parse/chunk/embed/index/graph jobs | NOT_IMPLEMENTED | 主链路只有粗粒度 deliver/canonicalize；无 worker/queue |
| 自动重试与 dead-letter | NOT_IMPLEMENTED | 状态结构存在，没有持续 worker 调度 |
| 渐进式可搜索状态 | NOT_IMPLEMENTED | 文档在 BM25 完成后直接 ready；无多索引 readiness |
| 并发版本号安全分配 | PARTIALLY_IMPLEMENTED | `max(version)+1`，并发冲突依赖数据库报错/重试 |
| DB 失败时对象存储补偿 | NOT_IMPLEMENTED | object write 先于 DB write，可能留下 orphan object |

### 4.3 Chunking and Profiles

| Requirement | Status | Evidence / Finding |
|---|---|---|
| Fixed-token | IMPLEMENTED_AND_VERIFIED | integration PASS |
| Structure-aware | IMPLEMENTED_AND_VERIFIED | integration PASS，当前唯一产品策略 |
| Parent-child | IMPLEMENTED_AND_VERIFIED | hierarchy/spans integration PASS |
| Table-aware | NOT_IMPLEMENTED | enum/架构目标存在，无 chunker 实现 |
| Semantic | NOT_IMPLEMENTED | 同上 |
| FAQ-aware | NOT_IMPLEMENTED | 同上 |
| Clause-aware | NOT_IMPLEMENTED | 同上 |
| Code-aware | NOT_IMPLEMENTED | 同上 |
| Versioned profile + config hash | IMPLEMENTED_AND_VERIFIED | projection/profile persistence 测试通过 |
| KB default / document override / routing | NOT_IMPLEMENTED | delivery 硬编码 `default-structure` + 320 tokens |
| Auto/adaptive profile selection | NOT_IMPLEMENTED | 无 analyzer/policy/router |
| Profile change → outdated detection/reindex | NOT_IMPLEMENTED | 无产品 API 或调度流程 |
| 多 projection 共存 | PARTIALLY_IMPLEMENTED | 数据模型允许；产品只创建一个 projection |
| Chunk quality statistics | PARTIALLY_IMPLEMENTED | 可预览 token 数；无 P50/P95/tiny/oversized 汇总 |

### 4.4 Retrieval

| Requirement | Status | Evidence / Finding |
|---|---|---|
| BM25/OpenSearch | IMPLEMENTED_AND_VERIFIED | integration + E2E PASS |
| Document-level public results | PARTIALLY_IMPLEMENTED | 以 document 聚合，但错误忽略 version boundary |
| Canonical Reader → Evidence | IMPLEMENTED_AND_VERIFIED | canonical quote/spans 验证通过 |
| Vector indexing/search | PARTIALLY_IMPLEMENTED | `vector_retrieval.py` 存在；只用 deterministic fake 验证 |
| Hybrid fusion/RRF | PARTIALLY_IMPLEMENTED | 算法与测试存在；产品 API 未调用 |
| Bounded rerank | PARTIALLY_IMPLEMENTED | 模块与 fake reranker 存在；无真实 adapter/主链路 |
| Concrete EmbeddingProvider | NOT_IMPLEMENTED | 仅 Protocol 和测试 fake |
| Concrete RerankProvider | NOT_IMPLEMENTED | 仅 Protocol 和测试 fake |
| Metadata filters | NOT_IMPLEMENTED | 公开 search 仅 query/route/limit |
| Multiple KB search | NOT_IMPLEMENTED | KB 为单一路径参数 |
| Active version/generation filtering | ARCHITECTURAL_MISMATCH | index 记录 generation，search 不过滤它，也不限定 active version |
| Stable output schema | IMPLEMENTED_AND_VERIFIED | `query/results/citations/source_files/meta`，未暴露搜索引擎 schema |

### 4.5 Pi Agentic Retrieval

| Requirement | Status | Evidence / Finding |
|---|---|---|
| Official Pi runtime loop | IMPLEMENTED_AND_VERIFIED | Node tests PASS；`apps/control-plane/src/pi-runtime.ts` |
| FAST/AUTO/DEEP hard budgets | IMPLEMENTED_AND_VERIFIED | turn/tool/time/result-byte 限制存在并有测试 |
| Query interpretation / tool planning | IMPLEMENTED_AND_VERIFIED | 使用模型流和 tool loop；测试为 fake provider |
| Pi determines returned retrieval result | ARCHITECTURAL_MISMATCH | Pi 在 FAST response 之后运行；`finalText`/新增发现未组装进 results |
| True hybrid search tool | ARCHITECTURAL_MISMATCH | 名称为 `hybrid_search`，实现实际调用 BM25 candidates |
| Deep retrieval | ARCHITECTURAL_MISMATCH | `deepSearch` 只是提高 limit 的 BM25 |
| Knowledge VFS injected into production Pi | NOT_IMPLEMENTED | adapter 仅在测试使用 |
| Graph search injected into production Pi | NOT_IMPLEMENTED | runtime 支持可选工具，但默认 assembly 未注入 |
| Evidence gap deterministic check | NOT_IMPLEMENTED | 主要依赖模型选择停止；只有外围硬预算 |
| Token/cost/aggregate byte/read budgets | PARTIALLY_IMPLEMENTED | 有结果大小/工具/时间预算；无 token、成本、累计读取预算 |
| Provider model capability discovery | NOT_IMPLEMENTED | provider/context window/max tokens 在 assembly 中硬编码 |

### 4.6 Knowledge VFS

| Requirement | Status | Evidence / Finding |
|---|---|---|
| `kb_list/kb_find/kb_grep/kb_read/kb_inspect` | IMPLEMENTED_AND_VERIFIED | 专项 integration PASS |
| Read-only logical paths | IMPLEMENTED_AND_VERIFIED | UUID 约束逻辑路径；不暴露 host shell/filesystem |
| Tenant + KB scope | IMPLEMENTED_AND_VERIFIED | server-side query scope 与隔离测试 |
| Bounded reads/results | IMPLEMENTED_AND_VERIFIED | 工具参数和服务端限制存在 |
| Production Pi reachability | NOT_IMPLEMENTED | `createKnowledgeVfsPiTools` 没有被生产 assembly 使用 |
| Historical version isolation | ARCHITECTURAL_MISMATCH | 查询 ready versions，缺少 active version 约束 |
| VFS findings → canonical Evidence | PARTIALLY_IMPLEMENTED | 读取 canonical nodes；未进入公开 result/citation assembly |

### 4.7 Graph / GraphRAG

| Requirement | Status | Evidence / Finding |
|---|---|---|
| Evidence-linked entity/relationship persistence | IMPLEMENTED_AND_VERIFIED | migration `0009` + integration PASS |
| Bounded AGE 1/2-hop traversal | IMPLEMENTED_AND_VERIFIED | tenant/KB labels，专项 integration PASS |
| Rebuildable graph generations | IMPLEMENTED_AND_VERIFIED | generation persistence 与 integration |
| Entity/relationship extraction | NOT_IMPLEMENTED | integration 直接提供 assertions；无 extractor/provider |
| Entity mentions and aliases | NOT_IMPLEMENTED | 无 mention/alias schema |
| Entity resolution/merge | NOT_IMPLEMENTED | 仅 normalized name/type/processor identity |
| Natural-language seed retrieval | PARTIALLY_IMPLEMENTED | 主要按 query substring 匹配 canonical name |
| Product ingestion wiring | NOT_IMPLEMENTED | delivery 不调用 graph index |
| Product search/Pi wiring | NOT_IMPLEMENTED | 默认 Pi assembly 不注入 graph |
| Community/global GraphRAG | NOT_IMPLEMENTED | ADR 明确延期；无 community/summary 流程 |
| Graph fact → supporting Evidence | IMPLEMENTED_AND_VERIFIED | schema/assembler 强制 evidence linkage；独立集成通过 |

### 4.8 Evidence, Citation and Source Viewer

| Requirement | Status | Evidence / Finding |
|---|---|---|
| Evidence from real canonical spans | IMPLEMENTED_AND_VERIFIED | quote 必须与 canonical/chunk 内容一致 |
| Page/section/node/offset/bbox preservation | PARTIALLY_IMPLEMENTED | 能保留 parser 提供的数据；不同格式完整度不同 |
| Citation resolves to source file | IMPLEMENTED_AND_VERIFIED | FAST E2E PASS |
| Citation/version consistency | ARCHITECTURAL_MISMATCH | assembler 只校验 document ID，不校验 document version ID |
| Exact quote in raw source bytes | PARTIALLY_IMPLEMENTED | canonical normalize 可移除 Markdown 标记/空行；quote 不保证是 raw bytes 连续子串 |
| Authorized source download | IMPLEMENTED_AND_VERIFIED | tenant isolation + E2E PASS |
| Source preview/highlight at citation location | NOT_IMPLEMENTED | UI 只有下载，无 viewer/position jump |
| Citation validation failure visibility | PARTIALLY_IMPLEMENTED | server 保证部分 invariant；没有用户级验证状态/诊断 |

### 4.9 API and UI

| Requirement | Status | Evidence / Finding |
|---|---|---|
| Health / KB create-list | IMPLEMENTED_AND_VERIFIED | API integration PASS |
| Document upload/list | IMPLEMENTED_AND_VERIFIED | E2E PASS |
| Job lookup | IMPLEMENTED_AND_VERIFIED | E2E PASS |
| Search FAST/AUTO/DEEP contract | PARTIALLY_IMPLEMENTED | 三种 route 可调用；AUTO/DEEP 不改变结果所有权 |
| Projection chunk preview | IMPLEMENTED_AND_VERIFIED | E2E/UI build PASS |
| Settings/capabilities | ARCHITECTURAL_MISMATCH | 默认报告未接通的 advanced capabilities 为 true |
| Graph API/UI | NOT_IMPLEMENTED | 无 route/view |
| Profile/ingestion studio | NOT_IMPLEMENTED | 无 profile CRUD、routing、reindex UI/API |
| Model management | NOT_IMPLEMENTED | 仅只读名称显示，无 registry/validation |
| Evaluation UI/API | NOT_IMPLEMENTED | 只有本地 harness/report |
| Search filters/pagination | NOT_IMPLEMENTED | list/search 缺少完整 pagination/filter contract |
| Browser UI E2E | NOT_IMPLEMENTED | 只有构建和 API/E2E，无 browser automation |

### 4.10 Security and Operations

| Requirement | Status | Evidence / Finding |
|---|---|---|
| Server-owned tenant scope | IMPLEMENTED_AND_VERIFIED | static token map；请求不能提交 tenant ID |
| Tenant isolation | IMPLEMENTED_AND_VERIFIED | KB/search/source integration PASS |
| Prompt cannot expand ACL/tool surface | IMPLEMENTED_AND_VERIFIED | tool closure + server scope；无 shell/filesystem tool |
| Production identity/RBAC/KB ACL | NOT_IMPLEMENTED | 只有静态 workspace bearer token |
| Secret redaction/no hardcoding | IMPLEMENTED_AND_VERIFIED | `.env` 边界与配置校验；未发现提交密钥 |
| Structured request/application logs | NOT_IMPLEMENTED | control plane `logger: false`；无统一结构日志 |
| Metrics/tracing/error tracking | NOT_IMPLEMENTED | 无持久 telemetry/OTel/metrics |
| Request/agent/job correlation | PARTIALLY_IMPLEMENTED | response 有 request ID、job ID；未贯穿持久 trace |
| Backpressure/streaming upload | NOT_IMPLEMENTED | 文件完整读入内存，Python 也读取完整 body |
| DB connection pooling | PARTIALLY_IMPLEMENTED | Node 有 pool；Python 常按操作新建连接 |
| Dependency license inventory | PARTIALLY_IMPLEMENTED | 本次可扫描；仓库无 LICENSE/NOTICE/自动 gate |

## 5. Critical Gaps by Priority

工作量：S（≤3 天）、M（约 1–2 周）、L（约 3–6 周）、XL（跨里程碑）。估算不包含组织审批和外部模型采购时间。

### P0-1 — Active version/index publication 缺失，导致旧版本和跨版本引用混用

- **Problem**：OpenSearch 查询只按 tenant、KB、kind 过滤；不按 active document version 或 published index generation 过滤。候选随后只按 `document_id` 聚合，Evidence assembler 也只校验 `document_id`。
- **Impact**：旧内容可能继续命中；一个结果可以声明 v1，却包含 v1/v2 的 citations 和 source files。用户无法确定回答依据的版本，破坏 evidence/citation 可追溯性。
- **Evidence**：`src/pi_rag/opensearch_bm25.py:148`；`src/pi_rag/retrieval.py:102`；`src/pi_rag/evidence.py:95`；补充 E2E 已复现。
- **Recommended fix**：增加明确的 active/published `DocumentVersion` 与 generation pointer；索引发布采用原子 alias/pointer；查询强制限定 published generation/version；聚合键改为 `(document_id, document_version_id)`；assembler 拒绝跨版本 evidence；为替换、回滚、重建建立测试。
- **Scope**：L。
- **Dependencies**：数据库迁移、BM25/vector/graph generation 语义、SearchResult contract 决策。

### P1-1 — Hybrid retrieval 只存在于孤立模块

- **Problem**：主 ingestion 不生成 embedding，主 search 不调用 vector/RRF/rerank，仓库没有真实 provider adapter；集成测试使用 deterministic fake。
- **Impact**：产品实际是 BM25 RAG，不能兑现 Hybrid RAG 的语义检索和 rerank 能力。
- **Evidence**：`src/pi_rag/delivery.py:166-186`；`src/pi_rag/vector_retrieval.py`；`src/pi_rag/vector_integration_check.py`。
- **Recommended fix**：实现集中式 HTTP Embedding/Rerank adapters；在 projection/index jobs 中按 content/model/version 生成 embedding；统一 BM25/vector candidate schema；RRF 后可选 bounded rerank；按 provider 健康与 index readiness 返回真实 capabilities。
- **Scope**：L。
- **Dependencies**：P0-1、model registry 最小字段、真实模型测试凭据。

### P1-2 — Pi 是搜索结果的旁路观察者，不是 retrieval owner

- **Problem**：AUTO/DEEP 先获得 FAST response，再运行 Pi；Pi 最终文本和新增 tool findings 没有参与公开 results/citations/source_files 组装。
- **Impact**：即使 Pi 发现更好证据，用户也看不到；route 名称与行为不一致。
- **Evidence**：`apps/control-plane/src/app.ts:397-432`。
- **Recommended fix**：让 Pi 输出受约束的 evidence selection/continuation decision，而非自由文本答案；所有工具返回统一 candidate/evidence refs；最终由确定性 assembler 生成稳定 response；FAST 保持无 agent 快路径。
- **Scope**：L。
- **Dependencies**：统一 retrieval tool contract、P0-1、P1-1。

### P1-3 — Knowledge VFS 与 Graph 工具未注入生产 Pi

- **Problem**：VFS adapter 和 graph optional tools 存在，但默认 `agent-search` assembly 只注入 BM25 candidates/evidence/deep BM25。
- **Impact**：所谓 slow retrieval 和 graph retrieval 在实际 AUTO/DEEP 请求中不可达。
- **Evidence**：`apps/control-plane/src/agent-search.ts:43-72`；`apps/control-plane/src/knowledge-vfs-pi.ts`。
- **Recommended fix**：按 capability/readiness 注入 VFS/graph；定义每次 read、累计 bytes、tool call、wall time 预算；VFS/graph 发现必须先解析到 canonical Evidence，再进入 assembler。
- **Scope**：M–L。
- **Dependencies**：P1-2；graph 还依赖 P1-5。

### P1-4 — Ingestion pipeline 同步、硬编码且不渐进

- **Problem**：上传请求中同步完成保存、解析、分块、BM25；profile 固定为 structure-aware/320；没有按阶段 worker jobs、自动 retry 或多索引 readiness。
- **Impact**：大文件容易超时/占内存；无法平滑重建 vector/graph；profile 变更不可运营。
- **Evidence**：`src/pi_rag/delivery.py:166-186`；`apps/control-plane/src/app.ts` multipart buffering。
- **Recommended fix**：保留现有 stage service，拆成 source-retain、canonicalize、project、lexical、embedding、graph、publish jobs；每阶段幂等；增加 progress、input hash、attempt、retry policy 与 manifest；上传返回 job。
- **Scope**：XL。
- **Dependencies**：P0-1 的 publication model、profile routing。

### P1-5 — Graph 缺少真实知识抽取和实体解析

- **Problem**：图存储/遍历可运行，但实体/关系断言只由测试直接构造；没有 mention、alias、merge、extractor 或 delivery wiring。
- **Impact**：新上传文档不会产生图，GraphRAG 对真实用户不可用。
- **Evidence**：`src/pi_rag/graph.py`、`src/pi_rag/graph_integration_check.py`、migration `0009`。
- **Recommended fix**：先实现 evidence-bound extraction schema 和 deterministic persistence；增加 EntityMention/Alias；采用保守 resolution 和人工可追踪 merge；再将 graph generation 接入 publish manifest。社区摘要应继续作为后续能力，不能冒充原始证据。
- **Scope**：XL。
- **Dependencies**：真实 LLM provider、P0-1、P1-4。

### P1-6 — 生产身份和细粒度授权缺失

- **Problem**：认证是静态 bearer token → 单 tenant，缺少 user、role、KB ACL、token lifecycle 和审计事件。
- **Impact**：适合本地/受控演示，不适合多用户生产环境。
- **Evidence**：`apps/control-plane/src/auth.ts` 及 authenticated integration check。
- **Recommended fix**：接入组织身份提供方；服务器解析 subject/tenant/roles；所有 KB/document/source/tool queries 强制 ACL；保留当前 tenant scope 作为底层 invariant。
- **Scope**：L。
- **Dependencies**：部署身份方案和产品角色模型。

### P1-7 — Citation 缺少严格 source viewer 定位语义

- **Problem**：citation quote 在 canonical 文本中可精确验证，但不保证是原始 Markdown/PDF bytes 的连续子串；UI 只下载文件，没有页/节点/bbox 高亮。
- **Impact**：用户能取得原文件，但不能稳定跳转到支持证据的位置。
- **Evidence**：`src/pi_rag/evidence_postgres.py`；`apps/web/app/page.tsx` source action。
- **Recommended fix**：明确 Citation 的 canonical quote 与 raw-source locator 两层契约；格式支持时提供 page/bbox/line；实现 source preview adapter 和定位 UI；无法精确定位时显式标记 locator quality。
- **Scope**：L。
- **Dependencies**：各 parser provenance 质量、P0-1。

### P2-1 — Capability reporting 与实际能力不一致

- **Problem**：control plane 默认把 vector/rerank/graph/VFS 全设为 true。
- **Impact**：UI 和 API 客户会认为高级能力已启用，掩盖配置/索引缺失。
- **Evidence**：`apps/control-plane/src/app.ts:109-118`。
- **Recommended fix**：capability 来源改为 provider health + adapter configuration + KB index manifest；未接通时为 false，并返回原因/readiness。
- **Scope**：S。
- **Dependencies**：最小 capability schema；最终应与 P1-1/P1-3/P1-5 统一。

### P2-2 — 可观测性不足

- **Problem**：control plane 关闭 logger；trace 不持久化；request/job/agent IDs 未贯穿；无 metrics/OTel。
- **Impact**：难以诊断 provider、检索质量、跨阶段延迟和租户问题，也无法审计 Pi 工具行为。
- **Evidence**：`apps/control-plane/src/app.ts:57`；无 SearchTrace migration。
- **Recommended fix**：结构化日志并默认脱敏；持久/可采样 SearchTrace；记录 tool、duration、count、status、安全输入摘要；增加 stage latency、error、queue、index freshness 指标，不记录 chain-of-thought 或完整私有内容。
- **Scope**：M。
- **Dependencies**：job/agent correlation schema。

### P2-3 — N+1、全量缓冲和缺少分页将限制规模

- **Problem**：evidence、preview、vector cache、graph persistence 存在逐条查询；文件完整缓冲；embedding/bulk 请求边界较粗；列表无完整分页。
- **Impact**：大文档、大 KB 或并发上传时延迟、内存和 DB 压力不可控。
- **Evidence**：`src/pi_rag/evidence_postgres.py`、`src/pi_rag/vector_postgres.py`、`apps/control-plane/src/app.ts`。
- **Recommended fix**：批量 SQL、server-side cursor/分页、streaming upload、chunked bulk、embedding batch ceiling、connection pool/statement timeout；用基准测试设定阈值。
- **Scope**：L。
- **Dependencies**：P1-4 pipeline，容量目标。

### P2-4 — Profile routing、重建和运营入口缺失

- **Problem**：虽然 profile/version/hash 表存在，但没有 KB default、document override、auto policy、outdated projection 检测或 reindex API/UI。
- **Impact**：无法根据文档类型使用 table/FAQ/code 等策略，也无法安全升级 chunking。
- **Evidence**：`src/pi_rag/delivery.py:174`；`src/pi_rag/chunking.py`。
- **Recommended fix**：实现 profile registry/router；先支持 fixed/structure/parent-child；增加 preview stats、dry run、rebuild generation 和原子 publish；其他策略按真实需求增量加入。
- **Scope**：L。
- **Dependencies**：P0-1、P1-4。

### P2-5 — License 和模型合规缺少仓库级闭环

- **Problem**：仓库没有 `LICENSE`/`NOTICE`；没有依赖/模型许可证 gate；实际部署模型许可证未知。
- **Impact**：无法仅凭仓库判断商业分发、归属声明和模型使用约束是否满足。
- **Evidence**：本地 Node/Python metadata scan；未发现仓库许可证文件。
- **Recommended fix**：明确项目许可证；生成 SBOM/third-party notices；CI 扫描依赖；model registry 保存 provider/model/version/license/source/approval；发布前法律复核 LGPL/CC-BY 等义务。
- **Scope**：M。
- **Dependencies**：组织许可证政策。此项不是法律意见。

### P3-1 — 评估覆盖面过窄

- **Problem**：现有 E2E evaluation 只有一个关键词型 case，不能证明自然语言、版本替换、混合检索、graph/VFS、引用定位质量。
- **Impact**：测试全绿仍可能发生本次发现的 P0。
- **Evidence**：`.runtime/test/evaluation-report.json` 在测试时显示 1 case；现有 E2E 主要走 FAST。
- **Recommended fix**：建立 golden dataset，覆盖 exact/natural/ambiguous/no-answer、multi-version、multi-tenant、PDF/table、hybrid、agent gap、graph/VFS、citation/source；CI 跑确定性子集，live-model 单独选择。
- **Scope**：M。
- **Dependencies**：各主链路完成后持续扩展。

### P3-2 — UI 仅覆盖基础演示路径

- **Problem**：只有 search/documents/settings 三个 view；无 graph、profile studio、model、evaluation、trace detail、source viewer。
- **Impact**：高级能力即使后端接通也无法运营和解释。
- **Evidence**：`apps/web/app/page.tsx:15`。
- **Recommended fix**：按后端真实性依次加入 index readiness、job progress、citation viewer、profile/reindex、trace、graph/evaluation；避免先做空 UI。
- **Scope**：L。
- **Dependencies**：对应后端 capability。

## 6. Architecture Deviations

### 6.1 与“Finder → Location → Reader → Evidence”的偏差

FAST 路径基本符合该结构；AUTO/DEEP 则把 agent 放在已完成的 FAST response 之后，Agent 的 Location/Evidence 发现没有成为最终 assembler 的输入。因此 Pi 目前更像 trace-producing sidecar，而不是 retrieval planner。

### 6.2 与“Hybrid RAG”的偏差

仓库有 vector、RRF、rerank 代码，但产品 ingestion/search 仍是 lexical-only。能力接口和 tool 名称把未接通模块描述为 hybrid，属于契约与运行事实不一致。

### 6.3 与“Knowledge VFS slow retrieval”的偏差

VFS 工具安全边界较好，但没有生产注入。DEEP route 目前只是提高 BM25 candidate limit，不是 controlled slow search。

### 6.4 与“Graph retrieval”的偏差

Graph storage/search 独立成立，却没有自动从文档生成 assertion，也没有进入 Pi/public search。当前应称为“graph foundation”，不能称为已交付 GraphRAG。

### 6.5 与“Derived indexes are rebuildable”的偏差

系统存有 generation 记录，但查询没有锁定 published generation，也没有完整 index manifest。旧 generation/旧 version 因而可能继续影响结果。可重建性不只是能重新写索引，还要求安全发布、切换、回滚和查询隔离。

### 6.6 与“every citation resolves to canonical evidence and original source”的偏差

单条 citation 的 canonical/source linkage 存在，但 result-level version invariant 不完整。只校验 document ID 不能保证同一 DocumentVersion；这是当前最严重的架构不变量缺口。

## 7. Dead, Duplicate, or Misleading Paths

### 7.1 生产不可达的实现

- `createKnowledgeVfsPiTools`：只有测试使用，生产 assembly 未导入。
- Graph optional Pi tools：runtime 能接受，默认 assembly 不提供。
- Vector/RRF/rerank：专项集成能运行，delivery/public search 不调用。
- Evaluation harness：本地可运行，API/UI 不可达。

这些代码不是完全 dead code，但属于“孤立能力岛”；继续扩展前应先接通一条最小产品路径。

### 7.2 重复/分叉流程

- 存在通用 canonicalization job runner，也存在 delivery 内部的整段同步状态机。
- internal `candidates`、公开 FAST retrieval、Pi 的 `hybrid_search` 共享 BM25 底层，却以不同名称表达不同能力。

建议以 stage services + persisted jobs 为单一写入编排，以统一 candidate/evidence contract 为单一查询编排。

### 7.3 误导性名称或状态

- `hybrid_search` 实际是 BM25。
- `deepSearch` 实际是更大 limit 的 BM25。
- capabilities 默认将未接通能力置为 true。
- 所有 work item 和 STATUS 标为完成，不能反映产品主链路缺口和 P0 版本问题。

## 8. Database Schema Audit

### 8.1 已有核心表

| Migration | Main entities |
|---|---|
| `0002` | knowledge_bases, documents, document_versions, source_files, canonical_documents, document_nodes |
| `0003` | ingestion_profiles, chunk_projections, chunks, chunk_spans, evidence, evidence_spans |
| `0005` | ingestion_jobs |
| `0007` | index_generations |
| `0008` | embedding_records |
| `0009` | entities, relationships, entity_evidence, relationship_evidence, graph_projection_generations |

### 8.2 优点

- 领域对象没有把 Document、Chunk、Evidence、Citation 混为一体。
- 关键表普遍携带 tenant/KB/document/version 维度。
- canonical、projection、embedding 和 graph generation 支持重建思路。
- evidence spans 保存 node/offset/page/bbox 等 provenance。
- entity/relationship 需要 evidence linkage，避免把图边直接当成已验证事实。

### 8.3 缺失或需修改

优先建议的 schema 变更：

1. `documents.active_document_version_id`，或独立 publication 表，明确对外可见版本。
2. KB/index family 的 published generation pointer/alias state，并记录 publish transaction。
3. SearchResult assembler 所需的 version-consistent constraints。
4. IndexManifest：canonical/lexical/vector/graph 的 status、generation、processor/model/version、error。
5. Model registry：provider、model、revision、dimension、token limits、capabilities、license metadata。
6. SearchTrace/AgentRun：仅保存安全工具轨迹、计数、时延、状态和关联 ID。
7. EntityMention/Alias/MergeEvent；需要人工可追踪的实体解析历史。
8. Profile assignment/routing policy 与 projection outdated 状态。

Citation 是否持久化应由产品审计需求决定；即使不持久化，也必须在响应 assembly 中强制 version/source invariant。

## 9. Public API Audit

### 9.1 当前公开 API

```text
GET  /health
GET  /v1/knowledge-bases
POST /v1/knowledge-bases
GET  /v1/knowledge-bases/:knowledgeBaseId/documents
POST /v1/knowledge-bases/:knowledgeBaseId/documents
GET  /v1/jobs/:jobId
GET  /v1/source-files/:sourceFileId
POST /v1/knowledge-bases/:knowledgeBaseId/search
GET  /v1/projections/:projectionId/chunks
GET  /v1/settings/capabilities
```

### 9.2 优点

- tenant ID 由服务端认证上下文提供，不接收客户端任意 tenant scope。
- 搜索输出保持 `query/results/citations/source_files/meta`，没有泄露 OpenSearch/DB schema。
- source download 再次进行 tenant scope 检查。
- error handler 通常不把 secret/内部异常完整暴露给客户端。

### 9.3 缺口

- search 缺少 metadata filter、pagination/cursor、minimum score、include flags、projection/profile、index readiness。
- 没有 profile CRUD/preview/reindex/publish API。
- 没有 graph exploration、model readiness、evaluation、trace retrieval API。
- capabilities 是静态声明，不是运行能力。
- upload 同步且完整缓冲，job contract 没有承担完整异步状态。
- 没有稳定的 citation locator/source preview API。

## 10. UI → API → Runtime Trace Audit

### 10.1 Upload

```text
UI Documents/upload
→ POST /v1/knowledge-bases/:id/documents
→ Fastify multipart toBuffer
→ internal Python delivery
→ S3 raw source
→ PostgreSQL document/version/canonical/projection/evidence
→ OpenSearch BM25
→ job/document response
```

结论：**可运行但同步、硬编码 profile、BM25-only。**

### 10.2 FAST Search

```text
UI Search FAST
→ POST /v1/knowledge-bases/:id/search
→ Python BM25 candidates
→ document aggregation
→ Evidence assembler
→ citations/source files
→ UI result cards/download
```

结论：**基础闭环已验证，但 version/generation P0 未满足。**

### 10.3 AUTO/DEEP Search

```text
UI Search AUTO/DEEP
→ FAST result is computed
→ Pi loop calls BM25 candidates/evidence/(larger-limit BM25)
→ Pi trace is appended
→ original FAST results/citations/source files are returned
```

结论：**Pi 运行存在，但没有拥有最终结果；VFS/graph/hybrid 不可达。**

### 10.4 Citation and Source

```text
UI citation/source action
→ source-file endpoint
→ tenant check
→ object-store bytes
→ browser download
```

结论：**授权下载已验证；没有页码/bbox/行级 viewer 跳转。**

### 10.5 Settings

```text
UI Settings
→ GET /v1/settings/capabilities
→ hard-coded defaults
→ advanced capabilities displayed as enabled
```

结论：**运行状态展示不可信，应尽快修正。**

## 11. Security Review

### 11.1 已满足的安全边界

- 静态 token 到 tenant 的映射使用服务器配置，避免客户端直接选择 tenant。
- KB、document、search、source 和 VFS 查询都在服务器侧携带 tenant/KB scope。
- Knowledge VFS 只接受受限逻辑路径，不暴露 shell、宿主文件系统或任意路径。
- HTML parser 禁止远程/本地任意资源抓取。
- secrets 来自根 `.env`，未在测试快照或日志中发现完整凭据。
- Pi 的 prompt 不能自行创建新工具或绕过服务端 scope。

### 11.2 尚不满足生产要求

- 无用户身份、角色、KB ACL、token expiry/rotation/revocation。
- 无安全审计事件、访问日志、异常检测和持久 tool trace。
- 全文件内存缓冲可能形成资源消耗攻击面。
- 未展示生产 rate limiting、quota、per-tenant concurrency、provider cost guard。
- P0 跨版本混用会造成数据语义越界，虽不是跨租户越权，仍是完整性风险。

## 12. Reliability, Performance and Observability

### 12.1 Reliability

已有 checksum、stable IDs、job attempts/lease 和 idempotent persistence，基础良好。主要不足是：

- 同步 delivery 将多个故障域绑在单一请求中。
- object store 与 DB 缺少补偿/outbox。
- `max(version)+1` 并发版本分配需要冲突重试策略。
- index publish 不原子，旧 generation 不隔离。
- 没有自动 worker/retry/dead-letter 运维闭环。

### 12.2 Performance

- upload 和 internal body 都完整读入内存，最大文件场景需要约束并发。
- evidence materialization、preview、embedding cache、graph persistence 有逐条 DB 调用。
- Python 数据库访问缺少统一 pool；多个操作频繁建立连接。
- OpenSearch bulk/embedding batch 缺少明确的 byte/item ceilings。
- 搜索 `top_k` 有上限，但文档/任务列表缺少系统化 pagination。

### 12.3 Observability

Pi trace 的安全方向正确：记录 tool、duration、count/status，而不暴露 chain-of-thought。但当前 trace 只在响应中，且应用日志关闭。生产至少需要：

- request_id、agent_run_id、tenant_id、KB/document/job ID 贯穿。
- stage/tool duration、result count、status、安全参数摘要。
- provider error class、retry、timeout、rate-limit 指标。
- index generation/readiness/freshness 指标。
- sampled trace persistence 与内容脱敏。

## 13. License and Supply-Chain Review

### 13.1 当前观察

- 本地 Node 依赖主要为 MIT、Apache-2.0、BSD、ISC。
- `@earendil-works/pi-*` metadata 显示 MIT。
- `sharp` Windows binary metadata 包含 `Apache-2.0 AND LGPL-3.0-or-later`。
- `caniuse-lite` 包含 CC-BY-4.0 metadata。
- Python 直接依赖大多为 MIT/Apache/BSD；`psycopg` metadata 为 LGPL-3.0-only。
- 没有在当前扫描中发现直接 AGPL/SSPL/BSL 依赖，但这不等于完整法律清查。
- 仓库没有项目级 `LICENSE` 或 `NOTICE`。
- 实际远程 LLM/embedding/rerank/vision 模型的权重、服务条款和商业许可未在代码中记录。

主要基础设施项目应继续以其官方许可文件为准：

- [Apache AGE LICENSE](https://github.com/apache/age/blob/master/LICENSE)
- [OpenSearch LICENSE](https://github.com/opensearch-project/OpenSearch/blob/main/LICENSE.txt)
- [SeaweedFS LICENSE](https://github.com/seaweedfs/seaweedfs/blob/master/LICENSE)

### 13.2 建议

1. 确定仓库本身的分发许可证并加入 LICENSE/NOTICE。
2. CI 生成 SBOM、第三方归属与 forbidden-license report。
3. 为动态/可选依赖和 Docker images 固定版本与 digest。
4. model registry 保存模型来源、revision、license、允许用途和审批状态。
5. 对 LGPL、CC-BY 和模型服务条款进行正式法律复核。

本节为工程风险识别，不构成法律意见。

## 14. Recommended Implementation Sequence

建议在现有架构上增量收敛，不重写代码库：

1. **修复版本/索引发布 P0**：active version、published generation、version-aware grouping、evidence invariant、回归测试。
2. **让能力报告诚实**：高级能力默认关闭，由 adapter health + KB manifest 驱动。
3. **接通真实 hybrid**：实现 embedding/rerank adapters；ingestion 生成 embedding；search 使用 BM25 + vector + RRF + bounded rerank。
4. **让 Pi 拥有 evidence selection**：工具返回统一 refs；Pi 规划检索，确定性 assembler 决定结果/citation；FAST 保持直接路径。
5. **接入 Knowledge VFS**：生产注入、严格累计预算、find/read 结果回到 canonical Evidence。
6. **建立渐进式 ingestion jobs**：拆阶段、manifest/readiness、自动 retry、原子 publish、profile routing/reindex。
7. **接入 evidence-linked graph**：真实抽取、mention/alias/resolution、graph generation；随后才开放 Pi graph tool。
8. **完善 citation/source viewer**：canonical quote + raw locator quality，PDF/page/bbox 或 text line 跳转。
9. **补生产底座**：身份/RBAC、结构日志、trace/metrics、rate limits、pool/batching、容量基准。
10. **扩充评估与供应链闭环**：golden sets、live-model suite、browser E2E、SBOM、model license gate。

前四步决定产品是否真正成为 Hybrid + Agentic RAG；第五至第七步决定是否兑现 VFS/Graph 定位；后续步骤决定能否可靠生产化。

## 15. Definition of Done

### 15.1 MVP Done

当且仅当以下条件同时满足，可称为本项目定位下的 MVP：

- 同一 Document 只有明确 published version 对外可检索；旧版本默认不可混入。
- lexical/vector index 使用同一 published generation，切换和回滚可验证。
- 上传 → canonical → selected profile → BM25 + embedding → searchable 为可重试、可观察路径。
- FAST 返回真实 hybrid/RRF 结果，可选 bounded rerank。
- AUTO 至少能由 Pi 选择检索工具和 evidence，选择结果真正进入公开 response。
- DEEP 能调用受限 Knowledge VFS，并把发现解析为 canonical Evidence。
- 每个 citation 与 result 的 document/version/source 一致，且 source 文件可授权访问。
- tenant isolation、no-answer、自然语言、旧版本、重复 retry、provider failure 均有 E2E。
- capabilities 只报告真实可用且当前 KB 已 ready 的能力。
- 基础结构日志、关联 ID、超时、turn/tool/result/token/读取预算存在。

Graph 不必阻塞最小 Hybrid + VFS Agentic MVP，但若产品宣传包含 GraphRAG，则 graph extraction/search/evidence closure 必须加入 MVP 条件。

### 15.2 V1 Done

V1 应在 MVP 上增加：

- 异步渐进式 pipeline、自动 retry/dead-letter、完整 IndexManifest。
- KB default、document override、auto profile routing、preview stats、reindex/publish UI。
- graph extraction、EntityMention/Alias、可追踪 resolution、evidence-backed graph search。
- citation source viewer 和 locator quality。
- 生产身份、role/KB ACL、审计日志、quota/rate limit。
- metrics/tracing/error tracking、性能基准、容量与恢复测试。
- graph/profile/models/evaluation/trace 的运营 UI。
- 多样 golden evaluation、live-model gate、browser E2E。
- SBOM、第三方 notices、模型许可证和发布审批闭环。

Community/global GraphRAG、自动摘要等可作为 V1 后续能力；其输出必须保持派生索引身份，不能替代 canonical Evidence。

## 16. Final Verdict

**PARTIALLY**

当前平台已具备扎实且经过验证的 lexical RAG 基础，以及相当一部分可复用的 hybrid、Pi、VFS、graph 组件。它不是概念验证空壳，但也尚未形成所声明的完整产品闭环。

在修复 P0 版本一致性、接通真实 hybrid、让 Pi 的检索选择进入最终 Evidence/Citation、注入 VFS/graph，并补齐渐进式 pipeline 与生产安全/观测之前，不能将其判定为 MOSTLY 或 YES。

最准确的产品描述是：

> **一个已验证 FAST BM25 + canonical evidence/source closure 的 RAG 基础平台，附带尚未接入主链路的 hybrid、Knowledge VFS 与 evidence-linked graph 能力，以及一个目前只产生辅助 trace 的 Pi agent runtime。**
