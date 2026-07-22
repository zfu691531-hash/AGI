import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { AgentWorkspace } from './AgentWorkspace';

describe('AgentWorkspace', () => {
  it('renders the overview route', () => {
    const route = { kind: 'agent-home' } as const;
    render(<AgentWorkspace route={route} onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: 'Agent 中心' })).toBeInTheDocument();
    expect(screen.getByTestId('agent-sidebar')).toBeInTheDocument();
  });

  it('renders collection and detail routes', () => {
    const { rerender } = render(<AgentWorkspace route={{ kind: 'component-collection', componentType: 'prompt' }} onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: '提示词库' })).toBeInTheDocument();

    rerender(<AgentWorkspace route={{ kind: 'component-detail', componentType: 'prompt', componentId: 'default-chat' }} onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: '组件编辑器' })).toBeInTheDocument();
  });

  it('renders the beginner guide route', () => {
    render(<AgentWorkspace route={{ kind: 'agent-guide' }} onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: '第一次了解 Agent' })).toBeInTheDocument();
  });

  it('renders the Registry editor and history for supported user components', async () => {
    const { rerender } = render(<AgentWorkspace route={{ kind: 'component-history', componentType: 'prompt', componentId: 'chinese-writing' }} onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: '历史版本' })).toBeInTheDocument();
    rerender(<AgentWorkspace route={{ kind: 'component-detail', componentType: 'prompt', componentId: 'chinese-writing' }} onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: '组件编辑器' })).toBeInTheDocument();
  });

  it('routes copied Registry component ids to the editor', () => {
    render(<AgentWorkspace route={{ kind: 'component-detail', componentType: 'prompt', componentId: 'default-chat-copy-1234' }} onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: '组件编辑器' })).toBeInTheDocument();
  });

  it('routes Agent recipes and their history', () => {
    const { rerender } = render(<AgentWorkspace route={{ kind: 'agent-recipe', agentId: 'writing-agent' }} onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: 'Agent 编辑器' })).toBeInTheDocument();
    rerender(<AgentWorkspace route={{ kind: 'agent-recipe-history', agentId: 'writing-agent' }} onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: '历史版本' })).toBeInTheDocument();
  });

  it('forwards overview navigation', () => {
    const onNavigate = vi.fn();
    render(<AgentWorkspace route={{ kind: 'agent-home' }} onNavigate={onNavigate} />);
    fireEvent.click(screen.getByRole('link', { name: '阅读 Agent 入门' }));
    expect(onNavigate).toHaveBeenCalledWith('/agent/guide');
  });
});
