# API 参考

平台暴露两个 HTTP 界面外加一个浏览器代理。**控制平面**是经过身份认证的公共 API。**内部交付 API** 是控制平面内部调用的 Python 运行时。Next.js web 工作台通过 `apps/web/app/api/platform/[...path]` 代理所有调用，把工作台密钥转换成 `Authorization` 头。契约位于 `packages/contracts/src/index.ts`（`contractVersion: "v1"`）。

## 身份认证

控制平面端点需要：

```
Authorization: Bearer <workspace key>
```

该密钥对应 `CONTROL_PLANE_API_TOKEN`，限定到 `CONTROL_PLANE_TENANT_ID`。当前身份边界（`StaticBearerAuthenticator`）把密钥视为该租户的 `admin` 主体。当身份认证已配置时，缺失或无效的密钥返回 `401`；角色不足返回 `403`；按主体的限流返回 `429`。

错误使用一致的封装：

```jsonc
{ "error": { "code": "invalid_request", "message": "..." } }
```

常见错误码：`invalid_request`（400）、`forbidden`（403）、`not_found`（404）、`slug_conflict`（409）、`rate_limited`（429）、`service_unavailable`（503）、`authentication_unavailable`（503）。

## 健康

### `GET /health`（控制平面）

报告 `configuration`、`postgresql`、`opensearch` 和 `object_storage` 的就绪状态。就绪时返回 200，否则 503。

```jsonc
{ "status": "ready", "dependencies": { "configuration": { "status": "ready" }, ... } }
```

### `GET /health`（内部交付 API）

内部运行时启动时返回 `{ "status": "ready" }`。

## 知识库

### `GET /v1/knowledge-bases`

列出限定到活动租户的知识库。

```jsonc
{ "items": [{ "id": "...", "slug": "...", "name": "...", "created_at": "..." }] }
```

### `POST /v1/knowledge-bases`

创建一个知识库。请求体：`{ "slug": string (1–63), "name": string (1–200) }`。创建返回 `201`，已存在的匹配 slug 返回 `200`，slug 冲突返回 `409`。

## 文档与任务

### `GET /v1/knowledge-bases/:knowledgeBaseId/documents`

列出知识库中的文档及交付状态。

### `POST /v1/knowledge-bases/:knowledgeBaseId/documents`

以 `multipart/form-data` 上传文档。字段：`file`（一个文件，≤ 50 MB）、`title`、`external_key`。以 `201` 返回文档项。

### `GET /v1/jobs/:jobId`

返回交付任务：`stage`、`processor_name`/`processor_version`、`status`（`queued`/`running`/`retryable`/`failed`/`succeeded`）、`attempt_count`/`max_attempts`、`lease_expires_at` 和 `last_error_code`。

### `GET /v1/source-files/:sourceFileId`

以其媒体类型和 content-disposition 头下载原始源文件。授权在读取时重新检查。

## 搜索

### `POST /v1/knowledge-bases/:knowledgeBaseId/search`

请求体：`{ "query": string (1–4000), "route": "fast"|"auto"|"deep", "limit": 1–100 }`。`route` 默认为 `fast`；`limit` 默认为 10。

响应（完整形状参见[搜索](../user-guide/SEARCH.md)）：

- `results[]` —— 带 `citation_ids` 的文档级结果。
- `citations[]` —— 带 `locator` 的证据级引用。
- `source_files[]` —— 可检索的源描述符。
- `meta` —— `request_id`、`route`、`duration_ms`、`warnings`、`trace`。

当请求 AUTO/DEEP 但不可用（无 LLM 提供方、智能体错误或无 Pi 选择）时，API 返回带 `agent_route_unavailable` 或 `pi_selection_unavailable` 等警告的降级 FAST 响应。

### `GET /v1/projections/:projectionId/chunks`

投影的块预览：`{ projection_id, chunks[] }`，其中每个块有 `id`、`ordinal`、`kind`（`leaf`/`parent`/`child`）、`parent_chunk_id`、`content`、`token_count` 和 `spans[]`。

## 能力

### `GET /v1/settings/capabilities?knowledge_base_id=<id>`

```jsonc
{
  "retrieval": { "bm25": true, "vector": true, "rerank": true, "graph": true, "knowledge_vfs": true },
  "agent_routes": ["fast", "auto", "deep"],
  "models": { "embedding": "...", "rerank": "...", "llm": "...", "vision": null },
  "scope": { "knowledge_base_id": "..." },
  "unavailable_reasons": { "retrieval": { "vector": "index_not_ready" }, "agent_routes": {} }
}
```

不可用的能力携带一个原因（`provider_unconfigured`、`index_not_ready`、`provider_unhealthy` 等）。

## 内部交付 API

这些端点只供控制平面使用，用内部服务 token 和租户头认证：

```
Authorization: Bearer <INTERNAL_SERVICE_TOKEN>
x-tenant-id: <tenant-uuid>
```

| 方法与路径 | 用途 |
|---|---|
| `POST /internal/v1/knowledge-bases/{kb}/documents` | 把文档上传进交付。 |
| `GET /internal/v1/knowledge-bases/{kb}/documents` | 列出文档。 |
| `GET /internal/v1/knowledge-bases/{kb}/capabilities` | 读取能力。 |
| `GET /internal/v1/jobs/{jobId}` | 读取一个任务。 |
| `GET /internal/v1/source-files/{id}` | 下载一个源文件。 |
| `POST /internal/v1/knowledge-bases/{kb}/search` | 运行快速搜索路径。 |
| `POST /internal/v1/knowledge-bases/{kb}/search/assemble` | 从候选选择组装响应。 |
| `GET /internal/v1/projections/{id}/chunks` | 块预览。 |
| `POST /internal/v1/knowledge-bases/{kb}/tools/candidates` | Finder 候选（Pi 工具）。 |
| `POST /internal/v1/knowledge-bases/{kb}/tools/evidence` | 把块解析为证据（Pi 工具）。 |
| `POST /internal/v1/knowledge-bases/{kb}/tools/graph` | 图候选（Pi 工具）。 |

这些位于 `src/uveriq/delivery_api.py`。
