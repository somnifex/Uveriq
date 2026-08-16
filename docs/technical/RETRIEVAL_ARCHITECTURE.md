# 检索架构

本页描述确定性检索路径。智能体路径参见[智能体架构](AGENT_ARCHITECTURE.md)。面向用户的视角参见[搜索](../user-guide/SEARCH.md)。

## 检索模型

```text
Finder -> Location -> Reader -> Evidence
```

Finder 发现候选位置；Reader 恢复规范内容；证据代表经过校验的源区间。**没有哪个 finder 分数本身是证据。**

## 快速路径

FAST 路由是确定性的：

1. 应用租户、知识库、文档和元数据过滤器。
2. 从启用中的 finder 检索候选（BM25 始终；配置嵌入提供方时用向量）。
3. 通过**倒数排名融合**（`rank_constant=60`）确定性归一化、融合并去重。
4. 当配置了重排提供方时，可选地对有界融合前缀重排（重排预算 20）。
5. 读取规范区间并校验溯源。
6. 分组到文档级结果。
7. 发出证据级引用和去重后的源文件描述符。

输出遵循稳定契约：`query`、`results`、`citations`、`source_files`、`meta`（参见[搜索](../user-guide/SEARCH.md)）。

## 后端

- **BM25** —— `OpenSearchBM25Backend`，基于 `uveriq-chunks-v1` 索引；强制严格映射；对内容和标题（标题 ×2）做多匹配，带租户、知识库、代和块类型（leaf + child）的词项过滤器。
- **向量** —— `OpenSearchVectorBackend`，用 `knn_vector`/HNSW/余弦相似度；索引身份从嵌入摘要派生（`opensearch-vector:{digest}`）。只在配置了嵌入提供方时可用；维度从不推断。
- **重排** —— 对融合前缀的可选有界重排。

## 路由选择

搜索路由：FAST、AUTO、DEEP。

- FAST 直接调用确定性路径。
- AUTO 和 DEEP 把规划交给 Pi 智能体（参见[智能体架构](AGENT_ARCHITECTURE.md)），然后根据智能体的证据选择确定性组装公共响应。

控制平面通过查询所选知识库的运行时能力来决定宣传哪些路由（参见[知识库](../user-guide/KNOWLEDGE_BASES.md)）。

## 失败行为

- 当另一路由仍有效时，失败的可选后端会带警告降级（例如 FAST 混合 → 已发布的 BM25）。
- 提供方错误被归类为可重试或永久，且从不泄露凭据。
- 缺少可解析证据的结果可能只作为非事实诊断保留，绝不作引用。
- 源访问在读取时重新检查授权。

## 图与 Knowledge VFS 检索

- 图搜索产生实体/关系候选，在被引用为事实结果前必须解析为支撑证据（[图架构](GRAPH_ARCHITECTURE.md)）。
- Knowledge VFS 工具是智能体的有界慢速检索路径（[智能体架构](AGENT_ARCHITECTURE.md)）。

## 相关

- [摄入架构](INGESTION_ARCHITECTURE.md) —— 文档如何成为已发布的代。
- [智能体架构](AGENT_ARCHITECTURE.md) —— AUTO/DEEP 规划和预算。