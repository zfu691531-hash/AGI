import type { ApiEnvelope } from '../types';
import type { KnowledgeBase, KnowledgeBinding, KnowledgeChunk, KnowledgeDocument, KnowledgeRetrievalResult } from './knowledgeTypes';

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) }, ...init });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || `请求失败（${response.status}）`);
  return (payload as ApiEnvelope<T>).data;
}

export const listKnowledgeBases = () => api<KnowledgeBase[]>('/agi/knowledge-bases');
export const getKnowledgeBase = (id: string) => api<KnowledgeBase>(`/agi/knowledge-bases/${encodeURIComponent(id)}`);
export const createKnowledgeBase = (body: { name: string; description?: string }) => api<KnowledgeBase>('/agi/knowledge-bases', { method: 'POST', body: JSON.stringify(body) });
export const updateKnowledgeBase = (id: string, body: Partial<Pick<KnowledgeBase, 'name' | 'description' | 'enabled'>>) => api<KnowledgeBase>(`/agi/knowledge-bases/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(body) });
export const deleteKnowledgeBase = (id: string) => api<{ deleted: boolean }>(`/agi/knowledge-bases/${encodeURIComponent(id)}`, { method: 'DELETE' });
export const listKnowledgeDocuments = (id: string) => api<KnowledgeDocument[]>(`/agi/knowledge-bases/${encodeURIComponent(id)}/documents`);
export const listKnowledgeDocumentChunks = (kbId: string, documentId: string) => api<KnowledgeChunk[]>(`/agi/knowledge-bases/${encodeURIComponent(kbId)}/documents/${encodeURIComponent(documentId)}/chunks`);
export const setKnowledgeDocumentEnabled = (kbId: string, documentId: string, enabled: boolean) => api<KnowledgeDocument>(`/agi/knowledge-bases/${encodeURIComponent(kbId)}/documents/${encodeURIComponent(documentId)}`, { method: 'PATCH', body: JSON.stringify({ enabled }) });
export const retryKnowledgeDocument = (kbId: string, documentId: string) => api<KnowledgeDocument>(`/agi/knowledge-bases/${encodeURIComponent(kbId)}/documents/${encodeURIComponent(documentId)}/retry`, { method: 'POST' });
export const deleteKnowledgeDocument = (kbId: string, documentId: string) => api<{ deleted: boolean }>(`/agi/knowledge-bases/${encodeURIComponent(kbId)}/documents/${encodeURIComponent(documentId)}`, { method: 'DELETE' });
export const testKnowledgeRetrieval = (kbId: string, query: string) => api<KnowledgeRetrievalResult>(`/agi/knowledge-bases/${encodeURIComponent(kbId)}/retrieval-test`, { method: 'POST', body: JSON.stringify({ query }) });
export const listAgentKnowledgeBindings = (agentId: string) => api<KnowledgeBinding[]>(`/agi/agents/${encodeURIComponent(agentId)}/knowledge-bases`);
export const bindAgentKnowledge = (agentId: string, kbId: string) => api<KnowledgeBinding>(`/agi/agents/${encodeURIComponent(agentId)}/knowledge-bases/${encodeURIComponent(kbId)}`, { method: 'PUT' });
export const unbindAgentKnowledge = (agentId: string, kbId: string) => api<{ deleted: boolean }>(`/agi/agents/${encodeURIComponent(agentId)}/knowledge-bases/${encodeURIComponent(kbId)}`, { method: 'DELETE' });

function bytesToBase64(bytes: ArrayBuffer): string {
  const view = new Uint8Array(bytes);
  let binary = '';
  const step = 0x8000;
  for (let index = 0; index < view.length; index += step) binary += String.fromCharCode(...view.subarray(index, index + step));
  return btoa(binary);
}

export async function uploadKnowledgeDocument(kbId: string, file: File): Promise<KnowledgeDocument> {
  const content_base64 = bytesToBase64(await file.arrayBuffer());
  return api<KnowledgeDocument>(`/agi/knowledge-bases/${encodeURIComponent(kbId)}/documents`, {
    method: 'POST', body: JSON.stringify({ filename: file.name, mime_type: file.type || undefined, content_base64 }),
  });
}
