import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';

import { AgentRecipePage } from './AgentRecipePage';
import * as agentApi from './agentApi';
import * as registryApi from './registryApi';

vi.mock('./agentApi');
vi.mock('./registryApi');

const draft = {
  agent_id: 'writing-agent', name: '写作助手', description: '帮助写作', avatar: '✍️', status: 'draft' as const,
  personality: { instructions: '清楚地写作', tone: '自然', answer_density: 'balanced' as const },
  model_policy: { route_preference: 'auto' as const }, prompt_version_ids: ['prompt-user-v2'],
  skill_version_ids: ['skill-v1'], test_cases: ['写一段介绍'],
};

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(agentApi.getAgent).mockResolvedValue(draft);
  vi.mocked(agentApi.saveAgentDraft).mockImplementation(async value => value);
  vi.mocked(agentApi.testAgentDraft).mockResolvedValue({ ok: true, errors: [], checked_component_versions: ['prompt-user-v2', 'skill-v1'] });
  vi.mocked(registryApi.listRegistryComponents).mockResolvedValue([
    { component_id: 'system-prompt', component_type: 'prompt', origin: 'system', name: '系统 Prompt', config: {} },
    { component_id: 'user-prompt', component_type: 'prompt', origin: 'user', name: '用户 Prompt', config: {} },
    { component_id: 'writer-skill', component_type: 'skill', origin: 'user', name: '写作 Skill', config: {} },
  ]);
  vi.mocked(registryApi.listRegistryVersions).mockImplementation(async id => id === 'system-prompt'
    ? [{ component_id: id, component_type: 'prompt', origin: 'system', name: '系统 Prompt', config: {}, version_id: 'prompt-system-v1', version_number: 1 }]
    : id === 'user-prompt'
      ? [{ component_id: id, component_type: 'prompt', origin: 'user', name: '用户 Prompt', config: {}, version_id: 'prompt-user-v2', version_number: 2 }]
      : [{ component_id: id, component_type: 'skill', origin: 'user', name: '写作 Skill', config: {}, version_id: 'skill-v1', version_number: 1 }]);
});

it('lists published Prompt and Skill versions from Registry candidates', async () => {
  render(<AgentRecipePage agentId="writing-agent" onNavigate={vi.fn()} />);
  expect(await screen.findByText('系统 Prompt · 版本 1')).toBeInTheDocument();
  expect(screen.getByText('用户 Prompt · 版本 2')).toBeInTheDocument();
  expect(screen.getByText('写作 Skill · 版本 1')).toBeInTheDocument();
  await waitFor(() => expect(registryApi.listRegistryVersions).toHaveBeenCalledTimes(3));
});

it('does not publish until the current draft has a passing test', async () => {
  const user = userEvent.setup();
  render(<AgentRecipePage agentId="writing-agent" onNavigate={vi.fn()} />);
  expect(await screen.findByRole('button', { name: '发布 Agent' })).toBeDisabled();
  await user.click(screen.getByRole('button', { name: '运行测试' }));
  expect(await screen.findByText('测试通过')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: '发布 Agent' })).toBeEnabled();
});

it('invalidates a passing test after the draft is edited', async () => {
  render(<AgentRecipePage agentId="writing-agent" onNavigate={vi.fn()} />);
  fireEvent.click(await screen.findByRole('button', { name: '运行测试' }));
  expect(await screen.findByRole('button', { name: '发布 Agent' })).toBeEnabled();
  fireEvent.change(screen.getByLabelText('Agent 名称'), { target: { value: '新版写作助手' } });
  expect(screen.getByRole('button', { name: '发布 Agent' })).toBeDisabled();
});
