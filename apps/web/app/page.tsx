"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import type {
  ChunkPreviewResponse,
  CapabilityUnavailableReason,
  Citation,
  DocumentItem,
  IngestionJobItem,
  KnowledgeBaseItem,
  PlatformCapabilities,
  RetrievalCapability,
  SearchResponse,
  SearchRoute,
} from "@pi-rag/contracts";

type View = "search" | "documents" | "settings";

class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function platformRequest<T>(
  key: string,
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(`/api/platform/${path}`, {
    ...init,
    headers: { ...init.headers, "x-workspace-key": key },
  });
  if (!response.ok) {
    let message = "请求未能完成。";
    try {
      const body = (await response.json()) as { error?: { message?: string } };
      message = body.error?.message ?? message;
    } catch {
      message = "请求未能完成。";
    }
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / 1024 / 1024).toFixed(1)} MB`;
}

const statusLabels: Record<DocumentItem["status"], string> = {
  pending: "等待处理",
  processing: "处理中",
  ready: "可检索",
  failed: "处理失败",
};

const retrievalCapabilities: readonly RetrievalCapability[] = [
  "bm25",
  "vector",
  "rerank",
  "graph",
  "knowledge_vfs",
];

const capabilityLabels: Record<RetrievalCapability, string> = {
  bm25: "关键词检索",
  vector: "向量检索",
  rerank: "结果重排",
  graph: "知识图谱",
  knowledge_vfs: "深度文档检索",
};

const reasonLabels: Record<CapabilityUnavailableReason, string> = {
  service_unavailable: "服务暂不可用",
  adapter_unavailable: "尚未接入",
  provider_unconfigured: "服务未配置",
  provider_unhealthy: "服务状态异常",
  index_not_ready: "索引尚未就绪",
  tool_unavailable: "检索工具尚未接入",
  migration_pending: "系统正在升级",
  disabled: "当前已停用",
};

const modelLabels: Readonly<Record<keyof PlatformCapabilities["models"], string>> = {
  embedding: "向量模型",
  rerank: "重排模型",
  llm: "语言模型",
  vision: "视觉模型",
};

function unavailableLabel(reason: CapabilityUnavailableReason | undefined): string {
  return (reason && reasonLabels[reason]) || "当前不可用";
}

function fallbackCapabilities(knowledgeBaseId: string | null): PlatformCapabilities {
  return {
    retrieval: {
      bm25: false,
      vector: false,
      rerank: false,
      graph: false,
      knowledge_vfs: false,
    },
    agent_routes: ["fast"],
    models: { embedding: null, rerank: null, llm: null, vision: null },
    scope: { knowledge_base_id: knowledgeBaseId },
    unavailable_reasons: {
      retrieval: {
        bm25: "service_unavailable",
        vector: "service_unavailable",
        rerank: "service_unavailable",
        graph: "service_unavailable",
        knowledge_vfs: "service_unavailable",
      },
      agent_routes: { auto: "service_unavailable", deep: "service_unavailable" },
    },
  };
}

export default function HomePage() {
  const [workspaceKey, setWorkspaceKey] = useState("");
  const [draftKey, setDraftKey] = useState("");
  const [knowledgeBases, setKnowledgeBases] = useState<readonly KnowledgeBaseItem[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [documents, setDocuments] = useState<readonly DocumentItem[]>([]);
  const [view, setView] = useState<View>("search");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [search, setSearch] = useState<SearchResponse | null>(null);
  const [preview, setPreview] = useState<ChunkPreviewResponse | null>(null);
  const [job, setJob] = useState<IngestionJobItem | null>(null);
  const [capabilities, setCapabilities] = useState<PlatformCapabilities>(() => fallbackCapabilities(null));

  const selected = useMemo(
    () => knowledgeBases.find((item) => item.id === selectedId),
    [knowledgeBases, selectedId],
  );

  const handleFailure = useCallback((reason: unknown) => {
    if (reason instanceof ApiError && reason.status === 401) {
      sessionStorage.removeItem("pi-rag-workspace-key");
      setWorkspaceKey("");
      setError("工作区密钥无效，请重新输入。");
      return;
    }
    setError(reason instanceof Error ? reason.message : "请求未能完成。");
  }, []);

  const loadKnowledgeBases = useCallback(
    async (key: string) => {
      const response = await platformRequest<{ items: readonly KnowledgeBaseItem[] }>(
        key,
        "knowledge-bases",
      );
      setKnowledgeBases(response.items);
      setSelectedId((current) =>
        response.items.some((item) => item.id === current) ? current : (response.items[0]?.id ?? ""),
      );
    },
    [],
  );

  const loadDocuments = useCallback(async () => {
    if (!workspaceKey || !selectedId) return;
    const response = await platformRequest<{ items: readonly DocumentItem[] }>(
      workspaceKey,
      `knowledge-bases/${selectedId}/documents`,
    );
    setDocuments(response.items);
  }, [workspaceKey, selectedId]);

  useEffect(() => {
    const saved = sessionStorage.getItem("pi-rag-workspace-key") ?? "";
    if (!saved) return;
    setWorkspaceKey(saved);
    void loadKnowledgeBases(saved).catch(handleFailure);
  }, [handleFailure, loadKnowledgeBases]);

  useEffect(() => {
    if (!selectedId || !workspaceKey) {
      setCapabilities(fallbackCapabilities(selectedId || null));
      return;
    }
    let cancelled = false;
    setSearch(null);
    setPreview(null);
    setCapabilities(fallbackCapabilities(selectedId));
    void loadDocuments().catch(handleFailure);
    void platformRequest<PlatformCapabilities>(
      workspaceKey,
      `settings/capabilities?knowledge_base_id=${encodeURIComponent(selectedId)}`,
    ).then((response) => {
      if (!cancelled && response.scope.knowledge_base_id === selectedId) {
        setCapabilities(response);
      }
    }).catch((reason) => {
      if (!cancelled) setCapabilities(fallbackCapabilities(selectedId));
      if (reason instanceof ApiError && reason.status === 401) handleFailure(reason);
    });
    return () => { cancelled = true; };
  }, [selectedId, workspaceKey, loadDocuments, handleFailure]);

  async function connect(event: FormEvent) {
    event.preventDefault();
    const key = draftKey.trim();
    if (!key) return;
    setBusy(true);
    setError("");
    try {
      await loadKnowledgeBases(key);
      sessionStorage.setItem("pi-rag-workspace-key", key);
      setWorkspaceKey(key);
      setDraftKey("");
    } catch (reason) {
      handleFailure(reason);
    } finally {
      setBusy(false);
    }
  }

  function disconnect() {
    sessionStorage.removeItem("pi-rag-workspace-key");
    setWorkspaceKey("");
    setKnowledgeBases([]);
    setSelectedId("");
    setDocuments([]);
    setSearch(null);
    setCapabilities(fallbackCapabilities(null));
  }

  async function createKnowledgeBase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy(true);
    setError("");
    try {
      const item = await platformRequest<KnowledgeBaseItem>(workspaceKey, "knowledge-bases", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ slug: form.get("slug"), name: form.get("name") }),
      });
      await loadKnowledgeBases(workspaceKey);
      setSelectedId(item.id);
      formElement.reset();
      setNotice("知识库已创建。");
    } catch (reason) {
      handleFailure(reason);
    } finally {
      setBusy(false);
    }
  }

  async function uploadDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId) return;
    const formElement = event.currentTarget;
    const data = new FormData(formElement);
    setBusy(true);
    setError("");
    setNotice("正在解析并建立索引，请稍候…");
    try {
      await platformRequest<DocumentItem>(
        workspaceKey,
        `knowledge-bases/${selectedId}/documents`,
        { method: "POST", body: data },
      );
      await loadDocuments();
      formElement.reset();
      setNotice("文档已准备好，可以检索。");
    } catch (reason) {
      setNotice("");
      handleFailure(reason);
    } finally {
      setBusy(false);
    }
  }

  async function runSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId) return;
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    setSearch(null);
    try {
      const response = await platformRequest<SearchResponse>(
        workspaceKey,
        `knowledge-bases/${selectedId}/search`,
        {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ query: data.get("query"), route: data.get("route") }),
        },
      );
      setSearch(response);
    } catch (reason) {
      handleFailure(reason);
    } finally {
      setBusy(false);
    }
  }

  async function showPreview(projectionId: string) {
    setBusy(true);
    setError("");
    try {
      setPreview(
        await platformRequest<ChunkPreviewResponse>(
          workspaceKey,
          `projections/${projectionId}/chunks`,
        ),
      );
    } catch (reason) {
      handleFailure(reason);
    } finally {
      setBusy(false);
    }
  }

  async function showJob(jobId: string) {
    setBusy(true);
    try {
      setJob(await platformRequest<IngestionJobItem>(workspaceKey, `jobs/${jobId}`));
    } catch (reason) {
      handleFailure(reason);
    } finally {
      setBusy(false);
    }
  }

  async function downloadSource(sourceId: string, filename: string) {
    setError("");
    try {
      const response = await fetch(`/api/platform/source-files/${sourceId}`, {
        headers: { "x-workspace-key": workspaceKey },
      });
      if (!response.ok) throw new ApiError("原文件暂时无法打开。", response.status);
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      handleFailure(reason);
    }
  }

  async function openSettings() {
    setView("settings");
  }

  if (!workspaceKey) {
    return (
      <main className="gate-shell">
        <section className="gate-card" aria-labelledby="gate-title">
          <p className="eyebrow">PI KNOWLEDGE WORKSPACE</p>
          <h1 id="gate-title">从原文，到可核验的答案。</h1>
          <p className="gate-copy">连接你的工作区，搜索文档、检查引用，并随时回到原始文件。</p>
          <form onSubmit={connect} className="gate-form">
            <label htmlFor="workspace-key">工作区密钥</label>
            <input
              id="workspace-key"
              type="password"
              autoComplete="current-password"
              value={draftKey}
              onChange={(event) => setDraftKey(event.target.value)}
              placeholder="输入访问密钥"
              required
            />
            <button type="submit" disabled={busy}>{busy ? "正在连接…" : "进入工作区"}</button>
          </form>
          {error && <p className="message error" role="alert">{error}</p>}
          <p className="privacy-note">密钥只保留在当前浏览器会话中。</p>
        </section>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div>
          <p className="brand">Pi Knowledge</p>
          <p className="brand-subtitle">可追溯知识工作台</p>
        </div>
        <nav aria-label="主要功能">
          <button className={view === "search" ? "nav-active" : ""} onClick={() => setView("search")}>检索</button>
          <button className={view === "documents" ? "nav-active" : ""} onClick={() => setView("documents")}>文档</button>
          <button className={view === "settings" ? "nav-active" : ""} onClick={openSettings}>能力与模型</button>
        </nav>
        <button className="quiet-button disconnect" onClick={disconnect}>退出工作区</button>
      </aside>

      <section className="workspace">
        <header className="workspace-header">
          <div>
            <p className="eyebrow">当前知识库</p>
            <select
              aria-label="选择知识库"
              value={selectedId}
              onChange={(event) => setSelectedId(event.target.value)}
            >
              <option value="">请选择</option>
              {knowledgeBases.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </div>
          <div className="header-actions">
            <details className="create-menu">
              <summary>新建知识库</summary>
              <form onSubmit={createKnowledgeBase} className="stack-form">
                <label>名称<input name="name" required maxLength={200} /></label>
                <label>简短标识<input name="slug" pattern="[a-z0-9-]+" required /></label>
                <button disabled={busy}>创建</button>
              </form>
            </details>
            <span className="health-pill"><span aria-hidden="true" />工作区已连接</span>
          </div>
        </header>

        {(error || notice) && (
          <div className={`message ${error ? "error" : "notice"}`} role={error ? "alert" : "status"}>
            {error || notice}
            <button aria-label="关闭提示" onClick={() => { setError(""); setNotice(""); }}>关闭</button>
          </div>
        )}

        {!knowledgeBases.length ? (
          <EmptyWorkspace onCreate={createKnowledgeBase} busy={busy} />
        ) : view === "search" ? (
          <SearchView
            selected={selected}
            documents={documents}
            result={search}
            routes={capabilities.agent_routes}
            busy={busy}
            onSearch={runSearch}
            onDownload={downloadSource}
          />
        ) : view === "documents" ? (
          <DocumentsView
            documents={documents}
            busy={busy}
            preview={preview}
            job={job}
            onUpload={uploadDocument}
            onRefresh={loadDocuments}
            onPreview={showPreview}
            onJob={showJob}
            onDownload={downloadSource}
          />
        ) : (
          <SettingsView capabilities={capabilities} />
        )}
      </section>
    </main>
  );
}

function EmptyWorkspace({ onCreate, busy }: { onCreate: (event: FormEvent<HTMLFormElement>) => void; busy: boolean }) {
  return (
    <section className="empty-card">
      <p className="eyebrow">第一步</p>
      <h2>创建第一个知识库</h2>
      <p>用一个清晰的名称整理同一主题下的文档。</p>
      <form onSubmit={onCreate} className="stack-form">
        <label>名称<input name="name" placeholder="例如：产品手册" required maxLength={200} /></label>
        <label>简短标识<input name="slug" placeholder="product-handbook" pattern="[a-z0-9-]+" required /></label>
        <button disabled={busy}>创建知识库</button>
      </form>
    </section>
  );
}

function SearchView({ selected, documents, result, routes, busy, onSearch, onDownload }: {
  selected: KnowledgeBaseItem | undefined;
  documents: readonly DocumentItem[];
  result: SearchResponse | null;
  routes: readonly SearchRoute[];
  busy: boolean;
  onSearch: (event: FormEvent<HTMLFormElement>) => void;
  onDownload: (sourceId: string, filename: string) => void;
}) {
  return (
    <div className="content-flow">
      <section className="hero-panel">
        <p className="eyebrow">{documents.filter((item) => item.status === "ready").length} 份可检索文档</p>
        <h1>在 {selected?.name ?? "知识库"} 中查找依据</h1>
        <form onSubmit={onSearch} className="search-form">
          <label className="sr-only" htmlFor="query">检索问题</label>
          <textarea id="query" name="query" placeholder="输入问题，例如：引用必须如何回到原始文件？" required maxLength={4000} />
          <div className="search-actions">
            <fieldset>
              <legend>检索方式</legend>
              {routes.map((route) => (
                <label key={route}><input type="radio" name="route" value={route} defaultChecked={route === "fast"} /><span>{route.toUpperCase()}</span></label>
              ))}
            </fieldset>
            <button disabled={busy || !routes.length || !documents.some((item) => item.status === "ready")}>{busy ? "正在检索…" : "开始检索"}</button>
          </div>
        </form>
      </section>
      {result ? <SearchResults response={result} onDownload={onDownload} /> : (
        <section className="guidance-grid" aria-label="检索说明">
          <article><strong>结果</strong><span>按文档汇总相关内容</span></article>
          <article><strong>引用</strong><span>逐条展示规范证据</span></article>
          <article><strong>来源</strong><span>一键回到原始文件</span></article>
        </section>
      )}
    </div>
  );
}

function locatorLabel(citation: Citation): string {
  const locator = citation.locator;
  if (locator?.quality === "page" && locator.page !== null) {
    return locator.bbox ? `第 ${locator.page} 页 · 已定位区域` : `第 ${locator.page} 页`;
  }
  if (locator?.quality === "line" && locator.line_start !== null) {
    return locator.line_end !== null && locator.line_end !== locator.line_start
      ? `第 ${locator.line_start}–${locator.line_end} 行`
      : `第 ${locator.line_start} 行`;
  }
  if (locator?.quality === "section" && locator.section) {
    return `章节 · ${locator.section}`;
  }
  if (citation.page !== null) {
    return `第 ${citation.page} 页`;
  }
  return "规范证据 · 无法精确定位";
}

function SearchResults({ response, onDownload }: { response: SearchResponse; onDownload: (id: string, filename: string) => void }) {
  const citationById = new Map(response.citations.map((item) => [item.id, item]));
  const sourceById = new Map(response.source_files.map((item) => [item.id, item]));
  return (
    <section className="results-section" aria-live="polite">
      <div className="section-heading"><div><p className="eyebrow">检索完成</p><h2>{response.results.length} 个相关文档</h2></div><span className="route-pill">{response.meta.route.toUpperCase()}</span></div>
      {response.meta.warnings.length > 0 && <p className="fallback-note">已使用可靠的快速检索完成本次请求。</p>}
      <div className="result-list">
        {response.results.map((item) => (
          <article className="result-card" key={item.document_id}>
            <div className="result-title"><h3>{item.title}</h3><span>{Math.round(item.score * 100) / 100}</span></div>
            {item.snippet && <p className="snippet">{item.snippet.replaceAll("<em>", "").replaceAll("</em>", "")}</p>}
            <div className="citation-list">
              {item.citation_ids.map((id) => {
                const citation = citationById.get(id);
                const source = citation ? sourceById.get(citation.source_file_id) : undefined;
                if (!citation) return null;
                return (
                  <blockquote key={id}>
                    <p>{citation.quote}</p>
                    <footer>
                      <span>{locatorLabel(citation)}</span>
                      {source && <button className="text-button" onClick={() => onDownload(source.id, source.filename)}>打开 {source.filename}</button>}
                    </footer>
                  </blockquote>
                );
              })}
            </div>
          </article>
        ))}
        {!response.results.length && <div className="empty-result"><h3>暂未找到相关内容</h3><p>尝试换一种说法，或确认文档已经完成处理。</p></div>}
      </div>
      <details className="trace-panel"><summary>查看检索活动</summary><ul>{response.meta.trace.map((step, index) => <li key={`${step.tool}-${index}`}><span>{step.tool.replaceAll("_", " ")}</span><span>{step.result_count} 项 · {step.duration_ms} ms</span></li>)}</ul></details>
    </section>
  );
}

function DocumentsView({ documents, busy, preview, job, onUpload, onRefresh, onPreview, onJob, onDownload }: {
  documents: readonly DocumentItem[];
  busy: boolean;
  preview: ChunkPreviewResponse | null;
  job: IngestionJobItem | null;
  onUpload: (event: FormEvent<HTMLFormElement>) => void;
  onRefresh: () => Promise<void>;
  onPreview: (id: string) => void;
  onJob: (id: string) => void;
  onDownload: (id: string, filename: string) => void;
}) {
  return (
    <div className="content-flow split-content">
      <section className="panel">
        <div className="section-heading"><div><p className="eyebrow">文档</p><h1>知识来源</h1></div><button className="quiet-button" onClick={() => void onRefresh()}>刷新</button></div>
        <form onSubmit={onUpload} className="upload-form">
          <label>显示名称<input name="title" placeholder="例如：员工手册 2026" required /></label>
          <label>文档标识<input name="external_key" placeholder="employee-handbook" required /></label>
          <label className="file-field">选择文件<input name="file" type="file" accept=".txt,.md,.pdf,.docx,.pptx,.html" required /><span>TXT、Markdown、PDF、DOCX、PPTX 或 HTML，最大 50 MB</span></label>
          <button disabled={busy}>上传并处理</button>
        </form>
        <div className="document-list">
          {documents.map((item) => (
            <article key={item.document_version_id}>
              <div><h3>{item.title}</h3><p>{item.filename} · {formatBytes(item.byte_size)} · 版本 {item.version_number}</p></div>
              <span className={`status status-${item.status}`}>{statusLabels[item.status]}</span>
              <div className="row-actions">
                <button className="text-button" onClick={() => onDownload(item.source_file_id, item.filename)}>原文件</button>
                {item.job_id && <button className="text-button" onClick={() => onJob(item.job_id!)}>处理详情</button>}
                {item.projection_id && <button className="text-button" onClick={() => onPreview(item.projection_id!)}>查看分块</button>}
              </div>
            </article>
          ))}
          {!documents.length && <p className="empty-line">还没有文档。上传一份文件开始构建知识库。</p>}
        </div>
      </section>
      {(preview || job) && <aside className="inspector" aria-label="文档详情">
        {job && <section><p className="eyebrow">处理详情</p><h2>{job.status === "succeeded" ? "处理完成" : job.status}</h2><dl><div><dt>步骤</dt><dd>{job.stage}</dd></div><div><dt>尝试次数</dt><dd>{job.attempt_count} / {job.max_attempts}</dd></div><div><dt>错误</dt><dd>{job.last_error_code ?? "无"}</dd></div></dl></section>}
        {preview && <section><p className="eyebrow">规范分块</p><h2>{preview.chunks.length} 个检索单元</h2><div className="chunk-list">{preview.chunks.slice(0, 20).map((chunk) => <article key={chunk.id}><span>#{chunk.ordinal + 1} · {chunk.kind}</span><p>{chunk.content}</p><small>{chunk.token_count} tokens · {chunk.spans.length} 个来源跨度</small></article>)}</div></section>}
      </aside>}
    </div>
  );
}

function SettingsView({ capabilities }: { capabilities: PlatformCapabilities }) {
  return (
    <section className="panel settings-panel">
      <p className="eyebrow">能力与模型</p><h1>当前工作区能力</h1><p className="lead">这里只显示启用状态和模型名称，不显示任何密钥。</p>
      <div className="capability-grid">{retrievalCapabilities.map((name) => {
        const enabled = capabilities.retrieval[name];
        return <article key={name}><span>{capabilityLabels[name]}</span><strong className={enabled ? "" : "unavailable"}>{enabled ? "已启用" : unavailableLabel(capabilities.unavailable_reasons.retrieval[name])}</strong></article>;
      })}</div>
      <h2>模型</h2><dl className="model-list">{(Object.keys(modelLabels) as (keyof PlatformCapabilities["models"])[]).map((name) => <div key={name}><dt>{modelLabels[name]}</dt><dd>{capabilities.models[name] ?? "未配置"}</dd></div>)}</dl>
      <h2>检索方式</h2><div className="route-row">{(["fast", "auto", "deep"] as const).map((route) => capabilities.agent_routes.includes(route) ? <span key={route}>{route.toUpperCase()}</span> : <span className="unavailable" key={route}>{route.toUpperCase()} · {unavailableLabel(capabilities.unavailable_reasons.agent_routes[route])}</span>)}</div>
    </section>
  );
}
