import { FormEvent, useEffect, useRef, useState } from 'react';
import { ArrowUp, Sparkles } from 'lucide-react';

import { createSession, getSophieSettings, listMessages, listSessions, streamChat } from './api/client';
import { listAgents } from './agent/agentApi';
import type { AgentSummary } from './agent/agentTypes';
import { AgentWorkspace } from './agent/AgentWorkspace';
import { SophieStudio } from './agent/SophieStudio';
import { selectContinuousSession } from './chat/continuousSession';
import { applyStreamEvent } from './chat/runtime';
import { ChatMessage } from './components/ChatMessage';
import { AgentSelector } from './components/AgentSelector';
import { SophieTopbar } from './components/SophieTopbar';
import { TaskWorkbench } from './tasks/TaskWorkbench';
import { RunRecordDetailPage } from './runs/RunRecordDetailPage';
import { RunRecordsPage } from './runs/RunRecordsPage';
import { SettingsWorkbench } from './settings/SettingsWorkbench';
import { navigateSophie, parseSophieRoute } from './navigation/sophieRoute';
import type { ChatAnswer, Message, StreamChatRequest } from './types';
import { KnowledgeBaseListPage } from './knowledge/KnowledgeBaseListPage';
import { KnowledgeBasePage } from './knowledge/KnowledgeBasePage';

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
  const messagePane = useRef<HTMLDivElement>(null);
  const skipHistoryLoad = useRef<string | undefined>(undefined);

  useEffect(() => {
    const updateRoute = () => setRoute(parseSophieRoute(window.location.pathname));
    window.addEventListener('popstate', updateRoute);
    return () => window.removeEventListener('popstate', updateRoute);
  }, []);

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
    void getSophieSettings().then((result) => setLocationAllowed(result.settings.location_access === 'ask')).catch(() => setLocationAllowed(true));
    void listSessions().then((items) => {
      setRuntimeOnline(true);
      const session = selectContinuousSession(items);
      if (session) {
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
    setMessages((current) => current.map((message) => message.message_uuid === temporaryId
      ? applyStreamEvent(message as ChatAnswer, event, payload)
      : message));
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const text = input.trim();
    if (!text || sending || sessionDiscoveryPending) return;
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

      const request: StreamChatRequest = { message: text, session_uuid: sessionId, ...(selectedAgentId ? { agent_id: selectedAgentId } : {}) };
      let locationRequired = false;
      const onEvent = (name: string, payload: Record<string, any>) => {
        if (name === 'location_required') {
          locationRequired = true;
          setNotice(payload.message || '需要定位授权');
          return;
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
    } catch (error) {
      const message = error instanceof Error ? error.message : '请求失败';
      setNotice(message);
      updateAnswer(temporaryId, 'error', { message, route: 'failed' });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="continuous-app">
      <main className="conversation-column">
        <SophieTopbar currentPath={window.location.pathname} runtimeOnline={runtimeOnline} onNavigate={navigateSophie} />
        <div hidden={route.kind !== 'chat'} style={{ display: route.kind === 'chat' ? 'contents' : 'none' }}>
          <header className="conversation-header"><p>你只需要说想做什么，Sophie 会说明本轮怎样处理。</p><span className="local-badge">仅在本机访问</span></header>
          {notice && <div className="scoped-notice" role="status">{notice}</div>}
          <section className="conversation-stream" ref={messagePane} aria-live="polite">
            {messages.length === 0 ? <div className="conversation-empty"><span><Sparkles size={25} /></span><h2>今天想让我帮你做什么？</h2><p>可以聊天、查询实时信息，或执行已支持的本机任务。</p></div>
              : messages.map((message, index) => <ChatMessage key={message.message_uuid || `${message.role}-${index}`} message={message} />)}
          </section>
          <AgentSelector agents={agents} value={selectedAgentId} onChange={(agentId) => {
            setSelectedAgentId(agentId);
            const name = agentId ? agents.find((agent) => agent.agent_id === agentId)?.name || agentId : 'Sophie';
            setNotice(`已切换到 ${name}，后续消息使用该 Agent。`);
          }} />
          <form className="continuous-composer" onSubmit={submit}>
            <textarea value={input} onChange={(e) => setInput(e.target.value)} placeholder="给 Sophie 发送消息" rows={2} aria-label="消息" />
            <button type="submit" aria-label="发送" disabled={sessionDiscoveryPending || sending || !input.trim()}><ArrowUp size={20} /></button>
            <p>Sophie 可能会出错。实时回答请检查来源。</p>
          </form>
        </div>
        {route.kind === 'tasks' && <TaskWorkbench />}
        {route.kind === 'runs' && <RunRecordsPage currentSessionId={activeSessionId} onNavigate={navigateSophie} />}
        {route.kind === 'run-detail' && <RunRecordDetailPage messageId={route.messageId} onNavigate={navigateSophie} />}
        {route.kind === 'settings' && <SettingsWorkbench onNavigate={navigateSophie} />}
        {route.kind === 'knowledge-home' && <KnowledgeBaseListPage onNavigate={navigateSophie} />}
        {route.kind === 'knowledge-detail' && <KnowledgeBasePage knowledgeBaseId={route.knowledgeBaseId} onNavigate={navigateSophie} />}
        {(route.kind.startsWith('agent') || route.kind.startsWith('component')) && <SophieStudio route={route} onNavigate={navigateSophie}><AgentWorkspace route={route} onNavigate={navigateSophie} /></SophieStudio>}
      </main>
    </div>
  );
}
