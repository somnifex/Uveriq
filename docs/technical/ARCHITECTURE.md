# 架构

本页是平台架构的紧凑地图。关于任何子系统的深度内容，参见链接页面。[技术白皮书](TECHNICAL_WHITEPAPER.md)是完整的文字说明；本页是导航性概览。

## 仓库布局

```text
src/pi_rag/                 Python 摄入和检索内核
  ingestion/                源保留、规范化、解析、任务
  providers/                Embedding / Rerank / LLM / Vision 适配器
  storage/                  S3 兼容对象存储
  domain/                   权威领域契约
  + chunking, retrieval, vector_retrieval, evidence, graph, profiles,
    delivery, model_registry, supply_chain
apps/control-plane/         Node Fastify API（身份认证、限流、审计、Pi 路由）
apps/web/                   Next.js 浏览器工作台
packages/contracts/         共享 TypeScript 契约
infra/                      WSL Docker Compose 定义
migrations/                 Alembic 迁移（Python 拥有）
scripts/                    PowerShell 任务运行器
tests/                      Python 单元 + 集成检查
docs/                       文档（本目录树）
```

## 部署边界

- **Python** 位于 `.venv` 处的仓库本地 `uv` 环境中——从不用全局 pip、Conda 或系统 Python。
- **Node** 依赖通过 pnpm 保持仓库本地。
- **PostgreSQL、OpenSearch、SeaweedFS** 只通过项目自有的 `infra/docker-compose.dev.yml` 在 `pi-rag-dev` Compose 边界内运行，使用可丢弃的容器 `tmpfs` 且无命名卷。
- 运行时状态、日志、缓存和测试输出位于 `.runtime/`（gitignored）下。

## 服务

| 服务                      | 技术                                    | 端口    |
| ----------------------- | ------------------------------------- | ----- |
| Web 工作台                 | Next.js（`@pi-rag/web`）                | 3000  |
| 控制平面                    | Fastify（`@pi-rag/control-plane`）      | 3001  |
| 内部交付 API                | Python FastAPI（`pi_rag.delivery_api`） | 18080 |
| PostgreSQL + Apache AGE | `apache/age:release_PG18_1.7.0`       | 55432 |
| OpenSearch              | 3.7.0                                 | 19200 |
| 对象存储                    | SeaweedFS 4.29                        | 18333 |

浏览器通过 `apps/web/app/api/platform/[...path]` 代理每个 API 调用，该层把工作台密钥转换成 `Authorization: Bearer` 头并转发给控制平面。控制平面通过已认证的内部端点调用内部交付运行时。

## 组件职责

- **Web UI** —— 知识库管理、上传、搜索、结果检查、引用导航、源预览、能力/设置视图。
- **控制平面** —— 稳定契约、身份认证和角色门、限流、安全审计事件、在确定性 FAST 路径和 Pi AUTO/DEEP 路径之间路由搜索。
- **摄入运行时** —— 源保留、解析、规范化、画像、投影、索引。
- **检索运行时** —— 查询处理、快速检索、有界慢速检索、融合、重排、证据校验、引用组装。
- **规范存储** —— 权威文档、版本、源文件、规范文档、节点、证据区间、溯源。
- **投影存储** —— OpenSearch BM25/向量、Apache AGE 图。
- **对象存储** —— 不可变源文件。
- **Knowledge VFS** —— 对已授权规范知识的只读逻辑视图。

## 横切不变量

- `Document != DocumentVersion != CanonicalDocument != DocumentNode != ChunkProjection != Chunk != Evidence != Citation != SourceFile`。不要合并这些概念。
- 派生记录携带版本/模型/配置标识符，使索引可复现、可重建；规范数据绝不因重新索引而被删除。
- 事实性引用解析为规范证据和原始源版本。
- 智能体循环有显式工具、token、时间和迭代预算；轨迹暴露安全的工具元数据，从不暴露隐藏推理。

## 指南

- [数据模型](DATA_MODEL.md) —— 权威/派生/响应实体和不变量。
- [摄入架构](INGESTION_ARCHITECTURE.md) —— 交付管道和分块。
- [检索架构](RETRIEVAL_ARCHITECTURE.md) —— finder/reader/evidence、路由、组装、失败行为。
- [智能体架构](AGENT_ARCHITECTURE.md) —— Pi 路由、预算、工具、选择。
- [图架构](GRAPH_ARCHITECTURE.md) —— 证据链接实体、抽取、搜索。
- [基础设施](INFRASTRUCTURE.md) —— 服务、迁移、可丢弃性。
- [技术白皮书](TECHNICAL_WHITEPAPER.md) —— 完整说明。