import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { listRunRecords } from '../api/client';
import { RunRecordsPage } from './RunRecordsPage';

vi.mock('../api/client', () => ({ listRunRecords: vi.fn() }));
const record = (runtime: Record<string, unknown>) => ({ message_uuid: 'm1', session_uuid: 's1', role: 'assistant' as const, content: '完成', status: 'success', runtime: { sources: [], steps: [], ...runtime } });

describe('RunRecordsPage Agent trace', () => {
  beforeEach(() => vi.mocked(listRunRecords).mockReset());
  it('shows Agent name and explicit version number', async () => {
    vi.mocked(listRunRecords).mockResolvedValue({ items: [record({ agent_name: '写作助手', agent_version_id: 'random-uuid', agent_version_number: 7 })], total: 1 });
    render(<RunRecordsPage onNavigate={vi.fn()} />);
    expect(await screen.findByText('Agent：写作助手 · v7')).toBeInTheDocument();
  });
  it('hides Agent metadata for default Sophie', async () => {
    vi.mocked(listRunRecords).mockResolvedValue({ items: [record({})], total: 1 });
    render(<RunRecordsPage onNavigate={vi.fn()} />);
    await screen.findByText('完成');
    expect(screen.queryByText(/Agent：/)).not.toBeInTheDocument();
  });
});
