# Uveriq

Uveriq 是一个 Agentic Knowledge Retrieval Platform，摄入异构文档并返回带有可溯源证据引用和原始源文件的搜索结果。它围绕严格的 **原始源（Raw Source）→ 规范知识（Canonical Knowledge）→ 派生投影（Derived Projections）** 模型构建：原始文件被不可变保留，解析为格式中立的规范形式，然后投影为可重建的索引（BM25、向量和证据链接图）。每条搜索结果都解析为经过校验的证据和原始源——凡不能溯源到源文件的内容都不会被引用。

## 问题

普通检索返回文本。本平台返回**你可以核实的答案**：每个文档级结果都携带证据级引用，指向原始上传文件中的一个精确位置（页、行、节或包围盒），并且你可以下载该文件。

## 核心能力

- **摄入** TXT、Markdown、PDF、DOCX、PPTX 和 HTML，带不可变、校验和验证的源保留，以及有版本的交付管道，具备幂等、可重试和可重建特性。
- **自适应分块**，由有版本的摄入画像驱动：结构感知（默认）、固定 token 和父子投影。
- **混合检索** —— 对 BM25（始终）和向量（在配置时）做确定性倒数排名融合，附带可选的有界重排。FAST 是无智能体路由。
- **Pi 智能体检索** —— AUTO 和 DEEP 路由，其中 Pi 在界定的工具上规划（混合搜索、证据读取、深度搜索、图搜索和只读 Knowledge VFS）。Pi 的自由文本从不进入响应；一个确定性组装器根据 Pi 的证据选择构建它。
- **证据与引用** —— 批量证据物化、定位质量（页/行/节/包围盒）和关闭即失败的版本校验。
- **证据链接图** —— Apache AGE 中的实体和关系，由接入交付的真实 LLM 抽取支撑；图结果在被引用前必须先解析为证据。
- **能力感知 UI**，只宣传当前所选知识库实际可用的能力。

## 工作流

1. 创建知识库（一个租户范围的集合与检索边界）。
2. 上传文档。每个文档成为一个新版本，然后被规范化、分块、索引并发布。
3. 以 FAST、AUTO 或 DEEP 搜索。
4. 检查引用并跳到精确的源位置；下载原始文件。

## 架构一览

Python 内核（`src/uveriq`）负责摄入和检索；Node 控制平面（`apps/control-plane`，Fastify）负责身份认证、限流、审计和 Pi 路由；Next.js Web 应用（`apps/web`）是浏览器工作台；共享契约位于 `packages/contracts`。PostgreSQL（带 Apache AGE）是规范存储和图后端，OpenSearch 存放 BM25/向量投影，SeaweedFS 是不可变对象存储。参见[架构概览](docs/technical/ARCHITECTURE.md)和[技术白皮书](docs/technical/TECHNICAL_WHITEPAPER.md)。

## 快速开始

前置要求：`uv`、WSL 2 上的 Docker Desktop。参见[安装](docs/getting-started/INSTALLATION.md)。

```powershell
uv sync --frozen
scripts/pnpm.ps1 install --frozen-lockfile
Copy-Item .env.example .env          # fill in the required variables

scripts/infra.ps1 up -d --wait
scripts/infra.ps1 --profile tools run --rm migrate upgrade head

$env:INTERNAL_SERVICE_TOKEN = "uveriq_internal_dev_only"
scripts/infra.ps1 --profile tools up -d delivery-api
```

然后在单独的 shell 中：

```powershell
# control plane
$env:INTERNAL_DELIVERY_URL = "http://127.0.0.1:18080"
$env:INTERNAL_SERVICE_TOKEN = "uveriq_internal_dev_only"
scripts/pnpm.ps1 --filter @uveriq/control-plane dev

# web workspace
scripts/pnpm.ps1 --filter @uveriq/web dev
```

打开 `http://127.0.0.1:3000`，输入你的工作台访问密钥，创建一个知识库，并上传一个文档进行搜索。完整指南在 [docs/getting-started/QUICKSTART.md](docs/getting-started/QUICKSTART.md)。

## 一个基本搜索请求

```powershell
curl -s -X POST "http://127.0.0.1:3001/v1/knowledge-bases/<kb-id>/search" \
  -H "authorization: Bearer <workspace-key>" \
  -H "content-type: application/json" \
  -d '{"query": "who owns the retention policy", "route": "fast", "limit": 5}'
```

响应包含文档级 `results`、带 `locator` 质量的证据级 `citations`、`source_files` 描述符，以及 `meta`（路由、计时、警告和安全工具轨迹）。参见[搜索](docs/user-guide/SEARCH.md)。

## 成熟度

核心路径——摄入、BM25 检索、证据引用、带选择契约的 Pi AUTO/DEEP 以及能力感知 UI——已经实现并由测试套件行使。向量/重排检索和真实 LLM 图抽取已经实现，但取决于配置的提供方，默认只在离线时行使。身份/RBAC、限流、审计和遥测可用但为内存态、每进程；真实身份提供方和持久可观测性已列入计划。异步交付 Worker、社区图和全局 GraphRAG 被明确延后。完整分类参见白皮书的[实现状态](docs/technical/TECHNICAL_WHITEPAPER.md#19-current-implementation-status)一节。

## 开发

```powershell
scripts/verify-project.ps1              # 确定性：Python + Node 套件、lint、类型检查、构建
scripts/verify-project.ps1 -Integration # 增加一次性集成门
```

开发服务刻意设计为可丢弃（容器 `tmpfs`，无命名卷）。`scripts/infra.ps1` 限定在 `uveriq-dev` Compose 边界内，从不触碰其他 Docker 资源。`.env` 被 gitignore 且从不提交。实时提供方检查（`scripts/test-live-providers.ps1`）是显式选择加入的，从不属于默认验证。

## 许可

在 Apache License 2.0 下许可。参见 [LICENSE](LICENSE) 和 [NOTICE](NOTICE)。供应链工具（`scripts/generate-sbom.ps1`、`scripts/check-licenses.ps1`）生成 SPDX SBOM 并强制禁止性许可证门。

## 文档

- [docs/](docs/README.md) —— 完整文档索引。
- [技术白皮书](docs/technical/TECHNICAL_WHITEPAPER.md)。
- [架构决策记录](docs/adr/README.md)。