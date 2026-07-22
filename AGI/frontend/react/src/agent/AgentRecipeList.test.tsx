import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { createAgent, listAgents } from './agentApi';
import { AgentRecipeList } from './AgentRecipeList';

vi.mock('./agentApi', () => ({
  createAgent: vi.fn(),
  listAgents: vi.fn(),
}));

const sophie = {
  agent_id: 'sophie',
  name: '默认 Sophie',
  description: '系统默认通用助手',
  avatar: 'sparkles',
  status: 'published' as const,
  current_version_id: 'sophie-version-1',
};

const writingAgent = {
  agent_id: 'writing-agent',
  name: '写作助手',
  description: '帮助整理和润色中文内容',
  avatar: 'bot',
  status: 'draft' as const,
  current_version_id: null,
};

describe('AgentRecipeList', () => {
  beforeEach(() => {
    vi.mocked(listAgents).mockResolvedValue([writingAgent]);
    vi.mocked(createAgent).mockResolvedValue({
      ...writingAgent,
      personality: { instructions: '', tone: 'balanced', answer_density: 'balanced' },
      model_policy: { route_preference: 'auto' },
      prompt_version_ids: [],
      skill_version_ids: [],
      test_cases: [],
    });
  });

  it('shows default Sophie and user agents in the existing Agent center', async () => {
    render(<AgentRecipeList onNavigate={vi.fn()} />);

    expect(await screen.findByText('默认 Sophie')).toBeInTheDocument();
    expect(await screen.findByText('写作助手')).toBeInTheDocument();
  });

  it('shows one local default Sophie when the API returns no agents', async () => {
    const onNavigate = vi.fn();
    vi.mocked(listAgents).mockResolvedValue([]);

    render(<AgentRecipeList onNavigate={onNavigate} />);

    expect(await screen.findAllByText('默认 Sophie')).toHaveLength(1);
    await userEvent.click(screen.getByRole('link', { name: '开始对话' }));
    expect(onNavigate).toHaveBeenCalledWith('/');
  });

  it('deduplicates Sophie when the API unexpectedly returns the system agent', async () => {
    vi.mocked(listAgents).mockResolvedValue([sophie, writingAgent]);

    render(<AgentRecipeList onNavigate={vi.fn()} />);

    expect(await screen.findByText('写作助手')).toBeInTheDocument();
    expect(screen.getAllByText('默认 Sophie')).toHaveLength(1);
  });

  it('creates a named agent and navigates to its recipe', async () => {
    const onNavigate = vi.fn();
    render(<AgentRecipeList onNavigate={onNavigate} />);

    await userEvent.click(screen.getByRole('button', { name: '新建 Agent' }));
    await userEvent.type(screen.getByRole('textbox', { name: 'Agent 名称' }), '写作助手');
    await userEvent.click(screen.getByRole('button', { name: '创建草稿' }));

    expect(createAgent).toHaveBeenCalledWith('写作助手');
    expect(onNavigate).toHaveBeenCalledWith('/agent/agents/writing-agent');
  });
});
