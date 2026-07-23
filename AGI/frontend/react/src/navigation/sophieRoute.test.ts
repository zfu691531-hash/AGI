import { describe, expect, it } from 'vitest';
import { parseSophieRoute } from './sophieRoute';

describe('parseSophieRoute', () => {
  it.each([
    ['/', { kind: 'chat' }],
    ['/agent', { kind: 'agent-home' }],
    ['/agent/guide', { kind: 'agent-guide' }],
    ['/agent/agents/writing-agent', { kind: 'agent-recipe', agentId: 'writing-agent' }],
    ['/agent/agents/writing-agent/history', { kind: 'agent-recipe-history', agentId: 'writing-agent' }],
    ['/agent/agents/writing-agent/memory', { kind: 'agent-memory', agentId: 'writing-agent' }],
    ['/components', { kind: 'component-home' }],
    ['/components/prompt', { kind: 'component-collection', componentType: 'prompt' }],
    ['/components/prompt/default-chat', { kind: 'component-detail', componentType: 'prompt', componentId: 'default-chat' }],
    ['/components/prompt/chinese-writing/history', { kind: 'component-history', componentType: 'prompt', componentId: 'chinese-writing' }],
    ['/agent/components/prompt', { kind: 'component-collection', componentType: 'prompt' }],
    ['/agent/components/prompt/default-chat', { kind: 'component-detail', componentType: 'prompt', componentId: 'default-chat' }],
    ['/agent/components/prompt/chinese-writing/history', { kind: 'component-history', componentType: 'prompt', componentId: 'chinese-writing' }],
    ['/tasks', { kind: 'tasks' }],
    ['/datasets', { kind: 'datasets' }],
    ['/runs', { kind: 'runs' }],
    ['/runs/message-1', { kind: 'run-detail', messageId: 'message-1' }],
    ['/settings', { kind: 'settings' }],
    ['/memory', { kind: 'memory' }],
  ])('parses %s', (pathname, expected) => {
    expect(parseSophieRoute(pathname)).toEqual(expected);
  });

  it('falls back to chat for unsupported paths', () => {
    expect(parseSophieRoute('/unknown')).toEqual({ kind: 'chat' });
  });
});
