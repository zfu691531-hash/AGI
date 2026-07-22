import { useMemo, useState } from 'react';

import { agentCategories, agentComponents } from './catalog';
import type { ComponentStatus } from './catalog';
import { AgentRecipeList } from './AgentRecipeList';

const statusLabels: Record<ComponentStatus, string> = {
  'connected-readonly': '已接入（只读）',
  'not-connected': '尚未接入',
  planned: '规划中',
};

const phaseLabels = {
  'part-2': '当前阶段：只读了解',
  'part-3': '后续阶段：管理与配置',
  'part-4': '后续阶段：外部连接与自动化',
  'part-5': '后续阶段：Agent 画布',
} as const;

function normalizeSearch(value: string) {
  return value.trim().toLocaleLowerCase('zh-CN').split('万能插座').join('通用插座');
}

function localNavigate(event: React.MouseEvent<HTMLAnchorElement>, pathname: string, onNavigate: (pathname: string) => void) {
  event.preventDefault();
  onNavigate(pathname);
}

export function AgentCenterPage({ onNavigate }: { onNavigate: (pathname: string) => void }) {
  const [query, setQuery] = useState('');
  const [categoryId, setCategoryId] = useState<string>();
  const normalizedQuery = normalizeSearch(query);
  const visibleComponents = useMemo(() => agentComponents.filter((definition) => {
    if (categoryId && definition.categoryId !== categoryId) return false;
    if (!normalizedQuery) return true;
    return [definition.name, definition.what, definition.problem, definition.example]
      .some((value) => normalizeSearch(value).includes(normalizedQuery));
  }), [categoryId, normalizedQuery]);

  return (
    <section className="agent-page">
      <div className="agent-workspace">
        <aside className="agent-sidebar" data-testid="agent-sidebar" aria-label="Agent 组件分类">
          <strong>组件分类</strong>
          <p style={{ color: 'var(--muted)', fontSize: '12px', lineHeight: 1.6 }}>从用途出发认识组成 Agent 的各类组件。</p>
          <nav>
            <button type="button" aria-pressed={!categoryId} onClick={() => setCategoryId(undefined)}>全部组件</button>
            {agentCategories.map((category) => (
              <button key={category.id} type="button" aria-pressed={categoryId === category.id} onClick={() => setCategoryId(category.id)}>
                {category.name}
              </button>
            ))}
          </nav>
        </aside>

        <div className="agent-main">
          <header>
            <h1>Agent 中心</h1>
            <p style={{ color: 'var(--muted)', lineHeight: 1.7 }}>在这里了解 Agent 由哪些组件组成、每类组件解决什么问题，以及 Sophie 当前接入到了哪一步。</p>
            <a href="/agent/guide" onClick={(event) => localNavigate(event, '/agent/guide', onNavigate)}>阅读 Agent 入门</a>
          </header>

          <AgentRecipeList onNavigate={onNavigate} />

          <div style={{ margin: '26px 0' }}>
            <label htmlFor="component-search">搜索组件</label>
            <input
              id="component-search"
              data-testid="component-search"
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="按名称、用途、问题或例子搜索"
              style={{ display: 'block', width: '100%', marginTop: '8px', padding: '11px 12px', border: '1px solid var(--line)', borderRadius: '8px', background: 'var(--surface)' }}
            />
          </div>

          {visibleComponents.length === 0 ? (
            <div role="status" style={{ padding: '44px 0', textAlign: 'center' }}>
              <p>没有找到匹配组件</p>
              <button type="button" onClick={() => setQuery('')}>清除搜索</button>
            </div>
          ) : (
            <div className="agent-card-grid" data-testid="component-grid">
              {visibleComponents.map((definition) => {
                const pathname = definition.instances.length > 0
                  ? `/agent/components/${definition.type}`
                  : `/agent/components/${definition.type}/${definition.type}`;
                return (
                  <article className="agent-card" key={definition.type}>
                    <div style={{ display: 'flex', alignItems: 'start', justifyContent: 'space-between', gap: '12px' }}>
                      <h2 style={{ margin: 0, fontSize: '17px' }}>{definition.name}</h2>
                      <span className="agent-status" data-component-status={definition.status}>{statusLabels[definition.status]}</span>
                    </div>
                    <p style={{ color: 'var(--muted)', fontSize: '13px', lineHeight: 1.65 }}>{definition.what}</p>
                    <p style={{ fontSize: '13px', lineHeight: 1.65 }}><strong>举个例子：</strong>{definition.example}</p>
                    <p style={{ color: 'var(--muted)', fontSize: '11px' }}>{definition.phase ? phaseLabels[definition.phase] : '后续规划：尚未排期'}</p>
                    <a href={pathname} aria-label={`查看 ${definition.name}`} onClick={(event) => localNavigate(event, pathname, onNavigate)} style={{ marginTop: 'auto' }}>查看说明</a>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
