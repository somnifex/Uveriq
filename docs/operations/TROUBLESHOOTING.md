# 故障排除

常见失败模式及其修复。所有命令都限定在仓库和 `uveriq-dev` Compose 边界内。

## 健康检查未就绪

控制平面 `/health` 把每个依赖（`configuration`、`postgresql`、`opensearch`、`object_storage`）报告为 `ready` / `unavailable` / `not_checked`。未就绪时返回 503。

```powershell
curl -s http://127.0.0.1:3001/health
scripts/infra.ps1 ps
```

修复特定的不可用依赖：

- **postgresql 不可用** —— 存储是否在运行？`scripts/infra.ps1 up -d --wait`。检查迁移：`scripts/infra.ps1 --profile tools run --rm migrate upgrade head`。
- **opensearch 不可用** —— OpenSearch 需要时间变就绪（健康检查 `wait_for_status=yellow`）。增加等待时间；确保其容器有 2 GB 内存可用。
- **object_storage 不可用** —— 验证 `OBJECT_STORAGE_ENDPOINT` 指向 SeaweedFS 主机（127.0.0.1:18333）且容器健康。

## 端口已被占用

该栈绑定 localhost 端口 3000（web）、3001（控制平面）、18080（交付）、55432（postgres）、19200（opensearch）、18333（对象存储）。`infra/docker-compose.dev.yml` 中存在覆盖项（`POSTGRES_PORT`、`OPENSEARCH_PORT`、`OBJECT_STORAGE_PORT`、`INTERNAL_DELIVERY_PORT`），控制平面用 `CONTROL_PLANE_PORT`。

在 Windows 上查找什么占用了端口：

```powershell
Get-NetTCPConnection -LocalPort 3001 -State Listen
```

## 基础设施无法启动（WSL / Docker）

`infra.ps1` 驱动 `wsl.exe -- docker compose`。如果失败：

1. 确认 WSL 和 Docker Desktop 在运行。
2. 确认 Docker 使用 WSL 2。
3. 确认没有其他东西绑定到服务端口。

不要运行 `docker system prune` 或触碰 `uveriq-dev` 之外的资源。

## 启动时的配置错误

控制平面用 zod schema 校验 `.env`，并在启动时记录一个 `ConfigurationError`，列出具体字段。常见原因：

- 某必需变量缺失或为空（例如存储 URL）。
- `CONTROL_PLANE_TENANT_ID` 不是有效 UUID，或只设置了 `CONTROL_PLANE_API_TOKEN`/`CONTROL_PLANE_TENANT_ID` 之一。
- 只设置了 `INTERNAL_DELIVERY_URL`/`INTERNAL_SERVICE_TOKEN` 之一。
- 设置了视觉变量但缺少 `VISION_MODEL`。

参见[配置](../getting-started/CONFIGURATION.md)。

## 浏览器无法认证

浏览器要求输入工作台访问密钥（`CONTROL_PLANE_API_TOKEN`）。确认：

- `.env` 设置了 `CONTROL_PLANE_API_TOKEN` 和 `CONTROL_PLANE_TENANT_ID`。
- 编辑 `.env` 后重启了控制平面。
- 输入的密钥与 `CONTROL_PLANE_API_TOKEN` 匹配。

## 搜索只返回 FAST/降级

AUTO/DEEP 和向量/重排取决于配置的提供方以及知识库的已发布索引。检查能力视图：

```powershell
curl -s "http://127.0.0.1:3001/v1/settings/capabilities?knowledge_base_id=<id>" -H "authorization: Bearer <key>"
```

每个被禁用的能力携带一个 `unavailable_reason`（`provider_unconfigured`、`index_not_ready` 等）。没有嵌入提供方时，搜索仅 BM25；没有 LLM 提供方时，AUTO/DEEP 和图抽取不可用。

## 智能体路由报错或超时

AUTO/DEEP 运行有界（轮次、工具调用、超时、字节预算）。响应 `meta` 中的 `agent_turn_budget`、`agent_tool_budget`、`agent_timeout` 或 `pi_selection_unavailable` 等警告表明智能体触达某个界限或未产生证据选择——API 回退到降级的 FAST 响应。确保 LLM 提供方可达，且查询能从知识库回答。

## 交付失败

交付任务最多重试三次，并报告状态和 `last_error_code`。失败被归类为 `invalid_source`（永久，例如不可解析/损坏的文件、超过 50 MB 上限）或 `temporary_failure`（可重试，例如提供方/基础设施错误）：

```powershell
curl -s http://127.0.0.1:3001/v1/jobs/<jobId> -H "authorization: Bearer <key>"
```

重新上传修复后的文件会创建新版本。图抽取失败对词法/向量发布是非致命的，因此即使图索引报告错误，文档仍可搜索。

## 本地测试失败

默认的 `scripts/verify-project.ps1` 不需要 Docker 或实时模型。如果 pytest 失败，直接运行它查看详情：

```powershell
uv run pytest
```

如果集成套件失败，确保存储已启动且迁移已应用，然后重新运行特定套件（`scripts/test-<name>.ps1`）。集成套件在每次运行后清理 `uveriq-dev` 资源。
