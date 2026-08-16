# 部署

平台目前是一个开发实现，其一次性的本地部署由 `infra/docker-compose.dev.yml` 定义。**目前还没有生产部署方案。**本页描述如何运行完整的本地栈，以及在生产部署可行之前还剩下什么。

## 本地部署

### 1. 安装与配置

```powershell
uv sync --frozen
scripts/pnpm.ps1 install --frozen-lockfile
Copy-Item .env.example .env   # 然后填充必需变量
```

参见[安装](../getting-started/INSTALLATION.md)和[配置](../getting-started/CONFIGURATION.md)。

### 2. 启动存储并应用迁移

```powershell
scripts/infra.ps1 up -d --wait
scripts/infra.ps1 --profile tools run --rm migrate upgrade head
```

### 3. 启动交付服务

```powershell
$env:INTERNAL_SERVICE_TOKEN = "uveriq_internal_dev_only"
scripts/infra.ps1 --profile tools up -d delivery-api
```

### 4. 启动控制平面和 web

```powershell
# control plane
$env:INTERNAL_DELIVERY_URL = "http://127.0.0.1:18080"
$env:INTERNAL_SERVICE_TOKEN = "uveriq_internal_dev_only"
scripts/pnpm.ps1 --filter @uveriq/control-plane dev

# web
scripts/pnpm.ps1 --filter @uveriq/web dev
```

打开 `http://127.0.0.1:3000`。

## 发布变更前的验证

```powershell
scripts/verify-project.ps1            # 确定性门
scripts/verify-project.ps1 -Integration  # + 一次性集成门
```

实时提供方检查选择加入，读取根 `.env` 而不打印秘密：

```powershell
scripts/test-live-providers.ps1
```

它们从不由默认或集成门运行。

## 生产缺口

这些已在[状态](../development/ROADMAP.md#current-status)和[白皮书](../technical/TECHNICAL_WHITEPAPER.md)中记录：

- 身份/RBAC、限流和审计状态是内存态、每进程的。多节点生产需要真实身份提供方（OIDC/SSO）、共享限流存储和持久审计/轨迹后端。
- 交付是同步的；异步 Worker 化被延后（ADR-0008）。
- 开发服务数据是可丢弃的容器 `tmpfs`，不是生产持久化设计。
- 向量/重排和真实 LLM 图抽取在生产使用之前需要实时提供方验证。
- `model_registry` 需要填充，并在模型权重许可证上取得法律签核。
