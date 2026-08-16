# 开发

本页涵盖如何在平台上开发：环境规则、单元测试边界和验证门。编码规则和工作流参见[工作流](../development/WORKFLOW.md)和[工程规则](../development/ENGINEERING_RULES.md)。

## 环境规则（摘要）

- Python 位于 `<repo>/.venv`，用 `uv` 管理（`uv sync`、`uv run pytest`）。绝不用全局 pip、Conda 或系统 Python。
- Node 依赖通过 pnpm 保持仓库本地。
- 所有开发命令都从仓库根目录运行。
- 项目运行时状态属于 `.runtime/`（gitignored）下。
- Docker 命令通过 `scripts/infra.ps1`，限定在 `uveriq-dev`。
- 绝不修改全局 Docker 配置或其他项目的资源。

## 运行器

| 脚本 | 用途 |
|---|---|
| `scripts/verify-project.ps1` | 确定性门：Python pytest，然后 pnpm lint/typecheck/test/build。`-Integration` 加一次性集成套件。 |
| `scripts/infra.ps1` | 限定在 `uveriq-dev` 的 WSL Docker Compose。 |
| `scripts/pnpm.ps1` | 仓库本地 pnpm 包装器。 |
| `scripts/test-*.ps1` | 单个集成套件（migrations、publication、vector-hybrid、knowledge-vfs、graph-retrieval、evaluation、document-delivery）。 |
| `scripts/generate-sbom.ps1` / `check-licenses.ps1` | 供应链检查。 |
| `scripts/test-live-providers.ps1` | **选择加入**的实时模型冒烟检查；从不属于默认验证。 |

## 测试类别

| 类别 | 默认运行 | 网络 | Docker | 凭据 |
|---|---|---|---:|---:|---:|
| 单元 | 是 | 否 | 否 | 否 |
| 集成 | 否 | 仅项目本地 | WSL Compose | 默认无 |
| 实时模型 | 否 | 仅配置的端点 | 可选 | 根 `.env` |
| E2E | 否 | 仅声明的依赖 | WSL Compose | 显式 |

实时模型测试需要显式标记/命令，从不在默认单元套件中运行。真实模型只出现在显式的实时模型测试中。

## 按关注点要求的覆盖

- **摄入** —— 解析器/规范映射和溯源；画像选择和块边界；重试/幂等和版本变化；部分失败和发布；投影到规范的引用完整性。
- **检索** —— BM25/向量融合和确定性去重；图结果解析为证据；Knowledge VFS 授权和读取限制；重排/提供方降级；稳定的 `results`/`citations`/`source_files` 契约。
- **安全与隐私** —— 租户/KB 隔离；源访问授权；秘密打码；有界智能体工具和预算。

## 声明完成之前

运行相关测试。通过代码审查不等于“行为路径可用”。对于搜索工作，验证 `query → retrieval → evidence → citation → source file`；对于摄入，验证 `upload → parse → canonical → chunk/index → searchable`。

完整策略参见[测试](TESTING.md)。
