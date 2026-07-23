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
  const durations = items
    .map((item) => item.duration_ms ?? item.runtime.duration_ms)
    .filter((value): value is number => value != null)
    .sort((left, right) => left - right);
  const routes = [...new Set(items.map((item) => item.runtime.route).filter(Boolean) as string[])];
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
    evaluation: {
      total: items.length,
      completed: success + failed,
      success,
      failed,
      pending_confirmation: pending,
      attention: failed + pending,
      success_rate: success + failed ? success / (success + failed) : null,
      duration_sample_count: durations.length,
      average_duration_ms: durations.length ? Math.round(durations.reduce((sum, value) => sum + value, 0) / durations.length) : null,
      p95_duration_ms: durations.length ? durations[Math.max(0, Math.ceil(durations.length * .95) - 1)] : null,
      source_runs: items.filter((item) => item.runtime.sources?.length).length,
      source_rate: items.length ? items.filter((item) => item.runtime.sources?.length).length / items.length : null,
      step_runs: items.filter((item) => item.runtime.steps?.length).length,
      step_rate: items.length ? items.filter((item) => item.runtime.steps?.length).length / items.length : null,
    },
    facets: {
      routes,
      route_stats: routes.map((route) => {
        const routeItems = items.filter((item) => item.runtime.route === route);
        const routeDurations = routeItems
          .map((item) => item.duration_ms ?? item.runtime.duration_ms)
          .filter((value): value is number => value != null);
        return {
          route,
          count: routeItems.length,
          share: routeItems.length / items.length,
          success: routeItems.filter((item) => item.status === 'success').length,
          failed: routeItems.filter((item) => item.status === 'failed').length,
          average_duration_ms: routeDurations.length ? Math.round(routeDurations.reduce((sum, value) => sum + value, 0) / routeDurations.length) : null,
          duration_sample_count: routeDurations.length,
        };
      }),
    },
  };
};

describe('RunRecordsPage operations view', () => {
  beforeEach(() => vi.mocked(listRunRecords).mockReset());

  it('surfaces attention totals and groups failures before successful runs', async () => {
    vi.mocked(listRunRecords).mockResolvedValue(page([
      record({ route: 'cloud_fast', sources: [{ title: '文档' }] }, { message_uuid: 'ok', content: '普通回答', duration_ms: 1000 }),
      record({ route: 'local_tool', error: '超时', steps: [{ skill_name: 'weather' }] }, { message_uuid: 'bad', content: '工具没有完成', status: 'failed', duration_ms: 3000 }),
    ]));

    render(<RunRecordsPage onNavigate={vi.fn()} />);

    expect(await screen.findByRole('heading', { name: '可靠性与性能' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '路线分布' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '运行明细' })).toBeInTheDocument();
    expect(screen.getByText('成功率').parentElement).toHaveTextContent('50%');
    expect(screen.getByText('来源记录率').parentElement).toHaveTextContent('50%');
    expect(screen.getByText('步骤记录率').parentElement).toHaveTextContent('50%');
    expect(screen.getByText('2.0 秒')).toBeInTheDocument();
    expect(screen.getAllByText('3.0 秒').length).toBeGreaterThanOrEqual(1);
    expect(await screen.findByRole('heading', { name: '需要处理' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '需关注 1' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '其他运行' })).toBeInTheDocument();
    expect(screen.getAllByText('本地工具').length).toBeGreaterThanOrEqual(2);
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

  it('shows honest empty metric values when there are no evaluation samples', async () => {
    vi.mocked(listRunRecords).mockResolvedValue(page([]));

    render(<RunRecordsPage onNavigate={vi.fn()} />);

    expect(await screen.findByRole('heading', { name: '可靠性与性能' })).toBeInTheDocument();
    expect(screen.getByText('成功率').parentElement).toHaveTextContent('—');
    expect(screen.getByText('平均耗时').parentElement).toHaveTextContent('耗时未记录');
    expect(screen.getByText('P95 耗时').parentElement).toHaveTextContent('耗时未记录');
    expect(screen.getByText('还没有足够的路线数据。')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '还没有可查看的记录' })).toBeInTheDocument();
  });

  it('does not count a pending-only sample as completed or successful', async () => {
    vi.mocked(listRunRecords).mockResolvedValue(page([
      record({ route: 'mcp_tool' }, { status: 'pending_confirmation', content: '等待确认' }),
    ]));

    render(<RunRecordsPage onNavigate={vi.fn()} />);

    await screen.findByText('等待确认');
    expect(screen.getByText('成功率').parentElement).toHaveTextContent('—');
    expect(screen.getByText('成功率').parentElement).toHaveTextContent('0 / 0 次已结束运行');
    expect(screen.getByText('待确认', { selector: '.run-metrics-grid span' }).parentElement).toHaveTextContent('1');
    expect(screen.getByText('平均耗时').parentElement).toHaveTextContent('0 条有效样本');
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
