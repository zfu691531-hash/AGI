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
  agent_id?: string | null;
}

export interface Message {
  id?: number;
  message_uuid?: string;
  session_uuid: string;
  role: 'user' | 'assistant' | 'system' | 'tool';
  content: string;
  content_type?: string;
  status?: string;
  duration_ms?: number;
  created_at?: string;
  runtime?: AnswerRuntime | null;
}

export interface AnswerRuntime {
  agent_id?: string;
  agent_name?: string;
  agent_version_id?: string;
  agent_version_number?: number;
  component_versions?: Record<string, string>;
  knowledge?: {
    degraded?: boolean;
    degradation_reason?: string | null;
    citations?: Array<Record<string, unknown>>;
    authorization?: {
      version?: string;
      agent_id?: string;
      bound_base_ids?: string[];
      eligible_base_ids?: string[];
      binding_ids?: string[];
      rejected?: Record<string, number>;
    } | null;
  } | null;
  route?: string;
  provider?: string;
  model?: string;
  duration_ms?: number;
  sources: SkillSource[];
  steps: SkillRun[];
  desktop_action?: Record<string, unknown> | null;
  registry?: RegistryTrace;
  context?: ContextTrace;
  agent?: AgentTrace;
  timing?: ProviderTiming;
  error?: string | { type?: string; message?: string };
  memory?: import('../memory/memoryTypes').MemoryTrace;
  memory_proposal?: import('../memory/memoryTypes').MemoryProposal | null;
  memory_activity?: { action: 'created'|'updated'|'unchanged'|'forget_detected'|'realtime_fast_path'|'low_signal_fast_path'|'memory_disabled'|'review_required'|'rejected'|'below_importance_threshold'|'below_confidence_threshold'; source?: 'model'|'memory_jury'|'fast_path'; memory_id?: string; title?: string; memory_type?: string; level?: number; scope?: string; confidence?: number; requires_review?: boolean; short_memory_preserved?: boolean; reason?: string } | null;
  postprocessing?: {
    status: 'queued' | 'running' | 'completed' | 'failed' | 'skipped';
    memory: 'queued' | 'running' | 'completed' | 'failed' | 'skipped';
    reason?: string | null;
    duration_ms?: number;
  };
  tool_confirmation?: { confirmation_id: string; summary: string; status: 'pending' | 'approved' | 'denied' };
  input?: VoiceInputTrace;
  voice_reply?: { status: string; provider?: string; playback_id?: string; error_msg?: string };
}

export interface ProviderTiming {
  queue_wait_ms?: number;
  ttft_ms?: number;
  inference_ms?: number;
  total_ms?: number;
  queued?: boolean;
  concurrency_limit?: number;
  response_ms?: number;
  postprocess_ms?: number | null;
  request_total_ms?: number | null;
}

export interface AgentTrace {
  version: string;
  max_iterations: number;
  iterations: number;
  stop_reason: string;
  calls: Array<{
    call_id: string;
    transport: 'mcp';
    server: string;
    tool: string;
    status: 'success' | 'failed';
    duration_ms: number;
    source_count: number;
  }>;
}

export interface ContextTrace {
  version: string;
  memory_needed: boolean;
  knowledge_needed: boolean;
  requires_local_model: boolean;
  counts: { memory?: number; knowledge?: number; tool_result?: number };
  items?: Array<{
    item_id: string;
    kind: 'memory' | 'knowledge' | 'tool_result';
    title: string;
    source: string;
    sensitivity: 'public' | 'private';
    cloud_allowed: boolean;
    score: number;
  }>;
}

export interface VoiceInputTrace {
  type: 'text' | 'voice_transcript';
  voice_input_id?: string;
  recording_duration_ms?: number;
  asr_provider?: string;
  asr_duration_ms?: number;
  refinement_status?: string;
  refinement_duration_ms?: number;
  was_edited?: boolean;
}

export interface VoiceInputDraft {
  voice_input_id: string;
  status: 'created' | 'uploaded' | 'transcribing' | 'refining' | 'ready' | 'failed' | 'cancelled' | 'sent';
  language: string;
  mime_type?: string;
  duration_ms?: number;
  raw_transcript: string;
  refined_transcript: string;
  refinement_status: string;
  asr_provider?: string;
  asr_duration_ms?: number;
  refinement_duration_ms?: number;
  was_edited: boolean;
  error_code?: string;
  error_message?: string;
  expires_at: number;
}

export interface RegistryTrace {
  snapshot_id?: string;
  component_versions?: Record<string, string>;
  prompt_versions?: Record<string, string>;
}

export type RunRecordStatus = 'success' | 'failed' | 'pending_confirmation';
export type RunRecordSort = 'attention' | 'newest' | 'oldest' | 'duration_desc';
export interface RunRecordRequest { message_uuid?: string; content: string; created_at?: string; }
export interface RunRecord extends Message {
  message_uuid: string;
  status?: RunRecordStatus;
  runtime: AnswerRuntime;
  request?: RunRecordRequest;
}
export interface RunRecordSummary {
  total: number;
  success: number;
  failed: number;
  pending_confirmation: number;
  attention: number;
}
export interface RunRecordEvaluation extends RunRecordSummary {
  completed: number;
  success_rate: number | null;
  duration_sample_count: number;
  average_duration_ms: number | null;
  p95_duration_ms: number | null;
  source_runs: number;
  source_rate: number | null;
  step_runs: number;
  step_rate: number | null;
}
export interface RunRouteStat {
  route: string;
  count: number;
  share: number;
  success: number;
  failed: number;
  average_duration_ms: number | null;
  duration_sample_count: number;
}
export interface RunRecordPage {
  items: RunRecord[];
  total: number;
  summary: RunRecordSummary;
  evaluation: RunRecordEvaluation;
  facets: { routes: string[]; route_stats: RunRouteStat[] };
}
export interface RunRecordFilters {
  status?: RunRecordStatus;
  attention?: boolean;
  route?: string;
  source?: boolean;
  steps?: boolean;
  session_uuid?: string;
  q?: string;
  sort?: RunRecordSort;
  limit?: number;
  offset?: number;
}

export interface ChatAnswer extends Message {
  role: 'assistant';
  loading?: boolean;
  error?: string;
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
  context?: ContextTrace;
}

export interface StreamChatRequest {
  message: string;
  input_type?: 'text' | 'voice_transcript' | 'realtime_voice';
  voice_input_id?: string;
  client_request_id?: string;
  agent_id?: string;
  memory_mode?: 'auto' | 'quick' | 'deep';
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
  status?: 'available' | 'degraded' | 'partial' | 'unavailable' | 'disabled' | 'planned';
  reason?: string;
  provider?: string;
  model?: string;
  missing_dependencies?: string[];
  [key: string]: unknown;
}

export interface DocumentCapabilities extends CapabilityItem {
  parsers: {
    txt: boolean;
    md: boolean;
    pdf: boolean;
    docx: boolean;
  };
}

export interface VoiceCapabilities extends CapabilityItem {
  input_enabled?: boolean;
  reply_enabled?: boolean;
  max_recording_seconds?: number;
}

export interface AGICapabilities {
  dependencies?: Record<string, { ready: boolean; required: boolean }>;
  chat: CapabilityItem;
  desktop: CapabilityItem;
  weather: CapabilityItem;
  news: CapabilityItem;
  drawing: CapabilityItem;
  voice: VoiceCapabilities;
  realtime_voice: CapabilityItem;
  documents: DocumentCapabilities;
  knowledge?: CapabilityItem;
  memory?: CapabilityItem;
  agents?: CapabilityItem;
  datasets?: CapabilityItem;
  hermes_desktop?: CapabilityItem;
  automation?: CapabilityItem;
  credentials?: CapabilityItem;
  office_connectors?: CapabilityItem;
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
  status: 'pending_confirmation' | 'in_progress' | 'scheduled' | 'completed' | 'failed';
  session_uuid?: string;
  source_text?: string;
  metadata: { next_step?: string; failure_reason?: string; suggested_by?: 'chat' | 'manual' };
  due_at?: string | null;
  triggered_at?: string | null;
  created_at?: string;
}

export type DatasetPurpose = 'fine_tuning' | 'evaluation' | 'both';
export type DatasetSource = 'manual' | 'file' | 'huggingface' | 'github' | 'url';

export interface DatasetSample {
  sample_uuid: string;
  sample_index: number;
  content: Record<string, unknown>;
  validation_status: 'valid' | 'warning';
  validation_issue?: string;
}

export interface DatasetJob {
  job_uuid: string;
  dataset_uuid: string;
  kind: 'fine_tuning' | 'agent_evaluation';
  status: 'waiting_for_executor' | 'queued' | 'running' | 'completed' | 'failed';
  target_id?: string;
  config: {
    dataset_sha256?: string;
    sample_count?: number;
    warning_count?: number;
    model?: string;
    train_split?: number;
    metric?: string;
    result_contract?: Record<string, unknown>;
  };
  run_message_uuid?: string;
  next_step: string;
  created_at?: string;
}

export interface Dataset {
  dataset_uuid: string;
  name: string;
  description: string;
  purpose: DatasetPurpose;
  source_type: DatasetSource;
  source_uri?: string;
  data_format: 'jsonl' | 'json' | 'csv';
  status: 'ready' | 'importing' | 'failed';
  sample_count: number;
  valid_count: number;
  warning_count: number;
  token_estimate: number;
  content_sha256?: string;
  schema: Record<string, string>;
  tags: string[];
  source_audit: {
    importer?: string;
    imported_at?: string;
    requested_uri?: string;
    resolved_uri?: string;
    content_bytes?: number;
  };
  samples?: DatasetSample[];
  jobs?: DatasetJob[];
  created_at?: string;
  updated_at?: string;
}

export interface SophieSettingsValues {
  answer_density: 'brief' | 'balanced' | 'detailed';
  network_policy: 'ask_when_realtime' | 'allow_realtime' | 'block_realtime';
  location_access: 'ask' | 'deny';
  desktop_permission_mode: 'unset' | 'auto_read_write' | 'confirm_writes' | 'confirm_all';
  notifications: 'off' | 'on';
  data_retention: 'standard' | 'minimal';
}
export interface SophieSettingsResponse { settings: SophieSettingsValues; source: 'persisted' | 'fallback'; capabilities: Record<string, { status: 'active' | 'planned'; message: string }>; }

export type ModelProviderId = 'qwen' | 'deepseek' | 'ollama';
export interface ModelProviderSettings {
  id: ModelProviderId;
  label: string;
  description: string;
  base_url: string;
  model: string;
  editable: boolean;
  testable: boolean;
  api_key_supported: boolean;
  api_key_configured: boolean;
  api_key_hint?: string | null;
  credential_source: 'macos_keychain' | 'project_env' | 'process_environment' | 'not_configured' | 'not_required';
  process_managed_fields: Array<'base_url' | 'model' | 'api_key'>;
  storage_location: string;
  effective_scope: string;
  restart_required: boolean;
}
export interface ModelProviderUpdate {
  base_url: string;
  model: string;
  api_key_action?: 'keep' | 'replace' | 'clear';
  api_key?: string;
}
export interface ModelProviderTestResult {
  provider_id: ModelProviderId;
  ok: boolean;
  code: 'connected' | 'rate_limited' | 'not_configured' | 'unauthorized' | 'unreachable' | 'invalid_configuration' | 'service_error';
  message: string;
  duration_ms: number;
}
