import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import type { AgentSummary } from '../agent/agentTypes';
import { AgentSelector } from './AgentSelector';

const publishedAgent: AgentSummary = {
  agent_id: 'writing-agent', name: '写作助手', description: '帮助写作', avatar: '✍️', status: 'published', current_version_id: 'agent-v1',
};
const draftAgent: AgentSummary = {
  ...publishedAgent, agent_id: 'draft-agent', name: '草稿助手', status: 'draft', current_version_id: null,
};

describe('AgentSelector', () => {
  it('offers default Sophie and only published agents', () => {
    render(<AgentSelector agents={[publishedAgent, draftAgent]} value="" onChange={vi.fn()} />);

    expect(screen.getByRole('option', { name: '默认 Sophie' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: '写作助手' })).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: '草稿助手' })).not.toBeInTheDocument();
  });

  it('reports the selected agent without other side effects', () => {
    const onChange = vi.fn();
    render(<AgentSelector agents={[publishedAgent]} value="" onChange={onChange} />);

    fireEvent.change(screen.getByRole('combobox', { name: '选择 Agent' }), { target: { value: 'writing-agent' } });

    expect(onChange).toHaveBeenCalledWith('writing-agent');
  });
});
