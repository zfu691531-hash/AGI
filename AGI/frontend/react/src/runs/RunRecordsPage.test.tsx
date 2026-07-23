import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { listRunRecords } from '../api/client';
import type { RunRecord, RunRecordPage } from '../types';
import { RunRecordsPage } from './RunRecordsPage';

vi.mock('../api/client', () => ({ listRunRecords: vi.fn() }));

const record = (runtime: Record<string, unknown>, overrides: Partial<RunRecord> = {}): RunRecord => ({
  message_uuid: 'm1',
  session_uuid: 'session-one',
  role: 'assistant',
  content: '完成',
  status: 'success',
  created_at: '2026-07-23T10:30:00',
  runtime: { sources: [], steps: [], ...runtime },
  ...overrides,
});

const page = (items: RunRecord[]): RunRecordPage => {
  const success = items.filter((item) => item.status === 'success').length;
  const failed = items.filter((item) => item.status === 'failed').length;
  const pending = items.filter((item) => item.status === 'pending_confirmation').length;
  return {
    items,
    total: items.length,
    summary: {
      total: items.length,
      success,
      failed,
      pending_confirmation: pending,
      attention: failed + pending,
    },
    facets: { routes: [...new Set(items.map((item) => item.runtime.route).filter(Boolean) as string[])] },
  };
};

describe('RunRecordsPage operations view', () => {
  beforeEach(() => vi.mocked(listRunRecords).mockReset());

  it('surfaces attention totals and groups failures before successful runs', async () => {
    vi.mocked(listRunRecords).mockResolvedValue(page([
      record({ route: 'cloud_fast' }, { message_uuid: 'ok', content: '普通回答' }),
      record({ route: 'local_tool', error: '超时' }, { message_uuid: 'bad', content: '工具没有完成', status: 'failed' }),
    ]));

    render(<RunRecordsPage onNavigate={vi.fn()} />);

    expect(await screen.findByRole('heading', { name: '需要处理' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /需关注1失败 1/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '其他运行' })).toBeInTheDocument();
    expect(screen.getByText('本地工具')).toBeInTheDocument();
  });

  it('submits keyword, status, route and sort through the list contract', async () => {
    const user = userEvent.setup();
    vi.mocked(listRunRecords).mockResolvedValue(page([
      record({ route: 'cloud_search' }),
    ]));
    render(<RunRecordsPage currentSessionId="session-one" onNavigate={vi.fn()} />);
    await screen.findByText('完成');

    await user.type(screen.getByRole('textbox', { name: '搜索运行' }), '超时');
    await user.click(screen.getByRole('button', { name: '搜索' }));
    fireEvent.change(screen.getByLabelText('结果'), { target: { value: 'failed' } });
    fireEvent.change(screen.getByLabelText('路线'), { target: { value: 'cloud_search' } });
    fireEvent.change(screen.getByLabelText('排序'), { target: { value: 'duration_desc' } });
    await user.click(screen.getByRole('checkbox', { name: '只看当前对话' }));

    await waitFor(() => expect(listRunRecords).toHaveBeenLastCalledWith(expect.objectContaining({
      q: '超时',
      status: 'failed',
      route: 'cloud_search',
      sort: 'duration_desc',
      session_uuid: 'session-one',
      offset: 0,
    })));
  });

  it('opens the selected run detail', async () => {
    const onNavigate = vi.fn();
    vi.mocked(listRunRecords).mockResolvedValue(page([record({ route: 'cloud_fast' })]));
    render(<RunRecordsPage onNavigate={onNavigate} />);

    await userEvent.click(await screen.findByRole('button', { name: /^成功完成/ }));

    expect(onNavigate).toHaveBeenCalledWith('/runs/m1');
  });

  it('shows Agent name and explicit version number', async () => {
    vi.mocked(listRunRecords).mockResolvedValue(page([
      record({ agent_name: '写作助手', agent_version_id: 'random-uuid', agent_version_number: 7 }),
    ]));
    render(<RunRecordsPage onNavigate={vi.fn()} />);
    expect(await screen.findByText('Agent：写作助手 · v7')).toBeInTheDocument();
  });

  it('hides Agent metadata for default Sophie', async () => {
    vi.mocked(listRunRecords).mockResolvedValue(page([record({})]));
    render(<RunRecordsPage onNavigate={vi.fn()} />);
    await screen.findByText('完成');
    expect(screen.queryByText(/Agent：/)).not.toBeInTheDocument();
  });
});
