import { useEffect, useRef, useState } from 'react';
import { getAgent, publishAgent, saveAgentDraft, testAgentDraft } from './agentApi';
import type { AgentDraft } from './agentTypes';
import { listRegistryComponents, listRegistryVersions } from './registryApi';
import type { RegistryVersion } from './registryTypes';
import { bindAgentKnowledge, listAgentKnowledgeBindings, listKnowledgeBases, unbindAgentKnowledge } from '../knowledge/knowledgeApi';
import type { KnowledgeBase } from '../knowledge/knowledgeTypes';

export function AgentRecipePage({ agentId, onNavigate }: { agentId: string; onNavigate: (path: string) => void }) {
  const [draft, setDraft] = useState<AgentDraft | null>(null);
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
    getAgent(agentId).then(value => { if (loadRef.current === request && agentRef.current === agentId) setDraft(value); }).catch(error => { if (loadRef.current === request && agentRef.current === agentId) setStatus(`加载失败：${error.message}`); });
    listRegistryComponents().then(items => Promise.all(
      items.filter(item => item.component_type === 'prompt' || item.component_type === 'skill')
        .map(item => listRegistryVersions(item.component_id)),
    )).then(groups => { if (loadRef.current === request && agentRef.current === agentId) setCapabilities(groups.flat()); }).catch(error => { if (loadRef.current === request && agentRef.current === agentId) setStatus(`能力加载失败：${error.message}`); });
    Promise.all([listKnowledgeBases(), listAgentKnowledgeBindings(agentId)]).then(([bases, bindings]) => {
      if (loadRef.current === request && agentRef.current === agentId) { setKnowledgeBases(bases); setBoundKnowledgeIds(bindings.map(item => item.knowledge_base_id)); }
    }).catch(error => { if (loadRef.current === request && agentRef.current === agentId) setStatus(`知识库加载失败：${error.message}`); });
    return () => { if (loadRef.current === request) loadRef.current += 1; };
  }, [agentId]);

  if (!draft || draft.agent_id !== agentId) return <main className="agent-page"><article className="agent-main agent-detail"><h1>Agent 编辑器</h1><p role="status">{status || '正在加载…'}</p></article></main>;
  const update = (next: AgentDraft) => { revisionRef.current += 1; setDraft(next); setTested(false); setStatus('草稿已修改，请重新测试'); };
  const beginAction = (action: 'save' | 'test' | 'publish') => {
    if (busyRef.current) return null;
    const token = Symbol(action); busyRef.current = token; setBusy(action); return token;
  };
  const finishAction = (token: symbol) => { if (busyRef.current === token) { busyRef.current = null; setBusy(null); } };
  const selectCapability = (version: RegistryVersion) => {
    const key = version.component_type === 'prompt' ? 'prompt_version_ids' : 'skill_version_ids';
    const selected = draft[key];
    const sameComponentVersions = new Set(capabilities.filter(item => item.component_id === version.component_id).map(item => item.version_id));
    update({ ...draft, [key]: [...selected.filter(id => !sameComponentVersions.has(id)), version.version_id] });
  };

  return <main className="agent-page"><article className="agent-main agent-detail">
    <a href="/agent" onClick={event => { event.preventDefault(); onNavigate('/agent'); }}>返回 Agent 中心</a>
    <p className="agent-eyebrow">Agent 配方</p><h1>{draft.name}</h1>
    <section><h2>概览</h2>
      <label>Agent 名称<input disabled={busy !== null} aria-label="Agent 名称" value={draft.name} onChange={event => update({ ...draft, name: event.target.value })} /></label>
      <label>描述<textarea disabled={busy !== null} aria-label="描述" value={draft.description} onChange={event => update({ ...draft, description: event.target.value })} /></label>
      <label>头像<input disabled={busy !== null} aria-label="头像" value={draft.avatar} onChange={event => update({ ...draft, avatar: event.target.value })} /></label>
    </section>
    <section><h2>人格</h2>
      <label>人格指令<textarea disabled={busy !== null} aria-label="人格指令" value={draft.personality.instructions} onChange={event => update({ ...draft, personality: { ...draft.personality, instructions: event.target.value } })} /></label>
      <label>语气<input disabled={busy !== null} aria-label="语气" value={draft.personality.tone} onChange={event => update({ ...draft, personality: { ...draft.personality, tone: event.target.value } })} /></label>
      <label>回答密度<select disabled={busy !== null} aria-label="回答密度" value={draft.personality.answer_density} onChange={event => update({ ...draft, personality: { ...draft.personality, answer_density: event.target.value as AgentDraft['personality']['answer_density'] } })}><option value="brief">简洁</option><option value="balanced">平衡</option><option value="detailed">详细</option></select></label>
    </section>
    <section><h2>能力</h2><p>只可选择已经发布的 Prompt 与 Skill 版本。</p><div className="agent-capability-picker">
      {capabilities.map(version => { const ids = version.component_type === 'prompt' ? draft.prompt_version_ids : draft.skill_version_ids; return <label className="agent-card" key={version.version_id}><input disabled={busy !== null} type="radio" name={`component-${version.component_id}`} checked={ids.includes(version.version_id)} onChange={() => selectCapability(version)} /><strong>{version.name} · 版本 {version.version_number}</strong><span>{version.component_type === 'prompt' ? 'Prompt' : 'Skill'}</span></label>; })}
    </div></section>
    <section><h2>知识库</h2><p>知识库独立于 Agent 配方和个人记忆；绑定变更影响后续请求，并在运行记录中固定实际索引版本。</p><div className="agent-capability-picker">
      {knowledgeBases.length === 0 ? <p>还没有知识库。<button type="button" className="quiet-button" onClick={() => onNavigate('/knowledge')}>前往创建</button></p> : knowledgeBases.map(item => <label className="agent-card" key={item.knowledge_base_id}><input type="checkbox" checked={boundKnowledgeIds.includes(item.knowledge_base_id)} onChange={async (event) => { const enabled = event.target.checked; try { if (enabled) await bindAgentKnowledge(agentId, item.knowledge_base_id); else await unbindAgentKnowledge(agentId, item.knowledge_base_id); setBoundKnowledgeIds(current => enabled ? [...new Set([...current, item.knowledge_base_id])] : current.filter(id => id !== item.knowledge_base_id)); setStatus(enabled ? '知识库已绑定' : '已解除知识库绑定'); } catch (error) { setStatus(`知识库绑定失败：${(error as Error).message}`); } }} /><strong>{item.name}</strong><span>{item.ready_count} 份可用文档</span><button type="button" className="quiet-button" onClick={(event) => { event.preventDefault(); onNavigate(`/knowledge/${item.knowledge_base_id}`); }}>管理知识库</button></label>)}
    </div></section>
    <section><h2>测试与发布</h2><label>测试用例<textarea disabled={busy !== null} aria-label="测试用例" value={draft.test_cases.join('\n')} onChange={event => update({ ...draft, test_cases: event.target.value.split('\n').filter(Boolean) })} /></label>
      <div className="registry-actions"><button type="button" disabled={busy !== null} onClick={async () => { const token = beginAction('save'); if (!token) return; const revision = revisionRef.current; const currentAgent = agentId; try { const saved = await saveAgentDraft(draft); if (agentRef.current !== currentAgent || revisionRef.current !== revision) return; setDraft(saved); setTested(false); setStatus('草稿已保存'); } catch (error) { if (agentRef.current === currentAgent && revisionRef.current === revision) setStatus(`保存失败：${(error as Error).message}`); } finally { finishAction(token); } }}>保存草稿</button>
        <button type="button" disabled={busy !== null} onClick={async () => { const token = beginAction('test'); if (!token) return; const revision = revisionRef.current; const currentAgent = agentId; try { const saved = await saveAgentDraft(draft); if (agentRef.current !== currentAgent || revisionRef.current !== revision) return; setDraft(saved); const result = await testAgentDraft(currentAgent); if (agentRef.current !== currentAgent || revisionRef.current !== revision) return; setTested(result.ok); setStatus(result.ok ? '测试通过' : `测试未通过：${result.errors[0]?.message ?? ''}`); } catch (error) { if (agentRef.current === currentAgent && revisionRef.current === revision) { setTested(false); setStatus(`测试未通过：${(error as Error).message}`); } } finally { finishAction(token); } }}>运行测试</button>
        <button type="button" disabled={busy !== null || !tested} onClick={async () => { const token = beginAction('publish'); if (!token) return; const revision = revisionRef.current; const currentAgent = agentId; try { const result = await publishAgent(currentAgent); if (agentRef.current !== currentAgent || revisionRef.current !== revision) return; setStatus(result.applied ? 'Agent 已发布' : `发布失败：${result.error ?? ''}`); setTested(false); } catch (error) { if (agentRef.current === currentAgent && revisionRef.current === revision) setStatus(`发布失败：${(error as Error).message}`); } finally { finishAction(token); } }}>发布 Agent</button>
        <button type="button" disabled={busy !== null} onClick={() => onNavigate(`/agent/agents/${agentId}/history`)}>历史版本</button></div>
      <p className={`agent-test-result${tested ? ' is-passing' : ''}`} role="status">{status}</p>
    </section>
  </article></main>;
}
