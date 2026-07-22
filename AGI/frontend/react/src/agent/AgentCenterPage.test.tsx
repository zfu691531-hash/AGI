import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { AgentCenterPage } from './AgentCenterPage';
import { ComponentLibraryPage } from './ComponentLibraryPage';
import { agentComponents } from './catalog';

describe('Agent and component information architecture', () => {
  it('keeps Agent focused on Sophie orchestration and personal agents', () => {
    const onNavigate = vi.fn();
    render(<AgentCenterPage onNavigate={onNavigate} />);

    expect(screen.getByRole('heading', { name: '设计 Sophie 的子 Agent' })).toBeInTheDocument();
    expect(screen.getByText('Sophie 主 Agent')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '我的 Agent' })).toBeInTheDocument();
    expect(screen.queryByTestId('component-grid')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /打开组件库/ }));
    expect(onNavigate).toHaveBeenCalledWith('/components');
  });

  it('moves the searchable component catalog into the component library', () => {
    render(<ComponentLibraryPage onNavigate={vi.fn()} />);

    expect(screen.getByRole('heading', { name: '组件库' })).toBeInTheDocument();
    expect(screen.getByText('Prompt')).toBeInTheDocument();
    expect(screen.getByText('MCP')).toBeInTheDocument();
    expect(within(screen.getByTestId('component-grid')).getAllByRole('article')).toHaveLength(agentComponents.length);
  });

  it('searches and filters reusable components independently', () => {
    render(<ComponentLibraryPage onNavigate={vi.fn()} />);
    fireEvent.change(screen.getByTestId('component-search'), { target: { value: '万能插座' } });
    expect(screen.getByText('MCP')).toBeInTheDocument();
    expect(screen.queryByText('Prompt')).not.toBeInTheDocument();

    fireEvent.change(screen.getByTestId('component-search'), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: '模型与路由' }));
    expect(screen.getByText('Model')).toBeInTheDocument();
    expect(screen.queryByText('Prompt')).not.toBeInTheDocument();
  });

  it('uses the independent component URL space', () => {
    const onNavigate = vi.fn();
    render(<ComponentLibraryPage onNavigate={onNavigate} />);
    fireEvent.click(screen.getByRole('link', { name: '查看 Prompt' }));
    expect(onNavigate).toHaveBeenCalledWith('/components/prompt');
  });
});
