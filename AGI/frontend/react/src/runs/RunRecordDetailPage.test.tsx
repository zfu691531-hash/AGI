import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { getRunRecord, resolveToolConfirmation } from '../api/client';
import type { RunRecord } from '../types';
import { RunRecordDetailPage } from './RunRecordDetailPage';

vi.mock('../api/client', () => ({
  getRunRecord: vi.fn(),
  resolveToolConfirmation: vi.fn(),
}));

const record = (runtime: Record<string, unknown>, overrides: Partial<RunRecord> = {}): RunRecord => ({
  message_uuid: 'm1',
  session_uuid: 's1',
  role: 'assistant',
  content: '完成',
  status: 'success',
  created_at: '2026-07-23T10:30:00',
  runtime: { sources: [], steps: [], ...runtime },
  ...overrides,
});

describe('RunRecordDetailPage trace', () => {
  beforeEach(() => {
    vi.mocked(getRunRecord).mockReset();
    vi.mocked(resolveToolConfirmation).mockReset();
  });

  it('connects the original request, route, steps and result', async () => {
    vi.mocked(getRunRecord).mockResolvedValue(record({
      route: 'cloud_search',
      provider: 'qwen',
      steps: [{ skill_name: 'news', title: '检索新闻', status: 'success', duration_ms: 240 }],
    }, {
      request: { message_uuid: 'q1', content: '查一下今天的 AI 新闻', created_at: '2026-07-23T10:29:59' },
      duration_ms: 1260,
    }));

    render(<RunRecordDetailPage messageId="m1" onNavigate={vi.fn()} />);

    expect(await screen.findByText('查一下今天的 AI 新闻')).toBeInTheDocument();
    expect(screen.getByText('选择 联网检索')).toBeInTheDocument();
    expect(screen.getByText('检索新闻')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '结果' })).toBeInTheDocument();
    expect(screen.getByText('运行 ID')).toBeInTheDocument();
    expect(screen.queryByText('Trace ID')).not.toBeInTheDocument();
  });

  it('shows the persisted error, failed step and an actionable next step', async () => {
    const onNavigate = vi.fn();
    vi.mocked(getRunRecord).mockResolvedValue(record({
      route: 'local_tool',
      provider: 'sophie-local',
      error: { type: 'TimeoutError', message: '天气服务超时' },
      steps: [{ skill_name: 'weather', title: '查询天气', status: 'failed', success: false, error_msg: 'provider timeout' }],
    }, { status: 'failed', content: '没有取得天气结果' }));

    render(<RunRecordDetailPage messageId="m1" onNavigate={onNavigate} />);

    expect(await screen.findByRole('heading', { name: '错误与下一步' })).toBeInTheDocument();
    expect(screen.getByText('天气服务超时')).toBeInTheDocument();
    expect(screen.getByText('查询天气：provider timeout')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /检查设置/ }));
    expect(onNavigate).toHaveBeenCalledWith('/settings');
  });

  it('allows a pending run to be resolved from the detail page', async () => {
    vi.mocked(getRunRecord).mockResolvedValue(record({
      route: 'mcp_tool',
      tool_confirmation: { confirmation_id: 'c1', summary: '创建文件夹“验收”', status: 'pending' },
    }, { status: 'pending_confirmation', content: '需要你确认' }));
    vi.mocked(resolveToolConfirmation).mockResolvedValue({
      message_uuid: 'm1',
      session_uuid: 's1',
      answer: '文件夹已创建',
      status: 'success',
      runtime: { route: 'mcp_tool', provider: 'sophie-mcp', sources: [], steps: [] },
    });

    render(<RunRecordDetailPage messageId="m1" onNavigate={vi.fn()} />);
    await userEvent.click(await screen.findByRole('button', { name: '允许这一次' }));

    expect(resolveToolConfirmation).toHaveBeenCalledWith('c1', true);
    expect(await screen.findByText('文件夹已创建')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '这次运行已完成' })).toBeInTheDocument();
  });

  it('shows Agent name and explicit version number', async () => {
    vi.mocked(getRunRecord).mockResolvedValue(record({
      agent_id: 'writing-agent',
      agent_name: '写作助手',
      agent_version_id: 'random-uuid',
      agent_version_number: 7,
      component_versions: { 'writing-prompt': 'prompt-random-uuid' },
    }));
    render(<RunRecordDetailPage messageId="m1" onNavigate={vi.fn()} />);
    expect(await screen.findByRole('heading', { name: 'Agent' })).toBeInTheDocument();
    expect(screen.getByText('写作助手 · v7')).toBeInTheDocument();
    expect(screen.getByText('writing-agent')).toBeInTheDocument();
    expect(screen.getByText('random-uuid')).toBeInTheDocument();
    expect(screen.getByText(/"writing-prompt": "prompt-random-uuid"/)).toBeInTheDocument();
  });

  it('shows Trace V2 provenance, runtime authorization and capability state', async () => {
    vi.mocked(getRunRecord).mockResolvedValue(record({
      context: { version: '2', memory_needed: true, knowledge_needed: true, requires_local_model: false, counts: { memory: 1 }, items: [{ item_id: 'k1', kind: 'knowledge', title: '项目手册', source: 'kb-1', sensitivity: 'private', cloud_allowed: false, score: 0.9 }] },
      memory: { mode: 'quick', recalled: [], granted_categories: ['profile'], graph_hops: 0 },
      knowledge: { citations: [], authorization: { agent_id: 'writing-agent', bound_base_ids: ['kb-1'], eligible_base_ids: ['kb-1'], binding_ids: ['binding-1'], rejected: {} } },
      tool_confirmation: { confirmation_id: 'c1', summary: '创建验收目录', status: 'approved' },
      steps: [{ skill_name: 'create_folder', title: '创建目录', status: 'success' }],
    }));
    render(<RunRecordDetailPage messageId="m1" onNavigate={vi.fn()} />);
    expect(await screen.findByRole('heading', { name: '上下文、授权与能力' })).toBeInTheDocument();
    expect(screen.getByText(/项目手册/)).toBeInTheDocument();
    expect(screen.getByText('通用记忆授权：profile')).toBeInTheDocument();
    expect(screen.getByText('当前 Agent 已绑定 1 个知识库，本轮符合条件 1 个。')).toBeInTheDocument();
    expect(screen.getByText(/已允许：创建验收目录/)).toBeInTheDocument();
  });

  it('shows privacy-safe voice input diagnostics', async () => {
    vi.mocked(getRunRecord).mockResolvedValue(record({ input: {
      type: 'voice_transcript',
      recording_duration_ms: 1800,
      asr_provider: 'whisper.cpp',
      asr_duration_ms: 240,
      refinement_status: 'success',
      was_edited: true,
    } }));
    render(<RunRecordDetailPage messageId="m1" onNavigate={vi.fn()} />);
    expect(await screen.findByRole('heading', { name: '语音输入' })).toBeInTheDocument();
    expect(screen.getByText('1.8 秒')).toBeInTheDocument();
    expect(screen.getByText('whisper.cpp · 240 ms')).toBeInTheDocument();
    expect(screen.getByText('已完成')).toBeInTheDocument();
  });
});
