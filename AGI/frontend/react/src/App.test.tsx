import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import App from './App';

const api = vi.hoisted(() => ({
  listSessions: vi.fn(), createSession: vi.fn(), listMessages: vi.fn(), getMessage: vi.fn(), streamChat: vi.fn(), getSophieSettings: vi.fn(), getCapabilities: vi.fn(),
  getSophieDiagnostics: vi.fn(), listModelProviders: vi.fn(), saveModelProvider: vi.fn(), saveSophieSettings: vi.fn(), testModelProvider: vi.fn(),
}));
const agentApi = vi.hoisted(() => ({ listAgents: vi.fn() }));

vi.mock('./api/client', () => api);
vi.mock('./agent/agentApi', () => agentApi);

describe('focused Sophie app', () => {
  beforeEach(() => {
    window.history.replaceState({}, '', '/');
    Object.values(api).forEach((mock) => mock.mockReset());
    api.listSessions.mockResolvedValue([]);
    api.createSession.mockResolvedValue({ session_uuid: 's1', title: '新对话' });
    api.listMessages.mockResolvedValue([]);
    api.getMessage.mockResolvedValue({ message_uuid: 'assistant-1', session_uuid: 's1', role: 'assistant', content: '你好', runtime: { sources: [], steps: [], postprocessing: { status: 'completed', memory: 'completed' } } });
    api.getSophieSettings.mockResolvedValue({ settings: { location_access: 'ask' }, source: 'fallback', capabilities: {} });
    api.getCapabilities.mockResolvedValue({ voice: { enabled: true, input_enabled: true }, realtime_voice: { enabled: true } });
    api.streamChat.mockImplementation(async (_body, onEvent) => {
      onEvent('message_start', { route: 'cloud_fast', provider: 'deepseek', model: 'chat' });
      onEvent('content', { content: '你好' });
      onEvent('message_end', { answer: '你好', route: 'cloud_fast', duration_ms: 10 });
      return { terminalEvent: 'message_end' };
    });
    agentApi.listAgents.mockReset();
    agentApi.listAgents.mockResolvedValue([
      { agent_id: 'writing-agent', name: '写作助手', description: '', avatar: '', status: 'published', current_version_id: 'agent-v1' },
      { agent_id: 'draft-agent', name: '草稿助手', description: '', avatar: '', status: 'draft', current_version_id: null },
    ]);
  });

  it('navigates to Agent and back to the shared chat shell', async () => {
    window.history.replaceState({}, '', '/');
    render(<App />);

    fireEvent.click(await screen.findByRole('link', { name: 'Agent' }));
    expect(await screen.findByRole('heading', { name: '设计 Sophie 的子 Agent' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('link', { name: '对话' }));
    expect(screen.getByPlaceholderText('给 Sophie 发送消息')).toBeInTheDocument();
  });

  it('preserves an unsent chat draft while visiting Agent', async () => {
    render(<App />);
    const composer = await screen.findByPlaceholderText('给 Sophie 发送消息');
    fireEvent.change(composer, { target: { value: '返回后仍要保留的草稿' } });

    fireEvent.click(screen.getByRole('link', { name: 'Agent' }));
    expect(await screen.findByRole('heading', { name: '设计 Sophie 的子 Agent' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('link', { name: '对话' }));

    expect(screen.getByPlaceholderText('给 Sophie 发送消息')).toHaveValue('返回后仍要保留的草稿');
  });

  it('uses the continuous C2 layout without session navigation', async () => {
    const { container } = render(<App />);

    expect(await screen.findByPlaceholderText('给 Sophie 发送消息')).toBeInTheDocument();
    expect(container.querySelector('.continuous-app')).toBeInTheDocument();
    expect(container.querySelector('.sophie-topbar')).toBeInTheDocument();
    expect(container.querySelector('.conversation-column')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: '对话控制' })).toBeInTheDocument();
    expect(container.querySelector('.continuous-composer')).toBeInTheDocument();
    expect(screen.getByText('云端优先 · 鉴权信息在本地脱敏')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /对话设置/ })).toHaveAttribute('aria-expanded', 'false');
    expect(container.querySelector('.sophie-sidebar')).not.toBeInTheDocument();
    expect(container.querySelector('.pending-nav')).not.toBeInTheDocument();
    expect(container.querySelector('.new-chat-button')).not.toBeInTheDocument();
  });

  it('opens directly into chat without login controls', async () => {
    render(<App />);
    expect(await screen.findByPlaceholderText('给 Sophie 发送消息')).toBeInTheDocument();
    expect(screen.queryByText('登录')).not.toBeInTheDocument();
    expect(screen.queryByText('注册')).not.toBeInTheDocument();
    expect(screen.queryByText('退出登录')).not.toBeInTheDocument();
    expect(screen.queryByText('新对话')).not.toBeInTheDocument();
    expect(screen.queryByText('最近对话')).not.toBeInTheDocument();
  });

  it('restores the active session without user action', async () => {
    api.listSessions.mockResolvedValueOnce([{ session_uuid: 'existing', title: '旧会话' }]);
    api.listMessages.mockResolvedValueOnce([
      { message_uuid: 'm1', session_uuid: 'existing', role: 'assistant', content: '欢迎回来' },
    ]);

    render(<App />);

    expect(await screen.findByText('欢迎回来')).toBeInTheDocument();
    expect(api.listMessages).toHaveBeenCalledWith('existing');
    expect(api.createSession).not.toHaveBeenCalled();
  });

  it('restores the Agent bound to the active session', async () => {
    api.listSessions.mockResolvedValueOnce([{ session_uuid: 'existing', title: '旧会话', agent_id: 'writing-agent' }]);
    render(<App />);
    await waitFor(() => expect(screen.getByRole('combobox', { name: '选择 Agent' })).toHaveValue('writing-agent'));
  });

  it('shows an Agent suggestion without silently changing the current Agent', async () => {
    api.streamChat.mockImplementationOnce(async (_body, onEvent) => {
      onEvent('agent_suggestion', { agent_id: 'writing-agent', reason: '适合润色' });
      onEvent('message_end', { answer: '仍由 Sophie 回答' });
      return { terminalEvent: 'message_end' };
    });
    render(<App />);
    fireEvent.change(await screen.findByPlaceholderText('给 Sophie 发送消息'), { target: { value: '润色这段文字' } });
    fireEvent.click(screen.getByRole('button', { name: '发送' }));
    expect(await screen.findByRole('complementary', { name: 'Agent 建议' })).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: '选择 Agent' })).toHaveValue('');
    fireEvent.click(screen.getByRole('button', { name: '使用此 Agent' }));
    expect(screen.getByRole('combobox', { name: '选择 Agent' })).toHaveValue('writing-agent');
  });

  it('disables unavailable voice entry points with an explicit reason', async () => {
    api.getCapabilities.mockResolvedValueOnce({
      voice: { enabled: false, input_enabled: false, reason: '缺少离线转写模型' },
      realtime_voice: { enabled: false, reason: 'LiveKit 或流式模型未就绪' },
    });
    render(<App />);
    expect(await screen.findByText('实时语音不可用：LiveKit 或流式模型未就绪')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /实时语音通话/ })).toBeDisabled();
    expect(screen.getByRole('button', { name: '开始录音' })).toBeDisabled();
  });

  it('waits for session discovery and history before sending into the existing session', async () => {
    let resolveSessions!: (sessions: Array<{ session_uuid: string }>) => void;
    let resolveMessages!: (messages: Array<{ message_uuid: string; session_uuid: string; role: string; content: string }>) => void;
    api.listSessions.mockReturnValueOnce(new Promise((resolve) => { resolveSessions = resolve; }));
    api.listMessages.mockReturnValueOnce(new Promise((resolve) => { resolveMessages = resolve; }));

    render(<App />);
    const input = screen.getByPlaceholderText('给 Sophie 发送消息');
    fireEvent.change(input, { target: { value: '继续聊' } });

    expect(screen.getByRole('button', { name: '发送' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: '发送' }));
    expect(api.createSession).not.toHaveBeenCalled();

    resolveSessions([{ session_uuid: 'existing' }]);
    await waitFor(() => expect(api.listMessages).toHaveBeenCalledWith('existing'));
    expect(screen.getByRole('button', { name: '发送' })).toBeDisabled();

    resolveMessages([{ message_uuid: 'old', session_uuid: 'existing', role: 'assistant', content: '历史消息' }]);
    await waitFor(() => expect(screen.getByRole('button', { name: '发送' })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: '发送' }));

    expect(await screen.findByText('历史消息')).toBeInTheDocument();
    expect(await screen.findAllByText('继续聊')).toHaveLength(1);
    expect(api.createSession).not.toHaveBeenCalled();
    expect(api.streamChat).toHaveBeenCalledWith(expect.objectContaining({ session_uuid: 'existing' }), expect.any(Function));
  });

  it('keeps the composer usable when initial sessions fail', async () => {
    api.listSessions.mockRejectedValueOnce(new Error('会话加载失败'));
    render(<App />);
    expect(await screen.findByText('会话加载失败')).toBeInTheDocument();
    expect(screen.getByText('本地运行不可用')).toBeVisible();
    expect(screen.queryByText('本地运行中')).not.toBeInTheDocument();
    expect(screen.getByPlaceholderText('给 Sophie 发送消息')).toBeEnabled();
  });

  it('stops loading after message_end', async () => {
    render(<App />);
    const input = await screen.findByPlaceholderText('给 Sophie 发送消息');
    fireEvent.change(input, { target: { value: '你好' } });
    fireEvent.click(screen.getByRole('button', { name: '发送' }));

    expect(await screen.findAllByText('你好')).toHaveLength(2);
    fireEvent.change(input, { target: { value: '再问一次' } });
    await waitFor(() => expect(screen.getByRole('button', { name: '发送' })).toBeEnabled());
    expect(screen.getByText('云端处理 · 10ms')).toBeInTheDocument();
  });

  it('unlocks the composer while memory review continues in the background', async () => {
    api.streamChat.mockImplementationOnce(async (_body, onEvent) => {
      onEvent('content', { content: '回答已经完成' });
      onEvent('message_end', {
        message_uuid: 'assistant-1',
        answer: '回答已经完成',
        route: 'cloud_fast',
        duration_ms: 15,
        postprocessing: { status: 'queued', memory: 'queued' },
      });
      return { terminalEvent: 'message_end' };
    });
    render(<App />);
    const input = await screen.findByPlaceholderText('给 Sophie 发送消息');
    fireEvent.change(input, { target: { value: '开始' } });
    fireEvent.click(screen.getByRole('button', { name: '发送' }));

    expect(await screen.findByText('回答已经完成')).toBeInTheDocument();
    expect(screen.getByText('正在后台整理记忆，不影响继续对话')).toBeInTheDocument();
    fireEvent.change(input, { target: { value: '下一条消息' } });
    await waitFor(() => expect(screen.getByRole('button', { name: '发送' })).toBeEnabled());
    expect(screen.queryByRole('button', { name: '取消运行' })).not.toBeInTheDocument();
  });

  it('retries denied location once without duplicating the user message', async () => {
    api.streamChat
      .mockImplementationOnce(async (_body, onEvent) => {
        onEvent('location_required', { message: '需要定位' });
        return { terminalEvent: 'eof' };
      })
      .mockImplementationOnce(async (body, onEvent) => {
        expect(body.location_denied).toBe(true);
        onEvent('message_end', { answer: '请告诉我城市', route: 'weather_tool' });
        return { terminalEvent: 'message_end' };
      });
    Object.defineProperty(navigator, 'geolocation', { value: { getCurrentPosition: (_ok: unknown, denied: (error: Error) => void) => denied(new Error('denied')) }, configurable: true });

    render(<App />);
    const input = await screen.findByPlaceholderText('给 Sophie 发送消息');
    fireEvent.change(input, { target: { value: '今天天气怎么样' } });
    fireEvent.click(screen.getByRole('button', { name: '发送' }));

    expect(await screen.findByText('请告诉我城市')).toBeInTheDocument();
    expect(screen.getAllByText('今天天气怎么样')).toHaveLength(1);
    expect(api.streamChat).toHaveBeenCalledTimes(2);
  });

  it('changes the current-session agent without creating a session or resending', async () => {
    api.listSessions.mockResolvedValueOnce([{ session_uuid: 'existing', title: '已有会话' }]);
    render(<App />);

    fireEvent.change(await screen.findByRole('combobox', { name: '选择 Agent' }), { target: { value: 'writing-agent' } });

    expect(await screen.findByText('已切换到 写作助手，后续消息使用该 Agent。')).toBeInTheDocument();
    expect(api.createSession).not.toHaveBeenCalled();
    expect(api.streamChat).not.toHaveBeenCalled();
  });

  it('keeps the selected agent on a location retry', async () => {
    api.streamChat
      .mockImplementationOnce(async (body, onEvent) => {
        expect(body.agent_id).toBe('writing-agent');
        onEvent('location_required', { message: '需要定位' });
        return { terminalEvent: 'eof' };
      })
      .mockImplementationOnce(async (body, onEvent) => {
        expect(body).toMatchObject({ agent_id: 'writing-agent', location_denied: true });
        onEvent('message_end', { answer: '请告诉我城市', route: 'weather_tool' });
        return { terminalEvent: 'message_end' };
      });
    Object.defineProperty(navigator, 'geolocation', { value: { getCurrentPosition: (_ok: unknown, denied: (error: Error) => void) => denied(new Error('denied')) }, configurable: true });
    render(<App />);
    fireEvent.change(await screen.findByRole('combobox', { name: '选择 Agent' }), { target: { value: 'writing-agent' } });
    const input = screen.getByPlaceholderText('给 Sophie 发送消息');
    fireEvent.change(input, { target: { value: '今天天气怎么样' } });
    fireEvent.click(screen.getByRole('button', { name: '发送' }));

    expect(await screen.findByText('请告诉我城市')).toBeInTheDocument();
    expect(api.streamChat).toHaveBeenCalledTimes(2);
  });

  it('keeps default Sophie chat usable when the Agent catalog fails', async () => {
    agentApi.listAgents.mockRejectedValueOnce(new Error('Agent 列表不可用'));
    render(<App />);
    expect(await screen.findByRole('option', { name: '默认 Sophie' })).toBeInTheDocument();
    const input = screen.getByPlaceholderText('给 Sophie 发送消息');
    fireEvent.change(input, { target: { value: '继续聊天' } });
    fireEvent.click(screen.getByRole('button', { name: '发送' }));
    await waitFor(() => expect(api.streamChat).toHaveBeenCalledWith(expect.not.objectContaining({ agent_id: expect.anything() }), expect.any(Function)));
  });

  it('keeps the selected agent on a successful location retry', async () => {
    api.streamChat
      .mockImplementationOnce(async (_body, onEvent) => { onEvent('location_required', {}); return { terminalEvent: 'eof' }; })
      .mockImplementationOnce(async (body, onEvent) => {
        expect(body).toMatchObject({ agent_id: 'writing-agent', latitude: 31.2, longitude: 121.5 });
        onEvent('message_end', { answer: '晴天' }); return { terminalEvent: 'message_end' };
      });
    Object.defineProperty(navigator, 'geolocation', { value: { getCurrentPosition: (ok: (position: unknown) => void) => ok({ coords: { latitude: 31.2, longitude: 121.5 } }) }, configurable: true });
    render(<App />);
    fireEvent.change(await screen.findByRole('combobox', { name: '选择 Agent' }), { target: { value: 'writing-agent' } });
    fireEvent.change(screen.getByPlaceholderText('给 Sophie 发送消息'), { target: { value: '天气' } });
    fireEvent.click(screen.getByRole('button', { name: '发送' }));
    expect(await screen.findByText('晴天')).toBeInTheDocument();
  });

  it('keeps the selected agent when settings deny location', async () => {
    api.getSophieSettings.mockResolvedValueOnce({ settings: { location_access: 'deny' }, source: 'persisted', capabilities: {} });
    api.streamChat
      .mockImplementationOnce(async (_body, onEvent) => { onEvent('location_required', {}); return { terminalEvent: 'eof' }; })
      .mockImplementationOnce(async (body, onEvent) => {
        expect(body).toMatchObject({ agent_id: 'writing-agent', location_denied: true });
        onEvent('message_end', { answer: '请输入城市' }); return { terminalEvent: 'message_end' };
      });
    render(<App />);
    await waitFor(() => expect(api.getSophieSettings).toHaveBeenCalled());
    fireEvent.change(await screen.findByRole('combobox', { name: '选择 Agent' }), { target: { value: 'writing-agent' } });
    fireEvent.change(screen.getByPlaceholderText('给 Sophie 发送消息'), { target: { value: '天气' } });
    fireEvent.click(screen.getByRole('button', { name: '发送' }));
    expect(await screen.findByText('请输入城市')).toBeInTheDocument();
  });

  it('refreshes published agents on returning to chat and clears an unpublished selection', async () => {
    render(<App />);
    fireEvent.change(await screen.findByRole('combobox', { name: '选择 Agent' }), { target: { value: 'writing-agent' } });
    fireEvent.click(screen.getByRole('link', { name: 'Agent' }));
    agentApi.listAgents.mockResolvedValueOnce([]);
    fireEvent.click(await screen.findByRole('link', { name: '对话' }));
    await waitFor(() => expect(screen.getByRole('combobox', { name: '选择 Agent' })).toHaveValue(''));
    expect(screen.queryByRole('option', { name: '写作助手' })).not.toBeInTheDocument();
  });
});
