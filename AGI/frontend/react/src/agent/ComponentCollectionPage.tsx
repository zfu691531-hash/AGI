import { ArrowUpRight, BookOpen, CheckCircle2, Cloud, FolderLock, Plus, ShieldCheck, Sparkles, Wrench, Zap } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';

import { getComponentType } from './catalog';
import { createRegistryComponent, listRegistryComponents, listRegistryVersions } from './registryApi';
import type { RegistryComponent, RegistryVersion } from './registryTypes';

const registryTypes = new Set(['prompt', 'skill', 'model', 'provider', 'router', 'tool', 'mcp', 'trace', 'storage']);

const typePresentation: Record<string, { eyebrow: string; promise: string; ready: string; icon: typeof Sparkles }> = {
  prompt: { eyebrow: 'INSTRUCTIONS', promise: '让 Agent 按你的要求理解任务与表达结果', ready: '可保存、测试、发布并固定到 Agent 版本。', icon: BookOpen },
  skill: { eyebrow: 'AGENT SKILLS', promise: '让 Agent 掌握稳定、可复用的做事方法', ready: '模型会按任务自主加载 Skill；成功的多步流程可沉淀为待审核草稿。', icon: Sparkles },
  tool: { eyebrow: 'RUNTIME TOOLS', promise: '让 Agent 获取实时信息并完成明确动作', ready: '模型自主选工具并观察结果；Runtime 负责权限、超时和 Trace。', icon: Wrench },
  mcp: { eyebrow: 'MCP CONNECTIONS', promise: '用受控连接把外部能力交给 Agent', ready: '模型只能调用已绑定且获准的工具；写入仍由 Runtime 拦截确认。', icon: Zap },
};

function descriptionOf(item: RegistryComponent, fallback: string) {
  return String(item.config.description ?? item.config.content ?? fallback).slice(0, 180);
}

function chipsOf(item: RegistryComponent) {
  if (item.component_type === 'skill' && item.config.generated_by === 'sophie-agent-loop') return ['Agent 自动沉淀', '等待审核', '不包含代码'];
  if (item.component_type === 'skill') return [item.config.requires_online ? '需要联网' : '本地运行', '固定实现', '有执行记录'];
  if (item.component_type === 'tool') return [item.config.read_only ? '只读' : '可写', `确认：${item.config.confirmation_policy === 'auto' ? '自动' : '需要确认'}`, '有 Trace'];
  if (item.component_type === 'mcp') return [`${(item.config.enabled_tools as string[] | undefined)?.length ?? 0} 个工具`, '固定 Server', item.config.server_definition_id === 'sophie-git-readonly' ? '全程只读' : '写入确认'];
  return item.origin === 'system' ? ['系统默认', '只读配置'] : ['用户创建', '可编辑'];
}

export function ComponentCollectionPage({ componentType, onNavigate }: {
  componentType: string;
  onNavigate: (pathname: string) => void;
}) {
  const definition = getComponentType(componentType);
  const presentation = typePresentation[componentType] ?? { eyebrow: 'REGISTRY', promise: definition?.what ?? '', ready: 'Registry 中的已发布版本可供 Runtime 固定使用。', icon: CheckCircle2 };
  const Icon = presentation.icon;
  const [registryItems, setRegistryItems] = useState<RegistryComponent[]>([]);
  const [versions, setVersions] = useState<Record<string, RegistryVersion[]>>({});
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState('');
  const [createStatus, setCreateStatus] = useState('');

  useEffect(() => {
    if (!registryTypes.has(componentType)) return;
    listRegistryComponents().then(async (items) => {
      const filtered = items.filter(item => item.component_type === componentType);
      setRegistryItems(filtered);
      const entries = await Promise.all(filtered.map(async item => [item.component_id, await listRegistryVersions(item.component_id).catch(() => [])] as const));
      setVersions(Object.fromEntries(entries));
    }).catch(() => undefined);
  }, [componentType]);

  const fallbackItems = useMemo<RegistryComponent[]>(() => definition?.instances.map(instance => ({
    component_id: instance.id,
    component_type: componentType as RegistryComponent['component_type'],
    origin: instance.origin,
    name: instance.name,
    config: {
      description: instance.summary,
      requires_online: ['news_research', 'daily-ai-news', 'webpage_reader'].includes(instance.id),
      ...(instance.id === 'local-files-mcp' ? { enabled_tools: ['list_files', 'read_text', 'search_files', 'file_info', 'create_folder', 'write_text'] } : {}),
      ...(instance.id === 'git-readonly-mcp' ? { server_definition_id: 'sophie-git-readonly', enabled_tools: ['git_status', 'git_log', 'git_branches', 'git_diff_summary'] } : {}),
      ...(['weather-tool', 'calculator-tool', 'datetime-tool'].includes(instance.id) ? { read_only: true, confirmation_policy: 'auto' } : {}),
    },
  })) ?? [], [componentType, definition]);
  const items = registryItems.length ? registryItems : fallbackItems;
  const featuredOrder = new Map((definition?.instances ?? []).map((instance, index) => [instance.id, index]));
  const systemItems = items.filter(item => item.origin === 'system').sort((a, b) => (featuredOrder.get(a.component_id) ?? 999) - (featuredOrder.get(b.component_id) ?? 999));
  const userItems = items.filter(item => item.origin === 'user');
  const publishedCount = items.filter(item => item.origin === 'system' || (versions[item.component_id]?.length ?? 0) > 0).length;

  if (!definition) return <main className="agent-page agent-main"><h1>未找到组件</h1><p>这个组件类型不在当前目录中。</p></main>;
  if (!definition.collectionTitle && !registryTypes.has(componentType)) return <main className="agent-page agent-main"><h1>集合页不可用</h1><p>{definition.name} 当前没有集合页。</p></main>;
  const collectionTitle = definition.collectionTitle ?? `${definition.name} 目录`;
  const canCreate = ['prompt', 'skill', 'tool', 'mcp'].includes(componentType);

  const renderCard = (item: RegistryComponent) => {
    const itemVersions = versions[item.component_id] ?? [];
    const latest = itemVersions[itemVersions.length - 1];
    const isReady = item.origin === 'system' || Boolean(latest);
    const tools = item.component_type === 'mcp' ? item.config.enabled_tools as string[] | undefined : undefined;
    return <article className="capability-card" key={item.component_id}>
      <div className="capability-card-top"><span className={`capability-mark ${item.component_type}`}><Icon size={17} /></span><span className={`capability-state ${isReady ? 'ready' : 'draft'}`}>{isReady ? <CheckCircle2 size={13} /> : null}{latest ? `已发布 v${latest.version_number}` : item.origin === 'system' ? '内置可用' : '草稿'}</span></div>
      <div><p className="capability-origin">{item.origin === 'system' ? 'SOPHIE BUILT-IN' : 'MY COMPONENT'}</p><h3>{item.name}</h3><p className="capability-description">{descriptionOf(item, definition.what)}</p></div>
      {tools?.length ? <div className="mcp-tool-preview">{tools.map(tool => <code key={tool}>{tool}</code>)}</div> : <div className="capability-chips">{chipsOf(item).map(chip => <span key={chip}>{chip}</span>)}</div>}
      <button type="button" className="capability-open" onClick={() => onNavigate(`/components/${componentType}/${item.component_id}`)}>{item.origin === 'system' ? '查看能力' : '配置能力'}<ArrowUpRight size={15} /></button>
    </article>;
  };

  return <main className="agent-page capability-page"><div className="agent-main">
    <a className="capability-back" href="/components" onClick={event => { event.preventDefault(); onNavigate('/components'); }}>← 返回组件库</a>
    <header className="capability-hero">
      <div className="capability-hero-copy"><p className="agent-eyebrow">{presentation.eyebrow}</p><h1>{collectionTitle}</h1><p>{presentation.promise}</p><div className="capability-hero-trust"><ShieldCheck size={15} /><span>{presentation.ready}</span></div></div>
      <div className={`capability-hero-icon ${componentType}`}><Icon size={34} /></div>
    </header>
    <section className="capability-summary" aria-label="能力摘要"><div><strong>{items.length}</strong><span>能力总数</span></div><div><strong>{publishedCount}</strong><span>可用于 Agent</span></div><div><strong>{componentType === 'mcp' ? items.reduce((sum, item) => sum + ((item.config.enabled_tools as string[] | undefined)?.length ?? 0), 0) : systemItems.length}</strong><span>{componentType === 'mcp' ? '已发现工具' : 'Sophie 内置'}</span></div></section>

    {canCreate && <div className="capability-toolbar"><div><strong>创建自己的 {definition.name}</strong><span>从安全模板开始，测试通过后再发布给 Agent。</span></div><button type="button" onClick={() => setCreating(value => !value)}><Plus size={16} />新建 {definition.name}</button></div>}
    {creating && <section className="registry-create capability-create"><label>组件名称<input aria-label="组件名称" value={newName} autoFocus onChange={event => setNewName(event.target.value)} placeholder={`例如：我的${definition.name}`} /></label><button type="button" disabled={!newName.trim()} onClick={async () => { try { const created = await createRegistryComponent(componentType as 'prompt' | 'skill' | 'tool' | 'mcp', newName.trim()); onNavigate(`/components/${componentType}/${created.component_id}`); } catch (error) { setCreateStatus(`创建失败：${(error as Error).message}`); } }}>创建草稿</button><p role="status">{createStatus}</p></section>}

    {systemItems.length > 0 && <section className="capability-group"><div className="capability-group-heading"><div><p className="agent-eyebrow">READY TO USE</p><h2>推荐能力</h2></div><span><Cloud size={14} />{componentType === 'skill' ? '本地与联网能力均明确标注' : '已注册到 Runtime'}</span></div><div className="capability-grid">{systemItems.map(renderCard)}</div></section>}
    {userItems.length > 0 && <section className="capability-group"><div className="capability-group-heading"><div><p className="agent-eyebrow">YOUR WORKSPACE</p><h2>我的能力</h2></div><span><FolderLock size={14} />发布前不影响当前 Agent</span></div><div className="capability-grid">{userItems.map(renderCard)}</div></section>}
    {!items.length && <div className="workbench-empty"><Icon size={26} /><h2>还没有 {definition.name}</h2><p>创建一个草稿，测试并发布后即可绑定到 Agent。</p></div>}
  </div></main>;
}
