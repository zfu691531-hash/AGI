import { useCallback, useEffect, useState } from 'react';
import { listAgentVersions, rollbackAgentVersion } from './agentApi';
import type { AgentVersion } from './agentTypes';

export function AgentRecipeHistoryPage({ agentId, onNavigate }: { agentId: string; onNavigate: (path: string) => void }) {
  const [versions, setVersions] = useState<AgentVersion[]>([]);
  const [status, setStatus] = useState('');
  const refresh = useCallback(() => listAgentVersions(agentId).then(setVersions), [agentId]);
  useEffect(() => { refresh().catch(error => setStatus(`加载失败：${error.message}`)); }, [refresh]);
  return <main className="agent-page"><article className="agent-main agent-detail">
    <a href={`/agent/agents/${agentId}`} onClick={event => { event.preventDefault(); onNavigate(`/agent/agents/${agentId}`); }}>返回 Agent</a><h1>历史版本</h1>
    {versions.map(version => <section className="registry-version" key={version.version_id}><h2>版本 {version.version_number}</h2><p>{version.name} · {version.description}</p><pre>{JSON.stringify(version.component_versions, null, 2)}</pre><button type="button" onClick={async () => { try { const result = await rollbackAgentVersion(agentId, version.version_id); if (!result.applied) { setStatus(`回滚失败：${result.error ?? ''}`); return; } setStatus('已回滚并发布为新版本'); await refresh(); } catch (error) { setStatus(`回滚失败：${(error as Error).message}`); } }}>回滚到版本 {version.version_number}</button></section>)}
    <p role="status">{status}</p>
  </article></main>;
}
