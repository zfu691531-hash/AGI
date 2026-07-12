import { render, screen } from '@testing-library/react';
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
  render(<AgentRecipeHistoryPage agentId="writing-agent" onNavigate={vi.fn()} />);
  await userEvent.click(await screen.findByRole('button', { name: '回滚到版本 1' }));
  expect(agentApi.rollbackAgentVersion).toHaveBeenCalledWith('writing-agent', 'agent-version-1');
  expect(await screen.findByText('已回滚并发布为新版本')).toBeInTheDocument();
  expect(agentApi.listAgentVersions).toHaveBeenCalledTimes(2);
});
