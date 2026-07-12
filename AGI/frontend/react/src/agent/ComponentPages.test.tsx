import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { ComponentCollectionPage } from './ComponentCollectionPage';
import { ComponentDetailPage } from './ComponentDetailPage';
import { getComponentInstance, getComponentType } from './catalog';
import * as registryApi from './registryApi';

vi.mock('./registryApi', () => ({ listRegistryComponents: vi.fn(), createRegistryComponent: vi.fn() }));

beforeEach(() => { vi.mocked(registryApi.listRegistryComponents).mockResolvedValue([]); });

describe('component collection pages', () => {
  it('shows the Prompt library as a Registry-backed collection', () => {
    const onNavigate = vi.fn();
    render(<ComponentCollectionPage componentType="prompt" onNavigate={onNavigate} />);

    expect(screen.getByRole('heading', { name: getComponentType('prompt')!.collectionTitle })).toBeInTheDocument();
    expect(screen.getByText(getComponentInstance('prompt', 'default-chat')!.name)).toBeInTheDocument();
    expect(screen.getByText(getComponentInstance('prompt', 'chinese-writing')!.name)).toBeInTheDocument();
    expect(screen.getByText('系统默认')).toBeInTheDocument();
    expect(screen.getByText('用户创建')).toBeInTheDocument();
    expect(screen.getByText('本地 Registry 已接入')).toBeInTheDocument();
    expect(screen.getByText(/用户草稿可保存/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '新建 Prompt' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('link', { name: '查看 Sophie 默认对话' }));
    expect(onNavigate).toHaveBeenCalledWith('/agent/components/prompt/default-chat');
  });

  it('creates a blank Prompt draft and navigates to its editor', async () => {
    const onNavigate = vi.fn();
    vi.mocked(registryApi.createRegistryComponent).mockResolvedValue({ component_id: 'prompt-new', component_type: 'prompt', origin: 'user', name: '营销助手', config: { content: '', scope: { route: 'chat' } } });
    render(<ComponentCollectionPage componentType="prompt" onNavigate={onNavigate} />);
    fireEvent.click(screen.getByRole('button', { name: '新建 Prompt' }));
    fireEvent.change(screen.getByLabelText('组件名称'), { target: { value: '营销助手' } });
    fireEvent.click(screen.getByRole('button', { name: '创建草稿' }));
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('/agent/components/prompt/prompt-new'));
  });

  it('shows the Skill library title and scope, origin, status, and summary', () => {
    render(<ComponentCollectionPage componentType="skill" onNavigate={vi.fn()} />);

    expect(screen.getByRole('heading', { name: '技能库' })).toBeInTheDocument();
    expect(screen.getByText('每日 AI 新闻')).toBeInTheDocument();
    expect(screen.getByText('系统默认')).toBeInTheDocument();
    expect(screen.getByText('规划中')).toBeInTheDocument();
    expect(screen.getByText('收集并整理每日 AI 动态的规划示例。')).toBeInTheDocument();
  });

  it('shows copied user drafts returned by the real Registry', async () => {
    vi.mocked(registryApi.listRegistryComponents).mockResolvedValue([{ component_id: 'copy-1', component_type: 'prompt', origin: 'user', name: '我的副本', config: { content: 'x' } }]);
    render(<ComponentCollectionPage componentType="prompt" onNavigate={vi.fn()} />);
    expect(await screen.findByText('我的副本')).toBeInTheDocument();
    expect(screen.getByText('草稿')).toBeInTheDocument();
  });

  it('keeps MCP disconnected without connection controls', () => {
    render(<ComponentCollectionPage componentType="mcp" onNavigate={vi.fn()} />);

    expect(screen.getByRole('heading', { name: 'MCP 连接规划' })).toBeInTheDocument();
    expect(screen.getByText('尚未接入')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /连接|测试|发现工具/ })).not.toBeInTheDocument();
  });

  it('shows a real Registry collection for Model', () => {
    render(<ComponentCollectionPage componentType="model" onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: 'Model 目录' })).toBeInTheDocument();
    expect(screen.queryByText('集合页不可用')).not.toBeInTheDocument();
  });
});

describe('unified component details', () => {
  it('shows all required read-only information and future placements', () => {
    render(<ComponentDetailPage componentType="skill" componentId="daily-ai-news" onNavigate={vi.fn()} />);

    for (const label of ['它是什么', '能解决什么问题', '生活化例子', '修改会影响什么', '当前状态', '连接的组件', '结构化配置']) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    for (const dependency of ['Prompt', 'Tool', 'Model', 'Guardrail']) {
      expect(screen.getByText(dependency)).toBeInTheDocument();
    }
    expect(screen.getByText('后续阶段能力')).toBeInTheDocument();
    for (const capability of ['草稿', '测试', '发布', '历史版本', '版本差异', '回滚', '最近运行']) {
      expect(screen.getByText(capability)).toBeInTheDocument();
    }
    for (const forbidden of ['保存草稿', '测试草稿', '发布并应用', '一键回滚']) {
      expect(screen.queryByRole('button', { name: forbidden })).not.toBeInTheDocument();
    }
  });

  it('explains the exact Runtime boundary for disconnected components', () => {
    render(<ComponentDetailPage componentType="mcp" componentId="local-files" onNavigate={vi.fn()} />);
    expect(screen.getByText('尚未接入 Runtime；当前只能阅读规划说明。')).toBeInTheDocument();
  });

  it.each([
    ['prompt', 'default-chat'],
    ['skill', 'daily-ai-news'],
    ['mcp', 'local-files'],
  ])('returns collection-backed %s details to their catalog collection', (componentType, componentId) => {
    const onNavigate = vi.fn();
    render(<ComponentDetailPage componentType={componentType} componentId={componentId} onNavigate={onNavigate} />);
    const link = screen.getByRole('link', { name: /返回.*目录/ });
    expect(link).toHaveAttribute('href', `/agent/components/${componentType}`);
    fireEvent.click(link);
    expect(onNavigate).toHaveBeenCalledWith(`/agent/components/${componentType}`);
  });

  it.each(['model', 'router', 'tool'])('returns non-collection %s details to the Agent center', (componentType) => {
    const onNavigate = vi.fn();
    render(<ComponentDetailPage componentType={componentType} componentId={componentType} onNavigate={onNavigate} />);
    const link = screen.getByRole('link', { name: '返回 Agent 中心' });
    expect(link).toHaveAttribute('href', '/agent');
    fireEvent.click(link);
    expect(onNavigate).toHaveBeenCalledWith('/agent');
  });
});
