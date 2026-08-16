# 引用与源定位

一条引用把公共搜索结果连接到支撑它的规范证据，并进一步链接到原始源文件。任何不能解析为经校验证据的内容都不会被引用。

## 证据链

```
query -> result -> evidence -> citation -> source file
```

- **证据（Evidence）** 是一个规范区间（处于某字符范围内的一个或多个文档节点），
  可以支撑事实性声明。
- **引用（Citation）** 是对一条或多条经校验证据区间的响应局部引用。
- **源文件（Source file）** 是原始上传文档，可按 id 检索。

没有可解析证据的引用绝不会出现。版本校验是关闭即失败的：证据只对正在组装的精确文档版本被引用。

## 定位质量

当溯源可用时，每条引用通过 `CitationLocator` 携带一个精确位置：

| 字段                     | 含义                                       |
| ------------------------ | ------------------------------------------ |
| `quality`                | `page`、`line`、`section` 或 `unavailable` |
| `page`                   | 页码（通过 Docling 解析的 PDF/PPTX）       |
| `bbox`                   | 包围盒（PDF 单元格）                       |
| `line_start` / `line_end`| 行区间                                     |
| `section`                | 节路径                                     |

定位质量从规范溯源经证据流入引用契约和 UI，因此用户可以跳到源中的精确位置，而不仅是文档。

## 在响应中读取引用

在搜索响应中（参见[搜索](SEARCH.md)）：

- `results[].citation_ids` 引用 `citations[]`。
- 每条 `citation` 携带 `evidence_ids`、一个 `quote`、`source_file_id`、`page`、`section`
  和一个 `locator`。
- `source_files[]` 提供下载用的描述符。

## 下载源

```
GET /v1/source-files/:sourceFileId
Authorization: Bearer <workspace key>
```

该文件以其原始媒体类型和 content-disposition 头提供。授权在读取时重新检查，因此下载始终受租户和知识库门控。

## 保证

- 引用必须解析为规范证据；证据必须解析为原始源版本。
- 缺少可解析证据的结果可能只作为非事实诊断出现，绝不作引用。
- 图置信度从不取代证据溯源。

## 下一步

- [搜索](SEARCH.md)
- [文档摄入](DOCUMENT_INGESTION.md)
