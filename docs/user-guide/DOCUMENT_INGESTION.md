# 文档摄入

文档通过上传进入平台，经交付管道处理，只有在发布后才变得可搜索。

## 支持的格式

| 格式     | 媒体类型                                              | 解析器                                 |
| -------- | ----------------------------------------------------- | -------------------------------------- |
| 纯文本   | `text/plain`                                          | `PlainTextParser`（确定性、本地）      |
| Markdown | `text/markdown`                                       | `MarkdownParser`（确定性、本地）       |
| PDF      | `application/pdf`                                     | `DoclingParser`                        |
| DOCX     | `application/vnd.openxmlformats-officedocument.*`     | `DoclingParser`                        |
| PPTX     | `application/vnd.openxmlformats-officedocument.*`     | `DoclingParser`                        |
| HTML     | `text/html`                                           | `DoclingParser`                        |

单次上传上限为 **50 MB**。由 Docling 解析的 PDF 单元格携带包围盒溯源。

## 交付管道

每次上传都经过一个分阶段管道：

```
upload
-> 保留源文件（不可变，校验和验证）
-> 创建文档版本
-> 检测并解析
-> 规范化（带溯源的有序文档节点）
-> 选择摄入画像
-> 构建块投影
-> 索引词法 / 向量 / 图
-> 校验并发布
```

### 源保留

原始文件作为**不可变**对象写入 S3 兼容对象存储。校验和在写入和读出时都验证，因此你取回的内容与你上传的内容逐字节一致。

### 文档版本

新的字节序列创建新的 `DocumentVersion`。重复的相同输入被去重。每个文档跟踪一个版本号；最新的健康版本是默认可搜索的版本。

### 规范化

解析产生由有序 `DocumentNode` 对象组成的格式中立 `CanonicalDocument`。在解析器提供时保留溯源（页、张、节、偏移、包围盒、解析器版本）。规范知识是权威的，绝不因重新索引而被删除。

### 分块

一个有版本的**摄入画像**选择分块策略和大小/重叠预算。已实现的策略：

- **结构感知**（交付默认值）—— 尊重文档结构。
- **固定 token** —— 带重叠的固定大小 token 窗口。
- **父子** —— 叶子块加一个父上下文块。

详情参见[摄入画像](INGESTION_PROFILES.md)。

### 索引与图

块被索引到 BM25（始终）和向量（当配置了嵌入提供方时）。发布之后，运行一个可选的证据链接图过程——当配置了 LLM 提供方时，对实体和关系做真实 LLM 图抽取。图抽取失败是**非致命的**：文档仍可通过词法和向量索引搜索。

### 发布

一个文档版本只有在必需投影成功且引用检查通过后才变得可搜索。发布是原子的；失败的向量构建让此前的发布保持有效。部分失败保持可观测、可重试，且从不静默替换最后一个健康的可搜索版本。

## 用任务跟踪交付

每次上传由一个交付任务跟踪：

- `stage` —— 当前管道阶段。
- `processor_name` / `processor_version` —— 标识交付处理器。
- `status` —— `queued` / `running` / `retryable` / `failed` / `succeeded`。
- `attempt_count` / `max_attempts` —— 交付最多重试三次。
- `lease_expires_at` —— 任务租约。

```
GET /v1/jobs/:jobId
Authorization: Bearer <workspace key>
```

## 列出和预览文档

一个知识库的文档及其交付状态：

```
GET /v1/knowledge-bases/:knowledgeBaseId/documents
Authorization: Bearer <workspace key>
```

投影的块预览（用于 UI 的文档检查器）：

```
GET /v1/projections/:projectionId/chunks
Authorization: Bearer <workspace key>
```

## 下载原始源

```
GET /v1/source-files/:sourceFileId
Authorization: Bearer <workspace key>
```

源文件以其原始媒体类型和 content-disposition 头提供。授权在读取时重新检查。

## 重试与幂等

交付是有版本的、幂等的、可重试的和可重建的。一个调用方稳定构建键统一词法和向量构建尝试，因此重试从不复制版本、块、嵌入、图断言或任务。

## 下一步

- [摄入画像](INGESTION_PROFILES.md)
- [搜索](SEARCH.md)
- [引用](CITATIONS.md)
