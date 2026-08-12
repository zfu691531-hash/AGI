import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { RegistryComponentPage } from './RegistryComponentPage';
import * as api from './registryApi';

vi.mock('./registryApi', () => ({
  getRegistryComponent: vi.fn(), saveRegistryDraft: vi.fn(), testRegistryDraft: vi.fn(), listRegistryTestRuns: vi.fn(), publishRegistryComponent: vi.fn(), copyRegistryComponent: vi.fn(),
}));

const userPrompt = { component_id: 'chinese-writing', component_type: 'prompt', origin: 'user', name: '我的中文写作助手', config: { content: '清晰表达', scope: { route: 'chat' } } } as const;

describe('RegistryComponentPage', () => {
  beforeEach(() => {
    vi.mocked(api.getRegistryComponent).mockResolvedValue(userPrompt);
    vi.mocked(api.saveRegistryDraft).mockResolvedValue(userPrompt);
    vi.mocked(api.testRegistryDraft).mockResolvedValue({ ok: true, mode: 'safe' });
    vi.mocked(api.listRegistryTestRuns).mockResolvedValue([{ test_id: 't1', component_id: 'chinese-writing', status: 'passed', result: { ok: true, mode: 'safe' } }]);
    vi.mocked(api.publishRegistryComponent).mockResolvedValue({ applied: true, snapshot: { snapshot_id: 's1', components: [userPrompt] }, version: { ...userPrompt, version_id: 'v1', version_number: 1 } });
  });

  it('saves, safely tests, and publishes a user Prompt', async () => {
    render(<RegistryComponentPage componentType="prompt" componentId="chinese-writing" onNavigate={vi.fn()} />);
    const editor = await screen.findByLabelText('Prompt 内容');
    fireEvent.change(editor, { target: { value: '更简洁' } });
    fireEvent.click(screen.getByRole('button', { name: '保存草稿' }));
    await waitFor(() => expect(api.saveRegistryDraft).toHaveBeenCalled());
    fireEvent.click(screen.getByRole('button', { name: '测试草稿' }));
    expect(await screen.findByText('安全测试通过')).toBeInTheDocument();
    expect(await screen.findByText('最近测试：通过 · safe')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '发布并应用' }));
    expect(await screen.findByText('已发布并应用 · 快照 s1')).toBeInTheDocument();
  });

  it('does not claim publication when runtime load fails', async () => {
    vi.mocked(api.publishRegistryComponent).mockRejectedValue(new Error('runtime_load_failed'));
    render(<RegistryComponentPage componentType="prompt" componentId="chinese-writing" onNavigate={vi.fn()} />);
    await screen.findByLabelText('Prompt 内容');
    fireEvent.click(screen.getByRole('button', { name: '发布并应用' }));
    expect(await screen.findByText('未应用：runtime_load_failed')).toBeInTheDocument();
  });

  it('saves and safely tests the current editor content before publishing it', async () => {
    const calls: string[] = [];
    vi.mocked(api.saveRegistryDraft).mockImplementation(async value => { calls.push(`save:${String(value.config.content)}`); return value; });
    vi.mocked(api.testRegistryDraft).mockImplementation(async () => { calls.push('test'); return { ok: true, mode: 'safe' }; });
    vi.mocked(api.publishRegistryComponent).mockImplementation(async () => { calls.push('publish'); return { applied: true, snapshot: { snapshot_id: 'current', components: [] } }; });
    render(<RegistryComponentPage componentType="prompt" componentId="chinese-writing" onNavigate={vi.fn()} />);
    fireEvent.change(await screen.findByLabelText('Prompt 内容'), { target: { value: '使用当前编辑内容' } });

    fireEvent.click(screen.getByRole('button', { name: '发布并应用' }));

    await waitFor(() => expect(calls).toEqual(['save:使用当前编辑内容', 'test', 'publish']));
  });

  it('copies a system component into a user draft', async () => {
    vi.mocked(api.getRegistryComponent).mockResolvedValue({ ...userPrompt, component_id: 'default-chat', origin: 'system' });
    vi.mocked(api.copyRegistryComponent).mockResolvedValue(userPrompt);
    const onNavigate = vi.fn();
    render(<RegistryComponentPage componentType="prompt" componentId="default-chat" onNavigate={onNavigate} />);
    expect(await screen.findByRole('heading', { name: '结构化配置' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '修改会影响什么' })).toBeInTheDocument();
    expect(screen.getByText(/system text|清晰表达/)).toBeInTheDocument();
    fireEvent.click(await screen.findByRole('button', { name: '复制为新版本' }));
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('/components/prompt/chinese-writing'));
  });

  it('keeps Trace and Storage as complete read-only status pages', async () => {
    vi.mocked(api.getRegistryComponent).mockResolvedValue({ component_id: 'trace', component_type: 'trace', origin: 'system', name: 'Trace 状态', config: { asset_ref: 'message-metadata' } });
    render(<RegistryComponentPage componentType="trace" componentId="trace" onNavigate={vi.fn()} />);
    expect(await screen.findByRole('heading', { name: '结构化配置' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '复制为新版本' })).not.toBeInTheDocument();
  });

  it('edits a bounded desktop Skill without exposing arbitrary code execution', async () => {
    const desktopSkill = {
      component_id: 'my-desktop-skill', component_type: 'skill', origin: 'user', name: '我的桌面技能',
      config: { kind: 'desktop_automation', implementation_ref: 'desktop_browser_search', description: '搜索', triggers: ['搜索{query}'], procedure: ['打开浏览器搜索 {query}'], confirmation_policy: 'sensitive_only', enabled: true, steps: [] },
    } as const;
    vi.mocked(api.getRegistryComponent).mockResolvedValue(desktopSkill);
    vi.mocked(api.saveRegistryDraft).mockImplementation(async value => value);

    render(<RegistryComponentPage componentType="skill" componentId="my-desktop-skill" onNavigate={vi.fn()} />);

    expect(await screen.findByRole('combobox', { name: 'Skill 类型' })).toHaveValue('desktop_automation');
    expect(screen.getByRole('combobox', { name: '桌面能力' })).toHaveValue('desktop_browser_search');
    fireEvent.change(screen.getByLabelText('触发说法'), { target: { value: '帮我查{query}\n搜索一下{query}' } });
    fireEvent.click(screen.getByRole('button', { name: '保存草稿' }));

    await waitFor(() => expect(api.saveRegistryDraft).toHaveBeenCalledWith(expect.objectContaining({
      component_type: 'skill',
      config: expect.objectContaining({ triggers: ['帮我查{query}', '搜索一下{query}'] }),
    })));
    expect(screen.queryByLabelText('脚本')).not.toBeInTheDocument();
  });
});
