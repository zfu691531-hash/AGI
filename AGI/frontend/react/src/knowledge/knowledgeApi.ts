import type { ApiEnvelope } from '../types';
import { normalizeApiError } from '../api/client';
import type { KnowledgeBase, KnowledgeBinding, KnowledgeChunk, KnowledgeDocument, KnowledgeRetrievalResult } from './knowledgeTypes';

const knowledgeErrorMessages: Record<string, string> = {
  knowledge_base_write_failed: '知识库暂时无法创建，请稍后重试。',
  knowledge_base_update_failed: '知识库设置保存失败，请重试。',
  knowledge_base_delete_failed: '知识库删除失败，请重试。',
  knowledge_document_write_failed: '文档记录保存失败，请重新上传。',
  knowledge_revision_write_failed: '文档版本保存失败，请重新上传。',
  knowledge_job_write_failed: '处理任务创建失败，请重试。',
  knowledge_document_update_failed: '文档设置保存失败，请重试。',
  knowledge_document_retry_failed: '暂时无法重新处理文档，请稍后重试。',
  knowledge_document_delete_failed: '文档删除失败，请重试。',
  knowledge_vector_delete_failed: '文档索引清理失败，请重试。',
  knowledge_binding_write_failed: 'Agent 绑定失败，请重试。',
  knowledge_base_not_found: '这个知识库不存在或已被删除。',
  knowledge_document_not_found: '这个文档不存在或已被删除。',
  agent_not_found: '这个 Agent 不存在或已被删除。',
  unsupported_document_type: '暂不支持这种文件。请选择 TXT、Markdown、PDF 或 DOCX。',
  empty_document: '文件内容为空，请选择其他文件。',
  document_too_large: '文件超过 30 MB，请压缩或拆分后再上传。',
  duplicate_document: '相同内容的文档已经导入，无需重复上传。',
  invalid_base64_content: '文件读取失败，请重新选择文件。',
  'Internal Server Error': '知识库服务发生异常，请稍后重试。',
};

export function friendlyKnowledgeError(message: string): string {
  return knowledgeErrorMessages[message] || message;
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, { ...init, headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) } });
  } catch {
    throw new Error('无法连接本地知识库服务，请确认 Sophie 正在运行后重试。');
  }
  if (!response.ok) throw new Error(friendlyKnowledgeError(await normalizeApiError(response)));
  const payload = await response.json();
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
