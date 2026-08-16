# 路线图

阶段是结果门，不是日期。每个实现会话通常完成一个限定范围的工作项。当前状态参见[状态](STATUS.md)。

## 阶段 0 —— 仓库基础

治理、仓库基线、Python `uv`、TypeScript/pnpm 工作区、校验过的配置、项目自有的 Docker 服务、迁移基线和本地健康验证。

退出：仓库可复现安装，PostgreSQL、OpenSearch 和 S3 兼容存储通过 `infra/docker-compose.dev.yml` 变健康，而不改变全局机器状态。

工作项：`TASK-0001` 到 `TASK-0007`。

## 阶段 1 —— 核心领域契约

定义 `Document`、`DocumentVersion`、`CanonicalDocument`、`DocumentNode`、`ChunkProjection`、`Chunk`、`Evidence`、`Citation`、`SourceFile`、稳定搜索契约和提供方接口。

## 阶段 2 —— 规范摄入

实现上传、源保留、Docling 解析、规范表示、文档版本化和可重试任务。

## 阶段 3 —— 自适应分块

实现有版本的摄入画像、文档分析、结构感知分块、固定 token 回退、父子投影和预览工具。

## 阶段 4 —— 快速检索

实现 OpenSearch BM25/向量索引、混合融合、元数据过滤器、嵌入和有界重排。

## 阶段 5 —— 证据与引用

验证完整的 `query → result → evidence → citation → source file` 路径。

## 阶段 6 —— Pi 智能体运行时

集成 Pi 进行查询路由和有界 FAST/AUTO/DEEP 规划，带安全执行轨迹。

## 阶段 7 —— Knowledge VFS

暴露受限、只读的 `kb_list`、`kb_find`、`kb_grep`、`kb_read` 和 `kb_inspect` 工具。

## 阶段 8 —— 图检索

构建证据链接的实体和关系、图搜索和 Apache AGE 集成。在合理之前延后社区/全局 GraphRAG。

## 阶段 9 —— 用户界面

构建知识库、文档、摄入、块预览、搜索、引用、源查看器、任务、模型和设置体验。

## 阶段 10 —— 评估

用可重复数据集衡量检索质量、引用正确性/覆盖、延迟和有界智能体工具使用。

## 当前状态

阶段 1–10 和延后的图抽取交付接线（TASK-0039）已交付。剩余工作是运营性的——真实模型权重许可、真实身份提供方和持久遥测——而不是主线功能缺口。详细当前状态和后续步骤参见[状态](STATUS.md)。
