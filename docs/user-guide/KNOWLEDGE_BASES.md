# 知识库

**知识库**是平台的租户范围集合与检索边界。文档被上传进一个知识库，搜索针对一个知识库进行。所有访问——在 API 和 Knowledge VFS 层面——在返回任何候选或文件之前，都会针对租户和知识库重新检查。

## 知识库是什么

一个知识库包含：

- **`slug`** —— 一个简短、URL 安全的标识符（1–63 字符）。
- **`name`** —— 一个人可读的显示名（1–200 字符）。
- **`created_at`** —— 一个 ISO 时间戳。

Slug 必须唯一。用已存在的 slug 创建知识库会返回 slug 冲突。

## 创建知识库

在浏览器工作台中，从首页视图输入 slug 和名称来创建知识库。通过 API：

```
POST /v1/knowledge-bases
Authorization: Bearer <workspace key>
Content-Type: application/json

{ "slug": "hr-policies", "name": "HR Policies" }
```

成功创建的知识库返回 `201`；已存在的 slug 返回 `409`。

## 列出知识库

浏览器工作台列出限定到活动租户的知识库。

```
GET /v1/knowledge-bases
Authorization: Bearer <workspace key>
```

## 每个知识库的能力

搜索路由和检索索引不是全局的——它们取决于配置的提供方**以及**所选知识库的已发布索引。能力视图按知识库读取这些内容：

```
GET /v1/settings/capabilities?knowledge_base_id=<id>
Authorization: Bearer <workspace key>
```

响应报告 `bm25`、`vector`、`rerank`、`graph` 和 `knowledge_vfs` 中哪些可用，宣传哪些智能体路由（`fast`/`auto`/`deep`），以及配置的模型名称。每个被禁用的能力都携带 `unavailable_reason`，以便 UI 解释原因（例如，当没有设置嵌入提供方时，vector 为 `provider_unconfigured`）。

浏览器 UI 按所选知识库刷新此信息，并只暴露当前支持的搜索路由。

## 多租户隔离

在返回候选或文件之前，强制租户和知识库授权。跨租户访问由评估数据集的隔离用例覆盖。一个请求不能读取其租户之外的知识库中的文档、源文件或进行搜索。

## 下一步

- [文档摄入](DOCUMENT_INGESTION.md) —— 上传并交付到知识库。
- [搜索](SEARCH.md) —— 查询一个知识库。
