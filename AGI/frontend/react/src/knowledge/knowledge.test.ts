import { describe, expect, it } from 'vitest';
import { parseSophieRoute } from '../navigation/sophieRoute';
import { visibleSources } from '../chat/runtime';

describe('knowledge navigation and citations', () => {
  it('parses the independent knowledge routes', () => {
    expect(parseSophieRoute('/knowledge')).toEqual({ kind: 'knowledge-home' });
    expect(parseSophieRoute('/knowledge/kb-1')).toEqual({ kind: 'knowledge-detail', knowledgeBaseId: 'kb-1' });
  });

  it('keeps internal knowledge citations visible without pretending they are web links', () => {
    const sources = visibleSources([
      { title: '手册', source_type: 'knowledge_document', url: null },
      { title: '隐藏', source_type: 'document', url: null },
    ]);
    expect(sources).toHaveLength(1);
    expect(sources[0].title).toBe('手册');
  });
});
