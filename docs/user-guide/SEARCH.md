# 搜索

搜索是核心检索界面。一个查询产生稳定的响应：文档级结果、证据级引用和源文件描述符。

## 路由

搜索有三种路由。控制平面通过查询当前能力来决定哪些可用。

- **FAST** —— 确定性混合检索。它应用元数据过滤、BM25 和（在配置时）向量检索，确定性地归一化并融合候选列表（倒数排名融合），可选地对一个有界前缀重排，读取规范证据，并组装响应。不涉及智能体。
- **AUTO** —— 一个 Pi 智能体在界定的工具上规划检索（混合搜索、证据读取、深层搜索、图搜索和 Knowledge VFS），然后一个确定性组装器根据智能体的证据选择构建公共响应。
- **DEEP** —— 相同的智能体中介路径，但预算更大、更慢。

智能体的自由文本从不进入公共响应。如果智能体未产生选择，API 返回带警告的降级 FAST 响应。

## 发起一次搜索

在浏览器工作台中选择一个知识库、选择一个路由并输入查询。通过 API：

```
POST /v1/knowledge-bases/:knowledgeBaseId/search
Authorization: Bearer <workspace key>
Content-Type: application/json

{ "query": "who owns the retention policy", "route": "deep", "limit": 5 }
```

- `query` —— 必填，1–4,000 字符。
- `route` —— `fast`（默认）、`auto` 或 `deep`。
- `limit` —— 1–100，默认 10。

## 响应契约

```jsonc
{
  "query": "...",
  "results": [                       // 文档级结果
    {
      "document_id": "...",
      "document_version_id": "...",
      "title": "...",
      "score": 0.9,
      "citation_ids": ["..."],
      "snippet": "..."
    }
  ],
  "citations": [                     // 证据级引用
    {
      "id": "...",
      "evidence_ids": ["..."],
      "source_file_id": "...",
      "quote": "...",
      "page": 3,
      "section": null,
      "locator": { "quality": "page", "page": 3, "bbox": null, "line_start": null, "line_end": null, "section": null }
    }
  ],
  "source_files": [                  // 可检索的源描述符
    {
      "id": "...",
      "document_version_id": "...",
      "filename": "...",
      "media_type": "...",
      "byte_size": 1234,
      "access_path": "..."
    }
  ],
  "meta": {
    "request_id": "...",
    "route": "deep",
    "duration_ms": 320,
    "warnings": [],
    "trace": [                        // 适用的安全智能体工具轨迹
      { "tool": "hybrid_search", "status": "succeeded", "duration_ms": 40, "result_count": 10, "input_summary": "bounded Pi retrieval tool" }
    ]
  }
}
```

该 schema 在 `packages/contracts` 中版本化（`contractVersion: "v1"`）。

## 能力与降级

实际参与的索引取决于配置。当向量/重排或智能体路由未配置时，FAST 降级为 BM25，UI 隐藏不可用的路由。当另一路由仍有效时，失败的可选后端会带警告降级。

## 下一步

- [引用](CITATIONS.md) —— 证据和源定位如何工作。
- [知识库](KNOWLEDGE_BASES.md)
- [技术白皮书](../technical/TECHNICAL_WHITEPAPER.md)
