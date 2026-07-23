import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

import { SophieStudio } from './SophieStudio';
import * as api from './registryAssistantApi';

vi.mock('./registryAssistantApi', () => ({ assistRegistryDraft: vi.fn() }));

it('opens as a native collaboration pane and applies a returned draft to the current page', async () => {
  const component = { component_id: 'mine', component_type: 'prompt', origin: 'user', name: 'Mine', config: { content: 'new' } } as const;
  vi.mocked(api.assistRegistryDraft).mockResolvedValue({ reply: '已修改', summary: '语气更自然', diff: '-old\n+new', component });
  const listener = vi.fn(); window.addEventListener('registry-draft-updated', listener);
  render(<SophieStudio route={{ kind: 'component-detail', componentType: 'prompt', componentId: 'mine' }} onNavigate={vi.fn()}><div>编辑工作区</div></SophieStudio>);
  fireEvent.click(screen.getByRole('button', { name: /与 Sophie 共创/ }));
  expect(screen.getByRole('heading', { name: 'Sophie 共创室' })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('告诉 Sophie 想怎么修改'), { target: { value: '改得自然' } });
  fireEvent.click(screen.getByRole('button', { name: '发送给 Sophie' }));
  expect(await screen.findByText('语气更自然')).toBeInTheDocument();
  expect(screen.getByText(/\+new/)).toBeInTheDocument();
  await waitFor(() => expect(listener).toHaveBeenCalled());
  window.removeEventListener('registry-draft-updated', listener);
});

it('passes the agent recipe route kind and agent id as assistant context', async () => {
  vi.mocked(api.assistRegistryDraft).mockResolvedValue({ reply: '已修改', summary: '已更新 Agent', diff: '' });
  render(<SophieStudio route={{ kind: 'agent-recipe', agentId: 'writing-agent' }} onNavigate={vi.fn()}><div>Agent 编辑器</div></SophieStudio>);
  fireEvent.click(screen.getByRole('button', { name: /与 Sophie 共创/ }));
  fireEvent.change(screen.getByLabelText('告诉 Sophie 想怎么修改'), { target: { value: '更简洁' } });
  fireEvent.click(screen.getByRole('button', { name: '发送给 Sophie' }));
  await waitFor(() => expect(api.assistRegistryDraft).toHaveBeenCalledWith('更简洁', { kind: 'agent-recipe', agentId: 'writing-agent' }));
});

it('keeps the entry in a dedicated page toolbar and exposes keyboard-safe panel controls', () => {
  render(<SophieStudio route={{ kind: 'agent-home' }} onNavigate={vi.fn()}><main className="agent-page">Agent 工作室</main></SophieStudio>);
  const entry = screen.getByRole('button', { name: '✦ 与 Sophie 共创' });

  expect(entry.closest('.sophie-studio-toolbar')).toHaveAttribute('aria-label', '页面共创操作');
  expect(entry).toHaveAttribute('aria-expanded', 'false');

  fireEvent.click(entry);
  const panel = screen.getByRole('complementary', { name: 'Sophie 共创室' });
  expect(entry).toHaveAttribute('aria-expanded', 'true');
  expect(entry).toHaveAttribute('aria-controls', panel.id);
  expect(screen.getByLabelText('告诉 Sophie 想怎么修改')).toHaveFocus();

  fireEvent.keyDown(window, { key: 'Escape' });
  expect(screen.queryByRole('complementary', { name: 'Sophie 共创室' })).not.toBeInTheDocument();
  expect(entry).toHaveFocus();
});

it('offers a panel-local close control when the narrow-screen overlay covers the entry', () => {
  render(<SophieStudio route={{ kind: 'component-home' }} onNavigate={vi.fn()}><main className="agent-page">组件库</main></SophieStudio>);
  const entry = screen.getByRole('button', { name: '✦ 与 Sophie 共创' });
  fireEvent.click(entry);
  fireEvent.click(screen.getByRole('button', { name: '关闭 Sophie 共创室' }));
  expect(screen.queryByRole('complementary', { name: 'Sophie 共创室' })).not.toBeInTheDocument();
  expect(entry).toHaveFocus();
});
