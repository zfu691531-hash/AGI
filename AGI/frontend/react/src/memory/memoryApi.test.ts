import { afterEach, describe, expect, it, vi } from 'vitest';
import { hardForgetMemory, listMemories, recallMemories } from './memoryApi';

afterEach(() => vi.unstubAllGlobals());

describe('memory API safety and recall trace endpoints', () => {
  it('requests an explicit lifecycle status when listing memories', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ data: [] }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);

    await listMemories('agent with space', 'disabled');

    expect(fetchMock).toHaveBeenCalledWith(
      '/agi/memory/cognitive?status=disabled&agent_id=agent+with+space',
      expect.any(Object),
    );
  });

  it('uses the dedicated irreversible hard-forget endpoint', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ data: { deleted: true, mode: 'hard' } }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);

    await hardForgetMemory('memory/with space');

    expect(fetchMock).toHaveBeenCalledWith('/agi/memory/cognitive/memory%2Fwith%20space/hard', expect.objectContaining({ method: 'DELETE' }));
  });

  it('sends the current question and explicit recall mode for explainability', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ data: { items: [], trace: { mode: 'deep', recalled: [] } } }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);

    await recallMemories('我偏好怎样汇报？', 'agent-1', 'deep');

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(fetchMock.mock.calls[0][0]).toBe('/agi/memory/cognitive/recall');
    expect(JSON.parse(String(init.body))).toEqual({ query: '我偏好怎样汇报？', agent_id: 'agent-1', mode: 'deep', limit: 8 });
  });
});
