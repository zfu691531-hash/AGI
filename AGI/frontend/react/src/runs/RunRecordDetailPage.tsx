import { useEffect, useState } from 'react';
import { ArrowLeft, CircleAlert, ExternalLink } from 'lucide-react';
import { getRunRecord } from '../api/client';
import { formatAgentTrace } from '../chat/runtime';
import type { RunRecord } from '../types';

function errorText(error: RunRecord['runtime']['error'], fallback: string) {
  if (typeof error === 'string') return error;
  return error?.message || error?.type || fallback;
}
export function RunRecordDetailPage({ messageId, onNavigate }: { messageId: string; onNavigate: (path: string) => void }) {
  const [record, setRecord] = useState<RunRecord>();
  const [error, setError] = useState('');
  useEffect(() => { getRunRecord(messageId).then(setRecord).catch((e) => setError(e instanceof Error ? e.message : '读取运行记录失败')); }, [messageId]);
  if (error) return <main className="workbench-page"><button className="back-button" onClick={() => onNavigate('/runs')}><ArrowLeft size={16} />运行记录</button><div className="inline-error"><CircleAlert size={18} />{error}</div></main>;
  if (!record) return <main className="workbench-page"><div className="workbench-empty">正在读取运行详情…</div></main>;
  const runtime = record.runtime;
  return <main className="workbench-page run-detail-page"><button className="back-button" onClick={() => onNavigate('/runs')}><ArrowLeft size={16} />运行记录</button><header className="workbench-hero"><div><p className="eyebrow">单次运行</p><h1>{record.status === 'failed' ? '这次运行遇到了问题' : '这次运行已完成'}</h1><p>{runtime.route || '本次未记录路线'} · {record.duration_ms ?? runtime.duration_ms ?? '未记录耗时'}{(record.duration_ms ?? runtime.duration_ms) != null ? ' ms' : ''}</p></div></header>
    <section className="detail-section"><h2>结果</h2><div className="result-body">{record.content}</div></section>
    {formatAgentTrace(runtime) && <section className="detail-section"><h2>Agent</h2><p>{formatAgentTrace(runtime)}</p><dl className="agent-trace-details"><div><dt>Agent ID</dt><dd>{runtime.agent_id || '本次未记录'}</dd></div><div><dt>Agent Version ID</dt><dd>{runtime.agent_version_id || '本次未记录'}</dd></div></dl>{runtime.component_versions && <><h3>Agent 固定组件版本</h3><pre>{JSON.stringify(runtime.component_versions, null, 2)}</pre></>}</section>}
    {runtime.knowledge && <section className="detail-section"><h2>知识检索</h2>{runtime.knowledge.degraded && <p className="planned-note">本轮知识检索发生降级：{runtime.knowledge.degradation_reason || '未记录原因'}</p>}<p>召回 {runtime.knowledge.citations?.length || 0} 个候选片段；回答实际引用显示在下方来源中。</p>{(runtime.knowledge.citations?.length || 0) > 0 && <pre>{JSON.stringify(runtime.knowledge.citations, null, 2)}</pre>}</section>}
    {runtime.sources?.length > 0 && <section className="detail-section"><h2>来源</h2><div className="source-list">{runtime.sources.map((source, index) => source.url ? <a key={`${source.url}-${index}`} href={source.url} target="_blank" rel="noreferrer">{source.title}<ExternalLink size={14} /></a> : <span key={`${source.title}-${index}`}>{source.title}</span>)}</div></section>}
    <section className="detail-section"><h2>执行步骤</h2>{runtime.steps?.length ? <ol className="step-list">{runtime.steps.map((step, index) => <li key={step.run_uuid || index}><span>{index + 1}</span><div><strong>{step.title || step.skill_name}</strong><p>{step.status || (step.success === false ? '失败' : '完成')}{step.duration_ms != null ? ` · ${step.duration_ms} ms` : ''}</p></div></li>)}</ol> : <p className="muted-copy">本次未记录执行步骤。</p>}</section>
    {record.status === 'failed' && <section className="detail-section error-section"><h2>错误与修复建议</h2><p>{errorText(runtime.error, record.content)}</p><p>请检查本机服务与相关组件状态后重试。</p></section>}
    <details className="advanced-details"><summary>高级信息</summary><dl><div><dt>Provider</dt><dd>{runtime.provider || '本次未记录'}</dd></div><div><dt>Model</dt><dd>{runtime.model || '本次未记录'}</dd></div><div><dt>Registry 快照</dt><dd>{runtime.registry?.snapshot_id || '本次未记录'}</dd></div><div><dt>排队</dt><dd>{runtime.timing?.queue_wait_ms ?? '—'} ms</dd></div><div><dt>首 token</dt><dd>{runtime.timing?.ttft_ms ?? '—'} ms</dd></div></dl>{runtime.agent && <><h3>Agent trace</h3><pre>{JSON.stringify(runtime.agent, null, 2)}</pre></>}{runtime.registry && <pre>{JSON.stringify({ component_versions: runtime.registry.component_versions, prompt_versions: runtime.registry.prompt_versions }, null, 2)}</pre>}</details>
  </main>;
}
