# 摄入架构

本页深入描述交付管道和分块。面向用户的视角参见[文档摄入](../user-guide/DOCUMENT_INGESTION.md)和[摄入画像](../user-guide/INGESTION_PROFILES.md)。

## 管道

```text
upload
-> 保留源文件
-> 创建文档版本
-> 检测并解析
-> 规范化
-> 选择摄入画像
-> 构建块投影
-> 嵌入 / 索引 / 抽取图
-> 校验并发布
```

每个阶段记录输入身份、处理器/模型版本、状态、尝试、耗时和安全错误详情。重试某阶段必须绝不复制版本、块、嵌入、图断言或任务。

## 源与规范层

- 保留每个被接受的原始文件及其校验和。对象存储在写入和读出时都验证 SHA-256 校验和。
- 新的字节序列创建新的 `DocumentVersion`；重复的相同输入被去重。
- 解析产生由有序 `DocumentNode` 对象组成的格式中立 `CanonicalDocument`。
- 在可用时保留溯源（页、张、表、节路径、偏移、包围盒、解析器版本）。
- 重新分块作用于规范数据，从不重新解析源。

已实现的解析器（`src/pi_rag/ingestion/canonicalization.py`、`src/pi_rag/ingestion/docling_parser.py`）：

- `PlainTextParser` —— `text/plain`。
- `MarkdownParser` —— `text/markdown`。
- `DoclingParser` —— `application/pdf`、DOCX、PPTX、`text/html`；50 MB 上限；PDF 单元格携带包围盒溯源。

## 摄入画像

一个 `IngestionProfile` 选择解析选项、分块策略和大小/重叠预算。`ProfileService` 持久化画像；交付通过 `ProfileRouter` 解析画像（默认：`default-structure`，结构感知，320 token 上限）。

已实现的分块策略（`src/pi_rag/chunking.py`）：

- `StructureAwareChunker`（交付默认值）。
- `FixedTokenChunker`。
- `ParentChildChunker`。

架构还命名了 `table-aware`、`semantic`、`faq-aware`、`clause-aware` 和 `code-aware` 策略。只有上面三种已实现；其余是预留给未来工作的枚举值。

## 交付编排

`DeliveryCoordinator`（`src/pi_rag/delivery.py`）同步运行整个管道：

1. `ensure_job` → `claim_job`（租约，尝试上限 3）。
2. `canonicalize` → 规范文档。
3. `select` 画像 → `create` 画像 → `project` 块。
4. `index` 词法（BM25）、可选 `index` 向量（嵌入提供方）。
5. `complete` 原子地发布词法（和向量）代。
6. 可选的 `graph_indexer.index` 在发布后运行；图失败是非致命的。

构建键是任务 id，因此词法和向量构建尝试共享一个调用方稳定身份。失败被归类为 `invalid_source`（永久）或 `temporary_failure`（可重试）。

## 发布清单

`PostgresDeliveryRepository` 原子地将发布清单和修订指针写入 `document_publications` + `document_publication_history`。查询被限制在就绪、当前已发布的代。失败的向量构建让此前的发布保持有效。支持回滚。

## 任务模型

`IngestionJob` 记录 `stage`、`processor_name`/`processor_version`、`status`（`queued`/`running`/`retryable`/`failed`/`succeeded`）、`attempt_count`/`max_attempts` 和 `lease_expires_at`。

## 相关

- [检索架构](RETRIEVAL_ARCHITECTURE.md) —— 已发布文档在查询时发生什么。
- [数据模型](DATA_MODEL.md) —— 实体关系。