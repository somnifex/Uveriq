# 安装

本仓库使用仓库本地的 Python 环境（`.venv` 处的 `uv`）外加仓库本地的 Node 工具链，并通过 WSL Docker Compose 运行 PostgreSQL/OpenSearch/对象存储服务。不会安装到全局 Python 或 Node 环境。

## 前置要求

- **Python 3.11+**，安装了 [`uv`](https://docs.astral.sh/uv/)。
- **启用 WSL 2 后端的 Docker Desktop**。PostgreSQL、OpenSearch 和 SeaweedFS 对象存储只在 `pi-rag-dev` Compose 边界内运行。
- **Git**，用于克隆。

## Windows 说明

提供的脚本是 PowerShell（`scripts/*.ps1`），并通过 `wsl.exe` 驱动 Docker。请从仓库根目录运行命令。`pnpm.ps1` 包装器使 Node 工具链保持仓库本地（下载到 `.runtime/toolchains`），因此你不需要全局安装 Node 或 pnpm。

## 1. 克隆并安装 Python 依赖

```powershell
git clone <repository> "RAG platform"
cd "RAG platform"
uv sync --frozen
```

`uv sync --frozen` 将 `uv.lock` 中精确锁定的版本安装到仓库本地的 `.venv`。不要使用全局 pip、Conda 或系统 Python。

## 2. 安装 Node 依赖

```powershell
scripts/pnpm.ps1 install --frozen-lockfile
```

这会把 monorepo 工作区（control-plane、web、contracts 包）安装进仓库本地的 `node_modules`，并把项目自有的 Node/pnpm 工具链固定到 `.runtime/` 下。

## 3. 配置

```powershell
Copy-Item .env.example .env
```

填充必需变量（数据库 URL、OpenSearch URL、对象存储，以及一个 `CONTROL_PLANE_API_TOKEN`）。`.env` 文件被 gitignore。参见[配置](CONFIGURATION.md)。

## 4. 启动基础设施

```powershell
scripts/infra.ps1 up -d --wait
```

这会在 `pi-rag-dev` 项目下启动可丢弃的存储（带 Apache AGE 的 PostgreSQL、OpenSearch、SeaweedFS），使用容器 `tmpfs`——无命名卷，在限定范围的 `down` 时所有数据被丢弃。

## 5. 应用迁移

```powershell
scripts/infra.ps1 --profile tools run --rm migrate upgrade head
```

Python 通过 Alembic 拥有 schema。应用 `head` 会运行全部迁移直到最新（`model_registry`）。

## 6. 启动交付运行时和服务

```powershell
$env:INTERNAL_SERVICE_TOKEN = "pi_rag_internal_dev_only"
scripts/infra.ps1 --profile tools up -d delivery-api
```

然后在单独的 shell 中：

```powershell
# control plane
$env:INTERNAL_DELIVERY_URL = "http://127.0.0.1:18080"
$env:INTERNAL_SERVICE_TOKEN = "pi_rag_internal_dev_only"
scripts/pnpm.ps1 --filter @pi-rag/control-plane dev

# web workspace
scripts/pnpm.ps1 --filter @pi-rag/web dev
```

打开 `http://127.0.0.1:3000`。

## 验证安装

```powershell
scripts/verify-project.ps1
```

在无需 Docker 或实时模型的情况下通过确定性的 Python 和 Node 套件。加 `-Integration` 标志可运行一次性集成门，它会在每个套件后清理 `pi-rag-dev` 资源：

```powershell
scripts/verify-project.ps1 -Integration
```

## 清理

停止可丢弃服务并丢弃其数据：

```powershell
scripts/infra.ps1 down
```

`infra.ps1` 只限定在 `pi-rag-dev` 项目；它从不触碰其他 Docker 资源。

## 故障排除

常见失败模式（端口占用、WSL/Docker 未运行、配置错误、健康检查未就绪）参见[故障排除](../operations/TROUBLESHOOTING.md)。
