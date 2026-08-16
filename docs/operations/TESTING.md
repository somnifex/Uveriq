# 测试

本页是详细的测试策略。快速版本参见[开发](DEVELOPMENT.md)。

## 测试类别

| 类别 | 默认运行 | 网络 | Docker | 凭据 |
|---|---|---|---:|---:|---:|
| 单元 | 是 | 否 | 否 | 否 |
| 集成 | 否 | 仅项目本地 | WSL Compose | 默认无 |
| 实时模型 | 否 | 仅配置的端点 | 可选 | 根 `.env` |
| E2E | 否 | 仅声明的依赖 | WSL Compose | 显式 |

实时模型测试必须有显式标记/命令，绝不在默认单元套件中运行。真实模型只由 `scripts/test-live-providers.ps1` 行使，它显式选择加入，从不属于默认验证。

## 环境

- 通过根 `uv` 运行 Python 命令，通常是 `uv run pytest`。
- 使用 `uv` 创建的 `.venv`；不要回退到全局 Python。
- 把缓存、日志、生成的夹具、报告和临时文件存储在 `.runtime/` 下。
- 只用项目 Compose 文件、`uveriq-dev` 项目名及其可丢弃 `tmpfs` 服务数据启动基础设施。
- 绝不针对无关的宿主或 Docker 服务。

## 按关注点要求的覆盖

### 摄入

- 解析器/规范映射和溯源
- 画像选择和块边界
- 重试/幂等和版本变化
- 部分失败和发布行为
- 投影到规范的引用完整性

### 检索

- BM25/向量融合和确定性去重
- 图结果解析为证据
- Knowledge VFS 授权和读取限制
- 重排/提供方降级
- 稳定的 `results`、`citations` 和 `source_files` 契约

### 安全与隐私

- 租户/知识库隔离
- 源访问授权
- 秘密打码
- 有界智能体工具和预算

## 验证门

```powershell
# 默认：确定性，无 Docker，无实时模型
scripts/verify-project.ps1

# 完整集成：一次性迁移、向量、VFS、图、评估和上传到评估路径；每个套件后清理 uveriq-dev 资源
scripts/verify-project.ps1 -Integration
```

机器可读的评估结果写入 `.runtime/test/evaluation-report.json`（只含指标，无文档正文或凭据）。评估门由 `tests/fixtures/evaluation/citation-baseline.json` 中的黄金数据集驱动。

## 报告

在活动工作项或交接中记录精确命令、结果以及任何有意跳过的套件。一个因清单或服务未实现而无法运行的命令是一个待解决问题，而不是通过的测试。
