export type SophieRoute =
  | { kind: 'chat' }
  | { kind: 'agent-home' }
  | { kind: 'agent-guide' }
  | { kind: 'agent-recipe'; agentId: string }
  | { kind: 'agent-recipe-history'; agentId: string }
  | { kind: 'component-home' }
  | { kind: 'agent-memory'; agentId: string }
  | { kind: 'component-collection'; componentType: string }
  | { kind: 'component-detail'; componentType: string; componentId: string }
  | { kind: 'component-history'; componentType: string; componentId: string }
  | { kind: 'tasks' }
  | { kind: 'datasets' }
  | { kind: 'runs' }
  | { kind: 'run-detail'; messageId: string }
  | { kind: 'settings' }
  | { kind: 'knowledge-home' }
  | { kind: 'knowledge-detail'; knowledgeBaseId: string }
  | { kind: 'memory' };

export function parseSophieRoute(pathname: string): SophieRoute {
  const segments = pathname.split('/').filter(Boolean);
  if (segments.length === 0) return { kind: 'chat' };
  if (segments.length === 1 && segments[0] === 'tasks') return { kind: 'tasks' };
  if (segments.length === 1 && segments[0] === 'datasets') return { kind: 'datasets' };
  if (segments.length === 1 && segments[0] === 'runs') return { kind: 'runs' };
  if (segments.length === 2 && segments[0] === 'runs') return { kind: 'run-detail', messageId: segments[1] };
  if (segments.length === 1 && segments[0] === 'settings') return { kind: 'settings' };
  if (segments.length === 1 && segments[0] === 'knowledge') return { kind: 'knowledge-home' };
  if (segments.length === 2 && segments[0] === 'knowledge') return { kind: 'knowledge-detail', knowledgeBaseId: segments[1] };
  if (segments.length === 1 && segments[0] === 'memory') return { kind: 'memory' };
  if (segments.length === 1 && segments[0] === 'components') return { kind: 'component-home' };
  if (segments.length === 2 && segments[0] === 'components') return { kind: 'component-collection', componentType: segments[1] };
  if (segments.length === 3 && segments[0] === 'components') return { kind: 'component-detail', componentType: segments[1], componentId: segments[2] };
  if (segments.length === 4 && segments[0] === 'components' && segments[3] === 'history') return { kind: 'component-history', componentType: segments[1], componentId: segments[2] };
  if (segments[0] !== 'agent') return { kind: 'chat' };
  if (segments.length === 1) return { kind: 'agent-home' };
  if (segments.length === 2 && segments[1] === 'guide') return { kind: 'agent-guide' };
  if (segments.length === 4 && segments[1] === 'agents' && segments[3] === 'history') {
    return { kind: 'agent-recipe-history', agentId: segments[2] };
  }
  if (segments.length === 4 && segments[1] === 'agents' && segments[3] === 'memory') {
    return { kind: 'agent-memory', agentId: segments[2] };
  }
  if (segments.length === 3 && segments[1] === 'agents') {
    return { kind: 'agent-recipe', agentId: segments[2] };
  }
  if (segments.length === 3 && segments[1] === 'components') {
    return { kind: 'component-collection', componentType: segments[2] };
  }
  if (segments.length === 4 && segments[1] === 'components') {
    return { kind: 'component-detail', componentType: segments[2], componentId: segments[3] };
  }
  if (segments.length === 5 && segments[1] === 'components' && segments[4] === 'history') {
    return { kind: 'component-history', componentType: segments[2], componentId: segments[3] };
  }
  return { kind: 'chat' };
}

export function navigateSophie(pathname: string): void {
  window.history.pushState({}, '', pathname);
  window.dispatchEvent(new PopStateEvent('popstate'));
}
