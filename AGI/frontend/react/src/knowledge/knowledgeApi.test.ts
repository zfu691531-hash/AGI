import { afterEach, describe, expect, it, vi } from 'vitest';

import { createKnowledgeBase, friendlyKnowledgeError } from './knowledgeApi';

describe('knowledge API errors', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('maps stable backend error codes to actionable Chinese copy', () => {
    expect(friendlyKnowledgeError('knowledge_base_write_failed')).toBe('知识库暂时无法创建，请稍后重试。');
    expect(friendlyKnowledgeError('duplicate_document')).toBe('相同内容的文档已经导入，无需重复上传。');
  });

  it('preserves the create request contract and surfaces a recoverable persistence error', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ detail: 'knowledge_base_write_failed' }),
      { status: 503, headers: { 'Content-Type': 'application/json' } },
    ));
    vi.stubGlobal('fetch', fetchMock);

    await expect(createKnowledgeBase({ name: '产品资料' })).rejects.toThrow('知识库暂时无法创建，请稍后重试。');
    expect(fetchMock).toHaveBeenCalledWith('/agi/knowledge-bases', expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ name: '产品资料' }),
    }));
  });

  it('explains how to recover when the local service cannot be reached', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));

    await expect(createKnowledgeBase({ name: '产品资料' })).rejects.toThrow(
      '无法连接本地知识库服务，请确认 Sophie 正在运行后重试。',
    );
  });
});
