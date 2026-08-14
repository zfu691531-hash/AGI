import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { TaskWorkbench } from './TaskWorkbench';

const api = vi.hoisted(() => ({
  createTask: vi.fn(),
  listTasks: vi.fn(),
  updateTask: vi.fn(),
}));

vi.mock('../api/client', () => api);

describe('TaskWorkbench automation', () => {
  beforeEach(() => {
    Object.values(api).forEach((mock) => mock.mockReset());
    api.listTasks.mockResolvedValue([]);
  });

  it('creates a time-triggered task using an explicit UTC timestamp', async () => {
    api.createTask.mockResolvedValue({
      task_uuid: 'task-1',
      title: '整理日报',
      status: 'scheduled',
      due_at: '2026-08-14T01:30:00Z',
      metadata: { suggested_by: 'manual' },
    });
    render(<TaskWorkbench />);

    fireEvent.click(await screen.findByRole('button', { name: '创建任务' }));
    fireEvent.change(screen.getByLabelText('想完成什么'), { target: { value: '整理日报' } });
    fireEvent.change(screen.getByLabelText('自动开始时间（可选）'), {
      target: { value: '2026-08-14T09:30' },
    });
    fireEvent.click(screen.getByRole('button', { name: '安排自动任务' }));

    await waitFor(() => expect(api.createTask).toHaveBeenCalledWith({
      title: '整理日报',
      next_step: undefined,
      due_at: new Date('2026-08-14T09:30').toISOString(),
    }));
    expect(await screen.findByText(/自动开始/)).toBeInTheDocument();
  });
});
