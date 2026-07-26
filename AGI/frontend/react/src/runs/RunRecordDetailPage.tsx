import { useEffect, useState } from 'react';
import {
  ArrowLeft,
  CheckCircle2,
  CircleAlert,
  Clock3,
  ExternalLink,
  Route,
  Settings2,
  Timer,
} from 'lucide-react';
import { getRunRecord, resolveToolConfirmation } from '../api/client';
import { formatAgentTrace } from '../chat/runtime';
import type { RunRecord } from '../types';

const ROUTE_LABELS: Record<string, string> = {
  agent_loop: 'Agent 协作',
  blocked: '已阻止',
  cloud_fast: '云端快速回答',
  cloud_search: '联网检索',
  local_fallback: '本地回退',
  local_tool: '本地工具',
  mcp_tool: 'MCP 工具',
};

function routeLabel(route?: string) {
  return route ? ROUTE_LABELS[route] || route : '路线未记录';
}

function formatDuration(value?: number) {
  if (value == null) return '未记录';
  if (value < 1000) return `${value} ms`;
  return `${(value / 1000).toFixed(value < 10000 ? 1 : 0)} 秒`;
}

function formatDateTime(value?: string) {
  if (!value) return '未记录';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '未记录';
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(date);
}

function errorText(error: RunRecord['runtime']['error'], fallback: string) {
  if (typeof error === 'string') return error;
  return error?.message || error?.type || fallback;
}

function stepFailed(step: RunRecord['runtime']['steps'][number]) {
  return step.status === 'failed' || step.success === false;
}

function repairAdvice(record: RunRecord) {
  const failedStep = record.runtime.steps?.find(stepFailed);
  if (record.runtime.route === 'blocked') {
    return '检查当前 Agent 是否已绑定并发布所需组件，再回到对话重试。';
  }
  if (failedStep) {
    return `运行停在“${failedStep.title || failedStep.skill_name}”。检查该步骤的输入、授权或组件状态后重试。`;
  }
  if (record.runtime.provider || record.runtime.model) {
    return '检查本次使用的 Provider、模型或本机服务配置，再回到对话重试相同请求。';
  }
  return '根据上方错误检查对应组件状态，再回到对话重试相同请求。';
}

export function RunRecordDetailPage({
  messageId,
  onNavigate,
}: {
  messageId: string;
  onNavigate: (path: string) => void;
}) {
  const [record, setRecord] = useState<RunRecord>();
  const [error, setError] = useState('');
  const [resolving, setResolving] = useState(false);
  const [actionError, setActionError] = useState('');

  useEffect(() => {
    let active = true;
    setError('');
    getRunRecord(messageId)
      .then((nextRecord) => {
        if (active) setRecord(nextRecord);
      })
      .catch((caught) => {
        if (active) setError(caught instanceof Error ? caught.message : '读取运行记录失败');
      });
    return () => { active = false; };
  }, [messageId]);

  const resolvePending = async (allow: boolean) => {
    if (!record?.runtime.tool_confirmation) return;
    setResolving(true);
    setActionError('');
    try {
      const result = await resolveToolConfirmation(record.runtime.tool_confirmation.confirmation_id, allow);
      setRecord((current) => current ? {
        ...current,
        content: result.answer,
        status: result.status,
        runtime: result.runtime,
      } : current);
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : '确认操作失败');
    } finally {
      setResolving(false);
    }
  };

  if (error) {
    return (
      <main className="workbench-page">
        <button className="back-button" type="button" onClick={() => onNavigate('/runs')}><ArrowLeft size={16} />运行评估</button>
        <div className="inline-error"><CircleAlert size={18} />{error}</div>
      </main>
    );
  }
  if (!record) return <main className="workbench-page"><div className="workbench-empty">正在读取运行详情…</div></main>;

  const runtime = record.runtime;
  const duration = record.duration_ms ?? runtime.duration_ms;
  const pending = record.status === 'pending_confirmation';
  const failed = record.status === 'failed';
  const statusLabel = pending ? '待确认' : failed ? '失败' : '成功';
  const headline = pending ? '这次运行需要你的确认' : failed ? '这次运行没有完成' : '这次运行已完成';
  const failedSteps = runtime.steps?.filter(stepFailed) || [];

  return (
    <main className="workbench-page run-detail-page">
      <button className="back-button" type="button" onClick={() => onNavigate('/runs')}><ArrowLeft size={16} />返回运行评估</button>
      <header className="workbench-hero run-detail-hero">
        <div>
          <p className="eyebrow">单次运行 · {record.message_uuid.slice(0, 8)}</p>
          <h1>{headline}</h1>
          <p>从原始请求到执行路线、步骤和结果，以下信息均来自本次持久化记录。</p>
        </div>
        <span className={`run-detail-status ${failed ? 'failed' : pending ? 'pending' : 'success'}`}>
          {failed ? <CircleAlert size={17} /> : pending ? <Clock3 size={17} /> : <CheckCircle2 size={17} />}
          {statusLabel}
        </span>
      </header>

      <section className="run-detail-summary" aria-label="本次运行概览">
        <div><span>结果</span><strong>{statusLabel}</strong></div>
        <div><span>路线</span><strong>{routeLabel(runtime.route)}</strong><small>{runtime.route || '未记录'}</small></div>
        <div><span>总耗时</span><strong>{formatDuration(duration)}</strong></div>
        <div><span>发生时间</span><strong>{formatDateTime(record.created_at)}</strong></div>
      </section>

      {pending && runtime.tool_confirmation && (
        <section className="run-action-panel pending" aria-labelledby="pending-action-title">
          <Clock3 size={21} />
          <div>
            <h2 id="pending-action-title">需要你决定是否继续</h2>
            <p>{runtime.tool_confirmation.summary}</p>
            {actionError && <p className="run-action-error" role="alert">{actionError}</p>}
            <div>
              <button type="button" disabled={resolving} onClick={() => void resolvePending(true)}>
                {resolving ? '正在处理…' : '允许这一次'}
              </button>
              <button className="quiet-button" type="button" disabled={resolving} onClick={() => void resolvePending(false)}>拒绝</button>
            </div>
          </div>
        </section>
      )}

      {failed && (
        <section className="run-action-panel failed" aria-labelledby="failed-action-title">
          <CircleAlert size={21} />
          <div>
            <h2 id="failed-action-title">错误与下一步</h2>
            <p className="run-error-message">{errorText(runtime.error, record.content)}</p>
            {failedSteps.map((step, index) => step.error_msg && (
              <p className="run-step-error" key={step.run_uuid || index}>
                {step.title || step.skill_name}：{step.error_msg}
              </p>
            ))}
            <p>{repairAdvice(record)}</p>
            <button type="button" onClick={() => onNavigate('/settings')}><Settings2 size={15} />检查设置</button>
          </div>
        </section>
      )}

      <section className="detail-section run-request-section">
        <div className="detail-heading">
          <div><p className="eyebrow">01 · 输入</p><h2>原始请求</h2></div>
          {record.request?.created_at && <span>{formatDateTime(record.request.created_at)}</span>}
        </div>
        {record.request ? <blockquote>{record.request.content}</blockquote> : <p className="muted-copy">旧记录未关联到原始请求；可用下方运行 ID 和会话 ID 继续追溯。</p>}
      </section>

      <section className="detail-section">
        <div className="detail-heading">
          <div><p className="eyebrow">02 · 执行</p><h2>这次发生了什么</h2></div>
          <span>{runtime.steps?.length || 0} 个已记录步骤</span>
        </div>
        <ol className="run-timeline">
          <li>
            <span><Route size={15} /></span>
            <div>
              <strong>选择 {routeLabel(runtime.route)}</strong>
              <p>{runtime.provider ? `Provider：${runtime.provider}` : '本次未记录 Provider'}{runtime.model ? ` · 模型：${runtime.model}` : ''}</p>
            </div>
          </li>
          {runtime.steps?.map((step, index) => (
            <li className={stepFailed(step) ? 'failed' : ''} key={step.run_uuid || index}>
              <span>{index + 1}</span>
              <div>
                <strong>{step.title || step.skill_name}</strong>
                <p>{stepFailed(step) ? '失败' : step.status || '完成'}{step.duration_ms != null ? ` · ${formatDuration(step.duration_ms)}` : ''}</p>
                {step.error_msg && <small>{step.error_msg}</small>}
              </div>
            </li>
          ))}
          <li className={failed ? 'failed' : pending ? 'pending' : ''}>
            <span>{failed ? <CircleAlert size={15} /> : pending ? <Clock3 size={15} /> : <CheckCircle2 size={15} />}</span>
            <div>
              <strong>{pending ? '等待确认' : failed ? '运行结束并报告错误' : '生成结果'}</strong>
              <p>总耗时 {formatDuration(duration)}</p>
            </div>
          </li>
        </ol>
      </section>

      <section className="detail-section">
        <div className="detail-heading">
          <div><p className="eyebrow">03 · 输出</p><h2>结果</h2></div>
        </div>
        <div className="result-body">{record.content || '本次没有记录文本结果。'}</div>
      </section>

      {runtime.input?.type === 'voice_transcript' && (
        <section className="detail-section">
          <h2>语音输入</h2>
          <dl className="agent-trace-details">
            <div><dt>录音时长</dt><dd>{runtime.input.recording_duration_ms != null ? `${(runtime.input.recording_duration_ms / 1000).toFixed(1)} 秒` : '本次未记录'}</dd></div>
            <div><dt>本地转写</dt><dd>{runtime.input.asr_provider || '本次未记录'}{runtime.input.asr_duration_ms != null ? ` · ${runtime.input.asr_duration_ms} ms` : ''}</dd></div>
            <div><dt>智能整理</dt><dd>{runtime.input.refinement_status === 'success' ? '已完成' : runtime.input.refinement_status === 'unavailable' ? '不可用，使用原文' : '未使用'}</dd></div>
            <div><dt>发送前编辑</dt><dd>{runtime.input.was_edited ? '是' : '否'}</dd></div>
          </dl>
        </section>
      )}

      {runtime.sources?.length > 0 && (
        <section className="detail-section">
          <h2>使用的来源</h2>
          <div className="source-list">
            {runtime.sources.map((source, index) => source.url
              ? <a key={`${source.url}-${index}`} href={source.url} target="_blank" rel="noreferrer">{source.title}<ExternalLink size={14} /></a>
              : <span key={`${source.title}-${index}`}>{source.title}</span>)}
          </div>
        </section>
      )}

      {formatAgentTrace(runtime) && (
        <section className="detail-section">
          <h2>Agent</h2>
          <p>{formatAgentTrace(runtime)}</p>
          <dl className="agent-trace-details">
            <div><dt>Agent ID</dt><dd>{runtime.agent_id || '本次未记录'}</dd></div>
            <div><dt>Agent Version ID</dt><dd>{runtime.agent_version_id || '本次未记录'}</dd></div>
          </dl>
          {runtime.component_versions && <><h3>Agent 固定组件版本</h3><pre>{JSON.stringify(runtime.component_versions, null, 2)}</pre></>}
        </section>
      )}

      {runtime.knowledge && (
        <section className="detail-section">
          <h2>知识检索</h2>
          {runtime.knowledge.degraded && <p className="planned-note">本轮知识检索发生降级：{runtime.knowledge.degradation_reason || '未记录原因'}</p>}
          <p>召回 {runtime.knowledge.citations?.length || 0} 个候选片段；回答实际引用显示在来源中。</p>
          {(runtime.knowledge.citations?.length || 0) > 0 && <pre>{JSON.stringify(runtime.knowledge.citations, null, 2)}</pre>}
        </section>
      )}

      {runtime.memory && (
        <section className="detail-section">
          <h2>记忆召回</h2>
          <p>{runtime.memory.mode === 'deep' ? '深度思考' : '快速回忆'} · 考察 {runtime.memory.considered_count ?? 0} 条 · 使用 {runtime.memory.recalled.length} 条 · 图遍历 {runtime.memory.graph_hops ?? 0} 跳</p>
          <pre>{JSON.stringify({ recalled: runtime.memory.recalled, granted_categories: runtime.memory.granted_categories, graph_links: runtime.memory.graph_links }, null, 2)}</pre>
        </section>
      )}

      {(runtime.context?.items?.length || runtime.memory?.granted_categories?.length || runtime.knowledge?.authorization || runtime.tool_confirmation || runtime.steps?.length) && (
        <section className="detail-section">
          <div className="detail-heading"><div><p className="eyebrow">Trace V2</p><h2>上下文、授权与能力</h2></div></div>
          {runtime.context?.items?.length ? <><h3>上下文来源</h3><ul className="source-list">{runtime.context.items.map(item => <li key={item.item_id}>{item.kind} · {item.title} · {item.source} · {item.sensitivity === 'private' ? '私有' : '公开'}</li>)}</ul></> : <p className="muted-copy">本次没有持久化上下文条目。</p>}
          {runtime.memory?.granted_categories?.length ? <><h3>运行态授权</h3><p>通用记忆授权：{runtime.memory.granted_categories.join('、')}</p></> : null}
          {runtime.knowledge?.authorization ? <><h3>知识库授权</h3><p>当前 Agent 已绑定 {runtime.knowledge.authorization.bound_base_ids?.length || 0} 个知识库，本轮符合条件 {runtime.knowledge.authorization.eligible_base_ids?.length || 0} 个。</p></> : null}
          {runtime.tool_confirmation ? <><h3>能力确认</h3><p>{runtime.tool_confirmation.status === 'pending' ? '待确认' : runtime.tool_confirmation.status === 'approved' ? '已允许' : '已拒绝'}：{runtime.tool_confirmation.summary}</p></> : null}
          {runtime.steps?.length ? <><h3>能力执行</h3><p>{runtime.steps.map(step => `${step.title || step.skill_name}（${step.status || '完成'}）`).join('、')}</p></> : null}
        </section>
      )}

      <details className="advanced-details">
        <summary>追溯与高级信息</summary>
        <dl>
          <div><dt>运行 ID</dt><dd>{record.message_uuid}</dd></div>
          <div><dt>会话 ID</dt><dd>{record.session_uuid}</dd></div>
          <div><dt>发生时间</dt><dd>{formatDateTime(record.created_at)}</dd></div>
          <div><dt>路线</dt><dd>{runtime.route || '本次未记录'}</dd></div>
          <div><dt>Provider</dt><dd>{runtime.provider || '本次未记录'}</dd></div>
          <div><dt>Model</dt><dd>{runtime.model || '本次未记录'}</dd></div>
          <div><dt>Registry 快照</dt><dd>{runtime.registry?.snapshot_id || '本次未记录'}</dd></div>
          <div><dt>排队</dt><dd>{runtime.timing?.queue_wait_ms != null ? `${runtime.timing.queue_wait_ms} ms` : '本次未记录'}</dd></div>
          <div><dt>首 token</dt><dd>{runtime.timing?.ttft_ms != null ? `${runtime.timing.ttft_ms} ms` : '本次未记录'}</dd></div>
        </dl>
        {runtime.agent && <><h3>Agent trace</h3><pre>{JSON.stringify(runtime.agent, null, 2)}</pre></>}
        {runtime.registry && <pre>{JSON.stringify({ component_versions: runtime.registry.component_versions, prompt_versions: runtime.registry.prompt_versions }, null, 2)}</pre>}
      </details>
    </main>
  );
}
