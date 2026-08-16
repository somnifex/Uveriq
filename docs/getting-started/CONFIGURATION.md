# 配置

配置通过从根目录 `.env` 文件加载的环境变量提供给 Python 和 Node 运行时。`.env` 被 gitignore 且不得提交。下面提到的提供方变量组名称是代码使用的变量名；文档从不显示实际访问密钥，运行时也从不打印它们。

## 必需的基础配置

| 变量 | 用途 |
|---|---|
| `DATABASE_URL` | 控制平面和规范存储使用的 PostgreSQL 连接。 |
| `OPENSEARCH_URL` | BM25 和向量投影的 OpenSearch 端点。 |
| `OBJECT_STORAGE_ENDPOINT` | S3 兼容对象存储端点（SeaweedFS）。 |
| `OBJECT_STORAGE_ACCESS_KEY` | 对象存储访问密钥。 |
| `OBJECT_STORAGE_SECRET_KEY` | 对象存储秘密密钥。 |
| `OBJECT_STORAGE_BUCKET` | 用于不可变源文档的对象存储桶。 |

## 提供方组

平台是提供方无关的：嵌入、重排和 LLM 调用通过匹配 OpenAI 风格契约（`/embeddings`、`/rerank`、`/chat/completions`）的 HTTP 适配器进行。每组用基础 URL、访问密钥和模型名称配置。

**嵌入**（`EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL`）外加：

| 变量 | 用途 |
|---|---|
| `EMBEDDING_MODEL_VERSION` | 用于派生向量索引身份的版本标签。 |
| `EMBEDDING_DIMENSIONS` | 声明的向量维度。维度从不从提供方输出推断；不匹配会在任何后端写入前被拒绝。 |

**重排**（`RERANK_BASE_URL`、`RERANK_API_KEY`、`RERANK_MODEL`）。

**LLM**（`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`）—— 供 Pi AUTO/DEEP 规划和真实 LLM 图抽取使用。

**视觉**（`VISION_BASE_URL`、`VISION_API_KEY`、`VISION_MODEL`）—— `VisionProvider` 接口存在，但尚未被任何交付路径使用。

向量、重排、LLM 图以及 Pi AUTO/DEEP 能力只在它们的适配器和所选知识库的索引实际可用时被宣传。缺少可选提供方会导致能力被隐藏，而不是启动失败。

## 工作台身份认证

| 变量 | 用途 |
|---|---|
| `CONTROL_PLANE_API_TOKEN` | 浏览器提示输入的工作台访问密钥。 |
| `CONTROL_PLANE_TENANT_ID` | 此工作台限定的租户（一个 UUID）。 |

这两个必须同时设置。控制平面的默认身份边界（`StaticBearerAuthenticator`）把 bearer 密钥视为限定到该租户的 `admin` 主体。当两者都未设置时，控制平面报告身份认证为不可用。

## 内部服务链接

| 变量 | 用途 |
|---|---|
| `INTERNAL_DELIVERY_URL` | 内部交付 API 的基础 URL（默认 `http://127.0.0.1:18080`）。 |
| `INTERNAL_SERVICE_TOKEN` | 控制平面用来向内部交付服务认证的共享秘密。 |

## 运行时旋钮

| 变量 | 用途 |
|---|---|
| `CONTROL_PLANE_PORT` | 控制平面监听端口（默认 `3001`）。 |
| `CONTROL_PLANE_HOST` | 控制平面监听主机（默认 `127.0.0.1`）。 |

## 秘密如何处理

- 所有秘密值在控制平面上用 `SecretValue` 包裹，它序列化为 `[REDACTED]`，且从不通过正常日志打印。
- 结构化日志器打码已知秘密键/值模式。
- `.env` 被 gitignore；已提交的文件和文档不包含真实密钥。
- Docker 命令始终限定在 `pi-rag-dev`，且 `.env` 从不被打印。

## 下一步

- [快速开始](QUICKSTART.md) —— 把整个栈启动起来。
- [安装](INSTALLATION.md) —— 完整前置要求和设置。
