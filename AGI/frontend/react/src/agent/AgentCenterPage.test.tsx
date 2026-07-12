import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { AgentCenterPage } from './AgentCenterPage';
import { agentComponents } from './catalog';

describe('AgentCenterPage', () => {
  it('explains the Agent center and exposes the catalog honestly', () => {
    render(<AgentCenterPage onNavigate={vi.fn()} />);

    expect(screen.getByRole('heading', { name: 'Agent 中心' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '我的 Agent' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: '阅读 Agent 入门' })).toBeInTheDocument();
    expect(screen.getByText('Prompt')).toBeInTheDocument();
    expect(screen.getByText('MCP')).toBeInTheDocument();
    expect(screen.getAllByText('尚未接入').length).toBeGreaterThan(0);
    const cards = within(screen.getByTestId('component-grid')).getAllByRole('article');
    expect(cards).toHaveLength(20);
    for (const [index, card] of cards.entries()) {
      const labels = card.querySelectorAll('[data-component-status]');
      expect(labels).toHaveLength(1);
      expect(labels[0]).toHaveAttribute('data-component-status', agentComponents[index].status);
    }
    expect(screen.queryByRole('button', { name: /保存|测试|发布/ })).not.toBeInTheDocument();
  });

  it('searches name, explanation, problem, and example text', () => {
    render(<AgentCenterPage onNavigate={vi.fn()} />);
    const search = screen.getByTestId('component-search');

    fireEvent.change(search, { target: { value: '万能插座' } });
    expect(screen.getByText('MCP')).toBeInTheDocument();
    expect(screen.queryByText('Prompt')).not.toBeInTheDocument();

    for (const [field, query] of [['what', '任务说明与表达要求'], ['problem', '能力不匹配'], ['example', '操作手册']] as const) {
      fireEvent.change(search, { target: { value: query } });
      const definition = agentComponents.find((item) => item[field].includes(query));
      expect(screen.getByText(definition!.name)).toBeInTheDocument();
    }
  });

  it('filters by catalog category and clears an empty search', () => {
    render(<AgentCenterPage onNavigate={vi.fn()} />);

    fireEvent.click(screen.getByRole('button', { name: '模型与路由' }));
    expect(screen.getByText('Model')).toBeInTheDocument();
    expect(screen.queryByText('Prompt')).not.toBeInTheDocument();

    fireEvent.change(screen.getByTestId('component-search'), { target: { value: '不存在的组件' } });
    expect(screen.getByText('没有找到匹配组件')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '清除搜索' }));
    expect(screen.getByText('Model')).toBeInTheDocument();
  });

  it('navigates instance-backed and generic cards to their truthful destinations', () => {
    const onNavigate = vi.fn();
    render(<AgentCenterPage onNavigate={onNavigate} />);

    fireEvent.click(screen.getByRole('link', { name: /查看 Prompt/ }));
    expect(onNavigate).toHaveBeenLastCalledWith('/agent/components/prompt');
    fireEvent.click(screen.getByRole('link', { name: /查看 Model/ }));
    expect(onNavigate).toHaveBeenLastCalledWith('/agent/components/model/model');
  });

  it('labels external connections and automation as Part 4 without mislabeling them as governance', () => {
    render(<AgentCenterPage onNavigate={vi.fn()} />);
    expect(screen.getAllByText('后续阶段：外部连接与自动化')).toHaveLength(5);
    expect(screen.queryByText('后续阶段：评估与治理')).not.toBeInTheDocument();
  });
});
