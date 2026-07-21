export interface KnowledgeSettings {
  parser_profile: string;
  chunker_profile: string;
  embedding_profile: string;
  retrieval_profile: string;
}

export interface KnowledgeBase {
  knowledge_base_id: string;
  name: string;
  description: string;
  enabled: boolean;
  settings: KnowledgeSettings;
  document_count: number;
  ready_count: number;
  processing_count: number;
  failed_count: number;
  bound_agent_ids: string[];
  created_at?: string;
  updated_at?: string;
}

export interface KnowledgeDocument {
  document_id: string;
  knowledge_base_id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  enabled: boolean;
  lifecycle_status: 'active' | 'disabled' | 'deleting' | 'deleted';
  ingestion_status: 'queued' | 'running' | 'ready' | 'failed';
  ingestion_stage: string;
  progress: number;
  error_code?: string | null;
  error_message?: string | null;
  current_revision: number;
  active_index_version?: number | null;
  char_count: number;
  chunk_count: number;
  created_at?: string;
  updated_at?: string;
}

export interface KnowledgeChunk {
  chunk_id: string;
  chunk_index: number;
  content: string;
  token_count: number;
  page_number?: number | null;
  section_path?: string | null;
  index_version: number;
}

export interface KnowledgeCitation {
  citation_id: string;
  knowledge_base_id: string;
  document_id: string;
  document_revision: number;
  index_version: number;
  chunk_id: string;
  filename: string;
  content: string;
  page_number?: number | null;
  section_path?: string | null;
  score: number;
}

export interface KnowledgeRetrievalResult {
  query: string;
  citations: KnowledgeCitation[];
  degraded: boolean;
  degradation_reason?: string | null;
}

export interface KnowledgeBinding {
  binding_id: string;
  agent_id: string;
  knowledge_base_id: string;
  enabled: boolean;
}
