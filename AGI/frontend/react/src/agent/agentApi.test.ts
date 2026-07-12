import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  createAgent,
  getAgent,
  listAgents,
  listAgentVersions,
  publishAgent,
  rollbackAgentVersion,
  saveAgentDraft,
  testAgentDraft,
} from './agentApi';
import type { AgentDraft } from './agentTypes';

const draft: AgentDraft = {
  agent_id: 'writing agent/中文',
  name: '写作助手',
  description: '',
  avatar: 'bot',
  status: 'draft',
  personality: { instructions: '清晰写作', tone: 'balanced', answer_density: 'balanced' },
  model_policy: { route_preference: 'auto' },
  prompt_version_ids: [],
  skill_version_ids: [],
  test_cases: ['写摘要'],
};

function mockData(data: unknown) {
  const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(
    new Response(JSON.stringify({ data }), { status: 200, headers: { 'Content-Type': 'application/json' } }),
  ));
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

describe('agentApi', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('creates and lists agents through the local API', async () => {
    const fetchMock = mockData(draft);
    expect((await createAgent('写作助手')).agent_id).toBe('writing agent/中文');
    expect(fetchMock).toHaveBeenCalledWith('/agi/agents', expect.objectContaining({ method: 'POST', body: JSON.stringify({ name: '写作助手' }) }));

    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ data: [draft] }), { status: 200 }));
    expect(await listAgents()).toEqual([draft]);
    expect(fetchMock).toHaveBeenLastCalledWith('/agi/agents', expect.any(Object));
  });

  it('gets and mutates a draft with encoded identifiers', async () => {
    const fetchMock = mockData(draft);
    await getAgent(draft.agent_id);
    expect(fetchMock).toHaveBeenLastCalledWith('/agi/agents/writing%20agent%2F%E4%B8%AD%E6%96%87', expect.any(Object));

    await saveAgentDraft(draft);
    expect(fetchMock).toHaveBeenLastCalledWith('/agi/agents/writing%20agent%2F%E4%B8%AD%E6%96%87/draft', expect.objectContaining({ method: 'PUT', body: JSON.stringify(draft) }));

    await testAgentDraft(draft.agent_id);
    expect(fetchMock).toHaveBeenLastCalledWith('/agi/agents/writing%20agent%2F%E4%B8%AD%E6%96%87/test', expect.objectContaining({ method: 'POST' }));

    await publishAgent(draft.agent_id);
    expect(fetchMock).toHaveBeenLastCalledWith('/agi/agents/writing%20agent%2F%E4%B8%AD%E6%96%87/publish', expect.objectContaining({ method: 'POST' }));
  });

  it('lists versions and rolls back an encoded version', async () => {
    const fetchMock = mockData([]);
    await listAgentVersions(draft.agent_id);
    expect(fetchMock).toHaveBeenLastCalledWith('/agi/agents/writing%20agent%2F%E4%B8%AD%E6%96%87/versions', expect.any(Object));

    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ data: { applied: true, version: null, error: null } }), { status: 200 }));
    await rollbackAgentVersion(draft.agent_id, 'version/一');
    expect(fetchMock).toHaveBeenLastCalledWith('/agi/agents/writing%20agent%2F%E4%B8%AD%E6%96%87/rollback/version%2F%E4%B8%80', expect.objectContaining({ method: 'POST' }));
  });
});
