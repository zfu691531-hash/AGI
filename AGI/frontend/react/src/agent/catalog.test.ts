import { describe, expect, it } from 'vitest';

import {
  agentCategories,
  agentComponents,
  getComponentInstance,
  getComponentType,
} from './catalog';

describe('agent component catalog', () => {
  it('contains every approved component exactly once', () => {
    const expected = ['prompt', 'persona', 'model', 'provider', 'router', 'tool', 'skill', 'mcp', 'hook', 'trigger', 'workflow', 'memory', 'knowledge', 'connector', 'guardrail', 'runtime', 'trace', 'evaluation', 'storage', 'config'];
    expect(agentComponents.map((item) => item.type).sort()).toEqual(expected.sort());
    expect(new Set(agentComponents.map((item) => item.type)).size).toBe(expected.length);
  });

  it('provides complete Chinese plain-language content and honest status', () => {
    for (const item of agentComponents) {
      for (const content of [item.what, item.problem, item.example, item.impact]) {
        expect(content.trim()).not.toBe('');
        expect(content).toMatch(/[\u3400-\u9fff]/u);
      }
      expect(['connected-readonly', 'not-connected', 'planned']).toContain(item.status);
    }
  });

  it('owns collection titles and approved instance display names as catalog presentation data', () => {
    expect(getComponentType('prompt')?.collectionTitle).toBe('提示词库');
    expect(getComponentType('skill')?.collectionTitle).toBe('技能中心');
    expect(getComponentType('tool')?.collectionTitle).toBe('工具中心');
    expect(getComponentType('mcp')?.collectionTitle).toBe('MCP 连接');
    expect(agentComponents.filter((item) => item.collectionTitle).map((item) => item.type).sort()).toEqual(['mcp', 'prompt', 'skill', 'tool']);
    expect(getComponentInstance('prompt', 'default-chat')?.name).toBe('Sophie 默认对话');
    expect(getComponentInstance('prompt', 'chinese-writing')?.name).toBe('我的中文写作助手');
  });

  it('keeps future automation disconnected while exposing the implemented MCP runtime', () => {
    expect(getComponentType('mcp')?.status).toBe('connected-readonly');
    for (const type of ['hook', 'trigger', 'workflow']) {
      expect(agentComponents.find((item) => item.type === type)?.status).toBe('not-connected');
    }
  });

  it('assigns automation connections to Part 4 and reserves Part 5 for the absent Agent canvas', () => {
    for (const type of ['hook', 'trigger', 'workflow']) {
      expect(getComponentType(type)?.phase).toBe('part-4');
    }
    expect(agentComponents.filter((item) => item.phase === 'part-5')).toEqual([]);
  });

  it('reports existing runtime tools as connected read-only', () => {
    expect(getComponentType('tool')?.status).toBe('connected-readonly');
  });

  it('reports the implemented memory, knowledge, and trace domains as connected', () => {
    for (const type of ['memory', 'knowledge', 'trace']) {
      expect(getComponentType(type)?.status).toBe('connected-readonly');
      expect(getComponentType(type)?.phase).toBe('part-3');
    }
  });

  it('exposes the approved read-only instances through lookup helpers', () => {
    expect(getComponentType('prompt')?.instances.map(({ id }) => id)).toEqual([
      'default-chat',
      'chinese-writing',
    ]);
    expect(getComponentInstance('skill', 'calculator')?.name).toBe('安全计算器');
    expect(getComponentInstance('skill', 'news_research')?.name).toBe('新闻检索');
    expect(getComponentInstance('mcp', 'local-files-mcp')?.status).toBe('connected-readonly');
    expect(getComponentInstance('mcp', 'git-readonly-mcp')?.name).toBe('Git 仓库只读');
    expect(getComponentInstance('tool', 'calculator-tool')?.status).toBe('connected-readonly');
    expect(getComponentInstance('skill', 'unit_converter')?.name).toBe('单位换算');
    expect(getComponentType('unknown')).toBeUndefined();
    expect(getComponentInstance('prompt', 'unknown')).toBeUndefined();
  });

  it('assigns every component to one declared category', () => {
    const categoryIds = new Set(agentCategories.map(({ id }) => id));
    expect(categoryIds.size).toBe(agentCategories.length);
    for (const item of agentComponents) {
      expect(categoryIds.has(item.categoryId)).toBe(true);
    }
  });
});
