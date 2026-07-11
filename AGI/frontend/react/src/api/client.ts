import type {
  ApiEnvelope,
  AGICapabilities,
  AuthUser,
  DocumentRecord,
  DrawingTask,
  Message,
  Note,
  RecalledMemory,
  Session,
  SkillRun,
  SkillSource,
  SophieDiagnostics,
  StreamChatRequest,
  Task,
} from '../types';

const ACCESS_TOKEN_KEY = 'agi_access_token';
const REFRESH_TOKEN_KEY = 'agi_refresh_token';

export function getAccessToken() {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function setTokens(accessToken: string, refreshToken?: string) {
  localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
  if (refreshToken) localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
}

export function clearTokens() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const token = getAccessToken();
  const headers = new Headers(options.headers || {});
  headers.set('Content-Type', 'application/json');
  if (token) headers.set('Authorization', `Bearer ${token}`);

  const res = await fetch(path, { ...options, headers });
  if (res.status === 401 && retry && (await refreshToken())) {
    return request<T>(path, options, false);
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || res.statusText);
  }
  return res.json();
}

export async function refreshToken() {
  const refresh_token = localStorage.getItem(REFRESH_TOKEN_KEY);
  if (!refresh_token) return false;
  try {
    const res = await fetch('/api/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token }),
    });
    if (!res.ok) return false;
    const json = (await res.json()) as ApiEnvelope<{ access_token: string }>;
    if (json.data?.access_token) {
      setTokens(json.data.access_token);
      return true;
    }
  } catch {
    return false;
  }
  return false;
}

export async function register(username: string, password: string) {
  return request<ApiEnvelope<AuthUser>>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username, password, source_module: 'agi' }),
  });
}

export async function login(username: string, password: string) {
  const res = await request<ApiEnvelope<AuthUser & { access_token: string; refresh_token: string }>>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
  setTokens(res.data.access_token, res.data.refresh_token);
  return res.data;
}

export async function me() {
  const res = await request<ApiEnvelope<AuthUser>>('/api/auth/me');
  return res.data;
}

export async function getCapabilities() {
  const res = await request<ApiEnvelope<AGICapabilities>>('/agi/capabilities');
  return res.data;
}

export async function getSophieDiagnostics(limit = 30) {
  const res = await request<ApiEnvelope<SophieDiagnostics>>(`/sophie/diagnostics?limit=${limit}`);
  return res.data;
}

export async function listSessions() {
  const res = await request<ApiEnvelope<Session[]>>('/agi/sessions');
  return res.data;
}

export async function createSession(title?: string) {
  const res = await request<ApiEnvelope<Session>>('/agi/sessions', {
    method: 'POST',
    body: JSON.stringify({ title }),
  });
  return res.data;
}

export async function listMessages(sessionUuid: string) {
  const res = await request<ApiEnvelope<Message[]>>(`/agi/sessions/${sessionUuid}/messages`);
  return res.data;
}

export async function chat(message: string, session_uuid?: string) {
  const res = await request<ApiEnvelope<{
    session_uuid: string;
    answer: string;
    recalled_memories: RecalledMemory[];
    sources: SkillSource[];
    skill_runs: SkillRun[];
  }>>(
    '/agi/chat',
    {
      method: 'POST',
      body: JSON.stringify({ message, session_uuid }),
    }
  );
  return res.data;
}

export async function streamChat(
  body: StreamChatRequest,
  onEvent: (event: string, payload: any) => void,
  retry = true
) {
  const token = getAccessToken();
  const res = await fetch('/agi/chat/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
  if (res.status === 401 && retry && (await refreshToken())) {
    return streamChat(body, onEvent, false);
  }
  if (!res.ok || !res.body) throw new Error(await res.text());

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split('\n\n');
    buffer = chunks.pop() || '';
    for (const chunk of chunks) {
      const lines = chunk.split('\n');
      const event = lines.find((line) => line.startsWith('event:'))?.slice(6).trim() || 'message';
      const dataLine = lines.find((line) => line.startsWith('data:'));
      if (!dataLine) continue;
      onEvent(event, JSON.parse(dataLine.slice(5).trim()));
    }
  }
}

export async function createDrawing(prompt: string, session_uuid?: string) {
  const res = await request<ApiEnvelope<{ session_uuid: string; task_uuid: string; status: string; outputs: any[] }>>(
    '/agi/drawings',
    {
      method: 'POST',
      body: JSON.stringify({ prompt, session_uuid }),
    }
  );
  return res.data;
}

export async function listDrawings(sessionUuid?: string) {
  const query = sessionUuid ? `?session_uuid=${encodeURIComponent(sessionUuid)}` : '';
  const res = await request<ApiEnvelope<DrawingTask[]>>(`/agi/drawings${query}`);
  return res.data;
}

export async function getShortMemory(sessionUuid: string) {
  const res = await request<ApiEnvelope<Message[]>>(`/agi/memory/short-term/${sessionUuid}`);
  return res.data;
}

export async function recallMemory(query: string, sessionUuid?: string) {
  const params = new URLSearchParams({ query });
  if (sessionUuid) params.set('session_uuid', sessionUuid);
  const res = await request<ApiEnvelope<RecalledMemory[]>>(`/agi/memory/recall?${params.toString()}`);
  return res.data;
}

export async function listSkillRuns(sessionUuid: string) {
  const params = new URLSearchParams({ session_uuid: sessionUuid });
  const res = await request<ApiEnvelope<SkillRun[]>>(`/agi/skills/runs?${params.toString()}`);
  return res.data;
}

export async function listDocuments() {
  const res = await request<ApiEnvelope<DocumentRecord[]>>('/agi/documents');
  return res.data;
}

export async function uploadDocument(body: { filename: string; content_base64?: string; text?: string; session_uuid?: string; title?: string }) {
  const res = await request<ApiEnvelope<DocumentRecord & { chunks?: unknown[] }>>('/agi/documents/upload', {
    method: 'POST',
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function listNotes() {
  const res = await request<ApiEnvelope<Note[]>>('/agi/notes');
  return res.data;
}

export async function createNote(body: { title: string; content: string; session_uuid?: string; message_uuid?: string }) {
  const res = await request<ApiEnvelope<Note>>('/agi/notes', {
    method: 'POST',
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function listTasks(status?: 'open' | 'done') {
  const query = status ? `?status=${status}` : '';
  const res = await request<ApiEnvelope<Task[]>>(`/agi/tasks${query}`);
  return res.data;
}

export async function createTask(body: { title: string; session_uuid?: string; source_text?: string }) {
  const res = await request<ApiEnvelope<Task>>('/agi/tasks', {
    method: 'POST',
    body: JSON.stringify(body),
  });
  return res.data;
}
