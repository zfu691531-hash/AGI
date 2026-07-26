import { FormEvent, lazy, Suspense, useEffect, useRef, useState } from 'react';
import { ArrowUp, ChevronDown, SlidersHorizontal, Sparkles, Square } from 'lucide-react';

import { cancelRuntimeRequest, createSession, getCapabilities, getMessage, getSophieSettings, listMessages, listSessions, resolveToolConfirmation, streamChat } from './api/client';
import { listAgents } from './agent/agentApi';
import type { AgentSummary } from './agent/agentTypes';
import { AgentWorkspace } from './agent/AgentWorkspace';
import { SophieStudio } from './agent/SophieStudio';
import { selectContinuousSession } from './chat/continuousSession';
import { applyStreamEvent } from './chat/runtime';
import { ChatMessage } from './components/ChatMessage';
import { AgentSelector } from './components/AgentSelector';
import { SophieTopbar } from './components/SophieTopbar';
import { VoiceInputControls } from './components/VoiceInputControls';
import { TaskWorkbench } from './tasks/TaskWorkbench';
import { RunRecordDetailPage } from './runs/RunRecordDetailPage';
import { RunRecordsPage } from './runs/RunRecordsPage';
import { SettingsWorkbench } from './settings/SettingsWorkbench';
import { MemoryBrainPage } from './memory/MemoryBrainPage';
import { DatasetWorkbench } from './datasets/DatasetWorkbench';
import { navigateSophie, parseSophieRoute } from './navigation/sophieRoute';
import type { AGICapabilities, ChatAnswer, Message, StreamChatRequest, VoiceInputDraft } from './types';
import { KnowledgeBaseListPage } from './knowledge/KnowledgeBaseListPage';
import { KnowledgeBasePage } from './knowledge/KnowledgeBasePage';

const RealtimeVoiceConversation = lazy(() => import('./components/RealtimeVoiceConversation').then((module) => ({ default: module.RealtimeVoiceConversation })));

function browserCoordinates(): Promise<{ latitude: number; longitude: number }> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) return reject(new Error('浏览器不支持定位'));
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ latitude: coords.latitude, longitude: coords.longitude }),
      reject,
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 },
    );
  });
}

function asChatMessage(message: Message): Message | ChatAnswer {
  if (message.role !== 'assistant') return message;
  return { ...message, role: 'assistant', loading: false };
}

export default function App() {
  const [route, setRoute] = useState(() => parseSophieRoute(window.location.pathname));
  const [activeSessionId, setActiveSessionId] = useState<string>();
  const [messages, setMessages] = useState<Array<Message | ChatAnswer>>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [sessionDiscoveryPending, setSessionDiscoveryPending] = useState(true);
  const [runtimeOnline, setRuntimeOnline] = useState(false);
  const [locationAllowed, setLocationAllowed] = useState(true);
  const [notice, setNotice] = useState('');
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [selectedAgentId, setSelectedAgentId] = useState('');
  const [agentSuggestion, setAgentSuggestion] = useState<{ agentId: string; reason: string } | null>(null);
  const [memoryMode, setMemoryMode] = useState<'auto' | 'quick' | 'deep'>('auto');
  const [chatControlsExpanded, setChatControlsExpanded] = useState(false);
  const [voiceDraft, setVoiceDraft] = useState<VoiceInputDraft | null>(null);
  const [capabilities, setCapabilities] = useState<AGICapabilities | null>(null);
  const [activeRequestId, setActiveRequestId] = useState('');
  const messagePane = useRef<HTMLDivElement>(null);
  const skipHistoryLoad = useRef<string | undefined>(undefined);
  const activeRequestIdRef = useRef('');
  const postprocessingTimers = useRef<Set<number>>(new Set());

  useEffect(() => {
    const updateRoute = () => setRoute(parseSophieRoute(window.location.pathname));
    window.addEventListener('popstate', updateRoute);
    return () => window.removeEventListener('popstate', updateRoute);
  }, []);

  useEffect(() => () => {
    postprocessingTimers.current.forEach((timer) => window.clearTimeout(timer));
    postprocessingTimers.current.clear();
  }, [activeSessionId]);

  useEffect(() => {
    if (route.kind !== 'chat') return;
    void listAgents().then((items) => {
      const published = items.filter((agent) => agent.status === 'published');
      setAgents(published);
      setSelectedAgentId((current) => current && !published.some((agent) => agent.agent_id === current) ? '' : current);
    }).catch(() => setAgents([]));
  }, [route.kind]);

  useEffect(() => {
    void listAgents().then((items) => setAgents(items.filter((agent) => agent.status === 'published'))).catch(() => setAgents([]));
    void getCapabilities().then(setCapabilities).catch(() => setCapabilities(null));
    void getSophieSettings().then((result) => setLocationAllowed(result.settings.location_access === 'ask')).catch(() => setLocationAllowed(true));
    void listSessions().then((items) => {
      setRuntimeOnline(true);
      const session = selectContinuousSession(items);
      if (session) {
        setSelectedAgentId(session.agent_id || '');
        setActiveSessionId(session.session_uuid);
      } else {
        setSessionDiscoveryPending(false);
      }
    }).catch((error) => {
      setRuntimeOnline(false);
      setNotice(error instanceof Error ? error.message : '会话加载失败');
      setSessionDiscoveryPending(false);
    });
  }, []);

  useEffect(() => {
    if (!activeSessionId) {
      setMessages([]);
      return;
    }
    if (skipHistoryLoad.current === activeSessionId) {
      skipHistoryLoad.current = undefined;
      return;
    }
    void listMessages(activeSessionId)
      .then((items) => setMessages(items.map(asChatMessage)))
      .catch((error) => {
        setRuntimeOnline(false);
        setNotice(error instanceof Error ? error.message : '消息加载失败');
      })
      .finally(() => setSessionDiscoveryPending(false));
  }, [activeSessionId]);

  useEffect(() => {
    if (messagePane.current && typeof messagePane.current.scrollTo === 'function') {
      messagePane.current.scrollTo({ top: messagePane.current.scrollHeight, behavior: 'smooth' });
    }
  }, [messages]);

  const updateAnswer = (temporaryId: string, event: string, payload: Record<string, any>) => {
    if (event === 'agent_suggestion') {
      const name = agents.find((agent) => agent.agent_id === payload.agent_id)?.name || payload.agent_id;
      setAgentSuggestion({ agentId: String(payload.agent_id || ''), reason: String(payload.reason || '') });
      setNotice(`Sophie 建议使用 ${name}；本轮仍由当前 Agent 回答。`);
      return;
    }
    setMessages((current) => current.map((message) => message.message_uuid === temporaryId
      ? applyStreamEvent(message as ChatAnswer, event, payload)
      : message));
  };

  const refreshPostprocessing = (sessionId: string, messageId: string, attempt = 0) => {
    const delays = [400, 800, 1500, 2500, 4000, 7000, 12000];
    if (attempt >= delays.length) {
      setMessages((current) => current.map((message) => (
        message.message_uuid === messageId && message.runtime
          ? {
              ...message,
              runtime: {
                ...message.runtime,
                postprocessing: {
                  status: 'failed',
                  memory: 'failed',
                  reason: 'status_refresh_timeout',
                },
              },
            }
          : message
      )));
      return;
    }
    const timer = window.setTimeout(async () => {
      postprocessingTimers.current.delete(timer);
      try {
        const fresh = await getMessage(messageId);
        if (fresh.session_uuid !== sessionId) return;
        setMessages((current) => current.map((message) => (
          message.message_uuid === messageId
            ? { ...message, ...asChatMessage(fresh), loading: false }
            : message
        )));
        const status = fresh.runtime?.postprocessing?.status;
        if (status === 'queued' || status === 'running') {
          refreshPostprocessing(sessionId, messageId, attempt + 1);
        }
      } catch {
        refreshPostprocessing(sessionId, messageId, attempt + 1);
      }
    }, delays[attempt]);
    postprocessingTimers.current.add(timer);
  };

  const sendMessage = async (rawText: string, options: { draft?: VoiceInputDraft | null } = {}) => {
    const text = rawText.trim();
    if (!text || sessionDiscoveryPending) return;
    if (sending) {
      return;
    }
    setInput('');
    setSending(true);
    setNotice('');

    let sessionId = activeSessionId;
    const temporaryId = crypto.randomUUID();
    try {
      if (!sessionId) {
        const session = await createSession(text.slice(0, 24));
        sessionId = session.session_uuid;
        skipHistoryLoad.current = sessionId;
        setActiveSessionId(sessionId);
      }
      const userMessage: Message = { session_uuid: sessionId, role: 'user', content: text };
      const assistant: ChatAnswer = {
        message_uuid: temporaryId, session_uuid: sessionId, role: 'assistant', content: '', loading: true,
        runtime: { sources: [], steps: [] },
      };
      setMessages((current) => [...current, userMessage, assistant]);

      const currentVoiceDraft = options.draft;
      const requestId = currentVoiceDraft ? `voice-${currentVoiceDraft.voice_input_id}` : crypto.randomUUID();
      const request: StreamChatRequest = {
        message: text,
        session_uuid: sessionId,
        memory_mode: memoryMode,
        client_request_id: requestId,
        enable_voice_reply: false,
        ...(currentVoiceDraft ? { input_type: 'voice_transcript', voice_input_id: currentVoiceDraft.voice_input_id } : {}),
        ...(selectedAgentId ? { agent_id: selectedAgentId } : {}),
      };
      setActiveRequestId(requestId);
      activeRequestIdRef.current = requestId;
      let streamedReply = '';
      let locationRequired = false;
      let completedMessageId = '';
      let postprocessingQueued = false;
      const onEvent = (name: string, payload: Record<string, any>) => {
        if (name === 'location_required') {
          locationRequired = true;
          setNotice(payload.message || '需要定位授权');
          return;
        }
        if (name === 'content' && payload.content) {
          streamedReply += payload.content;
        }
        if (name === 'message_end') {
          completedMessageId = String(payload.message_uuid || '');
          postprocessingQueued = ['queued', 'running'].includes(payload.postprocessing?.status);
        }
        updateAnswer(temporaryId, name, payload);
      };

      let terminal = await streamChat(request, onEvent);
      if (locationRequired) {
        if (!locationAllowed) {
          setNotice('定位已在设置中关闭，请直接告诉我城市名称');
          terminal = await streamChat({ ...request, location_denied: true }, onEvent);
        } else {
        try {
          const location = await browserCoordinates();
          setNotice('已获得本次位置，正在查询天气');
          terminal = await streamChat({ ...request, ...location }, onEvent);
        } catch {
          setNotice('未能获得定位，请直接告诉我城市名称');
          terminal = await streamChat({ ...request, location_denied: true }, onEvent);
        }
        }
      }
      if (terminal.terminalEvent === 'eof') {
        setMessages((current) => current.map((message) => message.message_uuid === temporaryId
          ? { ...message, loading: false, status: message.content ? 'success' : 'failed', error: message.content ? undefined : '回复意外中断，请重试。' } as ChatAnswer
          : message));
      }
      if (terminal.terminalEvent === 'message_end' || terminal.terminalEvent === 'error') setVoiceDraft(null);
      if (terminal.terminalEvent === 'message_end' && postprocessingQueued && completedMessageId && sessionId) {
        refreshPostprocessing(sessionId, completedMessageId);
      }
    } catch (error) {
      const message = error instanceof DOMException && error.name === 'AbortError' ? '已取消本次运行。' : error instanceof Error ? error.message : '请求失败';
      setNotice(message);
      updateAnswer(temporaryId, 'error', { message, route: 'failed' });
    } finally {
      setActiveRequestId('');
      activeRequestIdRef.current = '';
      setSending(false);
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    await sendMessage(input, { draft: voiceDraft });
  };

  return (
    <div className="continuous-app">
      <main className="conversation-column">
        <SophieTopbar currentPath={window.location.pathname} runtimeOnline={runtimeOnline} onNavigate={navigateSophie} />
        <div hidden={route.kind !== 'chat'} style={{ display: route.kind === 'chat' ? 'contents' : 'none' }}>
          <header className="conversation-header"><p>你只需要说想做什么，Sophie 会说明本轮怎样处理。</p><span className="local-badge">本地优先 · 需要时会使用云端或实时联网</span></header>
          {notice && <div className="scoped-notice" role="status">{notice}</div>}
          {agentSuggestion && <aside className="agent-suggestion-card" aria-label="Agent 建议"><strong>Sophie 建议切换到 {agents.find((agent) => agent.agent_id === agentSuggestion.agentId)?.name || agentSuggestion.agentId}</strong><p>{agentSuggestion.reason || '该 Agent 可能更适合后续请求。'}</p><button type="button" onClick={() => { setSelectedAgentId(agentSuggestion.agentId); setActiveSessionId(undefined); setMessages([]); setAgentSuggestion(null); setNotice('已确认切换；后续消息将使用该 Agent。'); }}>使用此 Agent</button><button type="button" className="quiet-button" onClick={() => setAgentSuggestion(null)}>继续使用 Sophie</button></aside>}
          <section className="conversation-stream" ref={messagePane} aria-live="polite">
            {messages.length === 0 ? <div className="conversation-empty"><span><Sparkles size={25} /></span><h2>今天想让我帮你做什么？</h2><p>可以聊天、查询实时信息，或执行已支持的本机任务。</p></div>
              : messages.map((message, index) => <ChatMessage key={message.message_uuid || `${message.role}-${index}`} message={message} onResolveTool={async (confirmationId, allow) => { try { const result = await resolveToolConfirmation(confirmationId, allow); setMessages(current => current.map(item => item.message_uuid === result.message_uuid ? { ...item, content: result.answer, status: result.status, runtime: result.runtime } : item)); } catch (error) { setNotice(error instanceof Error ? error.message : '确认操作失败'); } }} />)}
          </section>
          <div className="chat-composer-shell">
            <button
              className="chat-controls-toggle"
              type="button"
              aria-expanded={chatControlsExpanded}
              aria-controls="chat-control-dock"
              onClick={() => setChatControlsExpanded((expanded) => !expanded)}
            >
              <SlidersHorizontal size={16} />
              <span><strong>对话设置</strong><small>{agents.find((agent) => agent.agent_id === selectedAgentId)?.name || 'Sophie'} · {{ auto: '自动判断', quick: '快速回忆', deep: '深度思考' }[memoryMode]} · 实时语音</small></span>
              <ChevronDown size={17} />
            </button>
            <section id="chat-control-dock" className="chat-control-dock" data-expanded={chatControlsExpanded} aria-label="对话控制">
              <AgentSelector agents={agents} value={selectedAgentId} onChange={(agentId) => {
                setSelectedAgentId(agentId);
                setActiveSessionId(undefined);
                setMessages([]);
                const name = agentId ? agents.find((agent) => agent.agent_id === agentId)?.name || agentId : 'Sophie';
                setNotice(`已切换到 ${name}，后续消息使用该 Agent。`);
              }} />
              <div className="chat-mode-controls">
                <label className="memory-mode-selector"><span>记忆策略</span><select aria-label="记忆思考模式" value={memoryMode} onChange={(event) => setMemoryMode(event.target.value as typeof memoryMode)}><option value="auto">自动判断</option><option value="quick">快速回忆</option><option value="deep">深度思考</option></select></label>
                <Suspense fallback={<div className="realtime-voice-launch"><button type="button" disabled>正在加载实时语音…</button></div>}>
                  <RealtimeVoiceConversation
                    active={route.kind === 'chat'}
                    disabled={sessionDiscoveryPending || capabilities?.realtime_voice?.enabled === false}
                    sessionUuid={activeSessionId}
                    agentId={selectedAgentId}
                    memoryMode={memoryMode}
                    onSessionCommitted={(sessionUuid) => {
                      setActiveSessionId(sessionUuid);
                      void listMessages(sessionUuid)
                        .then((items) => setMessages(items.map(asChatMessage)))
                        .catch((error) => setNotice(error instanceof Error ? error.message : '实时通话记录刷新失败'));
                    }}
                    onNotice={setNotice}
                  />
                </Suspense>
                {capabilities?.realtime_voice?.enabled === false && <p className="voice-capability-note" role="status">实时语音不可用：{capabilities.realtime_voice.reason || '本机语音运行时尚未就绪。'}</p>}
              </div>
            </section>
            <form className="continuous-composer" onSubmit={submit}>
              <VoiceInputControls
                disabled={sending || sessionDiscoveryPending || capabilities?.voice?.input_enabled === false}
                input={input}
                draft={voiceDraft}
                onInputChange={setInput}
                onDraftChange={setVoiceDraft}
                onNotice={setNotice}
              />
              {capabilities?.voice?.input_enabled === false && <span className="voice-capability-note" title={capabilities.voice.reason}>录音转写未配置</span>}
              <textarea value={input} onChange={(e) => setInput(e.target.value)} placeholder="给 Sophie 发送消息" rows={2} aria-label="消息" />
              <div className="composer-actions">
                {sending
                  ? <button className="cancel-run-button" type="button" aria-label="取消运行" onClick={() => {
                    if (activeRequestId) void cancelRuntimeRequest(activeRequestId);
                    setNotice('正在取消本次运行…');
                  }}><Square size={16} /></button>
                  : <button className="send-button" type="submit" aria-label="发送" disabled={sessionDiscoveryPending || !input.trim()}><ArrowUp size={20} /></button>}
              </div>
              <p>Sophie 可能会出错。实时回答请检查来源。</p>
            </form>
          </div>
        </div>
        {route.kind === 'tasks' && <TaskWorkbench />}
        {route.kind === 'datasets' && <DatasetWorkbench onNavigate={navigateSophie} />}
        {route.kind === 'runs' && <RunRecordsPage currentSessionId={activeSessionId} onNavigate={navigateSophie} />}
        {route.kind === 'run-detail' && <RunRecordDetailPage messageId={route.messageId} onNavigate={navigateSophie} />}
        {route.kind === 'settings' && <SettingsWorkbench onNavigate={navigateSophie} />}
        {route.kind === 'knowledge-home' && <KnowledgeBaseListPage onNavigate={navigateSophie} />}
        {route.kind === 'knowledge-detail' && <KnowledgeBasePage knowledgeBaseId={route.knowledgeBaseId} onNavigate={navigateSophie} />}
        {route.kind === 'memory' && <MemoryBrainPage onNavigate={navigateSophie} />}
        {(route.kind.startsWith('agent') || route.kind.startsWith('component')) && <SophieStudio route={route} onNavigate={navigateSophie}><AgentWorkspace route={route} onNavigate={navigateSophie} /></SophieStudio>}
      </main>
    </div>
  );
}
