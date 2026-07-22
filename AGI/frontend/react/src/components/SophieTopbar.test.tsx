import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { SophieTopbar } from './SophieTopbar';

describe('SophieTopbar', () => {
  it('shows the active conversation and honest product state', () => {
    render(<SophieTopbar runtimeOnline currentPath="/" onNavigate={vi.fn()} />);

    expect(screen.getByText('Sophie')).toBeVisible();
    expect(screen.getByText('Personal Agent')).toBeVisible();
    expect(screen.getByText('对话')).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: '任务' })).toBeVisible();
    expect(screen.queryByText('历史')).not.toBeInTheDocument();
  });

  it('shows an honest unavailable state when runtime initialization fails', () => {
    render(<SophieTopbar runtimeOnline={false} currentPath="/" onNavigate={vi.fn()} />);

    expect(screen.getByText('本地运行不可用')).toBeVisible();
    expect(screen.queryByText('本地运行中')).not.toBeInTheDocument();
  });

  it('navigates to every available workbench', () => {
    const onNavigate = vi.fn();
    render(<SophieTopbar runtimeOnline currentPath="/" onNavigate={onNavigate} />);

    fireEvent.click(screen.getByRole('link', { name: 'Agent' }));

    expect(onNavigate).toHaveBeenCalledWith('/agent');
    fireEvent.click(screen.getByRole('link', { name: '组件库' }));
    fireEvent.click(screen.getByRole('link', { name: '任务' }));
    fireEvent.click(screen.getByRole('link', { name: '运行记录' }));
    fireEvent.click(screen.getByRole('link', { name: '设置' }));
    expect(onNavigate).toHaveBeenCalledWith('/tasks');
    expect(onNavigate).toHaveBeenCalledWith('/components');
    expect(onNavigate).toHaveBeenCalledWith('/runs');
    expect(onNavigate).toHaveBeenCalledWith('/settings');
  });
});
