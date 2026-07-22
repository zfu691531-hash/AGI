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
  status: 'active', importance: .8, confidence: .9, revision: 1, index_state: {},
};

describe('MemoryBrainPage safety and explainability', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.listMemories.mockResolvedValue([memory]);
    api.listProposals.mockResolvedValue([]);
    api.getGrants.mockResolvedValue([]);
    api.getNeuralSnapshot.mockResolvedValue({ regions: {}, engrams: [], synapses: [] });
    api.hardForgetMemory.mockResolvedValue({ forgotten: true, mode: 'hard' });
    api.deleteMemory.mockResolvedValue({ deleted: true });
  });

  it('shows compatible review status and requires a typed second confirmation for hard forget', async () => {
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    expect(await screen.findByText('已确认')).toHaveAttribute('title', expect.stringContaining('当前事实'));

    fireEvent.click(screen.getByRole('button', { name: '彻底遗忘（不可恢复）' }));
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

  it('keeps soft deletion auditable and labels the consequence', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: '移入已删除（可审计）' }));
    await waitFor(() => expect(api.deleteMemory).toHaveBeenCalledWith('m1'));
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('保留可审计的修订历史'));
  });

  it('keeps an empty memory page read-only until the user explicitly creates a memory', async () => {
    api.listMemories.mockResolvedValue([]);
    render(<MemoryBrainPage onNavigate={vi.fn()} />);

    expect(await screen.findByRole('status')).toHaveTextContent('还没有正式记忆');
    expect(api.bootstrapMemories).not.toHaveBeenCalled();
    expect(api.createMemory).not.toHaveBeenCalled();
  });

  it('renders query anchors, RRF sources, 2/3 jury and rejection reasons only inside advanced inspection', async () => {
    api.recallMemories.mockResolvedValue({ items: [], trace: {
      mode: 'quick', recalled: [], query_anchor: { intent: 'preference_lookup', entities: ['用户'], relations: ['汇报顺序'] },
      fusion: { method: 'rrf', k: 60, sources: { dense: 3, keyword: 2 } }, candidates: [{ memory_id: 'm1', rrf_score: .03,
        source_ranks: { dense: 1, keyword: 2 }, matched_anchors: ['relation:汇报顺序'], accepted: false,
        jury_votes: { relevance: { approve: true, reason: 'anchor_bound' }, temporal: { approve: false, reason: 'superseded' }, utility: { approve: false, reason: 'not_useful' } },
        rejection_reasons: ['jury_below_two_of_three'],
      }],
    }});
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    const summary = screen.getByText('高级可解释召回验证');
    expect(screen.queryByText('当前问题锚点')).not.toBeInTheDocument();
    fireEvent.click(summary);
    fireEvent.change(screen.getByLabelText('召回验证问题'), { target: { value: '怎么汇报？' } });
    fireEvent.click(screen.getByRole('button', { name: '验证召回' }));

    expect(await screen.findByText('当前问题锚点')).toBeInTheDocument();
    expect(screen.getByText('dense 3')).toBeInTheDocument();
    expect(screen.getByText(/1\/3 通过/)).toBeInTheDocument();
    expect(screen.getByText(/拒绝原因：jury_below_two_of_three/)).toBeInTheDocument();
  });

  it('states the dream review boundary and exposes cluster, edge and feedback metrics', async () => {
    api.runDream.mockResolvedValue({ run_id: 'd1', status: 'review_required', input_count: 4, suggestions: [], neural: {
      replayed_count: 4, feedback_count: 2, dream_plan: { trace: { cluster_count: 2, proposed_edge_count: 3, prevented_all_pairs: 4 } },
    }});
    render(<MemoryBrainPage onNavigate={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: '开始一次梦境整理' }));
    expect(await screen.findByText(/未审核的建议不会修改、覆盖或删除任何正式记忆/)).toBeInTheDocument();
    expect(screen.getByText('局部 Cluster').previousSibling).toHaveTextContent('2');
    expect(screen.getByText('证据 Edge').previousSibling).toHaveTextContent('3');
    expect(screen.getByText('反馈信号').previousSibling).toHaveTextContent('2');
  });
});
