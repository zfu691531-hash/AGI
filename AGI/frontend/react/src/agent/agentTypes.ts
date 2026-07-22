export type AgentStatus = 'draft' | 'published' | 'archived';

export interface AgentPersonality {
  instructions: string;
  tone: string;
  answer_density: 'brief' | 'balanced' | 'detailed';
}

export interface AgentModelPolicy {
  route_preference: 'auto' | 'local' | 'cloud';
}
export interface AgentMemoryPolicy { enabled:boolean; suggestion_enabled:boolean; default_mode:'auto'|'quick'|'deep'; max_recall:number; }

export type AgentActivationMode = 'sophie_decides' | 'explicit_only' | 'sophie_or_explicit';

export interface AgentActivationPolicy {
  mode: AgentActivationMode;
  delegation_description: string;
  trigger_phrases: string[];
}

export interface AgentDraft {
  agent_id: string;
  name: string;
  description: string;
  avatar: string;
  status: AgentStatus;
  personality: AgentPersonality;
  model_policy: AgentModelPolicy;
  activation_policy?: AgentActivationPolicy;
  memory_policy?: AgentMemoryPolicy;
  prompt_version_ids: string[];
  skill_version_ids: string[];
  tool_version_ids?: string[];
  mcp_tool_version_ids?: string[];
  test_cases: string[];
}

export interface AgentSummary {
  agent_id: string;
  name: string;
  description: string;
  avatar: string;
  status: AgentStatus;
  current_version_id: string | null;
  capability_counts?: Record<'prompt' | 'skill' | 'tool' | 'mcp', number>;
  activation_mode?: AgentActivationMode;
}

export interface AgentVersion extends AgentDraft {
  version_id: string;
  version_number: number;
  component_versions: Record<string, string>;
  published_at: string;
}

export interface AgentTestResult {
  ok: boolean;
  errors: Array<Record<string, string>>;
  checked_component_versions: string[];
  case_results?: Array<{ test_case: string; status: string; executed: boolean; verification: string; errors: string[] }>;
}

export interface AgentPublishResult {
  applied: boolean;
  version: AgentVersion | null;
  error: string | null;
}
