import { ChangeEvent, FormEvent, useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  Bot,
  Check,
  CheckCircle2,
  CircleAlert,
  Clock3,
  Eye,
  FileText,
  FileUp,
  Link2,
  LoaderCircle,
  Power,
  RefreshCw,
  RotateCcw,
  Search,
  Trash2,
} from 'lucide-react';

import { listAgents } from '../agent/agentApi';
import type { AgentSummary } from '../agent/agentTypes';
import {
  bindAgentKnowledge,
  deleteKnowledgeBase,
  deleteKnowledgeDocument,
  getKnowledgeBase,
  listKnowledgeDocumentChunks,
  listKnowledgeDocuments,
  retryKnowledgeDocument,
  setKnowledgeDocumentEnabled,
  testKnowledgeRetrieval,
  unbindAgentKnowledge,
  updateKnowledgeBase,
  uploadKnowledgeDocument,
} from './knowledgeApi';
import type { KnowledgeBase, KnowledgeChunk, KnowledgeDocument, KnowledgeRetrievalResult } from './knowledgeTypes';

const labels: Record<string, string> = {
  queued: '等待处理',
  running: '处理中',
  ready: '可使用',
  failed: '处理失败',
  uploaded: '已上传',
  parsing: '解析内容',
  chunking: '拆分片段',
  embedding: '生成向量',
  indexing: '写入索引',
  finalizing: '完成索引',
};

const size = (value: number) => value < 1024 * 1024
  ? `${Math.max(1, Math.round(value / 1024))} KB`
  : `${(value / 1024 / 1024).toFixed(1)} MB`;

type FlowState = 'complete' | 'current' | 'pending' | 'warning';

function FlowStep({ state, title, description }: { state: FlowState; title: string; description: string }) {
  return (
    <li data-state={state}>
      <span>{state === 'complete' ? <Check size={15} /> : state === 'warning' ? <CircleAlert size={15} /> : <span />}</span>
      <div><strong>{title}</strong><p>{description}</p></div>
    </li>
  );
}

function documentState(item: KnowledgeDocument) {
  if (item.ingestion_status === 'ready') {
    return { icon: CheckCircle2, className: 'ready', title: '可使用', detail: `${item.chunk_count} 个片段已建立索引` };
  }
  if (item.ingestion_status === 'failed') {
    return { icon: CircleAlert, className: 'failed', title: '处理失败', detail: item.error_message || '处理服务返回失败，可安全重试。' };
  }
  if (item.ingestion_status === 'running') {
    return { icon: LoaderCircle, className: 'running', title: `${labels[item.ingestion_stage] || item.ingestion_stage} ${item.progress}%`, detail: '可以离开此页面，后台会继续处理。' };
  }
  return { icon: Clock3, className: 'queued', title: '等待处理', detail: '任务已进入队列，即将开始解析。' };
}

export function KnowledgeBasePage({ knowledgeBaseId, onNavigate }: { knowledgeBaseId: string; onNavigate: (path: string) => void }) {
  const [base, setBase] = useState<KnowledgeBase>();
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<KnowledgeRetrievalResult>();
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [agentError, setAgentError] = useState('');
  const [notice, setNotice] = useState('');
  const [chunks, setChunks] = useState<Record<string, KnowledgeChunk[]>>({});

  const hasProcessing = useMemo(
    () => documents.some((item) => item.ingestion_status === 'queued' || item.ingestion_status === 'running'),
    [documents],
  );

  const load = useCallback(async () => {
    try {
      const [nextBase, nextDocuments, agentResult] = await Promise.all([
        getKnowledgeBase(knowledgeBaseId),
        listKnowledgeDocuments(knowledgeBaseId),
        listAgents().then(
          (value) => ({ value, error: '' }),
          (nextError: Error) => ({ value: [] as AgentSummary[], error: nextError.message }),
        ),
      ]);
      setBase(nextBase);
      setDocuments(nextDocuments);
      setAgents(agentResult.value);
      setAgentError(agentResult.error);
      setError('');
    } catch (nextError) {
      setError((nextError as Error).message);
    }
  }, [knowledgeBaseId]);

  useEffect(() => {
    setBase(undefined);
    setDocuments([]);
    setNotice('');
    setError('');
    setAgentError('');
    void load();
  }, [knowledgeBaseId, load]);

  useEffect(() => {
    if (!hasProcessing) return;
    const timer = window.setInterval(() => void load(), 1800);
    return () => window.clearInterval(timer);
  }, [hasProcessing, load]);

  const upload = async (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []);
    event.currentTarget.value = '';
    if (!files.length) return;
    setBusy('upload');
    setError('');
    setNotice('');
    const failures: string[] = [];
    let uploaded = 0;
    for (const file of files) {
      try {
        await uploadKnowledgeDocument(knowledgeBaseId, file);
        uploaded += 1;
      } catch (uploadError) {
        failures.push(`${file.name}：${(uploadError as Error).message}`);
      }
    }
    await load();
    setBusy('');
    if (uploaded) setNotice(`${uploaded} 份文档已导入，系统正在后台处理。`);
    if (failures.length) setError(`以下文件未能导入：${failures.join('；')}`);
  };

  const search = async (event: FormEvent) => {
    event.preventDefault();
    if (!query.trim()) return;
    setBusy('search');
    setError('');
    try {
      setResult(await testKnowledgeRetrieval(knowledgeBaseId, query.trim()));
    } catch (searchError) {
      setError((searchError as Error).message);
    } finally {
      setBusy('');
    }
  };

  const perform = async (key: string, action: () => Promise<unknown>, success: string) => {
    setBusy(key);
    setError('');
    setNotice('');
    try {
      await action();
      await load();
      setNotice(success);
    } catch (actionError) {
      setError((actionError as Error).message);
    } finally {
      setBusy('');
    }
  };

  if (!base) {
    return (
      <main className="workbench-page">
        <button className="back-button" onClick={() => onNavigate('/knowledge')}><ArrowLeft size={16} />知识库</button>
        {error ? (
          <div className="knowledge-load-failure" role="alert">
            <CircleAlert size={28} /><h1>知识库暂时无法打开</h1><p>{error}</p>
            <div><button type="button" onClick={() => void load()}><RefreshCw size={15} />重新加载</button><button className="quiet-button" type="button" onClick={() => onNavigate('/knowledge')}>返回列表</button></div>
          </div>
        ) : (
          <div className="workbench-empty"><LoaderCircle className="spin" size={25} /><p>正在读取知识库…</p></div>
        )}
      </main>
    );
  }

  const hasDocuments = documents.length > 0;
  const hasReady = documents.some((item) => item.ingestion_status === 'ready');
  const hasFailed = documents.some((item) => item.ingestion_status === 'failed');
  const hasBindings = base.bound_agent_ids.length > 0;

  return (
    <main className="workbench-page knowledge-page">
      <button className="back-button" onClick={() => onNavigate('/knowledge')}><ArrowLeft size={16} />全部知识库</button>
      <header className="workbench-hero knowledge-detail-hero">
        <div>
          <p className="eyebrow">RAG 知识库</p>
          <h1>{base.name}</h1>
          <p>{base.description || '导入资料并等待处理完成，再绑定给需要使用这些资料的 Agent。'}</p>
        </div>
        <div className="knowledge-base-actions">
          <span className="settings-source">{base.document_count} 份文档 · {base.bound_agent_ids.length} 个 Agent</span>
          <button
            className="quiet-button"
            type="button"
            disabled={Boolean(busy)}
            onClick={() => void perform('toggle-base', async () => {
              setBase(await updateKnowledgeBase(knowledgeBaseId, { enabled: !base.enabled }));
            }, base.enabled ? '知识库已停用。' : '知识库已启用。')}
          >
            <Power size={14} />{base.enabled ? '停用' : '启用'}
          </button>
          <button
            className="quiet-button"
            type="button"
            disabled={Boolean(busy)}
            onClick={async () => {
              if (!window.confirm(`删除知识库“${base.name}”及全部文档和索引？`)) return;
              try {
                await deleteKnowledgeBase(knowledgeBaseId);
                onNavigate('/knowledge');
              } catch (deleteError) {
                setError((deleteError as Error).message);
              }
            }}
          >
            <Trash2 size={14} />删除
          </button>
        </div>
      </header>

      <ol className="knowledge-flow" aria-label="知识库设置进度">
        <FlowStep state="complete" title="1. 创建知识库" description="资料空间已准备好" />
        <FlowStep state={hasDocuments ? 'complete' : 'current'} title="2. 导入资料" description={hasDocuments ? `${documents.length} 份已导入` : '从下方选择文件'} />
        <FlowStep
          state={!hasDocuments ? 'pending' : hasFailed ? 'warning' : hasProcessing ? 'current' : hasReady ? 'complete' : 'pending'}
          title="3. 自动处理"
          description={hasFailed ? '有文档需要恢复' : hasProcessing ? '解析与索引进行中' : hasReady ? `${base.ready_count} 份可用` : '等待导入'}
        />
        <FlowStep
          state={hasBindings ? 'complete' : hasReady ? 'current' : 'pending'}
          title="4. 绑定 Agent"
          description={hasBindings ? `${base.bound_agent_ids.length} 个已绑定` : hasReady ? '选择谁可以使用' : '资料可用后再绑定'}
        />
      </ol>

      {notice && <div className="knowledge-notice" role="status"><CheckCircle2 size={18} /><span>{notice}</span><button type="button" onClick={() => setNotice('')}>关闭</button></div>}
      {error && <div className="inline-error" role="alert"><CircleAlert size={18} /><span>{error}</span><button type="button" onClick={() => setError('')}>关闭</button></div>}

      <section className="detail-section knowledge-import-section">
        <div className="knowledge-section-heading">
          <div><p className="knowledge-step-label">第 2–3 步</p><h2>导入资料并等待处理</h2><p>支持 TXT、Markdown、DOCX 和文本型 PDF，单个文件不超过 30 MB。扫描 PDF 暂不支持 OCR。</p></div>
          <label className="knowledge-upload">
            <input type="file" accept=".txt,.md,.pdf,.docx" multiple disabled={busy === 'upload'} onChange={(event) => void upload(event)} />
            {busy === 'upload' ? <LoaderCircle className="spin" size={16} /> : <FileUp size={16} />}
            <span>{busy === 'upload' ? '正在导入…' : '选择文件导入'}</span>
          </label>
        </div>

        {documents.length === 0 ? (
          <div className="knowledge-drop-empty">
            <FileText size={28} />
            <strong>导入第一份可靠资料</strong>
            <p>选择文件后，上传、解析、切片和索引都会自动进行。处理时可以离开本页。</p>
          </div>
        ) : (
          <div className="knowledge-documents">
            {documents.map((item) => {
              const state = documentState(item);
              const StatusIcon = state.icon;
              return (
                <article className={`knowledge-document status-${state.className}`} key={item.document_id}>
                  <div className="knowledge-document-main">
                    <span className="knowledge-document-icon"><FileText size={18} /></span>
                    <div>
                      <strong>{item.filename}</strong>
                      <small>{size(item.size_bytes)}{item.active_index_version ? ` · 索引 v${item.active_index_version}` : ''}</small>
                      <div className={`knowledge-document-status ${state.className}`}>
                        <StatusIcon className={state.className === 'running' ? 'spin' : ''} size={15} />
                        <span><strong>{state.title}</strong><small>{state.detail}</small></span>
                      </div>
                      {(item.ingestion_status === 'running' || item.ingestion_status === 'queued') && (
                        <progress aria-label={`${item.filename} 处理进度`} max={100} value={item.ingestion_status === 'queued' ? 2 : item.progress} />
                      )}
                      {chunks[item.document_id] && (
                        <details className="knowledge-chunk-preview" open>
                          <summary>切片预览（{chunks[item.document_id].length}）</summary>
                          {chunks[item.document_id].map((chunk) => (
                            <article key={chunk.chunk_id}>
                              <small>#{chunk.chunk_index + 1} · {chunk.page_number ? `第 ${chunk.page_number} 页` : chunk.section_path || '未记录位置'} · {chunk.token_count} tokens</small>
                              <p>{chunk.content}</p>
                            </article>
                          ))}
                        </details>
                      )}
                    </div>
                  </div>
                  <div className="knowledge-document-actions">
                    <label title={item.ingestion_status !== 'ready' ? '处理完成后才能参与检索' : undefined}>
                      <input
                        type="checkbox"
                        checked={item.enabled}
                        disabled={item.ingestion_status !== 'ready' || Boolean(busy)}
                        onChange={(event) => void perform(
                          `enable-${item.document_id}`,
                          () => setKnowledgeDocumentEnabled(knowledgeBaseId, item.document_id, event.target.checked),
                          event.target.checked ? '文档已参与检索。' : '文档已暂停参与检索。',
                        )}
                      />
                      参与检索
                    </label>
                    {item.ingestion_status === 'ready' && (
                      <button
                        type="button"
                        disabled={Boolean(busy)}
                        onClick={async () => {
                          if (chunks[item.document_id]) {
                            setChunks((current) => {
                              const next = { ...current };
                              delete next[item.document_id];
                              return next;
                            });
                            return;
                          }
                          try {
                            const loaded = await listKnowledgeDocumentChunks(knowledgeBaseId, item.document_id);
                            setChunks((current) => ({ ...current, [item.document_id]: loaded }));
                          } catch (chunkError) {
                            setError((chunkError as Error).message);
                          }
                        }}
                      >
                        <Eye size={14} />{chunks[item.document_id] ? '收起切片' : '检查切片'}
                      </button>
                    )}
                    {item.ingestion_status === 'failed' && (
                      <button
                        type="button"
                        disabled={Boolean(busy)}
                        onClick={() => void perform(
                          `retry-${item.document_id}`,
                          () => retryKnowledgeDocument(knowledgeBaseId, item.document_id),
                          `“${item.filename}”已重新进入处理队列。`,
                        )}
                      >
                        <RotateCcw size={14} />重新处理
                      </button>
                    )}
                    <button
                      className="quiet-button"
                      type="button"
                      aria-label={`删除 ${item.filename}`}
                      disabled={Boolean(busy)}
                      onClick={() => {
                        if (!window.confirm(`删除“${item.filename}”及其索引？`)) return;
                        void perform(
                          `delete-${item.document_id}`,
                          () => deleteKnowledgeDocument(knowledgeBaseId, item.document_id),
                          `“${item.filename}”已删除。`,
                        );
                      }}
                    >
                      <Trash2 size={14} />删除
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <section className="detail-section knowledge-binding-section">
        <div className="knowledge-section-heading">
          <div><p className="knowledge-step-label">第 4 步</p><h2>绑定给 Agent</h2><p>绑定是显式授权。Agent 只有在被 Sophie 委派时才会检索这个知识库，取消绑定会立即停止后续检索。</p></div>
          <Link2 size={22} />
        </div>
        {!hasReady ? (
          <div className="knowledge-gated-note"><Clock3 size={18} /><span><strong>先等待至少一份资料处理完成</strong>处理完成后，这里就能选择 Agent。</span></div>
        ) : agentError ? (
          <div className="knowledge-gated-note"><CircleAlert size={18} /><span><strong>Agent 列表暂时无法读取</strong>{agentError}</span><button type="button" onClick={() => void load()}>重新加载</button></div>
        ) : agents.length === 0 ? (
          <div className="knowledge-gated-note"><Bot size={18} /><span><strong>还没有可绑定的 Agent</strong>先创建 Agent，再回来选择。</span><button type="button" onClick={() => onNavigate('/agent')}>前往 Agent 中心</button></div>
        ) : (
          <div className="knowledge-agent-list">
            {agents.map((agent) => {
              const checked = base.bound_agent_ids.includes(agent.agent_id);
              return (
                <label key={agent.agent_id} data-selected={checked}>
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={Boolean(busy)}
                    onChange={(event) => {
                      const enabled = event.target.checked;
                      void perform(
                        `bind-${agent.agent_id}`,
                        () => enabled
                          ? bindAgentKnowledge(agent.agent_id, knowledgeBaseId)
                          : unbindAgentKnowledge(agent.agent_id, knowledgeBaseId),
                        enabled ? `已允许 ${agent.name} 使用这个知识库。` : `已取消 ${agent.name} 的知识库授权。`,
                      );
                    }}
                  />
                  <span><Bot size={17} /></span>
                  <div><strong>{agent.name}</strong><small>{agent.description || (agent.status === 'published' ? '已发布 Agent' : 'Agent 草稿')}</small></div>
                  <em>{checked ? '已绑定' : '未绑定'}</em>
                </label>
              );
            })}
          </div>
        )}
      </section>

      <section className="detail-section">
        <div className="knowledge-section-heading">
          <div><h2>验证检索效果</h2><p>用一个真实问题检查是否能找到正确片段。只有“可使用”且参与检索的文档会返回结果。</p></div>
        </div>
        <form className="knowledge-search" onSubmit={search}>
          <input aria-label="检索问题" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="例如：设备首次安装要完成哪些步骤？" />
          <button disabled={!query.trim() || busy === 'search' || !hasReady}><Search size={15} />{busy === 'search' ? '正在检索…' : '测试检索'}</button>
        </form>
        {result && (
          <div className="knowledge-results">
            {result.degraded && <p className="planned-note">检索链路发生降级：{result.degradation_reason}</p>}
            {result.citations.length === 0 ? <p>没有找到达到条件的片段。可以检查文档状态、切片内容或换一种问法。</p> : result.citations.map((citation) => (
              <article key={citation.chunk_id}>
                <strong>[{citation.citation_id}] {citation.filename}</strong>
                <small>{citation.page_number ? `第 ${citation.page_number} 页` : citation.section_path || '未记录位置'} · 分数 {citation.score.toFixed(3)}</small>
                <p>{citation.content}</p>
              </article>
            ))}
          </div>
        )}
      </section>

      <details className="advanced-details knowledge-advanced">
        <summary>查看处理与检索配置</summary>
        <dl className="agent-trace-details">
          <div><dt>解析</dt><dd>{base.settings.parser_profile}</dd></div>
          <div><dt>切片</dt><dd>{base.settings.chunker_profile}</dd></div>
          <div><dt>Embedding</dt><dd>{base.settings.embedding_profile}</dd></div>
          <div><dt>检索</dt><dd>{base.settings.retrieval_profile}</dd></div>
        </dl>
      </details>
    </main>
  );
}
