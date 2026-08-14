import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { SettingsWorkbench } from './SettingsWorkbench';

const api = vi.hoisted(() => ({
  getCapabilities: vi.fn(),
  getSophieDiagnostics: vi.fn(),
  getSophieSettings: vi.fn(),
  listModelProviders: vi.fn(),
  saveModelProvider: vi.fn(),
  saveSophieSettings: vi.fn(),
  testModelProvider: vi.fn(),
}));
const registryApi = vi.hoisted(() => ({ listRegistryComponents: vi.fn() }));

vi.mock('../api/client', () => api);
vi.mock('../agent/registryApi', () => registryApi);

const qwenProvider = {
  id: 'qwen' as const,
  label: 'Qwen / DashScope',
  description: '用于云端对话、嵌入与绘图能力。',
  base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
  model: 'qwen3-max',
  editable: true,
  testable: true,
  api_key_supported: true,
  api_key_configured: true,
  api_key_hint: '••••••••',
  credential_source: 'project_env' as const,
  process_managed_fields: [],
  storage_location: '项目根目录 .env（仅本机，文件权限 600）',
  effective_scope: '新建客户端；后端重启后生效',
  restart_required: false,
};

describe('SettingsWorkbench', () => {
  beforeEach(() => {
    Object.values(api).forEach((mock) => mock.mockReset());
    registryApi.listRegistryComponents.mockReset();
    api.getSophieSettings.mockResolvedValue({
      settings: {
        answer_density: 'balanced',
        network_policy: 'ask_when_realtime',
        location_access: 'ask',
        desktop_permission_mode: 'unset',
        notifications: 'off',
        data_retention: 'standard',
      },
      source: 'persisted',
      capabilities: {
        answer_density: { status: 'planned', message: '偏好已保存，回答组织能力尚未接入。' },
        network_policy: { status: 'planned', message: '偏好已保存，联网确认能力尚未接入。' },
        desktop_permission_mode: { status: 'active', message: '已接入 Runtime。' },
        notifications: { status: 'planned', message: '通知尚未接入。' },
        data_retention: { status: 'planned', message: '清理尚未接入。' },
      },
    });
    api.listModelProviders.mockResolvedValue([qwenProvider]);
    api.getCapabilities.mockResolvedValue({
      chat: { enabled: true, status: 'available', provider: 'qwen/ollama' },
      agents: { enabled: true, status: 'available', provider: 'registry/mysql' },
      knowledge: { enabled: true, status: 'available', provider: 'milvus/ollama' },
      memory: { enabled: true, status: 'available', provider: 'redis/milvus/neo4j' },
      datasets: { enabled: true, status: 'partial', provider: 'mysql/minio', reason: '训练执行器尚未接入。' },
      hermes_desktop: { enabled: false, status: 'disabled', provider: 'hermes-agent/cua', reason: 'Hermes 已关闭。' },
      automation: { enabled: true, status: 'partial', provider: 'mysql/task-scheduler', reason: '定时任务已接入；事件触发尚未接入。' },
      credentials: { enabled: true, status: 'partial', provider: 'macos-keychain', reason: '模型密钥已接入 Keychain。' },
      office_connectors: { enabled: false, status: 'planned', provider: 'none', reason: '办公连接尚未接入。' },
      voice: { enabled: true, provider: 'macos' },
      realtime_voice: { enabled: false, reason: '需要 LiveKit。' },
      drawing: { enabled: false, reason: '未启用。' },
    });
    api.getSophieDiagnostics.mockResolvedValue({
      status: {
        backend: { active: true },
        runtime_log: { active: true, path: '/redacted', event_count: 2 },
        voice_listener: { active: false, microphone_active: false },
      },
      events: [],
    });
    registryApi.listRegistryComponents.mockResolvedValue([]);
  });

  it('shows runtime readiness separately from planned capabilities', async () => {
    render(<SettingsWorkbench onNavigate={vi.fn()} />);

    fireEvent.click(await screen.findByRole('button', { name: /运行与诊断/ }));

    expect(await screen.findByText('核心能力自检')).toBeInTheDocument();
    expect(screen.getByText('知识库')).toBeInTheDocument();
    expect(screen.getByText('训练执行器尚未接入。')).toBeInTheDocument();
    expect(screen.getByText('定时任务已接入；事件触发尚未接入。')).toBeInTheDocument();
    expect(screen.getByText('模型密钥已接入 Keychain。')).toBeInTheDocument();
  });

  it('shows masked credential state and only reveals the newly typed value', async () => {
    render(<SettingsWorkbench onNavigate={vi.fn()} />);

    const keyInput = await screen.findByLabelText('Qwen / DashScope API 密钥');
    expect(keyInput).toHaveAttribute('type', 'password');
    expect(keyInput).toHaveAttribute('placeholder', '••••••••');
    expect(screen.getByText(/保存后不可读取原值/)).toBeInTheDocument();

    fireEvent.change(keyInput, { target: { value: 'sk-new-local-value' } });
    fireEvent.click(screen.getByRole('button', { name: '显示本次输入的密钥' }));
    expect(keyInput).toHaveAttribute('type', 'text');
    expect(keyInput).toHaveValue('sk-new-local-value');
  });

  it('tests the current form through the real provider contract without rendering the secret', async () => {
    api.testModelProvider.mockResolvedValue({
      provider_id: 'qwen',
      ok: true,
      code: 'connected',
      message: '连接成功，服务已接受当前配置。',
      duration_ms: 18,
    });
    render(<SettingsWorkbench onNavigate={vi.fn()} />);
    const keyInput = await screen.findByLabelText('Qwen / DashScope API 密钥');
    fireEvent.change(keyInput, { target: { value: 'sk-test-secret' } });

    fireEvent.click(screen.getByRole('button', { name: '测试连接' }));

    expect(await screen.findByText(/连接成功/)).toBeInTheDocument();
    expect(api.testModelProvider).toHaveBeenCalledWith('qwen', expect.objectContaining({ api_key: 'sk-test-secret' }));
    expect(screen.queryByText('sk-test-secret')).not.toBeInTheDocument();
  });

  it('requires an explicit second action before clearing a stored key', async () => {
    api.saveModelProvider.mockResolvedValue({ ...qwenProvider, api_key_configured: false, api_key_hint: null, restart_required: true });
    render(<SettingsWorkbench onNavigate={vi.fn()} />);
    await screen.findByLabelText('Qwen / DashScope API 密钥');

    fireEvent.click(screen.getByRole('button', { name: '清除密钥' }));
    expect(screen.getByText('确定清除？')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '确认' }));

    await waitFor(() => expect(api.saveModelProvider).toHaveBeenCalledWith('qwen', {
      base_url: qwenProvider.base_url,
      model: qwenProvider.model,
      api_key_action: 'clear',
    }));
    expect(await screen.findByText(/密钥已清除/)).toBeInTheDocument();
  });

  it('labels planned preferences instead of presenting them as active runtime behavior', async () => {
    render(<SettingsWorkbench onNavigate={vi.fn()} />);
    await screen.findByText('模型与 API 密钥');

    fireEvent.click(screen.getByRole('button', { name: /运行与诊断/ }));

    expect(await screen.findAllByText('规划中')).not.toHaveLength(0);
    expect(screen.getByText('偏好已保存，回答组织能力尚未接入。')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '保存个人设置' })).toBeDisabled();
  });
});
