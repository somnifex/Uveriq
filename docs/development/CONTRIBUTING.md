# 贡献

为 Pi Agentic 混合 RAG 平台做贡献的指南。这是面向人的贡献指南；仓库根部的 `AGENTS.md` 是编码智能体的权威治理文档，[工程规则](ENGINEERING_RULES.md)列出不可协商的规则。

## 入门

- 做改动前阅读 `AGENTS.md`。
- 阅读[架构概览](../technical/ARCHITECTURE.md)，深入内容参见[技术白皮书](../technical/TECHNICAL_WHITEPAPER.md)。
- 查看[工作流](WORKFLOW.md)了解工作如何划定范围并关闭。
- 查看[状态](STATUS.md)了解当前阶段，以及[路线图](ROADMAP.md)了解里程碑范围。

## 许可

仓库在 Apache License 2.0 下许可（参见 `LICENSE` 和 `NOTICE`）。贡献者代码必须与此许可兼容。

## 报告问题

- 检查该问题是否已被活动工作项（`docs/work-items/`）覆盖。
- 描述仓库状态、精确命令，以及观察到的行为对比预期。
- 不要粘贴凭据、私有端点秘密或完整授权头。

## 提议改动

1. 从一个限定范围的工作项开始（`docs/work-items/TASK-*.md`，从 `docs/work-items/TEMPLATE.md` 复制）。工作项拥有范围、验收标准和测试。
2. 对于重大的设计选择（边界、数据契约、基础设施、安全、可替换提供方），首先在 `docs/adr/` 下记录一个 ADR。
3. 保持改动聚焦。不要重构无关区域或添加投机性抽象。
4. 验证行为，而不仅仅是它能编译（见下）。

## 验证

- 运行确定性门：`scripts/verify-project.ps1`。
- 对于集成路径（迁移、发布、向量/混合、Knowledge VFS、图、评估），运行 `scripts/verify-project.ps1 -Integration`。
- 把所有输出保留在仓库内（`.runtime/`）。绝不在默认单元套件中要求 Docker 或实时模型。
- 实时提供方检查（`scripts/test-live-providers.ps1`）仅选择加入。

## 编码标准

参见[工程规则](ENGINEERING_RULES.md)。简言之：环境隔离（`.venv`、仓库本地 Node、`pi-rag-dev` Compose）、代码或文档中无秘密、严格领域分离、有版本/幂等/可重试的摄入、证据锚定的引用、有界智能体、提供方接口，以及简洁代码与克制的注释。

## 获取帮助

- `docs/`：getting-started、user-guide、technical、operations、development。
- `docs/adr/`：带理由的架构决策记录。
- `AGENTS.md`：完整工程治理文档。
