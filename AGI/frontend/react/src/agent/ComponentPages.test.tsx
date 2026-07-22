import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { ComponentCollectionPage } from './ComponentCollectionPage';
import { ComponentDetailPage } from './ComponentDetailPage';
import { getComponentInstance, getComponentType } from './catalog';
import * as registryApi from './registryApi';

vi.mock('./registryApi', () => ({ listRegistryComponents: vi.fn(), listRegistryVersions: vi.fn(), createRegistryComponent: vi.fn() }));

beforeEach(() => { vi.mocked(registryApi.listRegistryComponents).mockResolvedValue([]); vi.mocked(registryApi.listRegistryVersions).mockResolvedValue([]); });

describe('component collection pages', () => {
  it('shows the Prompt library as a Registry-backed collection', () => {
    const onNavigate = vi.fn();
    render(<ComponentCollectionPage componentType="prompt" onNavigate={onNavigate} />);

    expect(screen.getByRole('heading', { name: getComponentType('prompt')!.collectionTitle })).toBeInTheDocument();
    expect(screen.getByText(getComponentInstance('prompt', 'default-chat')!.name)).toBeInTheDocument();
    expect(screen.getByText(getComponentInstance('prompt', 'chinese-writing')!.name)).toBeInTheDocument();
    expect(screen.getAllByText('SOPHIE BUILT-IN').length).toBeGreaterThan(0);
    expect(screen.getByText('MY COMPONENT')).toBeInTheDocument();
    expect(screen.getByText(/可保存、测试、发布/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '新建 Prompt' })).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('button', { name: '查看能力' })[0]);
    expect(onNavigate).toHaveBeenCalledWith('/components/prompt/default-chat');
  });

  it('creates a blank Prompt draft and navigates to its editor', async () => {
    const onNavigate = vi.fn();
    vi.mocked(registryApi.createRegistryComponent).mockResolvedValue({ component_id: 'prompt-new', component_type: 'prompt', origin: 'user', name: '营销助手', config: { content: '', scope: { route: 'chat' } } });
    render(<ComponentCollectionPage componentType="prompt" onNavigate={onNavigate} />);
    fireEvent.click(screen.getByRole('button', { name: '新建 Prompt' }));
    fireEvent.change(screen.getByLabelText('组件名称'), { target: { value: '营销助手' } });
    fireEvent.click(screen.getByRole('button', { name: '创建草稿' }));
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('/components/prompt/prompt-new'));
  });

  it('shows the Skill library title and scope, origin, status, and summary', () => {
    render(<ComponentCollectionPage componentType="skill" onNavigate={vi.fn()} />);

    expect(screen.getByRole('heading', { name: '技能中心' })).toBeInTheDocument();
    expect(screen.getByText('安全计算器')).toBeInTheDocument();
    expect(screen.getByText('新闻检索')).toBeInTheDocument();
    expect(screen.getAllByText('内置可用').length).toBeGreaterThan(0);
  });

  it('shows copied user drafts returned by the real Registry', async () => {
    vi.mocked(registryApi.listRegistryComponents).mockResolvedValue([{ component_id: 'copy-1', component_type: 'prompt', origin: 'user', name: '我的副本', config: { content: 'x' } }]);
    render(<ComponentCollectionPage componentType="prompt" onNavigate={vi.fn()} />);
    expect(await screen.findByText('我的副本')).toBeInTheDocument();
    expect(screen.getByText('草稿')).toBeInTheDocument();
  });

  it('shows the usable local-files MCP and its discovered tools', () => {
    render(<ComponentCollectionPage componentType="mcp" onNavigate={vi.fn()} />);

    expect(screen.getByRole('heading', { name: 'MCP 连接' })).toBeInTheDocument();
    expect(screen.getByText('本地文件')).toBeInTheDocument();
    expect(screen.getByText(/通过真实 MCP stdio/)).toBeInTheDocument();
    expect(screen.getByText('Git 仓库只读')).toBeInTheDocument();
    expect(screen.getByText('git_status')).toBeInTheDocument();
  });

  it('shows a real Registry collection for Model', () => {
    render(<ComponentCollectionPage componentType="model" onNavigate={vi.fn()} />);
    expect(screen.getByRole('heading', { name: 'Model 目录' })).toBeInTheDocument();
    expect(screen.queryByText('集合页不可用')).not.toBeInTheDocument();
  });
});

describe('unified component details', () => {
  it('shows all required read-only information and future placements', () => {
    render(<ComponentDetailPage componentType="skill" componentId="calculator" onNavigate={vi.fn()} />);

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

  it('shows the exact runtime boundary for the connected MCP component', () => {
    render(<ComponentDetailPage componentType="mcp" componentId="local-files-mcp" onNavigate={vi.fn()} />);
    expect(screen.getByText('已接入（只读）')).toBeInTheDocument();
  });

  it.each([
    ['prompt', 'default-chat'],
    ['skill', 'calculator'],
    ['mcp', 'local-files-mcp'],
  ])('returns collection-backed %s details to their catalog collection', (componentType, componentId) => {
    const onNavigate = vi.fn();
    render(<ComponentDetailPage componentType={componentType} componentId={componentId} onNavigate={onNavigate} />);
    const link = screen.getByRole('link', { name: /返回.*目录/ });
    expect(link).toHaveAttribute('href', `/components/${componentType}`);
    fireEvent.click(link);
    expect(onNavigate).toHaveBeenCalledWith(`/components/${componentType}`);
  });

  it.each(['model', 'router'])('returns non-collection %s details to the component library', (componentType) => {
    const onNavigate = vi.fn();
    render(<ComponentDetailPage componentType={componentType} componentId={componentType} onNavigate={onNavigate} />);
    const link = screen.getByRole('link', { name: '返回组件库' });
    expect(link).toHaveAttribute('href', '/components');
    fireEvent.click(link);
    expect(onNavigate).toHaveBeenCalledWith('/components');
  });
});
