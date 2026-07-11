import { FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  Bot,
  Database,
  FileText,
  Image as ImageIcon,
  Link,
  ListTodo,
  LogOut,
  MessageSquare,
  MicOff,
  Notebook,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  X,
} from 'lucide-react';
import {
  clearTokens,
  createNote,
  createTask,
  createDrawing,
  createSession,
  getCapabilities,
  getSophieDiagnostics,
  getAccessToken,
  getShortMemory,
  listDocuments,
  listDrawings,
  listNotes,
  listMessages,
  listSessions,
  listSkillRuns,
  listTasks,
  login,
  me,
  register,
  streamChat,
  uploadDocument,
} from './api/client';
import { VoiceControls } from './components/VoiceControls';
import type {
  AuthUser,
  AGICapabilities,
  ChatStartPayload,
  DocumentRecord,
  DrawingTask,
  Message,
  Note,
  Session,
  SkillRun,
  SkillSource,
  SophieDiagnostics,
  Task,
} from './types';

function getBrowserCoordinates(): Promise<{ latitude: number; longitude: number }> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('浏览器不支持定位'));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => resolve({
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
      }),
      reject,
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 },
    );
  });
}

function formatRoute(info: { route: string; provider?: string; model?: string; duration_ms?: number } | null) {
  if (!info) return '自动调度';
  const labels: Record<string, string> = {
    cloud_fast: '云端',
    cloud_reasoning: '云端推理',
    cloud_search: '云端搜索',
    local_tool: '本地工具',
    weather_tool: '天气工具',
    local_fallback: '本地回退',
    failed: '处理失败',
  };
  const detail = [info.provider, info.model, info.duration_ms != null ? `${info.duration_ms}ms` : ''].filter(Boolean).join(' · ');
  return `${labels[info.route] || info.route}${detail ? ` · ${detail}` : ''}`;
}

function LoginView({ onLogin }: { onLogin: (user: AuthUser) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (mode === 'register') await register(username, password);
      const user = await login(username, password);
      onLogin(user);
    } catch (err) {
      setError(err instanceof Error ? err.message : '操作失败');
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth-screen">
      <section className="auth-panel">
        <div className="brand-row">
          <div className="brand-mark"><Bot size={22} /></div>
          <div>
            <h1>Sophie</h1>
            <p>本地优先的个人电脑助手</p>
          </div>
        </div>

        <form className="auth-form" onSubmit={submit}>
          <div className="segmented">
            <button type="button" className={mode === 'login' ? 'active' : ''} onClick={() => setMode('login')}>登录</button>
            <button type="button" className={mode === 'register' ? 'active' : ''} onClick={() => setMode('register')}>注册</button>
          </div>
          <label>
            用户名
            <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" />
          </label>
          <label>
            密码
            <input value={password} onChange={(e) => setPassword(e.target.value)} type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} />
          </label>
          {error && <div className="error-text">{error}</div>}
          <button className="primary-button" disabled={loading || !username || !password}>
            {loading ? <RefreshCw size={16} className="spin" /> : <Sparkles size={16} />}
            {mode === 'login' ? '进入 Sophie' : '注册并进入'}
          </button>
        </form>
      </section>
    </main>
  );
}

function readFileAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || '');
      resolve(result.includes(',') ? result.split(',')[1] : result);
    };
    reader.onerror = () => reject(reader.error || new Error('文件读取失败'));
    reader.readAsDataURL(file);
  });
}

function AppShell({ user, onLogout }: { user: AuthUser; onLogout: () => void }) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [activeSession, setActiveSession] = useState<Session | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [mode, setMode] = useState<'chat' | 'drawing'>('chat');
  const [thinking, setThinking] = useState(false);
  const [voiceReplyEnabled, setVoiceReplyEnabled] = useState(false);
  const [voice, setVoice] = useState('default');
  const [loading, setLoading] = useState(false);
  const [routeInfo, setRouteInfo] = useState<{ route: string; provider?: string; model?: string; duration_ms?: number } | null>(null);
  const [drawings, setDrawings] = useState<DrawingTask[]>([]);
  const [shortMemory, setShortMemory] = useState<Message[]>([]);
  const [skillRuns, setSkillRuns] = useState<SkillRun[]>([]);
  const [sources, setSources] = useState<SkillSource[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [notes, setNotes] = useState<Note[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [contextError, setContextError] = useState('');
  const [actionNotice, setActionNotice] = useState('');
  const [capabilities, setCapabilities] = useState<AGICapabilities | null>(null);
  const [diagnostics, setDiagnostics] = useState<SophieDiagnostics | null>(null);
  const [diagnosticsError, setDiagnosticsError] = useState('');
  const [monitorOpen, setMonitorOpen] = useState(false);
  const messagesRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const activeSessionUuid = activeSession?.session_uuid;
  const drawingAvailable = Boolean(capabilities?.drawing?.enabled);
  const voiceAvailable = Boolean(capabilities?.voice?.enabled);
  const drawingDisabledReason = capabilities?.drawing?.reason || '绘画能力状态加载中';
  const voiceDisabledReason = capabilities?.voice?.reason || '语音能力状态加载中';

  useEffect(() => {
    void refreshSessions();
    void refreshAssistantContext();
    void refreshCapabilities();
    void refreshDiagnostics();
    const diagnosticsTimer = window.setInterval(() => void refreshDiagnostics(), 5000);
    return () => window.clearInterval(diagnosticsTimer);
  }, []);

  useEffect(() => {
    if (capabilities && !capabilities.voice.enabled && voiceReplyEnabled) {
      setVoiceReplyEnabled(false);
    }
    if (capabilities && !capabilities.drawing.enabled && mode === 'drawing') {
      setMode('chat');
    }
  }, [capabilities, mode, voiceReplyEnabled]);

  useEffect(() => {
    if (!activeSessionUuid) return;
    void loadSession(activeSessionUuid);
  }, [activeSessionUuid]);

  useEffect(() => {
    messagesRef.current?.scrollTo({ top: messagesRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages]);

  const refreshSessions = async () => {
    const data = await listSessions();
    setSessions(data);
    if (!activeSession && data[0]) setActiveSession(data[0]);
  };

  const loadSession = async (sessionUuid: string) => {
    const [history, drawingData, shortData, runData] = await Promise.all([
      listMessages(sessionUuid),
      listDrawings(sessionUuid),
      getShortMemory(sessionUuid),
      listSkillRuns(sessionUuid),
    ]);
    setMessages(history);
    setDrawings(drawingData);
    setShortMemory(shortData);
    setSkillRuns(runData);
  };

  const refreshAssistantContext = async () => {
    try {
      const [documentData, noteData, taskData] = await Promise.all([
        listDocuments(),
        listNotes(),
        listTasks('open'),
      ]);
      setDocuments(documentData);
      setNotes(noteData);
      setTasks(taskData);
      setContextError('');
    } catch (err) {
      setContextError(err instanceof Error ? err.message : '上下文加载失败');
    }
  };

  const refreshCapabilities = async () => {
    try {
      setCapabilities(await getCapabilities());
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : '能力状态加载失败');
    }
  };

  const refreshDiagnostics = async () => {
    try {
      setDiagnostics(await getSophieDiagnostics());
      setDiagnosticsError('');
    } catch (err) {
      setDiagnosticsError(err instanceof Error ? err.message : '运行监控加载失败');
    }
  };

  const newSession = async () => {
    const session = await createSession('新会话');
    setSessions((prev) => [session, ...prev]);
    setActiveSession(session);
    setMessages([]);
    setDrawings([]);
    setShortMemory([]);
    setSkillRuns([]);
    setSources([]);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const text = input.trim();
    if (!text || loading) return;
    if (mode === 'drawing' && !drawingAvailable) {
      setActionNotice(drawingDisabledReason);
      return;
    }
    setInput('');
    setLoading(true);

    let session = activeSession;
    if (!session) {
      session = await createSession(text.slice(0, 24));
      setActiveSession(session);
      setSessions((prev) => [session!, ...prev]);
    }

    const optimisticUser: Message = {
      session_uuid: session.session_uuid,
      role: 'user',
      content: text,
      content_type: mode === 'drawing' ? 'drawing' : 'text',
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      if (mode === 'drawing') {
        const result = await createDrawing(text, session.session_uuid);
        const assistantText = result.outputs?.length
          ? `已生成 ${result.outputs.length} 张图片，并保存到 MinIO。`
          : '绘画任务已完成。';
        setMessages((prev) => [...prev, { session_uuid: session!.session_uuid, role: 'assistant', content: assistantText, content_type: 'drawing' }]);
        setDrawings(await listDrawings(session.session_uuid));
      } else {
        const assistantId = crypto.randomUUID();
        setMessages((prev) => [...prev, { session_uuid: session!.session_uuid, role: 'assistant', content: '', message_uuid: assistantId }]);
        const request = {
          message: text,
          session_uuid: session.session_uuid,
          is_thinking: thinking,
          enable_voice_reply: voiceReplyEnabled,
          voice,
        };
        let locationRequired = false;
        const onStreamEvent = (event: string, payload: any) => {
            if (event === 'location_required') {
              locationRequired = true;
              setActionNotice(payload.message || '需要授权当前位置以查询天气');
            }
            if (event === 'message_start') {
              const start = payload as ChatStartPayload;
              setSources(start.sources || start.online_sources || []);
              setSkillRuns(start.skill_runs || []);
              setRouteInfo({ route: payload.route, provider: payload.provider, model: payload.model });
            }
            if (event === 'route') {
              setRouteInfo({ route: payload.route, provider: payload.provider, model: payload.model });
            }
            if (event === 'reasoning') {
              setMessages((prev) => prev.map((msg) => (msg.message_uuid === assistantId ? { ...msg, content: `${msg.content}\n[思考] ${payload.content}` } : msg)));
            }
            if (event === 'content') {
              setMessages((prev) => prev.map((msg) => (msg.message_uuid === assistantId ? { ...msg, content: `${msg.content}${payload.content}` } : msg)));
            }
            if (event === 'message_end') {
              setMessages((prev) => prev.map((msg) => (msg.message_uuid === assistantId ? { ...msg, message_uuid: payload.message_uuid, content: payload.answer || msg.content } : msg)));
              setSources(payload.sources || []);
              setRouteInfo({ route: payload.route, provider: payload.provider, model: payload.model, duration_ms: payload.duration_ms });
              if (payload.voice_reply && payload.voice_reply.status !== 'success') {
                setActionNotice(payload.voice_reply.error_msg || '语音回复暂不可用');
              }
            }
            if (event === 'error') {
              const message = payload.message || '请求失败';
              setActionNotice(message);
              setMessages((prev) => prev.map((msg) => (msg.message_uuid === assistantId ? { ...msg, content: message, status: 'failed' } : msg)));
              setRouteInfo({ route: payload.route || 'failed' });
            }
          };
        await streamChat(request, onStreamEvent);
        if (locationRequired) {
          try {
            const coordinates = await getBrowserCoordinates();
            setActionNotice('已获得本次定位，正在查询天气');
            await streamChat({ ...request, ...coordinates }, onStreamEvent);
          } catch {
            setActionNotice('未能获得定位，请告诉我城市名称');
            await streamChat({ ...request, location_denied: true }, onStreamEvent);
          }
        }
      }
      await refreshSessions();
      if (session?.session_uuid) {
        setShortMemory(await getShortMemory(session.session_uuid));
        setSkillRuns(await listSkillRuns(session.session_uuid));
      }
      await refreshAssistantContext();
    } catch (err) {
      const message = err instanceof Error ? err.message : '请求失败';
      setActionNotice(message);
      setMessages((prev) => [...prev, { session_uuid: session!.session_uuid, role: 'assistant', content: message, status: 'failed' }]);
    } finally {
      setLoading(false);
    }
  };

  const fillShortcut = (text: string) => {
    setMode('chat');
    setInput(text);
  };

  const ensureSession = async () => {
    if (activeSession) return activeSession;
    const session = await createSession('新会话');
    setActiveSession(session);
    setSessions((prev) => [session, ...prev]);
    return session;
  };

  const handleDocumentFile = async (file?: File) => {
    if (!file) return;
    setContextError('');
    setActionNotice('');
    const ext = file.name.split('.').pop()?.toLowerCase() || 'txt';
    const parsers = capabilities?.documents?.parsers;
    if ((ext === 'docx' || ext === 'pdf') && parsers && !parsers[ext]) {
      const dependency = ext === 'docx' ? 'python-docx' : 'PyPDF2';
      const message = `当前后端缺少 ${dependency}，暂时无法解析 ${ext.toUpperCase()} 文档。`;
      setContextError(message);
      setActionNotice(message);
      if (fileInputRef.current) fileInputRef.current.value = '';
      return;
    }
    try {
      const session = await ensureSession();
      const content_base64 = await readFileAsBase64(file);
      await uploadDocument({ filename: file.name, content_base64, session_uuid: session.session_uuid });
      await refreshAssistantContext();
      setActionNotice(`已上传文档：${file.name}`);
      setInput(`根据我上传的文档 ${file.name}，总结核心结论`);
    } catch (err) {
      const message = err instanceof Error ? err.message : '文档上传失败';
      setContextError(message);
      setActionNotice(message);
    } finally {
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const saveLastAssistantNote = async () => {
    const lastAssistant = [...messages].reverse().find((item) => item.role === 'assistant' && item.content.trim() && item.status !== 'failed');
    if (!lastAssistant) {
      const message = '没有可保存的成功回答';
      setContextError(message);
      setActionNotice(message);
      return;
    }
    if (lastAssistant.content.trim().startsWith('{"detail"')) {
      const message = '错误消息不能保存为笔记';
      setContextError(message);
      setActionNotice(message);
      return;
    }
    try {
      await createNote({
        title: lastAssistant.content.trim().slice(0, 40),
        content: lastAssistant.content,
        session_uuid: lastAssistant.session_uuid,
        message_uuid: lastAssistant.message_uuid,
      });
      await refreshAssistantContext();
      setContextError('');
      setActionNotice('已保存为笔记');
    } catch (err) {
      const message = err instanceof Error ? err.message : '保存笔记失败';
      setContextError(message);
      setActionNotice(message);
    }
  };

  const quickCreateTask = async () => {
    const title = input.trim();
    if (!title) {
      const message = '请先在输入框写下待办内容';
      setContextError(message);
      setActionNotice(message);
      return;
    }
    try {
      const session = await ensureSession();
      await createTask({ title, session_uuid: session.session_uuid, source_text: title });
      setInput('');
      await refreshAssistantContext();
      setContextError('');
      setActionNotice('已记入待办');
    } catch (err) {
      const message = err instanceof Error ? err.message : '创建待办失败';
      setContextError(message);
      setActionNotice(message);
    }
  };

  const sessionTitle = useMemo(() => activeSession?.title || '未选择会话', [activeSession]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="side-top">
          <div className="brand-row compact">
            <div className="brand-mark"><Bot size={20} /></div>
            <strong>Sophie</strong>
          </div>
          <button className="icon-button" onClick={newSession} title="新建会话"><Plus size={18} /></button>
        </div>
        <div className="session-list">
          {sessions.map((session) => (
            <button
              key={session.session_uuid}
              className={`session-item ${activeSessionUuid === session.session_uuid ? 'active' : ''}`}
              onClick={() => setActiveSession(session)}
            >
              <MessageSquare size={16} />
              <span>{session.title || '新会话'}</span>
            </button>
          ))}
        </div>
        <div className="user-row">
          <span>{user.username}</span>
          <button className="icon-button" onClick={onLogout} title="退出登录"><LogOut size={17} /></button>
        </div>
      </aside>

      <main className="chat-workspace">
        <header className="topbar">
          <div>
            <h2>{sessionTitle}</h2>
            <p>云端对话优先，本地负责安全、电脑操作与离线回退。</p>
          </div>
          <div className="toolbar">
            <button type="button" className={`mode-button ${mode === 'chat' ? 'active' : ''}`} onClick={() => setMode('chat')}><MessageSquare size={16} />聊天</button>
            <button
              type="button"
              className={`mode-button ${mode === 'drawing' ? 'active' : ''} ${!drawingAvailable ? 'disabled-control' : ''}`}
              disabled={!drawingAvailable}
              title={!drawingAvailable ? drawingDisabledReason : ''}
              onClick={() => setMode('drawing')}
            >
              <ImageIcon size={16} />绘画
            </button>
            <label className="toggle"><input type="checkbox" checked={thinking} onChange={(e) => setThinking(e.target.checked)} />思考</label>
            <span className="routing-status"><Sparkles size={15} />{formatRoute(routeInfo)}</span>
            <button type="button" className="mode-button" onClick={() => setMonitorOpen(true)}><Activity size={16} />运行监控</button>
            <VoiceControls
              voiceReplyEnabled={voiceReplyEnabled}
              voice={voice}
              voiceDisabled={!voiceAvailable}
              voiceDisabledReason={voiceDisabledReason}
              onVoiceReplyEnabledChange={setVoiceReplyEnabled}
              onVoiceChange={setVoice}
            />
          </div>
          <div className="quick-actions">
            <button type="button" onClick={() => fillShortcut('整理今天值得关注的新闻与资料，按重要性列出 5 条，附来源链接。')}><Sparkles size={15} />今日简报</button>
            <button type="button" onClick={() => fillShortcut('总结这个网页：https://')}><Link size={15} />总结网页</button>
            <button type="button" onClick={() => fileInputRef.current?.click()}><FileText size={15} />上传文档</button>
            <button type="button" onClick={() => fillShortcut('根据已上传文档和最新资料，生成一份研究简报。')}><Database size={15} />研究简报</button>
            <button type="button" onClick={saveLastAssistantNote}><Notebook size={15} />保存笔记</button>
            <button type="button" onClick={quickCreateTask}><ListTodo size={15} />记待办</button>
            <input
              ref={fileInputRef}
              className="hidden-file"
              type="file"
              accept=".txt,.md,.pdf,.docx"
              onChange={(event) => void handleDocumentFile(event.target.files?.[0])}
            />
          </div>
          {actionNotice && <div className="action-notice">{actionNotice}</div>}
        </header>

        <section className="message-pane" ref={messagesRef}>
          {messages.length === 0 ? (
            <div className="empty-state">
              <Sparkles size={28} />
              <span>和苏菲聊天，查询天气新闻，或让她打开电脑上的应用。</span>
            </div>
          ) : (
            messages.map((message, index) => (
              <article key={`${message.message_uuid || index}`} className={`message ${message.role}`}>
                <div className="message-meta">{message.role === 'user' ? '我' : '苏菲'}{message.status === 'failed' ? ' · 失败' : ''}</div>
                <div className="message-bubble">{message.content || (loading && message.role === 'assistant' ? '正在生成...' : '')}</div>
              </article>
            ))
          )}
        </section>

        <form className="composer" onSubmit={submit}>
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={mode === 'drawing' ? '描述要生成的图片...' : '输入消息...'}
            rows={2}
          />
          <button className="send-button" disabled={loading || !input.trim()} title="发送">
            {loading ? <RefreshCw className="spin" size={19} /> : <Send size={19} />}
          </button>
        </form>
      </main>

      {monitorOpen && (
        <div className="runtime-drawer" role="dialog" aria-modal="true" aria-label="Sophie 运行监控">
          <div className="runtime-drawer-header">
            <h3><Activity size={17} />运行监控</h3>
            <div>
              <button className="icon-button compact-icon" type="button" onClick={() => void refreshDiagnostics()} title="刷新运行状态"><RefreshCw size={14} /></button>
              <button className="icon-button compact-icon" type="button" onClick={() => setMonitorOpen(false)} title="关闭运行监控"><X size={15} /></button>
            </div>
          </div>
          {diagnosticsError && <p className="error-text">{diagnosticsError}</p>}
          <div className="runtime-state-list">
            <div className="runtime-state-row"><span className={`status-dot ${diagnostics?.status.backend.active ? 'active' : 'error'}`} /><span>后端服务</span><strong>{diagnostics?.status.backend.active ? '运行中' : '离线'}</strong></div>
            <div className="runtime-state-row"><span className="status-dot inactive" /><span><MicOff size={13} />麦克风</span><strong>{diagnostics?.status.voice_listener.microphone_active ? '采集中' : '已关闭'}</strong></div>
            <div className="runtime-state-row"><span className={`status-dot ${diagnostics?.status.runtime_log.active ? 'active' : 'error'}`} /><span>结构化日志</span><strong>{diagnostics?.status.runtime_log.event_count ?? 0} 条</strong></div>
          </div>
          <div className="runtime-events drawer-events">
            {(diagnostics?.events || []).map((event) => (
              <div className="runtime-event" key={event.event_id}>
                <div><strong>{event.component}</strong><span>{event.status}</span></div>
                <p>{event.event}{event.duration_ms != null ? ` · ${event.duration_ms}ms` : ''}</p>
                <time>{new Date(event.timestamp).toLocaleTimeString('zh-CN', { hour12: false })}</time>
              </div>
            ))}
            {diagnostics && diagnostics.events.length === 0 && <p className="muted">等待新的运行事件。</p>}
          </div>
        </div>
      )}

      <aside className="memory-panel">
        <section className="memory-section runtime-monitor">
          <div className="section-heading">
            <h3><Activity size={16} />运行监控</h3>
            <button className="icon-button compact-icon" type="button" onClick={() => void refreshDiagnostics()} title="刷新运行状态">
              <RefreshCw size={14} />
            </button>
          </div>
          {diagnosticsError && <p className="error-text">{diagnosticsError}</p>}
          <div className="runtime-state-list">
            <div className="runtime-state-row">
              <span className={`status-dot ${diagnostics?.status.backend.active ? 'active' : 'error'}`} />
              <span>后端服务</span><strong>{diagnostics?.status.backend.active ? '运行中' : '离线'}</strong>
            </div>
            <div className="runtime-state-row">
              <span className="status-dot inactive" />
              <span><MicOff size={13} />麦克风</span>
              <strong>{diagnostics?.status.voice_listener.microphone_active ? '采集中' : '已关闭'}</strong>
            </div>
            <div className="runtime-state-row">
              <span className={`status-dot ${diagnostics?.status.runtime_log.active ? 'active' : 'error'}`} />
              <span>结构化日志</span><strong>{diagnostics?.status.runtime_log.event_count ?? 0} 条</strong>
            </div>
          </div>
          <div className="runtime-events">
            {(diagnostics?.events || []).slice(0, 8).map((event) => (
              <div className="runtime-event" key={event.event_id}>
                <div><strong>{event.component}</strong><span>{event.status}</span></div>
                <p>{event.event}{event.duration_ms != null ? ` · ${event.duration_ms}ms` : ''}</p>
                <time>{new Date(event.timestamp).toLocaleTimeString('zh-CN', { hour12: false })}</time>
              </div>
            ))}
            {diagnostics && diagnostics.events.length === 0 && <p className="muted">等待新的运行事件。</p>}
          </div>
        </section>
        <section className="memory-section context-title">
          <h3><Sparkles size={16} />Assistant Context</h3>
          {contextError && <p className="error-text">{contextError}</p>}
        </section>
        <section className="memory-section">
          <h3><Sparkles size={16} />Skill 调用</h3>
          {skillRuns.length === 0 ? <p className="muted">发送消息后显示本轮调用。</p> : skillRuns.slice(0, 8).map((run, index) => {
            const ok = run.success ?? run.output?.success ?? run.status === 'success';
            const content = run.content || run.output?.content || '';
            return (
              <div className="memory-item" key={run.run_uuid || `${run.skill_name}-${index}`}>
                <strong>{run.title || run.output?.title || run.skill_name} · {ok ? '成功' : '失败'}</strong>
                {content && <p>{content}</p>}
              </div>
            );
          })}
        </section>
        <section className="memory-section">
          <h3><Link size={16} />引用来源</h3>
          {sources.length === 0 ? <p className="muted">新闻、网页和文档引用会显示在这里。</p> : sources.map((source, index) => (
            <div className="memory-item" key={`${source.url || source.title}-${index}`}>
              <strong>{source.title}</strong>
              {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.url}</a> : <p>{source.source_type || 'document'}</p>}
            </div>
          ))}
        </section>
        <section className="memory-section">
          <h3><MessageSquare size={16} />短期上下文</h3>
          {shortMemory.length === 0 ? <p className="muted">Redis 最近消息为空。</p> : shortMemory.map((item, index) => (
            <div className="memory-item compact-memory" key={item.message_uuid || index}>
              <strong>{item.role}</strong>
              <p>{item.content}</p>
            </div>
          ))}
        </section>
        <section className="memory-section">
          <h3><FileText size={16} />文档</h3>
          {documents.length === 0 ? <p className="muted">暂无上传文档。</p> : documents.slice(0, 8).map((document) => (
            <div className="memory-item" key={document.document_uuid}>
              <strong>{document.title || document.filename}</strong>
              <p>{document.filename} · {document.chunk_count || 0} 片段</p>
            </div>
          ))}
        </section>
        <section className="memory-section">
          <h3><Notebook size={16} />笔记</h3>
          {notes.length === 0 ? <p className="muted">暂无笔记。</p> : notes.slice(0, 8).map((note) => (
            <div className="memory-item compact-memory" key={note.note_uuid}>
              <strong>{note.title}</strong>
              <p>{note.content}</p>
            </div>
          ))}
        </section>
        <section className="memory-section">
          <h3><ListTodo size={16} />待办</h3>
          {tasks.length === 0 ? <p className="muted">暂无打开的待办。</p> : tasks.slice(0, 8).map((task) => (
            <div className="memory-item compact-memory" key={task.task_uuid}>
              <strong>{task.title}</strong>
              <p>{task.status}</p>
            </div>
          ))}
        </section>
        <section className="memory-section">
          <h3><ImageIcon size={16} />绘画记忆</h3>
          {drawings.length === 0 ? <p className="muted">暂无绘画记录。</p> : drawings.map((task) => (
            <div className="drawing-item" key={task.task_uuid}>
              <p>{task.prompt}</p>
              <div className="thumb-row">
                {(task.outputs || []).map((output) => output.image_url && (
                  <img key={output.output_uuid || output.object_name} src={output.image_url} alt={output.prompt || task.prompt} />
                ))}
              </div>
            </div>
          ))}
        </section>
      </aside>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    (async () => {
      if (!getAccessToken()) {
        setChecking(false);
        return;
      }
      try {
        setUser(await me());
      } catch {
        clearTokens();
      } finally {
        setChecking(false);
      }
    })();
  }, []);

  if (checking) return <div className="boot"><RefreshCw className="spin" size={22} />加载中</div>;
  if (!user) return <LoginView onLogin={setUser} />;
  return <AppShell user={user} onLogout={() => { clearTokens(); setUser(null); }} />;
}
