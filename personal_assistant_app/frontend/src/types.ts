export type PageKey = "friend" | "work" | "learning" | "commerce" | "profile";

export interface MemorySource {
  id?: string;
  node_id?: string;
  title: string;
  content: string;
  scene?: string;
  confidence?: number;
  reason?: string;
}

export interface MemoryNode {
  node_id: string;
  title: string;
  content: string;
  scene: string;
  status: string;
  confidence: number;
  updated_at?: string;
  scope?: string;
  function?: string;
}

export interface FriendChatResponse {
  reply: string;
  session_id: string;
  trace_id: string;
  memory_candidates: Array<{ node_id: string; content?: string; title?: string; confidence?: number }>;
  memory_write_status: string;
  context_strategy?: {
    stable_prefix_sections: string[];
    dynamic_tail_sections: string[];
    recent_turns: number;
    cache_hint?: string;
  };
  agent_actions?: Array<{ target: string; detail: string; route: PageKey | string; status: string }>;
  llm?: ModelRouteStatus;
  multimodal?: ModelRouteStatus;
  asr?: {
    status: string;
    items: Array<{ name: string; text: string; model: string; provider: string }>;
  };
}

export interface ModelRouteStatus {
  status: string;
  provider?: string;
  base_url?: string;
  model?: string;
  capability?: string;
}

export interface ChatAttachment {
  kind: "image" | "video" | "audio";
  url: string;
  name: string;
  mime_type: string;
}

export interface WorkGenerateResponse {
  draft: string;
  copy_version: string;
  reasons: string[];
  risks: string[];
  memory_sources: MemorySource[];
  memory_write_status: string;
  trace_id: string;
}

export interface LearningResponse {
  answer: string;
  sources: Array<{ title: string; excerpt: string; score: number }>;
  next_steps: string[];
  memory_sources: MemorySource[];
  memory_write_status: string;
}

export interface LearningAsset {
  title: string;
  type: string;
  meta: string;
}

export interface LearningDocument {
  id: string;
  name: string;
  file_name: string;
  mime_type?: string;
  size: number;
  uploaded_at: string;
  status: string;
  parser?: string;
  chunk_count: number;
  section_count?: number;
  knowledge_count: number;
  summary: string;
}

export interface LearningPlanItem {
  id: string;
  time: string;
  title: string;
  detail: string;
  status: "next" | "planned" | "done" | "auto";
}

export interface LearningMindmapNode {
  id: string;
  title: string;
  detail: string;
  progress: number;
  children: LearningMindmapNode[];
}

export interface LearningFlashcard {
  id: string;
  front: string;
  back: string;
  source: string;
  mastery: number;
}

export interface LearningExercise {
  id: string;
  question: string;
  answer: string;
  explanation: string;
  source: string;
  last_score?: number | null;
  last_answer?: string;
  last_result?: "correct" | "wrong";
}

export interface LearningMistake {
  id: string;
  exercise_id: string;
  question: string;
  user_answer: string;
  correct_answer: string;
  explanation: string;
  score: number;
  created_at: string;
  status: string;
}

export interface LearningWorkspace {
  topic: string;
  stage: string;
  progress_percent: number;
  streak_days: number;
  daily_minutes: number;
  completion_date: string;
  current_lesson: {
    id: string;
    title: string;
    subtitle: string;
    duration_minutes: number;
    cases: number;
    practice_count: number;
  };
  mindmap_enabled: boolean;
  documents: LearningDocument[];
  plan: LearningPlanItem[];
  mindmap: LearningMindmapNode[];
  flashcards: LearningFlashcard[];
  exercises: LearningExercise[];
  mistakes: LearningMistake[];
  assets: LearningAsset[];
  last_summary: string;
}

export interface LearningExerciseResult {
  exercise_id: string;
  score: number;
  correct: boolean;
  feedback: string[];
  expected_answer: string;
}

export interface Product {
  sku_id: string;
  title: string;
  merchant_id: string;
  merchant_name: string;
  price: number;
  delivery_minutes: number;
  stock: number;
  tags: string[];
  reasons: string[];
  evidence_refs: string[];
  score?: number;
}

export interface CommerceRecommendResponse {
  trace_id: string;
  summary: string;
  products: Product[];
  decision_id?: string;
  fallback?: Record<string, boolean>;
}

export interface OrderDraft {
  order_id: string;
  trace_id: string;
  sku_id: string;
  title: string;
  merchant_name: string;
  quantity: number;
  total_price: number;
  status: string;
  fulfillment_status: string;
}

export interface Preference {
  key: string;
  label: string;
  description: string;
  enabled: boolean;
}

export interface ProfileUser {
  name: string;
  title: string;
  days_together: number;
  tags: string[];
  avatar?: string;
}

export interface PersonaItem {
  label: string;
  value: number;
}

export interface DiaryMessage {
  role: "ai" | "user";
  content: string;
}

export interface DiaryEntry {
  id: string;
  title: string;
  time: string;
  summary: string;
  content: string;
  tags: string[];
  messages: DiaryMessage[];
}

export interface KnowledgeFolder {
  name: string;
  count: number;
  description: string;
  scene?: string;
  query?: string;
}

export interface KnowledgeBaseMemoryResponse {
  folder: KnowledgeFolder;
  items: MemoryNode[];
}

export interface ProfileDashboard {
  user: ProfileUser;
  stats: {
    memory_count: number;
    milestones: number;
    profile_score: number;
    work_rules: number;
    learning_assets: number;
    commerce_memories: number;
  };
  persona: PersonaItem[];
  rules: string[];
  diary: DiaryEntry[];
  knowledge_base: KnowledgeFolder[];
  preferences: Preference[];
  daily_plan?: Array<{ id: string; time: string; title: string; detail: string; status: string }>;
  diary_schedule?: { enabled: boolean; time: string; last_run_date?: string };
}
