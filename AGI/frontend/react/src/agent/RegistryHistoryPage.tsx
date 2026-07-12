import { useEffect, useState } from 'react';
import { listRegistryDiffs, listRegistryVersions, rollbackRegistryVersion } from './registryApi';
import type { RegistryVersion, RegistryVersionDiff } from './registryTypes';

export function RegistryHistoryPage({ componentType, componentId, onNavigate }: { componentType: string; componentId: string; onNavigate: (path: string) => void }) {
  const [versions, setVersions] = useState<RegistryVersion[]>([]); const [status, setStatus] = useState('');
  const [diffs, setDiffs] = useState<RegistryVersionDiff[]>([]);
  useEffect(() => { Promise.all([listRegistryVersions(componentId), listRegistryDiffs(componentId)]).then(([items, changes]) => { setVersions(items); setDiffs(changes); }).catch(e => setStatus(`加载失败：${e.message}`)); }, [componentId]);
  return <main className="agent-page"><article className="agent-main"><a href={`/agent/components/${componentType}/${componentId}`} onClick={e => { e.preventDefault(); onNavigate(`/agent/components/${componentType}/${componentId}`); }}>返回组件</a><h1>历史版本</h1>{versions.map(version => <section className="registry-version" key={version.version_id}><h2>版本 {version.version_number}</h2><pre>{String(version.config.content ?? JSON.stringify(version.config, null, 2))}</pre><button type="button" onClick={async () => { const result = await rollbackRegistryVersion(componentId, version.version_id); setStatus(`已回滚并生成新快照 ${result.snapshot.snapshot_id}`); }}>重新发布版本 {version.version_number}</button></section>)}{diffs.length > 0 && <section><h2>版本差异</h2>{diffs.map(change => <article className="registry-version" key={`${change.from_version}-${change.to_version}`}><h3>版本 {change.from_version} → {change.to_version}</h3><pre>{change.diff}</pre></article>)}</section>}<p role="status">{status}</p></article></main>;
}
