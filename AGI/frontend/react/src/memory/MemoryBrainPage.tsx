import { useEffect, useMemo, useState } from 'react';
import { BrainMap } from './BrainMap';
import {
  acceptDream,
  createMemory,
  decideProposal,
  deleteMemory,
  getGrants,
  getNeuralSnapshot,
  getOkf,
  hardForgetMemory,
  listMemories,
  listProposals,
  recallMemories,
  rejectDream,
  runDream,
  setGrant,
  updateMemory,
} from './memoryApi';
import { memoryRegions, memoryTypeLabel, regionForMemoryType } from './memoryConfig';
import type { DreamResult, MemoryProposal, MemoryRecord, MemoryTrace, NeuralSnapshot, OkfBundle } from './memoryTypes';

const categories = ['profile', 'preference', 'relationship', 'project', 'episodic', 'procedural'];
const writableTypes = ['episodic', 'semantic', 'preference', 'profile', 'project', 'relationship', 'procedural', 'correction', 'working'];

type MemoryView = 'atlas' | 'manage';
type MemorySort = 'updated_desc' | 'updated_asc' | 'confidence_desc' | 'importance_desc' | 'title_asc';
type MemoryStatusFilter = 'active' | 'disabled' | 'all';

function formatDate(value?: string | null) {
  if (!value) return '未记录';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

function percent(value: number) {
  return `${Math.round(Math.max(0, Math.min(1, value || 0)) * 100)}%`;
}

function confidenceCopy(value: number) {
  if (value >= .8) return '高置信';
  if (value >= .55) return '中置信';
  return '待核对';
}

function memorySource(item: MemoryRecord) {
  if (item.source_message_id?.startsWith('system:memory-onboarding:')) return '系统引导示例';
  if (item.source_message_id) return '来自对话消息';
  if (item.source_session_id) return '来自对话会话';
  return '手动创建';
}

function RecallInspector({ agentId }: { agentId?: string }) {
  const [query, setQuery] = useState('');
  const [mode, setMode] = useState<'quick' | 'deep'>('quick');
  const [trace, setTrace] = useState<MemoryTrace>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const inspect = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setError('');
    try {
      setTrace((await recallMemories(query.trim(), agentId, mode)).trace);
    } catch (value) {
      setError(value instanceof Error ? value.message : '召回验证失败');
    } finally {
      setLoading(false);
    }
  };
  const anchor = trace?.query_anchor || trace?.anchor;
  const fusion = trace?.fusion || trace?.rrf;
  return (
    <details className="memory-explainability">
      <summary>高级：验证一次召回</summary>
      <p>输入一个问题，查看 Sophie 会检索哪些记忆。这里是诊断工具，不会修改记忆。</p>
      <div className="recall-inspector-controls">
        <input aria-label="召回验证问题" placeholder="例如：我希望汇报先讲什么？" value={query} onChange={event => setQuery(event.target.value)} />
        <select aria-label="召回模式" value={mode} onChange={event => setMode(event.target.value as 'quick' | 'deep')}>
          <option value="quick">快速回忆</option>
          <option value="deep">深层联想</option>
        </select>
        <button disabled={loading || !query.trim()} onClick={inspect}>{loading ? '验证中…' : '验证召回'}</button>
      </div>
      {error && <p className="memory-inspector-error">{error}</p>}
      {trace && (
        <div className="recall-trace">
          <section>
            <h3>当前问题锚点</h3>
            {anchor ? (
              <dl>{Object.entries(anchor).filter(([, value]) => value !== null && value !== '' && (!Array.isArray(value) || value.length)).map(([key, value]) => (
                <div key={key}><dt>{key}</dt><dd>{Array.isArray(value) ? value.join(' · ') : String(value)}</dd></div>
              ))}</dl>
            ) : <p>本轮未返回结构化锚点。</p>}
          </section>
          <section>
            <h3>候选来源</h3>
            <p>{fusion?.method?.toUpperCase() || 'RRF'} · k={fusion?.k ?? '—'}</p>
            <div className="trace-chip-row">{Object.entries(fusion?.sources || {}).map(([source, count]) => <span key={source}>{source} {count}</span>)}</div>
          </section>
          <section>
            <h3>召回评审（至少 2/3 通过）</h3>
            {!trace.candidates?.length ? <p>没有候选进入评审。</p> : trace.candidates.map(candidate => {
              const votes = Object.entries(candidate.jury_votes || {});
              const approvals = votes.filter(([, vote]) => vote.approve === true || vote.verdict === 'ACCEPT').length;
              return (
                <article className={`recall-candidate ${candidate.accepted ? 'is-accepted' : 'is-rejected'}`} key={candidate.memory_id}>
                  <strong>{candidate.memory_id}</strong>
                  <span>{approvals}/{votes.length || 3} 通过 · RRF {candidate.rrf_score?.toFixed(4) ?? '—'}</span>
                  <small>来源：{Object.entries(candidate.source_ranks || {}).map(([source, rank]) => `${source} #${rank}`).join(' · ') || '未记录'}</small>
                  <small>锚点：{candidate.matched_anchors?.join(' · ') || '无'}</small>
                  {votes.map(([role, vote]) => <small key={role}>{role}：{vote.approve === true || vote.verdict === 'ACCEPT' ? '通过' : '拒绝'} · {vote.reason || '未记录理由'}</small>)}
                  {candidate.rejection_reasons?.length ? <p>拒绝原因：{candidate.rejection_reasons.join('；')}</p> : null}
                </article>
              );
            })}
          </section>
        </div>
      )}
    </details>
  );
}

function HardForgetDialog({ item, onCancel, onComplete }: { item: MemoryRecord; onCancel: () => void; onComplete: () => Promise<void> }) {
  const [phrase, setPhrase] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const confirmed = phrase === '彻底遗忘';
  return (
    <div className="memory-dialog-backdrop" role="presentation">
      <section className="memory-dialog" role="dialog" aria-modal="true" aria-labelledby="hard-forget-title">
        <p className="eyebrow">不可恢复操作</p>
        <h2 id="hard-forget-title">彻底遗忘“{item.title || memoryTypeLabel(item.memory_type)}”</h2>
        <p>系统将清理正式正文、历史修订、向量/图索引、梦境派生副本与相关神经关系，只保留不含原文的删除凭证。原始聊天记录不属于本操作范围，完成后不能恢复。</p>
        <label>请输入“彻底遗忘”完成二次确认
          <input autoFocus aria-label="彻底遗忘确认短语" value={phrase} onChange={event => setPhrase(event.target.value)} />
        </label>
        {error && <p role="alert" className="memory-inspector-error">清理失败：{error}。记忆尚未从界面移除，请重试。</p>}
        <div>
          <button onClick={onCancel}>取消</button>
          <button className="danger-action" disabled={!confirmed || busy} onClick={async () => {
            setBusy(true);
            setError('');
            try {
              await onComplete();
            } catch (value) {
              setError(value instanceof Error ? value.message : '未知错误');
            } finally {
              setBusy(false);
            }
          }}>{busy ? '正在清理副本…' : '确认彻底遗忘'}</button>
        </div>
      </section>
    </div>
  );
}

function SoftDeleteDialog({ item, onCancel, onComplete }: { item: MemoryRecord; onCancel: () => void; onComplete: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  return (
    <div className="memory-dialog-backdrop" role="presentation">
      <section className="memory-dialog" role="dialog" aria-modal="true" aria-labelledby="soft-delete-title">
        <p className="eyebrow">停止参与召回</p>
        <h2 id="soft-delete-title">删除“{item.title || memoryTypeLabel(item.memory_type)}”？</h2>
        <p>正文会替换为删除标记，不再参与召回。修订历史仍保留用于审计；如果必须同时清理历史和派生索引，请取消并选择“彻底遗忘”。</p>
        {error && <p role="alert" className="memory-inspector-error">删除失败：{error}</p>}
        <div>
          <button onClick={onCancel}>取消</button>
          <button className="danger-action danger-action-soft" disabled={busy} onClick={async () => {
            setBusy(true);
            setError('');
            try {
              await onComplete();
            } catch (value) {
              setError(value instanceof Error ? value.message : '未知错误');
              setBusy(false);
            }
          }}>{busy ? '正在删除…' : '确认删除并保留审计'}</button>
        </div>
      </section>
    </div>
  );
}

function MemoryDetail({
  item,
  onSaved,
  onClose,
  onDelete,
  onHardForget,
}: {
  item: MemoryRecord;
  onSaved: (message: string) => Promise<void>;
  onClose: () => void;
  onDelete: () => void;
  onHardForget: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(item.title);
  const [content, setContent] = useState(item.content);
  const [importance, setImportance] = useState(item.importance);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setEditing(false);
    setTitle(item.title);
    setContent(item.content);
    setImportance(item.importance);
    setError('');
  }, [item.memory_id, item.revision]);

  const save = async () => {
    if (!content.trim()) {
      setError('记忆正文不能为空');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await updateMemory(item.memory_id, { title: title.trim(), content: content.trim(), importance });
      setEditing(false);
      await onSaved('修改已保存，并已创建新的可审计修订');
    } catch (value) {
      setError(value instanceof Error ? value.message : '保存失败');
    } finally {
      setBusy(false);
    }
  };

  const toggleEnabled = async () => {
    setBusy(true);
    setError('');
    try {
      const enabling = item.status === 'disabled';
      await updateMemory(item.memory_id, { status: enabling ? 'active' : 'disabled' });
      await onSaved(enabling ? '记忆已重新启用，将参与后续召回' : '记忆已停用，不再参与召回');
    } catch (value) {
      setError(value instanceof Error ? value.message : '状态更新失败');
    } finally {
      setBusy(false);
    }
  };

  const region = regionForMemoryType(item.memory_type);
  return (
    <aside className="memory-detail-panel" aria-label="记忆详情">
      <header>
        <div><p className="eyebrow">记忆详情</p><h2>{item.title || memoryTypeLabel(item.memory_type)}</h2></div>
        <button aria-label="关闭记忆详情" onClick={onClose}>关闭</button>
      </header>

      {editing ? (
        <div className="memory-edit-form">
          <label>标题<input aria-label="编辑记忆标题" value={title} maxLength={255} onChange={event => setTitle(event.target.value)} /></label>
          <label>正文<textarea aria-label="编辑记忆正文" value={content} maxLength={12000} onChange={event => setContent(event.target.value)} /></label>
          <label>重要度：{percent(importance)}
            <input aria-label="编辑记忆重要度" type="range" min="0" max="1" step=".05" value={importance} onChange={event => setImportance(Number(event.target.value))} />
          </label>
          <div className="memory-detail-actions">
            <button onClick={() => setEditing(false)}>取消</button>
            <button className="primary-action" disabled={busy} onClick={save}>{busy ? '保存中…' : '保存修改'}</button>
          </div>
        </div>
      ) : (
        <>
          <p className="memory-detail-content">{item.content}</p>
          <dl className="memory-metadata">
            <div><dt>脑区映射</dt><dd>{region ? `${region.label} · ${region.mapping}` : '未映射类型'}</dd></div>
            <div><dt>实际类型</dt><dd>{memoryTypeLabel(item.memory_type)} <code>{item.memory_type}</code></dd></div>
            <div><dt>状态</dt><dd>{item.status === 'disabled' ? '已停用 · 不参与召回' : '启用中 · 可参与召回'}</dd></div>
            <div><dt>置信度</dt><dd>{percent(item.confidence)} · {confidenceCopy(item.confidence)}（不代表事实保证）</dd></div>
            <div><dt>重要度</dt><dd>{percent(item.importance)}</dd></div>
            <div><dt>更新时间</dt><dd>{formatDate(item.updated_at || item.created_at)}</dd></div>
            <div><dt>来源</dt><dd>{memorySource(item)}</dd></div>
            {item.source_session_id && <div><dt>来源会话 ID</dt><dd><code>{item.source_session_id}</code></dd></div>}
            {item.source_message_id && <div><dt>来源消息 ID</dt><dd><code>{item.source_message_id}</code></dd></div>}
            <div><dt>修订</dt><dd>第 {item.revision} 版</dd></div>
          </dl>
          {Object.keys(item.index_state || {}).length > 0 && (
            <details className="memory-index-state">
              <summary>索引同步状态</summary>
              <dl>{Object.entries(item.index_state).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
            </details>
          )}
          <div className="memory-detail-actions">
            <button onClick={() => setEditing(true)}>编辑</button>
            <button disabled={busy} onClick={toggleEnabled}>{item.status === 'disabled' ? '重新启用' : '停用（停止召回）'}</button>
          </div>
          <details className="memory-danger-zone">
            <summary>删除与遗忘</summary>
            <p>“删除”保留审计历史；“彻底遗忘”会清理正文、修订和派生索引。</p>
            <div>
              <button className="danger-action danger-action-soft" onClick={onDelete}>删除（保留审计）</button>
              <button className="danger-action" onClick={onHardForget}>彻底遗忘（不可恢复）</button>
            </div>
          </details>
        </>
      )}
      {error && <p role="alert" className="memory-inspector-error">{error}</p>}
    </aside>
  );
}

export function MemoryBrainPage({ agentId, onNavigate }: { agentId?: string; onNavigate: (path: string) => void }) {
  const [items, setItems] = useState<MemoryRecord[]>([]);
  const [proposals, setProposals] = useState<MemoryProposal[]>([]);
  const [view, setView] = useState<MemoryView>('manage');
  const [activeRegion, setActiveRegion] = useState('episodic');
  const [regionFilter, setRegionFilter] = useState('');
  const [query, setQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState<MemoryStatusFilter>('active');
  const [sort, setSort] = useState<MemorySort>('updated_desc');
  const [status, setStatus] = useState('');
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [draft, setDraft] = useState('');
  const [title, setTitle] = useState('');
  const [createType, setCreateType] = useState('episodic');
  const [dream, setDream] = useState<DreamResult>();
  const [okf, setOkf] = useState<OkfBundle>();
  const [grants, setGrants] = useState<string[]>([]);
  const [neural, setNeural] = useState<NeuralSnapshot>({ regions: {}, engrams: [], synapses: [] });
  const [selectedMemory, setSelectedMemory] = useState<string>();
  const [hardForgetTarget, setHardForgetTarget] = useState<MemoryRecord>();
  const [deleteTarget, setDeleteTarget] = useState<MemoryRecord>();

  const load = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [active, disabled, pending, allowed, snapshot] = await Promise.all([
        listMemories(agentId, 'active'),
        listMemories(agentId, 'disabled'),
        listProposals(agentId),
        agentId ? getGrants(agentId) : Promise.resolve([]),
        getNeuralSnapshot(agentId),
      ]);
      setItems(Array.from(new Map([...active, ...disabled].map(item => [item.memory_id, item])).values()));
      setProposals(pending);
      setGrants(allowed);
      setNeural(snapshot);
    } catch (value) {
      setLoadError(value instanceof Error ? value.message : '未知错误');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, [agentId]);

  const activeItems = useMemo(() => items.filter(item => item.status === 'active'), [items]);
  const counts = useMemo(() => Object.fromEntries(memoryRegions.map(region => [
    region.id,
    activeItems.filter(item => region.memoryTypes.includes(item.memory_type)).length,
  ])), [activeItems]);
  const selectedItem = items.find(item => item.memory_id === selectedMemory);
  const selectedEngram = neural.engrams.find(item => item.memory_id === selectedMemory);
  const activeRegions = activeRegion === 'dream' && dream?.neural?.regions ? dream.neural.regions : selectedEngram?.regions || neural.regions;
  const availableTypes = useMemo(() => Array.from(new Set(items.map(item => item.memory_type))).sort((a, b) => memoryTypeLabel(a).localeCompare(memoryTypeLabel(b), 'zh-CN')), [items]);
  const visibleItems = useMemo(() => {
    const normalizedQuery = query.trim().toLocaleLowerCase();
    const region = memoryRegions.find(item => item.id === regionFilter);
    return items
      .filter(item => statusFilter === 'all' || item.status === statusFilter)
      .filter(item => typeFilter === 'all' || item.memory_type === typeFilter)
      .filter(item => !region || region.memoryTypes.includes(item.memory_type))
      .filter(item => !normalizedQuery || [
        item.title,
        item.content,
        item.memory_type,
        memoryTypeLabel(item.memory_type),
        item.source_message_id,
        item.source_session_id,
      ].some(value => value?.toLocaleLowerCase().includes(normalizedQuery)))
      .sort((left, right) => {
        if (sort === 'confidence_desc') return right.confidence - left.confidence;
        if (sort === 'importance_desc') return right.importance - left.importance;
        if (sort === 'title_asc') return (left.title || left.content).localeCompare(right.title || right.content, 'zh-CN');
        const leftTime = new Date(left.updated_at || left.created_at || 0).getTime();
        const rightTime = new Date(right.updated_at || right.created_at || 0).getTime();
        return sort === 'updated_asc' ? leftTime - rightTime : rightTime - leftTime;
      });
  }, [items, query, regionFilter, sort, statusFilter, typeFilter]);

  const selectRegion = (regionId: string) => {
    setActiveRegion(regionId);
    setSelectedMemory(undefined);
    const region = memoryRegions.find(item => item.id === regionId);
    if (region && !region.processorOnly && regionId !== 'dream') {
      setRegionFilter(regionId);
      setTypeFilter('all');
      setView('manage');
    }
  };

  const add = async () => {
    if (!draft.trim()) return;
    try {
      await createMemory({
        scope: agentId ? 'agent_private' : 'sophie_global',
        agent_id: agentId || null,
        level: createType === 'working' ? 0 : createType === 'episodic' ? 1 : createType === 'procedural' ? 3 : 2,
        memory_type: createType,
        title: title.trim(),
        content: draft.trim(),
      });
      setDraft('');
      setTitle('');
      setShowCreate(false);
      setStatus('记忆已保存，并正在同步联想与关系索引');
      await load();
    } catch (value) {
      setStatus(`保存失败：${value instanceof Error ? value.message : '未知错误'}`);
    }
  };

  const exportOkf = async () => {
    const bundle = okf || await getOkf(agentId);
    setOkf(bundle);
    const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `sophie-memory-${bundle.scope}.okf.json`;
    link.click();
    URL.revokeObjectURL(url);
    setStatus('OKF 记忆包已导出');
  };

  return (
    <main className="workbench-page memory-page">
      <header className="workbench-hero memory-hero">
        <div>
          <p className="eyebrow">你的长期记忆库</p>
          <h1>{agentId ? 'Agent 独立记忆' : 'Sophie 的记忆'}</h1>
          <p>查看 Sophie 记住了什么、这些信息从哪里来，并随时修订、停用或遗忘。</p>
        </div>
        <button onClick={() => onNavigate(agentId ? `/agent/agents/${agentId}` : '/')}>返回</button>
      </header>

      <details className="memory-onboarding" open={items.length === 0 ? true : undefined}>
        <summary>第一次使用？了解 Sophie 怎样记忆</summary>
        <ol>
          <li><strong>确认</strong><span>对话中提取的候选会先出现在“待确认记忆”，不会悄悄成为正式记忆。</span></li>
          <li><strong>查找</strong><span>用管理视图搜索正文或来源，再按类型、状态、更新时间和置信度筛选排序。</span></li>
          <li><strong>理解</strong><span>脑图是实际记忆类型的导航：海马体对应情景/事件，新皮层对应事实/资料，杏仁核对应偏好/边界，小脑对应程序/纠正。</span></li>
          <li><strong>控制</strong><span>编辑会保留修订；停用可恢复；删除保留审计；彻底遗忘不可恢复。</span></li>
        </ol>
      </details>

      <section className="memory-summary" aria-label="记忆概览">
        <div><strong>{activeItems.length}</strong><span>启用中的正式记忆</span></div>
        <div><strong>{items.filter(item => item.status === 'disabled').length}</strong><span>已停用</span></div>
        <div><strong>{proposals.length}</strong><span>待你确认</span></div>
      </section>

      {loadError && <div className="inline-error" role="alert"><span>记忆加载失败：{loadError}</span><button onClick={() => void load()}>重试</button></div>}

      {proposals.length > 0 && (
        <section className="memory-proposals" aria-labelledby="memory-proposals-title">
          <header><div><p className="eyebrow">需要你的判断</p><h2 id="memory-proposals-title">待确认记忆</h2></div><span>{proposals.length}</span></header>
          {proposals.map(item => (
            <article className="memory-proposal-card" key={item.proposal_id}>
              <div><strong>{item.proposed_title || memoryTypeLabel(item.proposed_type)}</strong><small>{memoryTypeLabel(item.proposed_type)} · 置信度 {percent(item.confidence)}</small></div>
              <textarea aria-label={`${item.proposed_title || item.proposed_type}建议内容`} value={item.proposed_content} onChange={event => setProposals(current => current.map(value => value.proposal_id === item.proposal_id ? { ...value, proposed_content: event.target.value } : value))} />
              <div><button className="primary-action" onClick={async () => { await decideProposal(item.proposal_id, true, item.proposed_content); setStatus('候选已确认并写入正式记忆'); await load(); }}>确认记住</button><button onClick={async () => { await decideProposal(item.proposal_id, false); setStatus('候选已忽略，不会写入正式记忆'); await load(); }}>忽略</button></div>
            </article>
          ))}
        </section>
      )}

      <div className="memory-view-switcher" aria-label="记忆查看方式">
        <div>
          <button className={view === 'manage' ? 'active' : ''} aria-pressed={view === 'manage'} onClick={() => setView('manage')}>列表与管理</button>
          <button className={view === 'atlas' ? 'active' : ''} aria-pressed={view === 'atlas'} onClick={() => setView('atlas')}>脑图浏览</button>
        </div>
        <button className="primary-action" onClick={() => setShowCreate(current => !current)}>{showCreate ? '取消新建' : '新建记忆'}</button>
      </div>

      {showCreate && (
        <section className="memory-create" aria-label="新建记忆">
          <header><div><p className="eyebrow">明确写入</p><h2>新建一条正式记忆</h2></div><p>保存后会立即进入当前作用域，并参与后续召回。</p></header>
          <div className="memory-create-fields">
            <label>标题（可选）<input aria-label="记忆标题" placeholder="一句话概括" value={title} onChange={event => setTitle(event.target.value)} /></label>
            <label>实际类型<select aria-label="记忆类型" value={createType} onChange={event => setCreateType(event.target.value)}>{writableTypes.map(type => <option key={type} value={type}>{memoryTypeLabel(type)}</option>)}</select></label>
            <label className="memory-create-content">需要记住什么<textarea aria-label="记忆内容" placeholder="只写希望 Sophie 在以后使用的稳定信息" value={draft} onChange={event => setDraft(event.target.value)} /></label>
          </div>
          <button className="primary-action" disabled={!draft.trim()} onClick={add}>保存记忆</button>
        </section>
      )}

      {view === 'atlas' ? (
        <>
          <div className="memory-atlas-intro"><strong>把脑区当成导航，不是医学诊断</strong><span>数字表示该脑区映射的启用记忆数；悬停右侧数字可查看实时神经激活。点击存储区会进入对应的管理列表。</span></div>
          <BrainMap active={activeRegion} onSelect={selectRegion} counts={counts} activations={activeRegions} />
          {memoryRegions.find(region => region.id === activeRegion)?.processorOnly && (
            <section className="memory-processor-note">
              <strong>{memoryRegions.find(region => region.id === activeRegion)?.label}是处理区，不是记忆文件夹</strong>
              <p>{memoryRegions.find(region => region.id === activeRegion)?.description}</p>
            </section>
          )}
          <section className="memory-dream-entry">
            <div><p className="eyebrow">默认模式网络</p><h2>梦境整理</h2><p>重放薄弱或重要记忆，只生成待审核建议，不会直接覆盖正式记忆。</p></div>
            <button className="primary-action" onClick={async () => {
              try {
                setSelectedMemory(undefined);
                setDream(await runDream(agentId));
                setActiveRegion('dream');
              } catch (value) {
                setStatus(`梦境整理失败：${value instanceof Error ? value.message : '未知错误'}`);
              }
            }}>开始一次整理</button>
          </section>
          {activeRegion === 'dream' && (
            <section className="detail-section dream-review">
              <h2>梦境整理记录</h2>
              <div className="dream-safety-note"><strong>审核边界</strong><span>梦境只生成关系和抽象建议；未审核的建议不会修改、覆盖或删除任何正式记忆。</span></div>
              {!dream ? <p>尚未运行本次整理。</p> : (
                <>
                  <div className="dream-metrics">
                    <div><strong>{dream.neural?.dream_plan?.trace?.cluster_count ?? dream.neural?.dream_plan?.clusters?.length ?? 0}</strong><span>局部 Cluster</span></div>
                    <div><strong>{dream.neural?.dream_plan?.trace?.proposed_edge_count ?? dream.neural?.dream_plan?.edges?.length ?? 0}</strong><span>证据 Edge</span></div>
                    <div title="后端未回传反馈计数时显示为 —"><strong>{dream.neural?.feedback_count ?? dream.neural?.outcome_feedback_count ?? '—'}</strong><span>反馈信号</span></div>
                    <div><strong>{dream.neural?.dream_plan?.trace?.prevented_all_pairs ?? 0}</strong><span>阻止无证据连边</span></div>
                  </div>
                  <p>重放 {dream.neural?.replayed_count || 0} 条记忆，产生 {dream.suggestions.length} 条待审核抽象建议。</p>
                  {dream.suggestions.map((value, index) => {
                    const suggestion = value as { title?: string; content?: string; target_level?: number; status?: string };
                    return (
                      <article className="memory-card" key={index}>
                        <strong>{suggestion.title}</strong><p>{suggestion.content}</p>
                        <small>建议提升至 L{suggestion.target_level} · {suggestion.status === 'accepted' ? '已审核写入' : suggestion.status === 'rejected' ? '已拒绝' : '尚未修改正式记忆'}</small>
                        {suggestion.status === 'pending' && <div><button onClick={async () => { await acceptDream(dream.run_id, index); setDream({ ...dream, suggestions: dream.suggestions.map((item, itemIndex) => itemIndex === index ? { ...item, status: 'accepted' } : item) }); await load(); }}>审核通过并写入</button><button onClick={async () => { await rejectDream(dream.run_id, index); setDream({ ...dream, suggestions: dream.suggestions.map((item, itemIndex) => itemIndex === index ? { ...item, status: 'rejected' } : item) }); }}>拒绝建议</button></div>}
                      </article>
                    );
                  })}
                </>
              )}
            </section>
          )}
        </>
      ) : (
        <section className="memory-library" aria-labelledby="memory-library-title">
          <header><div><p className="eyebrow">查找与管理</p><h2 id="memory-library-title">记忆库</h2></div><span>{visibleItems.length} / {items.length} 条</span></header>
          <div className="memory-filters">
            <label className="memory-search"><span>搜索</span><input type="search" aria-label="搜索记忆" placeholder="搜索标题、正文、类型或来源 ID" value={query} onChange={event => setQuery(event.target.value)} /></label>
            <label><span>类型</span><select aria-label="按类型筛选" value={typeFilter} onChange={event => { setTypeFilter(event.target.value); setRegionFilter(''); }}><option value="all">全部类型</option>{availableTypes.map(type => <option key={type} value={type}>{memoryTypeLabel(type)}</option>)}</select></label>
            <label><span>状态</span><select aria-label="按状态筛选" value={statusFilter} onChange={event => setStatusFilter(event.target.value as MemoryStatusFilter)}><option value="active">启用中</option><option value="disabled">已停用</option><option value="all">全部状态</option></select></label>
            <label><span>排序</span><select aria-label="记忆排序" value={sort} onChange={event => setSort(event.target.value as MemorySort)}><option value="updated_desc">最近更新</option><option value="updated_asc">最早更新</option><option value="confidence_desc">置信度从高到低</option><option value="importance_desc">重要度从高到低</option><option value="title_asc">标题 A–Z</option></select></label>
          </div>
          {regionFilter && (
            <div className="memory-filter-chip">来自脑图：{memoryRegions.find(region => region.id === regionFilter)?.label}<button aria-label="清除脑区筛选" onClick={() => setRegionFilter('')}>清除</button></div>
          )}
          <div className={`memory-library-layout${selectedItem ? ' has-detail' : ''}`}>
            <div className="memory-list" aria-busy={loading}>
              {loading ? <div className="memory-empty"><strong>正在读取记忆…</strong></div> : visibleItems.length === 0 ? (
                <div className="memory-empty">
                  <strong>{items.length === 0 ? '还没有正式记忆' : '没有符合条件的记忆'}</strong>
                  <p>{items.length === 0 ? '你可以新建一条，或在对话后确认 Sophie 提出的记忆候选。系统不会自动填充示例数据。' : '尝试清除搜索词、脑区筛选或切换状态。'}</p>
                  {items.length > 0 && <button onClick={() => { setQuery(''); setTypeFilter('all'); setStatusFilter('all'); setRegionFilter(''); }}>清除全部筛选</button>}
                </div>
              ) : visibleItems.map(item => {
                const region = regionForMemoryType(item.memory_type);
                return (
                  <button className={`memory-list-item${selectedMemory === item.memory_id ? ' active' : ''}`} key={item.memory_id} aria-pressed={selectedMemory === item.memory_id} onClick={() => setSelectedMemory(item.memory_id)}>
                    <span className="memory-list-region">{region?.marker || '—'}</span>
                    <span className="memory-list-copy">
                      <span><strong>{item.title || memoryTypeLabel(item.memory_type)}</strong>{item.status === 'disabled' && <em>已停用</em>}</span>
                      <small>{item.content}</small>
                      <span className="memory-list-meta">{memoryTypeLabel(item.memory_type)} · {memorySource(item)} · 更新于 {formatDate(item.updated_at || item.created_at)}</span>
                    </span>
                    <span className={`memory-confidence confidence-${item.confidence >= .8 ? 'high' : item.confidence >= .55 ? 'medium' : 'low'}`}><strong>{percent(item.confidence)}</strong><small>{confidenceCopy(item.confidence)}</small></span>
                  </button>
                );
              })}
            </div>
            {selectedItem && <MemoryDetail item={selectedItem} onClose={() => setSelectedMemory(undefined)} onSaved={async message => { setStatus(message); await load(); }} onDelete={() => setDeleteTarget(selectedItem)} onHardForget={() => setHardForgetTarget(selectedItem)} />}
          </div>
        </section>
      )}

      <details className="memory-advanced-tools">
        <summary>高级工具与数据迁移</summary>
        <div className="memory-toolbar"><button onClick={async () => setOkf(await getOkf(agentId))}>查看 OKF</button><button onClick={exportOkf}>导出 OKF</button><span>{neural.synapses.length} 个可塑性突触</span></div>
        <RecallInspector agentId={agentId} />
        {agentId && <section className="detail-section"><h2>Sophie 通用记忆授权</h2><p>选择这个 Agent 可以读取的 Sophie 通用记忆类别。</p><div className="memory-grants">{categories.map(category => <label key={category}><input type="checkbox" checked={grants.includes(category)} onChange={async event => { await setGrant(agentId, category, event.target.checked); setGrants(await getGrants(agentId)); }} />{memoryTypeLabel(category)}</label>)}</div></section>}
        {okf && <section className="detail-section"><h2>OKF 0.1 · {okf.scope}</h2><pre>{okf.index}</pre>{okf.entries.slice(0, 10).map(entry => <details key={entry.path}><summary>{entry.path}</summary><pre>{entry.content}</pre></details>)}</section>}
      </details>

      <p role="status" className="memory-page-status">{status}</p>

      {deleteTarget && <SoftDeleteDialog item={deleteTarget} onCancel={() => setDeleteTarget(undefined)} onComplete={async () => { await deleteMemory(deleteTarget.memory_id); setDeleteTarget(undefined); setSelectedMemory(undefined); setStatus('记忆已删除：不再参与召回，审计修订仍保留'); await load(); }} />}
      {hardForgetTarget && <HardForgetDialog item={hardForgetTarget} onCancel={() => setHardForgetTarget(undefined)} onComplete={async () => { await hardForgetMemory(hardForgetTarget.memory_id); setHardForgetTarget(undefined); setSelectedMemory(undefined); setStatus('已从认知记忆中彻底遗忘：正文、修订、索引、派生副本与神经关系已清理'); await load(); }} />}
    </main>
  );
}
