import { normalizeApiError } from '../api/client';
import type { AgentDraft, AgentPublishResult, AgentSummary, AgentTestResult, AgentVersion } from './agentTypes';

async function agentRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
  });
  if (!response.ok) throw new Error(await normalizeApiError(response));
  return ((await response.json()) as { data: T }).data;
}

const agentPath = (agentId: string) => `/agi/agents/${encodeURIComponent(agentId)}`;

export const listAgents = () => agentRequest<AgentSummary[]>('/agi/agents');
export const createAgent = (name: string) => agentRequest<AgentDraft>('/agi/agents', {
  method: 'POST',
  body: JSON.stringify({ name }),
});
export const getAgent = (agentId: string) => agentRequest<AgentDraft>(agentPath(agentId));
export const saveAgentDraft = (draft: AgentDraft) => agentRequest<AgentDraft>(`${agentPath(draft.agent_id)}/draft`, {
  method: 'PUT',
  body: JSON.stringify(draft),
});
export const testAgentDraft = (agentId: string) => agentRequest<AgentTestResult>(`${agentPath(agentId)}/test`, { method: 'POST' });
export const publishAgent = (agentId: string) => agentRequest<AgentPublishResult>(`${agentPath(agentId)}/publish`, { method: 'POST' });
export const listAgentVersions = (agentId: string) => agentRequest<AgentVersion[]>(`${agentPath(agentId)}/versions`);
export const rollbackAgentVersion = (agentId: string, versionId: string) => agentRequest<AgentPublishResult>(
  `${agentPath(agentId)}/rollback/${encodeURIComponent(versionId)}`,
  { method: 'POST' },
);
