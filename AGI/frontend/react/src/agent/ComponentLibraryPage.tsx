import { useMemo, useState } from 'react';

import { agentCategories, agentComponents } from './catalog';
import type { ComponentStatus } from './catalog';

const statusLabels: Record<ComponentStatus, string> = {
  'connected-readonly': '已接入（只读）',
  'not-connected': '尚未接入',
  planned: '规划中',
};

const phaseLabels = {
  'part-2': '当前阶段：只读了解',
  'part-3': '管理、测试与配置',
  'part-4': '外部连接与自动化',
  'part-5': 'Agent 画布',
} as const;

function normalizeSearch(value: string) {
  return value.trim().toLocaleLowerCase('zh-CN').split('万能插座').join('通用插座');
}

export function ComponentLibraryPage({ onNavigate }: { onNavigate: (pathname: string) => void }) {
  const [query, setQuery] = useState('');
  const [categoryId, setCategoryId] = useState<string>();
  const normalizedQuery = normalizeSearch(query);
  const visibleComponents = useMemo(() => agentComponents.filter(definition => {
    if (categoryId && definition.categoryId !== categoryId) return false;
    if (!normalizedQuery) return true;
    return [definition.name, definition.what, definition.problem, definition.example]
      .some(value => normalizeSearch(value).includes(normalizedQuery));
  }), [categoryId, normalizedQuery]);
  const navigate = (event: React.MouseEvent<HTMLAnchorElement>, pathname: string) => {
    event.preventDefault(); onNavigate(pathname);
  };

  return <main className="agent-page component-library-page">
    <div className="agent-workspace">
      <aside className="agent-sidebar" data-testid="agent-sidebar" aria-label="组件库分类">
        <strong>组件分类</strong><p>按职责查找可复用组件。</p>
        <nav><button type="button" aria-pressed={!categoryId} onClick={() => setCategoryId(undefined)}>全部组件</button>{agentCategories.map(category => <button key={category.id} type="button" aria-pressed={categoryId === category.id} onClick={() => setCategoryId(category.id)}>{category.name}</button>)}</nav>
      </aside>
      <div className="agent-main">
        <header className="component-library-hero"><p className="agent-eyebrow">Reusable Building Blocks</p><h1>组件库</h1><p>在这里创建、测试和发布可复用组件。Agent 工作室只引用已发布版本，不复制组件内容。</p><button type="button" onClick={() => onNavigate('/agent')}>返回 Agent 工作室</button></header>
        <div className="component-search"><label htmlFor="component-search">搜索组件</label><input id="component-search" data-testid="component-search" type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="搜索 Prompt、Skill、Tool、MCP…" /></div>
        {visibleComponents.length === 0 ? <div role="status" className="component-empty"><p>没有找到匹配组件</p><button type="button" onClick={() => setQuery('')}>清除搜索</button></div> : <div className="agent-card-grid" data-testid="component-grid">{visibleComponents.map(definition => {
          const pathname = definition.instances.length > 0 ? `/components/${definition.type}` : `/components/${definition.type}/${definition.type}`;
          return <article className="agent-card component-library-card" key={definition.type}><div><h2>{definition.name}</h2><span className="agent-status" data-component-status={definition.status}>{statusLabels[definition.status]}</span></div><p>{definition.what}</p><p><strong>解决：</strong>{definition.problem}</p><small>{definition.phase ? phaseLabels[definition.phase] : '尚未排期'}</small><a href={pathname} aria-label={`查看 ${definition.name}`} onClick={event => navigate(event, pathname)}>管理组件</a></article>;
        })}</div>}
      </div>
    </div>
  </main>;
}
