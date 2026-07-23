import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryBrainPage } from './MemoryBrainPage';

const api = vi.hoisted(() => ({
  listMemories: vi.fn(), listProposals: vi.fn(), getGrants: vi.fn(), getNeuralSnapshot: vi.fn(), bootstrapMemories: vi.fn(),
  createMemory: vi.fn(), updateMemory: vi.fn(), deleteMemory: vi.fn(), hardForgetMemory: vi.fn(), decideProposal: vi.fn(),
  setGrant: vi.fn(), runDream: vi.fn(), acceptDream: vi.fn(), rejectDream: vi.fn(), getOkf: vi.fn(), recallMemories: vi.fn(),
}));
vi.mock('./memoryApi', () => api);

const memory = {
  memory_id: 'm1', user_id: 'u1', scope: 'sophie_global' as const, level: 1, memory_type: 'episodic', title: '汇报偏好', content: '先讲用户价值',
  status: 'active', importance: .8, confidence: .9, revision: 2, source_session_id: 'session-1', source_message_id: 'message-1',
  created_at: '2026-07-20T10:00:00Z', updated_at: '2026-07-22T10:00:00Z', index_state: {},
};

function openMemoryDetail() {
  fireEvent.click(screen.getByRole('button', { name: /汇报偏好/ }));
  return screen.getByLabelText('记忆详情');
}

function openDangerZone() {
  const detail = openMemoryDetail();
  fireEvent.click(within(detail).getByText('删除与遗忘'));
  return detail;
}

describe('MemoryBrainPage management paths', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.listMemories.mockImplementation((_agentId?: string, status = 'active') => Promise.resolve(status === 'active' ? [memory] : []));
    api.listProposals.mockResolvedValue([]);
    api.getGrants.mockResolvedValue([]);
    api.getNeuralSnapshot.mockResolvedValue({ regions: {}, engrams: [], synapses: [] });
    api.hardForgetMemory.mockResolvedValue({ forgotten: true, mode: 'hard' });
    api.deleteMemory.mockResolvedValue({ deleted: true });
    api.updateMemory.mockResolvedValue(memory);
  });

  it('shows source, confidence, update time and revision in memory details', async () => {
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    expect(await screen.findByRole('button', { name: /汇报偏好/ })).toBeInTheDocument();

    const detail = openMemoryDetail();

    expect(within(detail).getByText(/90% · 高置信/)).toHaveTextContent('不代表事实保证');
    expect(within(detail).getByText('来自对话消息')).toBeInTheDocument();
    expect(within(detail).getByText('session-1')).toBeInTheDocument();
    expect(within(detail).getByText('message-1')).toBeInTheDocument();
    expect(within(detail).getByText('第 2 版')).toBeInTheDocument();
    expect(within(detail).getByText(/2026/)).toBeInTheDocument();
  });

  it('requires a typed second confirmation for irreversible hard forget', async () => {
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    await screen.findByRole('button', { name: /汇报偏好/ });
    const detail = openDangerZone();
    fireEvent.click(within(detail).getByRole('button', { name: '彻底遗忘（不可恢复）' }));

    const dialog = screen.getByRole('dialog');
    expect(within(dialog).getByText(/历史修订、向量\/图索引、梦境派生副本与相关神经关系/)).toBeInTheDocument();
    expect(within(dialog).getByText(/原始聊天记录不属于本操作范围/)).toBeInTheDocument();
    const finalButton = within(dialog).getByRole('button', { name: '确认彻底遗忘' });
    expect(finalButton).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText('彻底遗忘确认短语'), { target: { value: '彻底遗忘' } });
    expect(finalButton).toBeEnabled();
    fireEvent.click(finalButton);

    await waitFor(() => expect(api.hardForgetMemory).toHaveBeenCalledWith('m1'));
    expect(await screen.findByRole('status')).toHaveTextContent('正文、修订、索引、派生副本与神经关系已清理');
  });

  it('explains and confirms auditable soft deletion', async () => {
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    await screen.findByRole('button', { name: /汇报偏好/ });
    const detail = openDangerZone();
    fireEvent.click(within(detail).getByRole('button', { name: '删除（保留审计）' }));

    const dialog = screen.getByRole('dialog');
    expect(within(dialog).getByText(/修订历史仍保留用于审计/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: '确认删除并保留审计' }));

    await waitFor(() => expect(api.deleteMemory).toHaveBeenCalledWith('m1'));
  });

  it('keeps an empty page honest and explains the first-use path', async () => {
    api.listMemories.mockResolvedValue([]);
    render(<MemoryBrainPage onNavigate={vi.fn()} />);

    expect(await screen.findByText('还没有正式记忆')).toBeInTheDocument();
    expect(screen.getByText(/系统不会自动填充示例数据/)).toBeInTheDocument();
    expect(screen.getByText(/海马体对应情景\/事件/)).toBeInTheDocument();
    expect(api.bootstrapMemories).not.toHaveBeenCalled();
    expect(api.createMemory).not.toHaveBeenCalled();
  });

  it('searches, filters and sorts the loaded real records', async () => {
    const preference = { ...memory, memory_id: 'm2', memory_type: 'preference', title: '回答语言', content: '使用中文', confidence: .6, updated_at: '2026-07-23T10:00:00Z' };
    api.listMemories.mockImplementation((_agentId?: string, status = 'active') => Promise.resolve(status === 'active' ? [memory, preference] : []));
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    await screen.findByText('回答语言');

    fireEvent.change(screen.getByLabelText('搜索记忆'), { target: { value: '用户价值' } });
    expect(screen.getByText('汇报偏好')).toBeInTheDocument();
    expect(screen.queryByText('回答语言')).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('搜索记忆'), { target: { value: '' } });
    fireEvent.change(screen.getByLabelText('按类型筛选'), { target: { value: 'preference' } });
    expect(screen.getByText('回答语言')).toBeInTheDocument();
    expect(screen.queryByText('汇报偏好')).not.toBeInTheDocument();
  });

  it('edits and disables a memory through supported PATCH fields', async () => {
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    await screen.findByRole('button', { name: /汇报偏好/ });
    const detail = openMemoryDetail();
    fireEvent.click(within(detail).getByRole('button', { name: '编辑' }));
    fireEvent.change(within(detail).getByLabelText('编辑记忆正文'), { target: { value: '先讲结论，再讲用户价值' } });
    fireEvent.click(within(detail).getByRole('button', { name: '保存修改' }));

    await waitFor(() => expect(api.updateMemory).toHaveBeenCalledWith('m1', expect.objectContaining({ content: '先讲结论，再讲用户价值', importance: .8 })));

    fireEvent.click(within(detail).getByRole('button', { name: '停用（停止召回）' }));
    await waitFor(() => expect(api.updateMemory).toHaveBeenCalledWith('m1', { status: 'disabled' }));
  });

  it('renders query anchors, RRF sources, jury votes and rejection reasons inside advanced tools', async () => {
    api.recallMemories.mockResolvedValue({ items: [], trace: {
      mode: 'quick', recalled: [], query_anchor: { intent: 'preference_lookup', entities: ['用户'], relations: ['汇报顺序'] },
      fusion: { method: 'rrf', k: 60, sources: { dense: 3, keyword: 2 } }, candidates: [{ memory_id: 'm1', rrf_score: .03,
        source_ranks: { dense: 1, keyword: 2 }, matched_anchors: ['relation:汇报顺序'], accepted: false,
        jury_votes: { relevance: { approve: true, reason: 'anchor_bound' }, temporal: { approve: false, reason: 'superseded' }, utility: { approve: false, reason: 'not_useful' } },
        rejection_reasons: ['jury_below_two_of_three'],
      }],
    }});
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    await screen.findByRole('button', { name: /汇报偏好/ });
    fireEvent.click(screen.getByText('高级工具与数据迁移'));
    fireEvent.click(screen.getByText('高级：验证一次召回'));
    fireEvent.change(screen.getByLabelText('召回验证问题'), { target: { value: '怎么汇报？' } });
    fireEvent.click(screen.getByRole('button', { name: '验证召回' }));

    expect(await screen.findByText('当前问题锚点')).toBeInTheDocument();
    expect(screen.getByText('dense 3')).toBeInTheDocument();
    expect(screen.getByText(/1\/3 通过/)).toBeInTheDocument();
    expect(screen.getByText(/拒绝原因：jury_below_two_of_three/)).toBeInTheDocument();
  });

  it('uses the brain as a real type navigator and keeps dream writes review-gated', async () => {
    api.runDream.mockResolvedValue({ run_id: 'd1', status: 'review_required', input_count: 4, suggestions: [], neural: {
      replayed_count: 4, feedback_count: 2, dream_plan: { trace: { cluster_count: 2, proposed_edge_count: 3, prevented_all_pairs: 4 } },
    }});
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    await screen.findByRole('button', { name: /汇报偏好/ });
    fireEvent.click(screen.getByRole('button', { name: '脑图浏览' }));
    expect(screen.getByText(/把脑区当成导航/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /海马体实际类型：情景、事件、对话1 条/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '开始一次整理' }));

    expect(await screen.findByText(/未审核的建议不会修改、覆盖或删除任何正式记忆/)).toBeInTheDocument();
    expect(screen.getByText('局部 Cluster').previousSibling).toHaveTextContent('2');
    expect(screen.getByText('证据 Edge').previousSibling).toHaveTextContent('3');
    expect(screen.getByText('反馈信号').previousSibling).toHaveTextContent('2');
  });
});
