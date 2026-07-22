import { useEffect, useState } from 'react';
import { ArrowRight, CheckCircle2, CircleAlert, Clock3, Route } from 'lucide-react';
import { listRunRecords } from '../api/client';
import { formatAgentTrace } from '../chat/runtime';
import type { RunRecord, RunRecordFilters } from '../types';

export function RunRecordsPage({ currentSessionId, onNavigate }: { currentSessionId?: string; onNavigate: (path: string) => void }) {
  const [filters, setFilters] = useState<RunRecordFilters>({});
  const [items, setItems] = useState<RunRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = () => { setLoading(true); setError(''); listRunRecords(filters).then((page) => setItems(page.items)).catch((e) => setError(e instanceof Error ? e.message : '读取运行记录失败')).finally(() => setLoading(false)); };
  useEffect(load, [filters.status, filters.session_uuid]);
  return <main className="workbench-page runs-page"><header className="workbench-hero"><div><p className="eyebrow">真实执行轨迹</p><h1>运行记录</h1><p>回看 Sophie 做了什么、走了哪条路线，以及哪里需要你的注意。</p></div></header>
    <div className="filter-row"><label>结果<select value={filters.status || ''} onChange={(e) => setFilters((value) => ({ ...value, status: (e.target.value || undefined) as RunRecordFilters['status'] }))}><option value="">全部</option><option value="success">成功</option><option value="failed">失败</option><option value="pending_confirmation">待确认</option></select></label>{currentSessionId && <label className="check-filter"><input type="checkbox" checked={filters.session_uuid === currentSessionId} onChange={(e) => setFilters((value) => ({ ...value, session_uuid: e.target.checked ? currentSessionId : undefined }))} />只看当前对话</label>}</div>
    {loading ? <div className="workbench-empty">正在读取真实运行记录…</div> : error ? <div className="inline-error"><CircleAlert size={18} /><span>{error}</span><button onClick={load}>重试</button></div> : items.length === 0 ? <div className="workbench-empty"><Clock3 size={28} /><h2>还没有可查看的记录</h2><p>完成一次 Sophie 请求后，本次真实路线和结果会出现在这里。</p></div> : <div className="run-list">{items.map((item) => { const pending = item.status === 'pending_confirmation'; const failed = item.status === 'failed'; return <button className="run-card" key={item.message_uuid} onClick={() => onNavigate(`/runs/${item.message_uuid}`)}><span className={`result-icon ${failed ? 'failed' : pending ? 'pending' : 'success'}`}>{failed ? <CircleAlert size={18} /> : pending ? <Clock3 size={18} /> : <CheckCircle2 size={18} />}</span><span className="run-copy"><strong>{item.content || '本次回答没有文本摘要'}</strong>{pending && <span className="run-agent-label">等待你确认后才会执行</span>}{formatAgentTrace(item.runtime) && <span className="run-agent-label">Agent：{formatAgentTrace(item.runtime)}</span>}<small><Route size={13} />{item.runtime.route || '本次未记录路线'}<span>·</span>{item.duration_ms ?? item.runtime.duration_ms ?? '—'}{(item.duration_ms ?? item.runtime.duration_ms) != null ? ' ms' : ''}</small></span><ArrowRight size={17} /></button>; })}</div>}
  </main>;
}
