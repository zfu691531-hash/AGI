import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { AgentGuidePage } from './AgentGuidePage';

describe('AgentGuidePage', () => {
  it('defines Prompt in plain Chinese at its first occurrence', () => {
    render(<AgentGuidePage onNavigate={vi.fn()} />);

    const articleText = screen.getByRole('article').textContent ?? '';
    const firstPrompt = articleText.indexOf('Prompt');
    expect(firstPrompt).toBeGreaterThanOrEqual(0);
    expect(articleText.slice(firstPrompt)).toMatch(/^Prompt（交给模型的工作说明）/);
  });

  it('explains the complete Agent path and its core concepts in plain Chinese', () => {
    render(<AgentGuidePage onNavigate={vi.fn()} />);

    expect(screen.getByRole('heading', { name: '第一次了解 Agent' })).toBeInTheDocument();
    for (const heading of [
      '一次回答怎样完成',
      'Prompt 是什么',
      'Router 是什么',
      'Tool 和 Skill 有什么不同',
      'MCP 是什么',
      '版本为什么重要',
    ]) {
      expect(screen.getByRole('heading', { name: heading })).toBeInTheDocument();
    }

    const steps = screen.getAllByTestId('answer-step').map((step) => step.textContent);
    expect(steps).toEqual([
      expect.stringContaining('请求'),
      expect.stringContaining('本地安全门'),
      expect.stringContaining('Router'),
      expect.stringMatching(/模型.*搜索.*Tool/),
      expect.stringContaining('回答'),
      expect.stringContaining('Trace'),
    ]);
    expect(screen.getAllByText(/工作说明/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/分诊台/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Tool.*动作.*Skill.*操作手册/)).toBeInTheDocument();
    expect(screen.getByText(/通用插座/)).toBeInTheDocument();
    expect(screen.getAllByText(/草稿/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/发布快照/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/回滚/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Trace/).length).toBeGreaterThan(0);
  });

  it('states current limits honestly and only offers explanatory navigation', () => {
    const onNavigate = vi.fn();
    render(<AgentGuidePage onNavigate={onNavigate} />);

    expect(screen.getByText(/MCP、.*Hook.*画布.*尚未接入/)).toBeInTheDocument();
    expect(screen.getAllByText(/未来.*连接/).length).toBeGreaterThan(0);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('link', { name: '查看 Prompt 组件' }));
    expect(onNavigate).toHaveBeenCalledWith('/agent/components/prompt');
  });
});
