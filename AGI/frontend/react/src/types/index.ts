export interface ApiEnvelope<T> {
  data: T;
  msg?: string;
  status_code?: number;
}

export interface AuthUser {
  id: number;
  username: string;
  source_module: string;
  email?: string;
}

export interface Session {
  id?: number;
  session_uuid: string;
  title?: string;
  summary?: string;
  model_name?: string;
  status?: string;
  updated_at?: string;
}

export interface Message {
  id?: number;
  message_uuid?: string;
  session_uuid: string;
  role: 'user' | 'assistant' | 'system' | 'tool';
  content: string;
  content_type?: string;
  status?: string;
  created_at?: string;
}

export interface DrawingOutput {
  output_uuid?: string;
  image_url?: string;
  bucket_name?: string;
  object_name?: string;
  prompt?: string;
}

export interface DrawingTask {
  task_uuid: string;
  prompt: string;
  status: string;
  created_at?: string;
  error_msg?: string;
  outputs?: DrawingOutput[];
}

export interface RecalledMemory {
  memory_uuid?: string;
  memory_type?: string;
  title?: string;
  content?: string;
  distance?: number;
  score?: number;
}

export interface SkillSource {
  title: string;
  url?: string | null;
  source_type?: string;
  published_at?: string | null;
  snippet?: string | null;
  metadata?: Record<string, unknown>;
}

export interface SkillRun {
  run_uuid?: string;
  skill_name: string;
  title?: string;
  content?: string;
  status?: string;
  success?: boolean;
  duration_ms?: number;
  sources?: SkillSource[];
  output?: {
    title?: string;
    content?: string;
    success?: boolean;
    sources?: SkillSource[];
  };
  error_msg?: string | null;
}

export interface ChatStartPayload {
  session_uuid: string;
  message_uuid: string;
  recalled_memories?: RecalledMemory[];
  online_sources?: SkillSource[];
  sources?: SkillSource[];
  skill_runs?: SkillRun[];
  notes_created?: Note[];
  document_refs?: SkillSource[];
}

export interface StreamChatRequest {
  message: string;
  session_uuid?: string;
  is_thinking?: boolean;
  enable_voice_reply?: boolean;
  voice?: string;
  latitude?: number;
  longitude?: number;
  location_denied?: boolean;
}

export interface CapabilityItem {
  enabled: boolean;
  reason?: string;
  provider?: string;
  model?: string;
}

export interface DocumentCapabilities extends CapabilityItem {
  parsers: {
    txt: boolean;
    md: boolean;
    pdf: boolean;
    docx: boolean;
  };
}

export interface AGICapabilities {
  chat: CapabilityItem;
  desktop: CapabilityItem;
  weather: CapabilityItem;
  news: CapabilityItem;
  drawing: CapabilityItem;
  voice: CapabilityItem;
  documents: DocumentCapabilities;
}

export interface SophieRuntimeEvent {
  event_id: string;
  timestamp: string;
  component: string;
  event: string;
  status: string;
  duration_ms?: number | null;
  details: Record<string, unknown>;
}

export interface SophieDiagnostics {
  status: {
    backend: { active: boolean };
    runtime_log: { active: boolean; path: string; event_count: number };
    voice_listener: { active: boolean; microphone_active: boolean; pid?: number | null; updated_at?: string | null };
  };
  events: SophieRuntimeEvent[];
}

export interface DocumentRecord {
  document_uuid: string;
  filename: string;
  file_type: string;
  title?: string;
  status?: string;
  char_count?: number;
  chunk_count?: number;
  created_at?: string;
}

export interface Note {
  note_uuid: string;
  title: string;
  content: string;
  session_uuid?: string;
  message_uuid?: string;
  created_at?: string;
}

export interface Task {
  task_uuid: string;
  title: string;
  status: 'open' | 'done';
  session_uuid?: string;
  source_text?: string;
  created_at?: string;
}
