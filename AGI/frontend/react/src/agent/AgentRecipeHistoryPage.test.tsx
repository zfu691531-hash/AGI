import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';

import { AgentRecipeHistoryPage } from './AgentRecipeHistoryPage';
import * as agentApi from './agentApi';

vi.mock('./agentApi');

const version = {
  agent_id: 'writing-agent', version_id: 'agent-version-1', version_number: 1, name: '写作助手', description: '帮助写作', avatar: '✍️', status: 'published' as const,
  personality: { instructions: '清楚地写作', tone: '自然', answer_density: 'balanced' as const }, model_policy: { route_preference: 'auto' as const },
  prompt_version_ids: ['prompt-v1'], skill_version_ids: [], test_cases: [], component_versions: { prompt: 'prompt-v1' }, published_at: '2026-07-01T00:00:00Z',
};

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(agentApi.listAgentVersions).mockResolvedValue([version]);
  vi.mocked(agentApi.rollbackAgentVersion).mockResolvedValue({ applied: true, version: { ...version, version_id: 'agent-version-2', version_number: 2 }, error: null });
});

it('rolls back by publishing a selected historical version as a new version and refreshes history', async () => {
  const version2 = { ...version, version_id: 'agent-version-2', version_number: 2 };
  vi.mocked(agentApi.listAgentVersions).mockResolvedValueOnce([version]).mockResolvedValueOnce([version2, version]);
  render(<AgentRecipeHistoryPage agentId="writing-agent" onNavigate={vi.fn()} />);
  await userEvent.click(await screen.findByRole('button', { name: '回滚到版本 1' }));
  expect(agentApi.rollbackAgentVersion).toHaveBeenCalledWith('writing-agent', 'agent-version-1');
  expect(await screen.findByText('已回滚并发布为新版本')).toBeInTheDocument();
  expect(agentApi.listAgentVersions).toHaveBeenCalledTimes(2);
  expect(await screen.findByRole('heading', { name: '版本 2' })).toBeInTheDocument();
});

it('ignores delayed history from the previous agent', async () => {
  let resolveOld!: (items: typeof version[]) => void;
  const oldHistory = new Promise<typeof version[]>(resolve => { resolveOld = resolve; });
  const version2 = { ...version, agent_id: 'agent-b', version_id: 'agent-b-v2', version_number: 2, name: 'Agent B' };
  vi.mocked(agentApi.listAgentVersions).mockReturnValueOnce(oldHistory).mockResolvedValueOnce([version2]);
  const { rerender } = render(<AgentRecipeHistoryPage agentId="agent-a" onNavigate={vi.fn()} />);
  rerender(<AgentRecipeHistoryPage agentId="agent-b" onNavigate={vi.fn()} />);
  expect(await screen.findByText(/Agent B/)).toBeInTheDocument();
  await act(async () => { resolveOld([version]); await oldHistory; });
  await waitFor(() => expect(screen.queryByText(/写作助手/)).not.toBeInTheDocument());
});
