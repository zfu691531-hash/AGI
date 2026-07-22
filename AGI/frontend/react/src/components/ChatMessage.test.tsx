import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import type { ChatAnswer } from '../types';
import { ChatMessage } from './ChatMessage';

const answer: ChatAnswer = {
  message_uuid: 'm1', session_uuid: 's1', role: 'assistant', content: '这是回答', status: 'failed', error: '实时来源不可用',
  runtime: {
    route: 'cloud_search', provider: 'qwen', model: 'qwen3-max', duration_ms: 120,
    sources: [{ title: '来源一', url: 'https://example.com' }, { title: '无链接' }],
    steps: [{ skill_name: 'news', title: '新闻检索', status: 'success' }],
  },
};

describe('ChatMessage', () => {
  it('keeps route, sources, steps and errors with the answer', () => {
    const { container } = render(<ChatMessage message={answer} />);

    expect(screen.getByText('这是回答')).toBeInTheDocument();
    expect(screen.getByText('实时搜索 · 120ms')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: '来源一' })).toHaveAttribute('href', 'https://example.com');
    expect(screen.queryByText('无链接')).not.toBeInTheDocument();
    expect(screen.getByText('新闻检索')).toBeInTheDocument();
    expect(screen.getByText('实时来源不可用')).toBeInTheDocument();
    expect(container.querySelector('.compact-tool-result')).toBeInTheDocument();
    expect(container.querySelector('.answer-sources')).toBeInTheDocument();
    expect(container.querySelector('.answer-details')).toBeInTheDocument();
  });

  it('hides provider and model until diagnostics are expanded', () => {
    render(<ChatMessage message={answer} />);
    expect(screen.getByText(/qwen3-max/)).not.toBeVisible();

    fireEvent.click(screen.getByText('高级诊断'));
    expect(screen.getByText(/qwen3-max/)).toBeVisible();
  });

  it('renders message content as safe Markdown', () => {
    render(<ChatMessage message={{ message_uuid: 'm2', session_uuid: 's1', role: 'assistant', content: '**重点**' }} />);

    expect(screen.getByText('重点').tagName).toBe('STRONG');
  });

  it('shows custom agent trace and hides metadata for default Sophie', () => {
    const { rerender } = render(<ChatMessage message={{ ...answer, runtime: { ...answer.runtime!, agent_name: '写作助手', agent_version_id: 'agent-v1', agent_version_number: 1 } }} />);
    expect(screen.getByText('写作助手 · v1')).toBeInTheDocument();

    rerender(<ChatMessage message={answer} />);
    expect(screen.queryByText(/agent-v1|写作助手/)).not.toBeInTheDocument();
  });

  it('shows an explicit one-time Tool confirmation', () => {
    const resolve = vi.fn();
    render(<ChatMessage onResolveTool={resolve} message={{ ...answer, error: undefined, runtime: { ...answer.runtime!, tool_confirmation: { confirmation_id: 'c1', summary: '创建文件夹“验收”', status: 'pending' } } }} />);
    expect(screen.getByText('创建文件夹“验收”')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '允许这一次' }));
    expect(resolve).toHaveBeenCalledWith('c1', true);
  });
});
