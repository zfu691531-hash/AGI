import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import type { ChatAnswer } from '../types';
import { ChatMessage } from './ChatMessage';

vi.mock('../memory/memoryApi', () => ({ decideProposal: vi.fn() }));
import { decideProposal } from '../memory/memoryApi';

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

  it('renders knowledge cards even when the model omitted bracket citations', () => {
    render(<ChatMessage message={{
      ...answer,
      error: undefined,
      runtime: {
        ...answer.runtime!,
        sources: [],
        knowledge: {
          citations: [{
            citation_id: 'K1',
            filename: 'BGE-M3.pdf',
            page_number: 8,
            chunk_id: 'chunk-1',
          }],
        },
      },
    }} />);

    expect(screen.getByText('[K1] BGE-M3.pdf · 第 8 页')).toBeInTheDocument();
  });

  it('shows an explicit one-time Tool confirmation', () => {
    const resolve = vi.fn();
    render(<ChatMessage onResolveTool={resolve} message={{ ...answer, error: undefined, runtime: { ...answer.runtime!, tool_confirmation: { confirmation_id: 'c1', summary: '创建文件夹“验收”', status: 'pending' } } }} />);
    expect(screen.getByText('创建文件夹“验收”')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '允许这一次' }));
    expect(resolve).toHaveBeenCalledWith('c1', true);
  });

  it('lets the user edit a memory proposal before accepting it', async () => {
    render(<ChatMessage message={{ ...answer, runtime: { ...answer.runtime!, memory_proposal: { proposal_id: 'p1', proposed_content: '原始偏好', proposed_title: '偏好', proposed_type: 'preference', proposed_level: 1, confidence: 0.9, status: 'pending' } } }} />);
    fireEvent.change(screen.getByRole('textbox', { name: '编辑建议记忆' }), { target: { value: '编辑后的偏好' } });
    fireEvent.click(screen.getByRole('button', { name: '确认记住' }));
    await Promise.resolve();
    expect(decideProposal).toHaveBeenCalledWith('p1', true, '编辑后的偏好');
  });
});
