# 智能体架构

Pi 智能体是 AUTO 和 DEEP 搜索路由中的规划层。Pi 通过 `@earendil-works/pi-agent-core` 和 `@earendil-works/pi-ai` 作为无会话的 `agentLoop` 运行，接线于 `apps/control-plane/src/pi-runtime.ts`。

## 职责分工

**Pi 拥有：** 查询解释、检索规划、工具选择、迭代检索、证据缺口检测和有界慢速搜索。

**Pi 不拥有：** 数据库存储、ACL 强制执行、分数归一化、确定性去重、秘密管理、引用校验或最终响应组装。这些留在智能体外部的确定性代码中。

## 路由与预算

`PiRetrievalRuntime` 应用每路由策略。预算是硬性的：在未完成时耗尽预算，运行停止，并返回带警告的最佳已校验部分结果。

| 路由   | maxTurns | maxToolCalls | 超时        | maxToolResultBytes | 累计预算   |
| ---- | -------- | ------------ | --------- | ------------------ | ------ |
| FAST | 3        | 2            | 5,000 ms  | 64 KB              | 128 KB |
| AUTO | 5        | 6            | 10,000 ms | 128 KB             | 256 KB |
| DEEP | 8        | 12           | 20,000 ms | 256 KB             | 512 KB |

FAST 策略治理智能体中介路径的最小界限；实际上 FAST 由确定性路径服务（[搜索](../user-guide/SEARCH.md)）。

向调用方呈现的停止原因：`completed`、`turn_budget`、`tool_budget`、`timeout`。结果过大的工具响应会被阻止并记录，而不是静默丢弃。

## 工具

智能体被赋予有界工具。在非 FAST 路由上：

- `hybrid_search` —— 已授权知识库内的排序文档和块候选。
- `evidence_read` —— 把选中的块 id 解析为规范证据和源元数据（这是智能体选择成为响应的证据的方式）。
- `deep_search` —— 有界深层遍历。
- `graph_search` —— 解析为证据的有界一跳/两跳关系候选。
- Knowledge VFS —— `kb_list`、`kb_find`、`kb_grep`、`kb_read`、`kb_inspect`。

Knowledge VFS 暴露带有限输出的逻辑授权路径（参见下方的[Knowledge VFS](#knowledge-vfs)）。

## 选择契约

Pi 的自由文本从不进入公共响应（ADR-0012）。智能体通过 `evidence_read` 选择块 id；确定性 `EvidenceResponseAssembler` 根据该选择构建公共 `SearchResponse`。如果 Pi 未产生选择，API 返回带 `pi_selection_unavailable` 的降级 FAST 响应。

## 工具轨迹与可观测性

暴露的轨迹步骤只携带安全元数据：工具名、状态（`succeeded`/`degraded`）、耗时、结果计数和安全输入摘要。思维链和隐藏推理从不暴露。轨迹通过 `request_id` / `agent_run_id` 关联。

## Knowledge VFS

Knowledge VFS（`apps/control-plane/src/knowledge-vfs.ts`）是对已授权规范知识的只读逻辑视图，作为工具暴露给智能体：

- `kb_list` —— 列出有界逻辑目录。
- `kb_find` —— 按标题或源文件名查找规范文档。
- `kb_grep` —— 搜索规范节点文本；返回带短摘录的逻辑路径。
- `kb_read` —— 从规范节点读取有界字符范围。
- `kb_inspect` —— 在不读取正文的情况下检查逻辑路径的安全元数据。

逻辑路径形如 `/documents/{documentId}/canonical/{canonicalId}/nodes/{ordinal}`。工具是只读、有界的，从不提供无限制的 shell 或宿主文件系统访问。

## 相关

- [检索架构](RETRIEVAL_ARCHITECTURE.md) —— 确定性 FAST 路径。
- [图架构](GRAPH_ARCHITECTURE.md) —— `graph_search` 工具的支撑存储。
- [技术白皮书](TECHNICAL_WHITEPAPER.md) —— 第 8–9 节。