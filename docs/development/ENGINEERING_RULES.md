# 工程规则

这些是从 `AGENTS.md` 推导出的不可协商的工程规则。在此保留为面向人的参考；仓库根部的 `AGENTS.md` 仍是编码智能体的权威文档。

## 环境隔离

- **Python** 只存在于 `<repo>/.venv` 中，用 `uv` 管理（`uv sync`、`uv run pytest`、`uv run python`）。绝不用 `sudo pip`、`pip install --user`、全局 pip、Conda 环境或系统 Python 修改。依赖属于 `pyproject.toml` 和 `uv.lock`。
- **Node** 依赖通过 pnpm 保持仓库本地，带已提交的 lockfile。
- **Docker** 基础设施只通过 `infra/docker-compose.dev.yml` 在 `pi-rag-dev` 项目名下使用可丢弃的 `tmpfs` 运行。绝不修改全局 Docker 配置或其他项目的资源。
- **运行时状态**属于 `.runtime/`（gitignored）下。所有命令和产物都从仓库根目录发起。

## 秘密

绝不硬编码或提交秘密：没有 `.env`、API 密钥、授权头、token 或密码。运行时模型凭据从根 `.env` 读取；`.env.example` 只包含变量名和非秘密示例。绝不打印完整凭据；日志必须打码秘密；测试不得快照秘密。

## 架构与领域规则

- 系统遵循 **Raw Source → Canonical Knowledge → Derived Indexes**。规范数据是真相之源；OpenSearch/向量/图/社区/摘要索引可重建。
- 不要合并 `Document`、`DocumentVersion`、`CanonicalDocument`、`DocumentNode`、`ChunkProjection`、`Chunk`、`Evidence`、`Citation`、`SourceFile`、`Entity`、`Relationship`。特别是：`Document != Chunk`、`Chunk != Evidence`、`Evidence != Citation`、`Graph edge != verified fact`。
- 所有最终引用解析为规范证据和原始源文件。

## 摄入

摄入（和索引）是**有版本的、幂等的、可重试的、可观测的和可重建的**。原始文件被保留。解析和分块是分离的阶段；重新分块从不重新解析。派生产物记录处理器/模型版本。

## 检索与智能体

- 检索是 `Finder → Location → Reader → Evidence`。没有哪个 finder 分数本身是证据。
- Knowledge VFS 工具（`kb_list`、`kb_find`、`kb_grep`、`kb_read`、`kb_inspect`）从不暴露无限制的 shell 或宿主文件系统访问。
- 智能体循环必须有显式工具/token/时间/迭代预算。不要只依赖 LLM 自行报告的停止。
- 公共搜索响应独立于底层引擎：`query`、`results`、`citations`、`source_files`、`meta`。结果通常是文档级的；引用是证据级的。
- 图搜索结果在作为事实引用出现前必须解析为支撑证据。

## 提供方

外部模型服务保持在 `EmbeddingProvider`、`RerankProvider`、`LLMProvider` 和 `VisionProvider` 之后。把 HTTP 集成集中在提供方适配器中。

## 测试边界

测试是 `unit`、`integration`、`live-model` 和 `e2e`。单元测试是确定性的（无真实模型、无 Docker、无外部网络）。实时模型测试显式选择，从不在默认套件中运行。

## 编码风格

- 写简洁的生产代码；对明显操作不做解释性注释。注释只解释非显然的推理、协议约束、算法注意事项、安全约束或重要不变量。
- 不要写长篇 docstring。Docstring 用于公共 API、非显然行为、复杂算法和外部契约。
- 保持抽象纪律：只在保护真实可替换边界（对象存储、搜索后端、图存储、提供方适配器、分块器、finder、reader）时创建抽象。避免投机性接口、深层层级、泛型工厂和不必要的服务层。
- 实现任务时不要重构无关区域。记录无关缺陷，而不是机会主义修复。

## 数据库变更

Schema 变更要求通过 Alembic 做可复现迁移。不要只把手动修改开发数据库当作实现。测试应证明关键迁移行为。

## 文件安全

未经显式操作绝不删除或覆盖用户源文件。绝不运行宽泛破坏性命令（`docker system prune`、`rm -rf ~` 等）。把生成的产物保留在受控运行时目录中。

## 错误处理与日志

在能改善处理的地方使用类型化/领域错误。区分用户输入错误、提供方错误、临时基础设施错误、永久摄入错误、授权错误和内部 bug。用带 `request_id`、`agent_run_id` 和实体 id 的结构化日志；绝不记录 API 密钥、授权头、私有文档内容或隐藏模型推理。

## 安全开发的定义

任何时候都必须可确定：Python 包位于 `.venv`；Node 包仓库本地；数据库在项目 Docker Compose 中运行；持久开发状态属于 `.runtime`；秘密属于 `.env`；测试从这个仓库运行；没有无关机器状态被修改。
