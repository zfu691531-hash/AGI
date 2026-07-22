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

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>(next => { resolve = next; });
  return { promise, resolve };
}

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

it('replaces the selected version when choosing a newer version of the same component', async () => {
  vi.mocked(registryApi.listRegistryVersions).mockImplementation(async id => id === 'user-prompt' ? [
    { component_id: id, component_type: 'prompt', origin: 'user', name: '用户 Prompt', config: {}, version_id: 'prompt-user-v1', version_number: 1 },
    { component_id: id, component_type: 'prompt', origin: 'user', name: '用户 Prompt', config: {}, version_id: 'prompt-user-v2', version_number: 2 },
  ] : []);
  vi.mocked(agentApi.getAgent).mockResolvedValueOnce({ ...draft, prompt_version_ids: ['prompt-user-v1'], skill_version_ids: [] });
  render(<AgentRecipePage agentId="writing-agent" onNavigate={vi.fn()} />);
  fireEvent.click(await screen.findByRole('radio', { name: /用户 Prompt · 版本 2/ }));
  fireEvent.click(screen.getByRole('button', { name: '保存草稿' }));
  await waitFor(() => expect(agentApi.saveAgentDraft).toHaveBeenCalledWith(expect.objectContaining({
    prompt_version_ids: ['prompt-user-v2'],
  })));
});

it('assembles Tool components by drag and drop and saves the Sophie activation policy', async () => {
  vi.mocked(registryApi.listRegistryComponents).mockResolvedValueOnce([
    { component_id: 'weather-tool', component_type: 'tool', origin: 'system', name: '天气工具', config: {} },
  ]);
  vi.mocked(registryApi.listRegistryVersions).mockResolvedValueOnce([
    { component_id: 'weather-tool', component_type: 'tool', origin: 'system', name: '天气工具', config: {}, version_id: 'tool-v1', version_number: 1 },
  ]);
  const { container } = render(<AgentRecipePage agentId="writing-agent" onNavigate={vi.fn()} />);
  const tool = await screen.findByRole('radio', { name: '天气工具 · 版本 1' });
  const transfer = {
    value: '', effectAllowed: '', dropEffect: '',
    setData(_type: string, value: string) { this.value = value; },
    getData() { return this.value; },
  };
  fireEvent.dragStart(tool.closest('label')!, { dataTransfer: transfer });
  fireEvent.drop(container.querySelector('[data-capability-type="tool"]')!, { dataTransfer: transfer });
  fireEvent.click(screen.getByRole('radio', { name: /仅用户明确指令/ }));
  fireEvent.click(screen.getByRole('button', { name: '保存草稿' }));

  await waitFor(() => expect(agentApi.saveAgentDraft).toHaveBeenCalledWith(expect.objectContaining({
    tool_version_ids: ['tool-v1'],
    activation_policy: expect.objectContaining({ mode: 'explicit_only' }),
  })));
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

it('disables editing and overlapping actions while testing the current draft', async () => {
  const testing = deferred<{ ok: boolean; errors: Array<Record<string, string>>; checked_component_versions: string[] }>();
  vi.mocked(agentApi.testAgentDraft).mockReturnValueOnce(testing.promise);
  render(<AgentRecipePage agentId="writing-agent" onNavigate={vi.fn()} />);
  fireEvent.click(await screen.findByRole('button', { name: '运行测试' }));
  await waitFor(() => expect(agentApi.testAgentDraft).toHaveBeenCalledTimes(1));
  expect(screen.getByLabelText('Agent 名称')).toBeDisabled();
  expect(screen.getByRole('radio', { name: /用户 Prompt · 版本 2/ })).toBeDisabled();
  expect(screen.getByRole('button', { name: '保存草稿' })).toBeDisabled();
  expect(screen.getByRole('button', { name: '运行测试' })).toBeDisabled();
  fireEvent.click(screen.getByRole('button', { name: '运行测试' }));
  fireEvent.click(screen.getByRole('button', { name: '保存草稿' }));
  expect(agentApi.saveAgentDraft).toHaveBeenCalledTimes(1);
  expect(agentApi.testAgentDraft).toHaveBeenCalledTimes(1);
  testing.resolve({ ok: true, errors: [], checked_component_versions: [] });
  expect(await screen.findByText('测试通过')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: '发布 Agent' })).toBeEnabled();
});

it('ignores delayed responses from the previous agent after agentId changes', async () => {
  const oldAgent = deferred<typeof draft>();
  const nextDraft = { ...draft, agent_id: 'agent-b', name: 'Agent B' };
  vi.mocked(agentApi.getAgent).mockReturnValueOnce(oldAgent.promise).mockResolvedValueOnce(nextDraft);
  const { rerender } = render(<AgentRecipePage agentId="agent-a" onNavigate={vi.fn()} />);
  rerender(<AgentRecipePage agentId="agent-b" onNavigate={vi.fn()} />);
  expect(await screen.findByRole('heading', { name: 'Agent B' })).toBeInTheDocument();
  oldAgent.resolve({ ...draft, agent_id: 'agent-a', name: 'Agent A' });
  await waitFor(() => expect(agentApi.getAgent).toHaveBeenCalledTimes(2));
  expect(screen.queryByRole('heading', { name: 'Agent A' })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: '发布 Agent' })).toBeDisabled();
});
