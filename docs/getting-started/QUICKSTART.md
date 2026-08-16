# 快速开始

让本地开发实例运行起来，并端到端地搜索一个文档。这假定一台带 WSL 上 Docker Desktop 的 Windows 机器；完整前置要求参见[安装](INSTALLATION.md)。

## 1. 安装依赖

```powershell
uv sync --frozen
scripts/pnpm.ps1 install --frozen-lockfile
```

## 2. 配置

复制示例环境并填充必需变量。你至少需要存储和数据库 URL，外加一个用于控制平面的工作台 token。

```powershell
Copy-Item .env.example .env
```

仓库本地的 `.env` 被 gitignore 且从不提交。每个变量参见[配置](CONFIGURATION.md)。

## 3. 启动基础设施和交付服务

可丢弃的存储和内部交付运行时通过 WSL Docker Compose 运行：

```powershell
scripts/infra.ps1 up -d --wait
scripts/infra.ps1 --profile tools run --rm migrate upgrade head
$env:INTERNAL_SERVICE_TOKEN = "uveriq_internal_dev_only"
scripts/infra.ps1 --profile tools up -d delivery-api
```

控制平面通过内部 token 与交付服务通信，因此请让两个值保持一致。

## 4. 启动 API

在第二个 shell 中，启动经过身份认证的控制平面：

```powershell
$env:INTERNAL_DELIVERY_URL = "http://127.0.0.1:18080"
$env:INTERNAL_SERVICE_TOKEN = "uveriq_internal_dev_only"
scripts/pnpm.ps1 --filter @uveriq/control-plane dev
```

## 5. 启动浏览器工作台

在第三个 shell 中：

```powershell
scripts/pnpm.ps1 --filter @uveriq/web dev
```

打开 `http://127.0.0.1:3000`。浏览器要求输入工作台访问密钥（`CONTROL_PLANE_API_TOKEN`）；它只在当前浏览器会话中保留。

## 6. 创建一个知识库并搜索

1. 创建一个知识库。
2. 上传一个文档（TXT、Markdown、PDF、DOCX、PPTX 或 HTML）。
3. 运行一次 FAST（如果配置了，还有 AUTO/DEEP）搜索，并检查结果、引用和源下载。

混合向量/重排和 Pi AUTO/DEEP 路由只有在 `.env` 中配置了相应提供方时可用。没有它们，FAST 返回 BM25 结果。

## 7. 验证

```powershell
scripts/verify-project.ps1
```

这会运行确定性的 Python 和 Node 套件、lint、类型检查和生产构建，无需 Docker 或实时模型。加 `-Integration` 还可以运行一次性集成门：

```powershell
scripts/verify-project.ps1 -Integration
```

## 下一步

- [配置](CONFIGURATION.md) —— 每个环境变量。
- [搜索](../user-guide/SEARCH.md) —— FAST/AUTO/DEEP 路由和响应契约。
- [文档摄入](../user-guide/DOCUMENT_INGESTION.md) —— 格式、管道和发布。
- [技术白皮书](../technical/TECHNICAL_WHITEPAPER.md) —— 完整架构。
