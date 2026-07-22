import { DragEvent, useEffect, useRef, useState } from 'react';
import { Bot, GripVertical, Plus, ShieldCheck, Sparkles, X } from 'lucide-react';

import { bindAgentKnowledge, listAgentKnowledgeBindings, listKnowledgeBases, unbindAgentKnowledge } from '../knowledge/knowledgeApi';
import type { KnowledgeBase } from '../knowledge/knowledgeTypes';
import { getAgent, publishAgent, saveAgentDraft, testAgentDraft } from './agentApi';
import type { AgentActivationMode, AgentActivationPolicy, AgentDraft } from './agentTypes';
import { listRegistryComponents, listRegistryVersions } from './registryApi';
import type { RegistryVersion } from './registryTypes';

type CapabilityType = 'prompt' | 'skill' | 'tool' | 'mcp';
type CapabilityKey = 'prompt_version_ids' | 'skill_version_ids' | 'tool_version_ids' | 'mcp_tool_version_ids';
type ComposerDraft = AgentDraft & {
  activation_policy: AgentActivationPolicy;
  tool_version_ids: string[];
  mcp_tool_version_ids: string[];
};

const capabilityMeta: Record<CapabilityType, { label: string; key: CapabilityKey; description: string }> = {
  prompt: { label: 'Prompt', key: 'prompt_version_ids', description: '角色、任务与输出要求' },
  skill: { label: 'Skill', key: 'skill_version_ids', description: '可复用的工作方法' },
  tool: { label: 'Tool', key: 'tool_version_ids', description: 'Sophie 批准的明确动作' },
  mcp: { label: 'MCP', key: 'mcp_tool_version_ids', description: '外部服务与数据连接' },
};

const activationOptions: Array<{ value: AgentActivationMode; title: string; description: string }> = [
  { value: 'sophie_or_explicit', title: 'Sophie 判断或用户指令', description: 'Sophie 可按触发条件委派，用户也可点名使用。' },
  { value: 'sophie_decides', title: '由 Sophie 判断', description: '匹配职责时由 Sophie 自动委派；用户仍可在对话框手动切换。' },
  { value: 'explicit_only', title: '仅用户明确指令', description: '不自动启用，只有用户点名或手动选择时运行。' },
];

function normalizeDraft(value: AgentDraft): ComposerDraft {
  return {
    ...value,
    activation_policy: value.activation_policy ?? {
      mode: 'sophie_or_explicit',
      delegation_description: '在任务与此 Agent 的职责明显匹配时启用。',
      trigger_phrases: [],
    },
    tool_version_ids: value.tool_version_ids ?? [],
    mcp_tool_version_ids: value.mcp_tool_version_ids ?? [],
  };
}

export function AgentRecipePage({ agentId, onNavigate }: { agentId: string; onNavigate: (path: string) => void }) {
  const [draft, setDraft] = useState<ComposerDraft | null>(null);
  const [capabilities, setCapabilities] = useState<RegistryVersion[]>([]);
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [boundKnowledgeIds, setBoundKnowledgeIds] = useState<string[]>([]);
  const [status, setStatus] = useState('');
  const [tested, setTested] = useState(false);
  const [busy, setBusy] = useState<'save' | 'test' | 'publish' | null>(null);
  const busyRef = useRef<symbol | null>(null);
  const revisionRef = useRef(0);
  const loadRef = useRef(0);
  const agentRef = useRef(agentId);
  agentRef.current = agentId;

  useEffect(() => {
    const request = ++loadRef.current;
    revisionRef.current = 0;
    busyRef.current = null;
    setDraft(null); setCapabilities([]); setTested(false); setStatus(''); setBusy(null);
    getAgent(agentId)
      .then(value => { if (loadRef.current === request && agentRef.current === agentId) setDraft(normalizeDraft(value)); })
      .catch(error => { if (loadRef.current === request && agentRef.current === agentId) setStatus(`加载失败：${error.message}`); });
    listRegistryComponents().then(items => Promise.all(
      items.filter(item => ['prompt', 'skill', 'tool', 'mcp'].includes(item.component_type))
        .map(item => listRegistryVersions(item.component_id)),
    )).then(groups => {
      if (loadRef.current === request && agentRef.current === agentId) setCapabilities(groups.flat());
    }).catch(error => {
      if (loadRef.current === request && agentRef.current === agentId) setStatus(`能力加载失败：${error.message}`);
    });
    Promise.all([listKnowledgeBases(), listAgentKnowledgeBindings(agentId)]).then(([bases, bindings]) => {
      if (loadRef.current === request && agentRef.current === agentId) {
        setKnowledgeBases(bases);
        setBoundKnowledgeIds(bindings.map(item => item.knowledge_base_id));
      }
    }).catch(error => {
      if (loadRef.current === request && agentRef.current === agentId) setStatus(`知识库加载失败：${error.message}`);
    });
    return () => { if (loadRef.current === request) loadRef.current += 1; };
  }, [agentId]);

  if (!draft || draft.agent_id !== agentId) {
    return <main className="agent-page"><article className="agent-main agent-detail"><h1>Agent 编辑器</h1><p role="status">{status || '正在加载…'}</p></article></main>;
  }

  const update = (next: ComposerDraft) => {
    revisionRef.current += 1;
    setDraft(next);
    setTested(false);
    setStatus('草稿已修改，请重新测试');
  };
  const beginAction = (action: 'save' | 'test' | 'publish') => {
    if (busyRef.current) return null;
    const token = Symbol(action); busyRef.current = token; setBusy(action); return token;
  };
  const finishAction = (token: symbol) => {
    if (busyRef.current === token) { busyRef.current = null; setBusy(null); }
  };
  const capabilityType = (version: RegistryVersion) => version.component_type as CapabilityType;
  const selectedIds = (type: CapabilityType) => draft[capabilityMeta[type].key] ?? [];
  const selectCapability = (version: RegistryVersion) => {
    const type = capabilityType(version);
    if (!(type in capabilityMeta)) return;
    const key = capabilityMeta[type].key;
    const selected = draft[key] ?? [];
    const sameComponentVersions = new Set(capabilities.filter(item => item.component_id === version.component_id).map(item => item.version_id));
    update({ ...draft, [key]: [...selected.filter(id => !sameComponentVersions.has(id)), version.version_id] });
  };
  const removeCapability = (type: CapabilityType, versionId: string) => {
    const key = capabilityMeta[type].key;
    update({ ...draft, [key]: (draft[key] ?? []).filter(id => id !== versionId) });
  };
  const handleDrop = (event: DragEvent<HTMLDivElement>, type: CapabilityType) => {
    event.preventDefault();
    const version = capabilities.find(item => item.version_id === event.dataTransfer.getData('application/x-sophie-component'));
    if (version && capabilityType(version) === type) selectCapability(version);
  };

  return <main className="agent-page agent-composer-page"><article className="agent-main agent-detail">
    <a href="/agent" onClick={event => { event.preventDefault(); onNavigate('/agent'); }}>返回 Agent 中心</a>
    <div className="agent-composer-heading">
      <div><p className="agent-eyebrow">Sophie 子 Agent</p><h1>{draft.name}</h1><p>把组件拖入画布组装能力。Sophie 始终是主 Agent，负责委派、权限与结果接管。</p></div>
      <span><ShieldCheck size={16} /> 由 Sophie 接管</span>
    </div>

    <section className="agent-composer-section"><h2>1. 身份与职责</h2><div className="agent-form-grid">
      <label>Agent 名称<input disabled={busy !== null} aria-label="Agent 名称" value={draft.name} onChange={event => update({ ...draft, name: event.target.value })} /></label>
      <label>头像<input disabled={busy !== null} aria-label="头像" value={draft.avatar} onChange={event => update({ ...draft, avatar: event.target.value })} /></label>
      <label className="wide">描述<textarea disabled={busy !== null} aria-label="描述" value={draft.description} onChange={event => update({ ...draft, description: event.target.value })} /></label>
      <label className="wide">人格指令<textarea disabled={busy !== null} aria-label="人格指令" value={draft.personality.instructions} onChange={event => update({ ...draft, personality: { ...draft.personality, instructions: event.target.value } })} /></label>
      <label>语气<input disabled={busy !== null} aria-label="语气" value={draft.personality.tone} onChange={event => update({ ...draft, personality: { ...draft.personality, tone: event.target.value } })} /></label>
      <label>回答密度<select disabled={busy !== null} aria-label="回答密度" value={draft.personality.answer_density} onChange={event => update({ ...draft, personality: { ...draft.personality, answer_density: event.target.value as AgentDraft['personality']['answer_density'] } })}><option value="brief">简洁</option><option value="balanced">平衡</option><option value="detailed">详细</option></select></label>
    </div></section>

    <section className="agent-composer-section"><div className="agent-section-title"><div><h2>2. 组件画布</h2><p>从左侧组件库拖到对应插槽；同一组件的新版本会替换旧版本。</p></div><span>{Object.values(capabilityMeta).reduce((count, item) => count + (draft[item.key]?.length ?? 0), 0)} 个组件</span></div>
      <div className="agent-builder">
        <aside className="agent-component-palette" aria-label="可用组件">
          <strong>组件库</strong><p>拖拽或点击 + 添加</p>
          {capabilities.length === 0 && <span className="agent-empty-copy">暂无已发布组件</span>}
          {capabilities.map(version => {
            const type = capabilityType(version);
            if (!(type in capabilityMeta)) return null;
            const selected = selectedIds(type).includes(version.version_id);
            return <label className="agent-palette-card" draggable={!selected && busy === null} onDragStart={event => { event.dataTransfer.setData('application/x-sophie-component', version.version_id); event.dataTransfer.effectAllowed = 'copy'; }} key={version.version_id} data-selected={selected}>
              <GripVertical size={15} /><span><strong>{version.name}</strong><small>{capabilityMeta[type].label} · v{version.version_number}</small><span className="sr-only">{version.name} · 版本 {version.version_number}</span></span>
              <input disabled={busy !== null} type="radio" name={`component-${version.component_id}`} checked={selected} onChange={() => selectCapability(version)} aria-label={`${version.name} · 版本 ${version.version_number}`} />
              <Plus size={15} aria-hidden="true" />
            </label>;
          })}
        </aside>
        <div className="agent-canvas" aria-label="Agent 组装画布">
          <div className="agent-supervisor-node"><span><Sparkles size={18} /></span><div><strong>Sophie</strong><small>主 Agent · 统一调度与安全接管</small></div></div>
          <div className="agent-connector" aria-hidden="true" />
          <div className="agent-child-node"><span><Bot size={18} /></span><div><strong>{draft.name}</strong><small>子 Agent · 执行获委派的任务</small></div></div>
          <div className="agent-canvas-lanes">
            {(Object.keys(capabilityMeta) as CapabilityType[]).map(type => {
              const meta = capabilityMeta[type];
              const selected = capabilities.filter(item => capabilityType(item) === type && selectedIds(type).includes(item.version_id));
              return <div className="agent-drop-zone" key={type} data-capability-type={type} onDragOver={event => { event.preventDefault(); event.dataTransfer.dropEffect = 'copy'; }} onDrop={event => handleDrop(event, type)}>
                <header><strong>{meta.label}</strong><span>{selected.length}</span></header><p>{meta.description}</p>
                {selected.length === 0 ? <div className="agent-drop-empty"><Plus size={15} />拖到这里</div> : selected.map(version => <div className="agent-selected-component" key={version.version_id}><span><strong>{version.name}</strong><small>固定版本 v{version.version_number}</small></span><button type="button" disabled={busy !== null} onClick={() => removeCapability(type, version.version_id)} aria-label={`移除 ${version.name}`}><X size={14} /></button></div>)}
              </div>;
            })}
          </div>
        </div>
      </div>
    </section>
    <section className="agent-composer-section"><h2>3. Sophie 何时启用它</h2><p>启用策略只决定是否委派；子 Agent 不会绕过 Sophie 的权限、工具审批与运行记录。</p>
      <div className="agent-activation-options">{activationOptions.map(option => <label key={option.value} data-selected={draft.activation_policy.mode === option.value}><input type="radio" name="activation-mode" checked={draft.activation_policy.mode === option.value} onChange={() => update({ ...draft, activation_policy: { ...draft.activation_policy, mode: option.value } })} /><span><strong>{option.title}</strong><small>{option.description}</small></span></label>)}</div>
      <div className="agent-form-grid">
        <label className="wide">委派职责说明<textarea aria-label="委派职责说明" value={draft.activation_policy.delegation_description} onChange={event => update({ ...draft, activation_policy: { ...draft.activation_policy, delegation_description: event.target.value } })} /></label>
        <label className="wide">自动触发词<input aria-label="自动触发词" value={draft.activation_policy.trigger_phrases.join('，')} onChange={event => update({ ...draft, activation_policy: { ...draft.activation_policy, trigger_phrases: event.target.value.split(/[，,\n]/).map(item => item.trim()).filter(Boolean) } })} placeholder="例如：周报，润色，写作" /><small>仅在允许 Sophie 自动判断的模式下生效；用逗号分隔。</small></label>
      </div>
    </section>

    <section className="agent-composer-section"><h2>4. 知识库</h2><p>知识库独立于 Agent 配方和个人记忆；绑定后只在这个子 Agent 获得委派时参与检索。</p><div className="agent-capability-picker">
      {knowledgeBases.length === 0 ? <p>还没有知识库。<button type="button" className="quiet-button" onClick={() => onNavigate('/knowledge')}>前往创建</button></p> : knowledgeBases.map(item => <label className="agent-card" key={item.knowledge_base_id}><input type="checkbox" checked={boundKnowledgeIds.includes(item.knowledge_base_id)} onChange={async event => { const enabled = event.target.checked; try { if (enabled) await bindAgentKnowledge(agentId, item.knowledge_base_id); else await unbindAgentKnowledge(agentId, item.knowledge_base_id); setBoundKnowledgeIds(current => enabled ? [...new Set([...current, item.knowledge_base_id])] : current.filter(id => id !== item.knowledge_base_id)); setStatus(enabled ? '知识库已绑定' : '已解除知识库绑定'); } catch (error) { setStatus(`知识库绑定失败：${(error as Error).message}`); } }} /><strong>{item.name}</strong><span>{item.ready_count} 份可用文档</span><button type="button" className="quiet-button" onClick={event => { event.preventDefault(); onNavigate(`/knowledge/${item.knowledge_base_id}`); }}>管理知识库</button></label>)}
    </div></section>

    <section className="agent-composer-section"><h2>5. 记忆与思考</h2><p>记忆正文与实时授权独立保存，不复制进 Agent 版本。</p><div className="agent-form-grid">
      <label><span><input type="checkbox" checked={draft.memory_policy?.enabled ?? true} onChange={event => update({ ...draft, memory_policy: { enabled: event.target.checked, suggestion_enabled: draft.memory_policy?.suggestion_enabled ?? true, default_mode: draft.memory_policy?.default_mode ?? 'auto', max_recall: draft.memory_policy?.max_recall ?? 8 } })} />启用 Agent 独立长期记忆</span></label>
      <label><span><input type="checkbox" checked={draft.memory_policy?.suggestion_enabled ?? true} onChange={event => update({ ...draft, memory_policy: { enabled: draft.memory_policy?.enabled ?? true, suggestion_enabled: event.target.checked, default_mode: draft.memory_policy?.default_mode ?? 'auto', max_recall: draft.memory_policy?.max_recall ?? 8 } })} />对话后提出记忆建议</span></label>
      <label>默认思考模式<select value={draft.memory_policy?.default_mode ?? 'auto'} onChange={event => update({ ...draft, memory_policy: { enabled: draft.memory_policy?.enabled ?? true, suggestion_enabled: draft.memory_policy?.suggestion_enabled ?? true, default_mode: event.target.value as 'auto' | 'quick' | 'deep', max_recall: draft.memory_policy?.max_recall ?? 8 } })}><option value="auto">自动</option><option value="quick">快速回忆</option><option value="deep">深度思考</option></select></label>
      <div><button type="button" className="quiet-button" onClick={() => onNavigate(`/agent/agents/${agentId}/memory`)}>管理记忆与通用授权</button></div>
    </div></section>

    <section className="agent-composer-section"><h2>6. 测试与发布</h2><label>测试用例<textarea disabled={busy !== null} aria-label="测试用例" value={draft.test_cases.join('\n')} onChange={event => update({ ...draft, test_cases: event.target.value.split('\n').filter(Boolean) })} /></label>
      <div className="registry-actions"><button type="button" disabled={busy !== null} onClick={async () => { const token = beginAction('save'); if (!token) return; const revision = revisionRef.current; try { const saved = await saveAgentDraft(draft); if (agentRef.current !== agentId || revisionRef.current !== revision) return; setDraft(normalizeDraft(saved)); setTested(false); setStatus('草稿已保存'); } catch (error) { if (revisionRef.current === revision) setStatus(`保存失败：${(error as Error).message}`); } finally { finishAction(token); } }}>保存草稿</button>
        <button type="button" disabled={busy !== null} onClick={async () => { const token = beginAction('test'); if (!token) return; const revision = revisionRef.current; try { const saved = await saveAgentDraft(draft); if (agentRef.current !== agentId || revisionRef.current !== revision) return; setDraft(normalizeDraft(saved)); const result = await testAgentDraft(agentId); if (agentRef.current !== agentId || revisionRef.current !== revision) return; setTested(result.ok); setStatus(result.ok ? '测试通过' : `测试未通过：${result.errors[0]?.message ?? ''}`); } catch (error) { if (revisionRef.current === revision) { setTested(false); setStatus(`测试未通过：${(error as Error).message}`); } } finally { finishAction(token); } }}>运行测试</button>
        <button type="button" disabled={busy !== null || !tested} onClick={async () => { const token = beginAction('publish'); if (!token) return; const revision = revisionRef.current; try { const result = await publishAgent(agentId); if (agentRef.current !== agentId || revisionRef.current !== revision) return; setStatus(result.applied ? 'Agent 已发布并交由 Sophie 调度' : `发布失败：${result.error ?? ''}`); setTested(false); } catch (error) { if (revisionRef.current === revision) setStatus(`发布失败：${(error as Error).message}`); } finally { finishAction(token); } }}>发布 Agent</button>
        <button type="button" disabled={busy !== null} onClick={() => onNavigate(`/agent/agents/${agentId}/history`)}>历史版本</button></div>
      <p className={`agent-test-result${tested ? ' is-passing' : ''}`} role="status">{status}</p>
    </section>
  </article></main>;
}
