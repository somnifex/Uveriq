# 基础设施

开发基础设施刻意设计为可丢弃。PostgreSQL、OpenSearch 和对象存储只在项目自有的 `pi-rag-dev` Compose 边界内运行，使用容器 `tmpfs` 且无命名卷。

## 服务

Compose 文件 `infra/docker-compose.dev.yml` 定义：

| 服务               | 镜像                                   | 用途                             | 宿主端口  |
| ---------------- | ------------------------------------ | ------------------------------ | ----- |
| `postgres`       | `apache/age:release_PG18_1.7.0`      | 规范存储 + Apache AGE 图            | 55432 |
| `opensearch`     | `opensearchproject/opensearch:3.7.0` | BM25 和向量投影                     | 19200 |
| `object-storage` | `chrislusf/seaweedfs:4.29`           | 不可变源文件（S3 兼容）                  | 18333 |
| `migrate`        | `infra/Dockerfile.migrations`        | Alembic 迁移（tools profile）      | —     |
| `python-tool`    | `infra/Dockerfile.migrations`        | 交付镜像中的临时 Python（tools profile） | —     |
| `delivery-api`   | `infra/Dockerfile.migrations`        | 内部交付 HTTP API                  | 18080 |

端口可通过 `POSTGRES_PORT`、`OPENSEARCH_PORT`、`OBJECT_STORAGE_PORT` 和 `INTERNAL_DELIVERY_PORT` 配置（默认值如上）。服务只绑定到 localhost。

## 运行基础设施

```powershell
scripts/infra.ps1 up -d --wait        # 启动存储，等待健康
scripts/infra.ps1 --profile tools run --rm migrate upgrade head   # 应用迁移
scripts/infra.ps1 --profile tools up -d delivery-api              # 启动交付 API
scripts/infra.ps1 ps                  # 状态
scripts/infra.ps1 down                # 停止并丢弃可丢弃数据
```

`infra.ps1` 驱动 `wsl.exe -- docker compose`，并限定在 `pi-rag-dev` 项目。它从不触碰其他项目的容器、网络、镜像或卷。

## Schema 迁移

Python 通过 **Alembic** 拥有数据库 schema。迁移文件位于 `migrations/versions/` 下（当前 0013 个文件，从基线到 `model_registry`）。迁移可从空的项目本地数据库可复现，并由集成门验证。

## 健康

控制平面暴露 `/health`，报告 `configuration`、`postgresql`、`opensearch` 和 `object_storage` 的状态（ready / unavailable / not_checked）及失败码，未就绪时快速失败到 503。健康探测使用短超时（默认 2,000 ms）。

## 两个运行时

- **控制平面**（`apps/control-plane`，Fastify，端口 3001）—— 经过身份认证的 API 和 Pi 路由。直接读取 `.env`。
- **内部交付 API**（`src/pi_rag/delivery_api.py`，FastAPI，端口 18080）—— Python 摄入/检索运行时，由控制平面通过已认证的内部端点调用。

Web 工作台（Next.js）代理到控制平面。

## 状态布局

```text
.runtime/          gitignored 运行时状态（日志、测试、工具链）
  tmp/
  logs/
  test/
  sbom/
.venv/             仓库本地 Python 环境（gitignored）
```

## 相关

- [部署](../operations/DEPLOYMENT.md) —— 运行和验证整个栈。
- [架构](ARCHITECTURE.md) —— 组件地图。