import { useEffect, useState } from 'react';
import { getComponentType } from './catalog';
import type { ComponentStatus } from './catalog';
import { createRegistryComponent, listRegistryComponents } from './registryApi';
import type { RegistryComponent } from './registryTypes';

const statusLabels: Record<ComponentStatus, string> = {
  'connected-readonly': '已接入（只读）',
  'not-connected': '尚未接入',
  planned: '规划中',
};

export function ComponentCollectionPage({ componentType, onNavigate }: {
  componentType: string;
  onNavigate: (pathname: string) => void;
}) {
  const definition = getComponentType(componentType);
  const [registryItems, setRegistryItems] = useState<RegistryComponent[]>([]);
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState('');
  const [createStatus, setCreateStatus] = useState('');
  const registryTypes = new Set(['prompt', 'skill', 'model', 'provider', 'router', 'tool', 'trace', 'storage']);
  useEffect(() => {
    if (!registryTypes.has(componentType)) return;
    listRegistryComponents().then(items => setRegistryItems(items.filter(item => item.component_type === componentType))).catch(() => undefined);
  }, [componentType]);
  if (!definition) {
    return <main className="agent-page agent-main"><h1>未找到组件</h1><p>这个组件类型不在当前目录中。</p></main>;
  }
  if (!definition.collectionTitle && !registryTypes.has(componentType)) {
    return <main className="agent-page agent-main"><h1>集合页不可用</h1><p>{definition.name} 当前没有集合页。</p></main>;
  }
  const collectionTitle = definition.collectionTitle ?? `${definition.name} 目录`;

  return (
    <main className="agent-page">
      <div className="agent-main">
        <header>
          <a href="/agent" onClick={(event) => { event.preventDefault(); onNavigate('/agent'); }}>返回组件总览</a>
          <div className="registry-collection-heading"><h1>{collectionTitle}</h1>{(componentType === 'prompt' || componentType === 'skill') && <button type="button" onClick={() => setCreating(value => !value)}>新建 {definition.name}</button>}</div>
          <p style={{ color: 'var(--muted)', lineHeight: 1.7 }}>{definition.what}</p>
        </header>

        {creating && <section className="registry-create"><label>组件名称<input aria-label="组件名称" value={newName} onChange={event => setNewName(event.target.value)} /></label><button type="button" disabled={!newName.trim()} onClick={async () => { try { const created = await createRegistryComponent(componentType as 'prompt' | 'skill', newName.trim()); onNavigate(`/agent/components/${componentType}/${created.component_id}`); } catch (error) { setCreateStatus(`创建失败：${(error as Error).message}`); } }}>创建草稿</button><p role="status">{createStatus}</p></section>}

        {componentType === 'mcp' ? <aside style={{ margin: '24px 0', padding: '14px 16px', border: '1px solid var(--line)', borderRadius: '10px', background: 'var(--surface)' }}><strong>后续阶段开放</strong><p style={{ marginBottom: 0 }}>创建、测试和发布将在后续阶段开放</p></aside> : <aside className="registry-ready"><strong>本地 Registry 已接入</strong><p>用户草稿可保存、测试、发布并查看历史；系统条目需要先复制。</p></aside>}

        <div className="agent-card-grid">
          {definition.instances.map((instance) => {
            const name = instance.name;
            return (
              <article className="agent-card" key={instance.id}>
                <h2 style={{ marginTop: 0, fontSize: '18px' }}>{name}</h2>
                <p><span>{instance.origin === 'system' ? '系统默认' : '用户创建'}</span> · <span className="agent-status" data-component-status={instance.status}>{statusLabels[instance.status]}</span></p>
                {instance.configPreview.map((item) => <p key={item.label}><strong>{item.label}：</strong>{item.value}</p>)}
                <p style={{ color: 'var(--muted)', lineHeight: 1.65 }}>{instance.summary}</p>
                <a
                  href={`/agent/components/${componentType}/${instance.id}`}
                  aria-label={`查看 ${name}`}
                  onClick={(event) => { event.preventDefault(); onNavigate(`/agent/components/${componentType}/${instance.id}`); }}
                >查看详情</a>
              </article>
            );
          })}
          {registryItems.filter(item => !definition.instances.some(instance => instance.id === item.component_id)).map(item => <article className="agent-card" key={item.component_id}>
            <h2 style={{ marginTop: 0, fontSize: '18px' }}>{item.name}</h2>
            <p><span>{item.origin === 'system' ? '系统默认' : '用户创建'}</span> · <span className="agent-status">{item.origin === 'system' ? '已发布' : '草稿'}</span></p>
            <p style={{ color: 'var(--muted)', lineHeight: 1.65 }}>{item.component_type === 'prompt' ? String(item.config.content ?? 'Prompt 草稿') : item.component_type === 'skill' ? '结构化 Skill 草稿' : `${definition.name} 配置`}</p>
            <a href={`/agent/components/${componentType}/${item.component_id}`} aria-label={`查看 ${item.name}`} onClick={event => { event.preventDefault(); onNavigate(`/agent/components/${componentType}/${item.component_id}`); }}>查看详情</a>
          </article>)}
        </div>
      </div>
    </main>
  );
}
