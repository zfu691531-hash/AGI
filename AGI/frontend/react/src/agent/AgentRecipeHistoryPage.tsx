import { useCallback, useEffect, useRef, useState } from 'react';
import { listAgentVersions, rollbackAgentVersion } from './agentApi';
import type { AgentVersion } from './agentTypes';

export function AgentRecipeHistoryPage({ agentId, onNavigate }: { agentId: string; onNavigate: (path: string) => void }) {
  const [versions, setVersions] = useState<AgentVersion[]>([]);
  const [status, setStatus] = useState('');
  const requestRef = useRef(0);
  const agentRef = useRef(agentId);
  agentRef.current = agentId;
  const refresh = useCallback(async () => { const request = ++requestRef.current; const items = await listAgentVersions(agentId); if (requestRef.current === request && agentRef.current === agentId) setVersions(items); }, [agentId]);
  useEffect(() => { setVersions([]); setStatus(''); refresh().catch(error => { if (agentRef.current === agentId) setStatus(`加载失败：${error.message}`); }); return () => { requestRef.current += 1; }; }, [agentId, refresh]);
  return <main className="agent-page"><article className="agent-main agent-detail">
    <a href={`/agent/agents/${agentId}`} onClick={event => { event.preventDefault(); onNavigate(`/agent/agents/${agentId}`); }}>返回 Agent</a><h1>历史版本</h1>
    {versions.map(version => <section className="registry-version" key={version.version_id}><h2>版本 {version.version_number}</h2><p>{version.name} · {version.description}</p><pre>{JSON.stringify(version.component_versions, null, 2)}</pre><button type="button" onClick={async () => { const currentAgent = agentId; try { const result = await rollbackAgentVersion(currentAgent, version.version_id); if (agentRef.current !== currentAgent) return; if (!result.applied) { setStatus(`回滚失败：${result.error ?? ''}`); return; } setStatus('已回滚并发布为新版本'); await refresh(); } catch (error) { if (agentRef.current === currentAgent) setStatus(`回滚失败：${(error as Error).message}`); } }}>回滚到版本 {version.version_number}</button></section>)}
    <p role="status">{status}</p>
  </article></main>;
}
