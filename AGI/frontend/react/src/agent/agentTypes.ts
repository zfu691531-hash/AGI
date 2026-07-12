export type AgentStatus = 'draft' | 'published' | 'archived';

export interface AgentPersonality {
  instructions: string;
  tone: string;
  answer_density: 'brief' | 'balanced' | 'detailed';
}

export interface AgentModelPolicy {
  route_preference: 'auto' | 'local' | 'cloud';
}

export interface AgentDraft {
  agent_id: string;
  name: string;
  description: string;
  avatar: string;
  status: AgentStatus;
  personality: AgentPersonality;
  model_policy: AgentModelPolicy;
  prompt_version_ids: string[];
  skill_version_ids: string[];
  test_cases: string[];
}

export interface AgentSummary {
  agent_id: string;
  name: string;
  description: string;
  avatar: string;
  status: AgentStatus;
  current_version_id: string | null;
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
}

export interface AgentPublishResult {
  applied: boolean;
  version: AgentVersion | null;
  error: string | null;
}
