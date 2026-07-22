import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { getRunRecord } from '../api/client';
import { RunRecordDetailPage } from './RunRecordDetailPage';

vi.mock('../api/client', () => ({ getRunRecord: vi.fn() }));
const record = (runtime: Record<string, unknown>) => ({ message_uuid: 'm1', session_uuid: 's1', role: 'assistant' as const, content: '完成', status: 'success', runtime: { sources: [], steps: [], ...runtime } });

describe('RunRecordDetailPage Agent trace', () => {
  beforeEach(() => vi.mocked(getRunRecord).mockReset());
  it('shows Agent name and explicit version number', async () => {
    vi.mocked(getRunRecord).mockResolvedValue(record({
      agent_id: 'writing-agent', agent_name: '写作助手', agent_version_id: 'random-uuid', agent_version_number: 7,
      component_versions: { 'writing-prompt': 'prompt-random-uuid' },
    }));
    render(<RunRecordDetailPage messageId="m1" onNavigate={vi.fn()} />);
    expect(await screen.findByRole('heading', { name: 'Agent' })).toBeInTheDocument();
    expect(screen.getByText('写作助手 · v7')).toBeInTheDocument();
    expect(screen.getByText('Agent ID')).toBeInTheDocument();
    expect(screen.getByText('writing-agent')).toBeInTheDocument();
    expect(screen.getByText('Agent Version ID')).toBeInTheDocument();
    expect(screen.getByText('random-uuid')).toBeInTheDocument();
    expect(screen.getByText('Agent 固定组件版本')).toBeInTheDocument();
    expect(screen.getByText(/"writing-prompt": "prompt-random-uuid"/)).toBeInTheDocument();
  });
  it('hides Agent metadata for default Sophie', async () => {
    vi.mocked(getRunRecord).mockResolvedValue(record({}));
    render(<RunRecordDetailPage messageId="m1" onNavigate={vi.fn()} />);
    await screen.findByText('完成');
    expect(screen.queryByRole('heading', { name: 'Agent' })).not.toBeInTheDocument();
    expect(screen.queryByText('Agent ID')).not.toBeInTheDocument();
    expect(screen.queryByText('Agent Version ID')).not.toBeInTheDocument();
    expect(screen.queryByText('Agent 固定组件版本')).not.toBeInTheDocument();
  });
});
