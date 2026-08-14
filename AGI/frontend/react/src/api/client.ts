import type {
  ApiEnvelope,
  AGICapabilities,
  AnswerRuntime,
  AuthUser,
  DocumentRecord,
  Dataset,
  DatasetJob,
  DatasetPurpose,
  DatasetSource,
  DrawingTask,
  Message,
  ModelProviderId,
  ModelProviderSettings,
  ModelProviderTestResult,
  ModelProviderUpdate,
  Note,
  RecalledMemory,
  RunRecord,
  RunRecordFilters,
  RunRecordPage,
  Session,
  SkillRun,
  SkillSource,
  SophieDiagnostics,
  SophieSettingsResponse,
  SophieSettingsValues,
  StreamChatRequest,
  Task,
  VoiceInputDraft,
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
  const isSophieRequest = path.startsWith('/agi') || path.startsWith('/sophie');
  if (token && !isSophieRequest) headers.set('Authorization', `Bearer ${token}`);

  const res = await fetch(path, { ...options, headers });
  if (res.status === 401 && retry && (await refreshToken())) {
    return request<T>(path, options, false);
  }
  if (!res.ok) {
    throw new Error(await normalizeApiError(res));
  }
  return res.json();
}

export async function normalizeApiError(response: Response): Promise<string> {
  const text = await response.text();
  if (text) {
    try {
      const payload = JSON.parse(text) as { detail?: string; message?: string };
      if (typeof payload.detail === 'string') return payload.detail;
      if (typeof payload.message === 'string') return payload.message;
    } catch {
      return text;
    }
    return text;
  }
  return response.statusText || '请求失败';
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

export type RealtimeVoiceSession = {
  url: string;
  token: string;
  room_name: string;
  participant_identity: string;
  agent_name: string;
  expires_at: number;
  transport: 'livekit-webrtc';
  microphone_active: false;
  desktop_control_enabled: boolean;
};

export async function createRealtimeVoiceSession(body: {
  session_uuid?: string;
  agent_id?: string;
  memory_mode: 'auto' | 'quick' | 'deep';
  voice_id: string;
  desktop_control_enabled: boolean;
}) {
  const res = await request<ApiEnvelope<RealtimeVoiceSession>>('/agi/voice/realtime/sessions', {
    method: 'POST',
    body: JSON.stringify(body),
  });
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

export async function getMessage(messageUuid: string) {
  const res = await request<ApiEnvelope<Message>>(`/agi/messages/${encodeURIComponent(messageUuid)}`);
  return res.data;
}

export async function listRunRecords(filters: RunRecordFilters = {}) {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined) query.set(key, String(value)); });
  const suffix = query.size ? `?${query.toString()}` : '';
  const res = await request<ApiEnvelope<RunRecordPage>>(`/agi/runs${suffix}`);
  return res.data;
}

export async function getRunRecord(messageUuid: string) {
  const res = await request<ApiEnvelope<RunRecord>>(`/agi/runs/${encodeURIComponent(messageUuid)}`);
  return res.data;
}

export async function resolveToolConfirmation(confirmationId: string, allow: boolean) {
  const res = await request<ApiEnvelope<{ message_uuid: string; session_uuid: string; answer: string; status: 'success' | 'failed'; runtime: AnswerRuntime }>>(
    `/agi/tool-confirmations/${encodeURIComponent(confirmationId)}/resolve`,
    { method: 'POST', body: JSON.stringify({ allow }) },
  );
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
  options: { signal?: AbortSignal } = {},
): Promise<{ terminalEvent: 'message_end' | 'error' | 'eof' }> {
  const res = await fetch('/agi/chat/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
    signal: options.signal,
  });
  if (!res.ok) throw new Error(await normalizeApiError(res));
  if (!res.body) throw new Error('服务器没有返回流式响应');

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let terminalEvent: 'message_end' | 'error' | 'eof' = 'eof';

  const emitFrame = (chunk: string) => {
    const lines = chunk.split('\n');
    const event = lines.find((line) => line.startsWith('event:'))?.slice(6).trim() || 'message';
    const dataLines = lines.filter((line) => line.startsWith('data:'));
    if (dataLines.length === 0) return false;
    try {
      const payload = JSON.parse(dataLines.map((line) => line.slice(5).trim()).join('\n'));
      onEvent(event, payload);
    } catch {
      throw new Error('流式响应格式错误，请重试。');
    }
    if (event === 'message_end' || event === 'error') {
      terminalEvent = event;
      return true;
    }
    return false;
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split('\n\n');
    buffer = chunks.pop() || '';
    for (const chunk of chunks) {
      if (!chunk.trim()) continue;
      if (emitFrame(chunk)) {
        await reader.cancel();
        return { terminalEvent };
      }
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) emitFrame(buffer);
  return { terminalEvent };
}

export async function createVoiceInput(language = 'zh') {
  const res = await request<ApiEnvelope<VoiceInputDraft>>('/agi/voice/inputs', {
    method: 'POST', body: JSON.stringify({ language }),
  });
  return res.data;
}

export async function uploadVoiceInputAudio(voiceInputId: string, audio: Blob, durationMs: number) {
  const form = new FormData();
  const extension = audio.type.includes('ogg') ? 'ogg' : audio.type.includes('mp4') ? 'm4a' : 'webm';
  form.append('audio', audio, `recording.${extension}`);
  form.append('duration_ms', String(durationMs));
  const res = await fetch(`/agi/voice/inputs/${encodeURIComponent(voiceInputId)}/audio`, { method: 'POST', body: form });
  if (!res.ok) throw new Error(await normalizeApiError(res));
  return ((await res.json()) as ApiEnvelope<VoiceInputDraft>).data;
}

export async function transcribeVoiceInput(voiceInputId: string, refine = true) {
  const res = await request<ApiEnvelope<VoiceInputDraft>>(`/agi/voice/inputs/${encodeURIComponent(voiceInputId)}/transcribe`, {
    method: 'POST', body: JSON.stringify({ refine }),
  });
  return res.data;
}

export async function updateVoiceTranscript(voiceInputId: string, text: string) {
  const res = await request<ApiEnvelope<VoiceInputDraft>>(`/agi/voice/inputs/${encodeURIComponent(voiceInputId)}/transcript`, {
    method: 'PATCH', body: JSON.stringify({ text }),
  });
  return res.data;
}

export async function cancelVoiceInput(voiceInputId: string) {
  const res = await request<ApiEnvelope<VoiceInputDraft>>(`/agi/voice/inputs/${encodeURIComponent(voiceInputId)}/cancel`, { method: 'POST' });
  return res.data;
}

export async function cancelRuntimeRequest(requestId: string) {
  const res = await request<ApiEnvelope<{ request_id: string; status: string }>>(`/agi/requests/${encodeURIComponent(requestId)}/cancel`, { method: 'POST' });
  return res.data;
}

export async function listNeuralVoices() {
  const res = await request<ApiEnvelope<{
    voices: Array<{ id: string; name: string; description: string; language: string }>;
    provider: string;
    runtime_installed: boolean;
    model_ready: boolean;
    worker_ready: boolean;
  }>>('/agi/voice/neural/voices');
  return res.data;
}

export async function synthesizeNeuralVoice(text: string, voice: string, instruct?: string, signal?: AbortSignal) {
  const res = await fetch('/agi/voice/neural/synthesize', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, voice, instruct }),
    signal,
  });
  if (!res.ok) throw new Error(await normalizeApiError(res));
  return {
    audio: await res.blob(),
    provider: res.headers.get('X-Sophie-Voice-Provider') || 'qwen3-tts-mlx',
    generationMs: Number(res.headers.get('X-Sophie-Generation-Ms') || 0),
  };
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

export async function listTasks(status?: Task['status']) {
  const query = status ? `?status=${status}` : '';
  const res = await request<ApiEnvelope<Task[]>>(`/agi/tasks${query}`);
  return res.data;
}

export async function createTask(body: { title: string; next_step?: string; due_at?: string }) {
  const res = await request<ApiEnvelope<Task>>('/agi/tasks', {
    method: 'POST',
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function updateTask(taskUuid: string, body: { status: Task['status'] | 'dismissed'; next_step?: string; failure_reason?: string; due_at?: string }) {
  const res = await request<ApiEnvelope<Task>>(`/agi/tasks/${encodeURIComponent(taskUuid)}`, { method: 'PATCH', body: JSON.stringify(body) });
  return res.data;
}

export async function listDatasets() {
  const res = await request<ApiEnvelope<Dataset[]>>('/agi/datasets');
  return res.data;
}

export async function getDataset(datasetUuid: string) {
  const res = await request<ApiEnvelope<Dataset>>(`/agi/datasets/${encodeURIComponent(datasetUuid)}`);
  return res.data;
}

export async function importDataset(body: {
  name: string;
  description?: string;
  purpose: DatasetPurpose;
  source_type: DatasetSource;
  source_uri?: string;
  data_format?: 'jsonl' | 'json' | 'csv';
  content?: string;
  tags?: string[];
}) {
  const res = await request<ApiEnvelope<Dataset>>('/agi/datasets/import', { method: 'POST', body: JSON.stringify(body) });
  return res.data;
}

export async function deleteDataset(datasetUuid: string) {
  const res = await request<ApiEnvelope<{ deleted: boolean; dataset_uuid: string }>>(`/agi/datasets/${encodeURIComponent(datasetUuid)}`, { method: 'DELETE' });
  return res.data;
}

export async function createDatasetJob(datasetUuid: string, body: {
  kind: DatasetJob['kind'];
  target_id?: string;
  model?: string;
  train_split?: number;
  metric?: string;
}) {
  const res = await request<ApiEnvelope<DatasetJob>>(`/agi/datasets/${encodeURIComponent(datasetUuid)}/jobs`, { method: 'POST', body: JSON.stringify(body) });
  return res.data;
}

export async function getSophieSettings() {
  const res = await request<ApiEnvelope<SophieSettingsResponse>>('/sophie/settings');
  return res.data;
}

export async function saveSophieSettings(body: Partial<SophieSettingsValues>) {
  const res = await request<ApiEnvelope<SophieSettingsResponse>>('/sophie/settings', { method: 'PUT', body: JSON.stringify(body) });
  return res.data;
}

export async function listModelProviders() {
  const res = await request<ApiEnvelope<ModelProviderSettings[]>>('/sophie/settings/model-providers');
  return res.data;
}

export async function saveModelProvider(providerId: ModelProviderId, body: ModelProviderUpdate) {
  const res = await request<ApiEnvelope<ModelProviderSettings>>(`/sophie/settings/model-providers/${providerId}`, {
    method: 'PUT',
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function testModelProvider(providerId: ModelProviderId, body: { base_url?: string; model?: string; api_key?: string }) {
  const res = await request<ApiEnvelope<ModelProviderTestResult>>(`/sophie/settings/model-providers/${providerId}/test`, {
    method: 'POST',
    body: JSON.stringify(body),
  });
  return res.data;
}
