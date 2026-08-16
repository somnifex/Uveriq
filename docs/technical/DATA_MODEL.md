# 数据模型

知识模型把实体分为三类：权威、派生和响应。这一区分至关重要——参见[架构](ARCHITECTURE.md)和[白皮书](TECHNICAL_WHITEPAPER.md)。

## 权威实体

| 实体                  | 职责                               |
| ------------------- | -------------------------------- |
| `KnowledgeBase`     | 租户范围的集合、策略和检索边界。                 |
| `Document`          | 稳定逻辑文档身份。                        |
| `DocumentVersion`   | 由源校验和创建的不可变版本。                   |
| `SourceFile`        | 原始对象：媒体类型、大小、校验和（SHA-256）、存储定位符。 |
| `CanonicalDocument` | 文档版本的有版本、格式中立表示。                 |
| `DocumentNode`      | 带文本/内容和源位置的有序结构单元。               |
| `Evidence`          | 适合事实支撑的规范区间。                     |

## 派生实体

| 实体                 | 职责                 |
| ------------------ | ------------------ |
| `IngestionProfile` | 有版本的解析/分块/丰富/索引策略。 |
| `ChunkProjection`  | 对一个规范文档的一次可复现分块运行。 |
| `Chunk`            | 链接到规范节点/区间范围的检索单元。 |
| `EmbeddingRecord`  | 某个投影单元的模型/版本专属向量。  |
| `Entity`           | 带溯源的抽取图节点。         |
| `Relationship`     | 带支撑证据引用的抽取图边。      |
| `IndexGeneration`  | 后端投影版本和发布状态。       |

## 响应实体

| 实体                     | 职责                    |
| ---------------------- | --------------------- |
| `SearchResult`         | 带分数解释的排序结果，通常为文档级。    |
| `Citation`             | 对一条或多条经校验证据区间的响应局部引用。 |
| `SourceFileDescriptor` | 已授权文件身份和检索/预览元数据。     |

## 必需关系

```text
KnowledgeBase 1--* Document
Document 1--* DocumentVersion
DocumentVersion 1--1 SourceFile
DocumentVersion 1--* CanonicalDocument
CanonicalDocument 1--* DocumentNode
CanonicalDocument 1--* ChunkProjection
ChunkProjection 1--* Chunk
Evidence *--1 CanonicalDocument
Evidence *--* DocumentNode
Citation *--* Evidence
Relationship *--* Evidence
```

## 不变量

- `Document != DocumentVersion != CanonicalDocument`。
- `Chunk != Evidence != Citation`。特别是 `Evidence != Citation`：证据是规范、稳定的；引用是响应局部的引用。
- `Graph edge != verified fact`。图陈述在被引用前必须解析为证据。
- 派生记录包含其算法/模型/配置版本。
- 稳定 id 和唯一性约束使重试幂等。
- 规范与证据定位字段保持足以恢复源上下文。
- 删除或取代某个索引从不删除权威源/规范数据。
- 图置信度从不取代证据溯源。

schema 由 Python 通过 Alembic 迁移拥有（参见[基础设施](INFRASTRUCTURE.md)）。
