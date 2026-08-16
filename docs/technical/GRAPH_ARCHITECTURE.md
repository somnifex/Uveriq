# 图架构

图是一个证据链接知识图：抽取的实体和关系是**候选线索**，不是事实。一条陈述只有在解析到支撑证据后才可能作为事实结果出现。

## 存储

`ApacheAgeGraphBackend`（`src/uveriq/graph_age.py`）在 **Apache AGE**（PostgreSQL 的图扩展）中存储实体和 `RELATED` 关系。`GraphSearchService` 执行一跳或两跳遍历（`max_hops in {1, 2}`），并通过别名感知匹配查找种子实体。

## 证据链接

实体和关系链接到支撑它们的规范证据：

- `entity_evidence` 和 `relationship_evidence` 表把每条断言关联到证据 id。
- `GraphPostgresRepository` 强制身份唯一性（一个稳定的 `identity_sha256`），并在写入时把每条断言链接到其证据。
- 图投影在 `graph_projection_generations` 中带状态跟踪。

## 抽取

真实 LLM 图抽取已接入文档交付（ADR-0016、`src/uveriq/delivery_graph.py`）。在词法/向量发布之后：

1. `PostgresGraphEvidenceLoader` 为文档版本加载规范证据，必要时物化它。
2. `LLMGraphExtractor` 用严格抽取提示调用 `LLMProvider`。
3. `parse_extraction` 校验 JSON 草稿——证据 UUID 必须存在、实体键必须唯一、关系必须引用真实实体。
4. `GraphIndexService` 把实体、关系、提及和别名索引到 Apache AGE。

抽取失败对词法/向量发布是**非致命的**：图是一个可重建的派生索引。`DeliveryGraphIndexer` 返回带错误码的结果，使失败保持可观测。

## 搜索

`graph_search` 在 AUTO/DEEP 路由上暴露给 Pi 智能体（[智能体架构](AGENT_ARCHITECTURE.md)）。它返回解析为证据的有界候选线索。`graph_search` 工具和图检索能力只在配置了 LLM 提供方且图索引健康时被宣传。

## 状态

已实现：证据链接存储、一跳/两跳搜索、接入交付的真实 LLM 抽取。

延后（ADR-0007）：社区检测、生成的图摘要和全局 GraphRAG。

## 相关

- [智能体架构](AGENT_ARCHITECTURE.md) —— `graph_search` 工具。
- [数据模型](DATA_MODEL.md) —— `Entity`、`Relationship` 和证据溯源。
