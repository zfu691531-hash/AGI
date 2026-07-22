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
  expect(screen.getByText('82%')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /04海马体事件索引82%/ })).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByRole('button', { name: /02丘脑信息门控64%/ })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: '默认模式网络 · 梦境整理' })).toBeInTheDocument();
});
