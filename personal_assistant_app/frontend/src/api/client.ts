import type {
  ChatAttachment,
  CommerceRecommendResponse,
  FriendChatResponse,
  LearningAsset,
  LearningDocument,
  LearningExerciseResult,
  LearningPlanItem,
  LearningResponse,
  LearningWorkspace,
  KnowledgeFolder,
  KnowledgeBaseMemoryResponse,
  MemoryNode,
  OrderDraft,
  Preference,
  PersonaItem,
  Product,
  ProfileDashboard,
  ProfileUser,
  WorkGenerateResponse,
} from "../types";

const API_BASE = import.meta.env.VITE_GATEWAY_API_BASE_URL ?? "http://127.0.0.1:8022";

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `HTTP ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export async function health(): Promise<Record<string, unknown>> {
  return parseResponse(await fetch(`${API_BASE}/health`));
}

export async function chatWithFriend(message: string, sessionId: string, allowMemoryWrite = true) {
  return parseResponse<FriendChatResponse>(
    await fetch(`${API_BASE}/v1/friend/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, session_id: sessionId, allow_memory_write: allowMemoryWrite }),
    }),
  );
}

export type FriendChatPayload = {
  message: string;
  session_id: string;
  allow_memory_write?: boolean;
  chat_mode?: "butler" | "friend" | "assistant" | "digital_twin";
  response_mode?: "quick" | "deep_think" | "web_search";
  agent_target?: "friend" | "work" | "learning" | "commerce" | "profile";
  allow_web_search?: boolean;
  conversation_summary?: string;
  conversation_history?: Array<{ role: "ai" | "user"; content: string }>;
  recent_turns?: number;
  attachments?: ChatAttachment[];
};

type StreamHandlers = {
  onMeta?: (meta: Record<string, unknown>) => void;
  onToken?: (delta: string) => void;
  onDone?: (response: Omit<FriendChatResponse, "reply">) => void;
};

function dispatchSseBlock(block: string, handlers: StreamHandlers) {
  const lines = block.split(/\r?\n/);
  let event = "message";
  const dataLines: string[] = [];
  for (const line of lines) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
  }
  if (!dataLines.length) return;
  const data = JSON.parse(dataLines.join("\n"));
  if (event === "meta") handlers.onMeta?.(data);
  if (event === "token") handlers.onToken?.(data.delta ?? "");
  if (event === "done") handlers.onDone?.(data);
  if (event === "error") throw new Error(data.message ?? "stream failed");
}

export async function streamChatWithFriend(payload: FriendChatPayload, handlers: StreamHandlers = {}) {
  const response = await fetch(`${API_BASE}/v1/friend/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok || !response.body) {
    return parseResponse<FriendChatResponse>(
      await fetch(`${API_BASE}/v1/friend/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    );
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split(/\n\n/);
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      dispatchSseBlock(block, handlers);
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) dispatchSseBlock(buffer, handlers);
}

export async function generateWork(payload: {
  task_type: "reply" | "report" | "meeting" | "task_plan" | "advice";
  context: string;
  counterpart: string;
  tone: string;
  material: string;
  allow_memory_write: boolean;
}) {
  return parseResponse<WorkGenerateResponse>(
    await fetch(`${API_BASE}/v1/work/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function askLearning(payload: {
  topic: string;
  question: string;
  material: string;
  output_mode: "qa" | "notes" | "mindmap" | "plan" | "quiz";
  allow_memory_write: boolean;
}) {
  return parseResponse<LearningResponse>(
    await fetch(`${API_BASE}/v1/learning/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function getLearningAssets() {
  const body = await parseResponse<{ items: LearningAsset[] }>(await fetch(`${API_BASE}/v1/learning/assets`));
  return body.items;
}

export async function getLearningWorkspace() {
  return parseResponse<LearningWorkspace>(await fetch(`${API_BASE}/v1/learning/workspace`));
}

export async function uploadLearningDocument(payload: {
  file_name: string;
  content: string;
  mime_type?: string;
  size?: number;
}) {
  return parseResponse<{ workspace: LearningWorkspace; document: LearningDocument; chunks: Array<Record<string, unknown>> }>(
    await fetch(`${API_BASE}/v1/learning/documents`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function uploadLearningFile(file: File) {
  const form = new FormData();
  form.append("file", file);
  return parseResponse<{ workspace: LearningWorkspace; document: LearningDocument; chunks: Array<Record<string, unknown>> }>(
    await fetch(`${API_BASE}/v1/learning/documents/upload`, {
      method: "POST",
      body: form,
    }),
  );
}

export async function updateLearningPlan(items: LearningPlanItem[]) {
  return parseResponse<LearningWorkspace>(
    await fetch(`${API_BASE}/v1/learning/plan`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items }),
    }),
  );
}

export async function updateLearningMindmapEnabled(enabled: boolean) {
  return parseResponse<LearningWorkspace>(
    await fetch(`${API_BASE}/v1/learning/mindmap-settings`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    }),
  );
}

export async function summarizeLearningDay(current_focus: string, minutes: number) {
  return parseResponse<{ workspace: LearningWorkspace; summary: string }>(
    await fetch(`${API_BASE}/v1/learning/summarize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current_focus, minutes }),
    }),
  );
}

export async function submitLearningExercise(exercise_id: string, answer: string) {
  return parseResponse<{ workspace: LearningWorkspace; result: LearningExerciseResult }>(
    await fetch(`${API_BASE}/v1/learning/exercises/submit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ exercise_id, answer }),
    }),
  );
}

export async function getCommerceHome() {
  return parseResponse<{ products: Product[]; categories: string[]; agent_steps: Array<Record<string, string>> }>(
    await fetch(`${API_BASE}/v1/commerce/home`),
  );
}

export async function recommendCommerce(text: string) {
  return parseResponse<CommerceRecommendResponse>(
    await fetch(`${API_BASE}/v1/commerce/recommend`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }),
  );
}

export async function createOrderDraft(traceId: string, skuId: string, quantity = 1) {
  return parseResponse<OrderDraft>(
    await fetch(`${API_BASE}/v1/commerce/orders/drafts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ trace_id: traceId, sku_id: skuId, quantity }),
    }),
  );
}

export async function getProfileDashboard() {
  return parseResponse<ProfileDashboard>(await fetch(`${API_BASE}/v1/profile/dashboard`));
}

export async function updateProfileUser(user: ProfileUser) {
  return parseResponse<ProfileDashboard>(
    await fetch(`${API_BASE}/v1/profile/me`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(user),
    }),
  );
}

export async function updatePersona(payload: { persona: PersonaItem[]; rules: string[] }) {
  return parseResponse<ProfileDashboard>(
    await fetch(`${API_BASE}/v1/profile/persona`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function createDiaryEntry(payload: {
  title: string;
  summary: string;
  content: string;
  tags: string[];
  messages: Array<{ role: "ai" | "user"; content: string }>;
}) {
  return parseResponse<ProfileDashboard>(
    await fetch(`${API_BASE}/v1/profile/diary`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function updateDiaryEntry(
  entryId: string,
  payload: {
    title: string;
    summary: string;
    content: string;
    tags: string[];
    messages: Array<{ role: "ai" | "user"; content: string }>;
  },
) {
  return parseResponse<ProfileDashboard>(
    await fetch(`${API_BASE}/v1/profile/diary/${encodeURIComponent(entryId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function deleteDiaryEntry(entryId: string) {
  return parseResponse<ProfileDashboard>(
    await fetch(`${API_BASE}/v1/profile/diary/${encodeURIComponent(entryId)}`, {
      method: "DELETE",
    }),
  );
}

export async function updateDiarySchedule(payload: { enabled: boolean; time: string }) {
  return parseResponse<ProfileDashboard>(
    await fetch(`${API_BASE}/v1/profile/diary/schedule`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function getKnowledgeBaseMemories(folderName: string) {
  const body = await parseResponse<KnowledgeBaseMemoryResponse>(
    await fetch(`${API_BASE}/v1/knowledge-base/${encodeURIComponent(folderName)}/memories`),
  );
  return body;
}

export async function updateKnowledgeFolder(folderName: string, folder: KnowledgeFolder) {
  return parseResponse<ProfileDashboard>(
    await fetch(`${API_BASE}/v1/profile/knowledge-base/${encodeURIComponent(folderName)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(folder),
    }),
  );
}

export async function listMemories(query = "") {
  const params = new URLSearchParams({ include_inactive: "true", limit: "80" });
  if (query.trim()) params.set("query", query.trim());
  const body = await parseResponse<{ items: MemoryNode[] }>(await fetch(`${API_BASE}/v1/memories?${params}`));
  return body.items;
}

export async function updateMemory(memoryId: string, content: string) {
  return parseResponse<Record<string, unknown>>(
    await fetch(`${API_BASE}/v1/memories/${memoryId}/update`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content }),
    }),
  );
}

export async function deleteMemory(memoryId: string) {
  return parseResponse<Record<string, unknown>>(
    await fetch(`${API_BASE}/v1/memories/${memoryId}`, {
      method: "DELETE",
    }),
  );
}

export async function updatePreference(key: string, enabled: boolean) {
  const body = await parseResponse<{ items: Preference[] }>(
    await fetch(`${API_BASE}/v1/preferences`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key, enabled }),
    }),
  );
  return body.items;
}
