import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { BrainMap } from './BrainMap';

it('exposes functional and anatomical brain regions', () => {
  const onSelect = vi.fn();
  render(<BrainMap active="episodic" onSelect={onSelect} counts={{ episodic: 3 }} activations={{ hippocampus: .82, thalamus: .64 }} />);
  const hippocampus = screen.getByRole('button', { name: '海马体 · 情景记忆' });
  fireEvent.click(hippocampus);
  expect(onSelect).toHaveBeenCalledWith('episodic');
  expect(screen.getByText('当前认知载体')).toBeInTheDocument();
  expect(screen.getAllByText('实际类型：情景、事件、对话')).toHaveLength(2);
  expect(screen.getByRole('button', { name: /04海马体实际类型：情景、事件、对话3 条/ })).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByRole('button', { name: /02丘脑处理区 · 不单独存储记忆中枢/ })).toHaveAttribute('title', '神经激活 64%');
  expect(screen.getByRole('button', { name: '默认模式网络 · 梦境整理' })).toBeInTheDocument();
});
